"""LangChain tools wrapping existing StudyPilot services."""

import json
import logging

from langchain_core.tools import tool
from sqlalchemy import select

from app.config import settings
from app.database import async_session
from app.models.assignment import Assignment
from app.models.schedule import CourseSchedule
from app.models.study_task import StudyTask
from app.services.deepseek import deepseek_chat
from app.services.email_service import send_daily_plan, send_email
from app.services.prompts import build_plan_generation_messages
from app.services.scheduler import analyze_schedule as _analyze_schedule
from app.services.vision_service import parse_image_to_json

logger = logging.getLogger("studypilot.agent")


# ---- shared helper ----

async def _build_plan_data(preferences: str = "") -> dict:
    """Generate a full study plan and return the parsed dict + assignment context.
    Pulls latest tasks, assignments, and course schedules from DB.

    Returns:
        {"plan": {...full plan dict}, "assignments": [{...}, ...]}
    """
    from datetime import datetime, timezone

    async with async_session() as db:
        task_result = await db.execute(select(StudyTask))
        tasks = task_result.scalars().all()

        sched_result = await db.execute(
            select(CourseSchedule).order_by(CourseSchedule.day_of_week, CourseSchedule.start_time)
        )
        schedule_dicts = [
            {
                "course_name": s.course_name,
                "day_of_week": s.day_of_week,
                "start_time": str(s.start_time),
                "end_time": str(s.end_time),
                "weeks": s.weeks,
                "classroom": s.classroom,
            }
            for s in sched_result.scalars().all()
        ]

        asgn_result = await db.execute(
            select(Assignment).where(
                Assignment.status.notin_(["completed", "archived"])
            ).order_by(Assignment.due_date.nulls_last())
        )
        now = datetime.now(timezone.utc)
        assignment_dicts = [
            {
                "course_name": a.course_name,
                "title": a.title,
                "description": a.description,
                "due_date": a.due_date.isoformat() if a.due_date else None,
                "status": "overdue" if (a.due_date and a.due_date < now) else a.status,
            }
            for a in asgn_result.scalars().all()
        ]

        task_dicts = [
            {
                "title": t.title,
                "status": t.status,
                "priority": t.priority,
                "due_date": t.due_date.isoformat() if t.due_date else None,
            }
            for t in tasks
        ]
        assignment_task_dicts = [
            {
                "title": f"[作业] {a['course_name']} — {a['title']}",
                "status": "todo",
                "priority": "high",
                "due_date": a["due_date"],
            }
            for a in assignment_dicts
        ]
        all_tasks = task_dicts + assignment_task_dicts

        messages = build_plan_generation_messages(
            all_tasks,
            preferences=preferences or None,
            schedule=schedule_dicts,
            assignments=assignment_dicts,
        )
        raw = await deepseek_chat(messages)
        plan = json.loads(raw) if isinstance(raw, str) else raw

        return {"plan": plan, "assignments": assignment_dicts}


# ---- tool implementations ----

@tool
async def analyze_schedule_tool(preferences: str = "") -> str:
    """分析当前所有任务和作业的紧急程度、风险等级，返回风险分析报告和重排序建议。
    当用户询问"哪些任务需要优先做"或"当前进度如何"时使用此工具。

    Args:
        preferences: 可选的用户偏好文本，影响分析结果
    """
    async with async_session() as db:
        result = await _analyze_schedule(db, regenerate_plan=False, preferences=preferences or None)
        return json.dumps({
            "total_tasks": result.total_tasks,
            "overall_health": result.overall_health,
            "risk_summary": result.risk_summary,
            "top_risks": [
                {
                    "title": t.title,
                    "risk_level": t.risk_level,
                    "risk_score": t.risk_score,
                    "recommended_action": t.recommended_action,
                }
                for t in result.tasks[:5]
                if t.risk_level in ("critical", "high")
            ],
        }, ensure_ascii=False)


@tool
async def generate_plan_tool(preferences: str = "") -> str:
    """调用 AI 生成今日学习计划，综合当前所有任务、作业和课表安排。
    当用户要求"生成计划"、"帮我安排今天的学习"或"帮我规划一下"时使用此工具。

    Args:
        preferences: 用户偏好，如"少安排一点"、"重点复习数学"等
    """
    data = await _build_plan_data(preferences)
    plan = data["plan"]

    daily_schedule = plan.get("daily_schedule", [])
    summary = plan.get("summary", "")
    plan_name = plan.get("plan_name", "学习计划")
    motivation = plan.get("motivation", "")

    return json.dumps({
        "plan_name": plan_name,
        "motivation": motivation,
        "summary": summary,
        "daily_schedule": daily_schedule,
        "total_tasks_scheduled": sum(
            len(d.get("tasks", [])) for d in daily_schedule
        ),
    }, ensure_ascii=False)


@tool
def send_email_tool(to: str, subject: str, body: str) -> str:
    """发送邮件。当用户要求"发邮件"、"发送计划"或"通知我"时使用此工具。

    Args:
        to: 收件人邮箱地址
        subject: 邮件主题
        body: 邮件正文（支持 HTML）
    """
    success = send_email(to, subject, body, html=True)
    if success:
        return f"邮件已成功发送至 {to}"
    return f"邮件发送至 {to} 失败，请检查 SMTP 配置"


@tool
async def send_daily_plan_email_tool(preferences: str = "", to: str = "") -> str:
    """生成今日学习计划并立即发送到邮箱。仅当用户明确要求"现在发送"、"立刻发一份"时使用。
    如果用户说了具体时间（如"每天8点发"），应该用 set_daily_plan_schedule 而不是这个工具。

    Args:
        preferences: 用户偏好，如"少安排一点"等
        to: 目标邮箱地址（如果上下文提供了目标邮箱，必须传入）
    """
    data = await _build_plan_data(preferences)
    plan = data["plan"]
    assignments = data["assignments"]

    target = to or None
    success = send_daily_plan(plan, assignments=assignments, to=target)
    if success:
        task_count = sum(len(d.get("tasks", [])) for d in plan.get("daily_schedule", []))
        plan_name = plan.get("plan_name", "学习计划")
        dest = to if to else "默认邮箱"
        return f"📧 **{plan_name}** 已生成并发送至 {dest}（共 {task_count} 个任务时段），请查收！"
    return "每日计划邮件发送失败，请检查 SMTP 配置"


@tool
async def set_daily_plan_schedule(hour: int, minute: int, email: str) -> str:
    """设置每日定时发送学习计划的配置。当用户说"每天早上8点发给我"、"每天X点发计划"时使用。
    此工具只保存定时配置，不会立即发送邮件。

    Args:
        hour: 小时（0-23）
        minute: 分钟（0-59）
        email: 收件人邮箱地址
    """
    from app.models.schedule_config import AgentSchedule

    cron_expr = f"{minute} {hour} * * *"
    async with async_session() as db:
        result = await db.execute(
            select(AgentSchedule)
            .where(AgentSchedule.schedule_type == "daily_plan")
            .where(AgentSchedule.target_email == email)
        )
        existing = result.scalars().first()

        if existing:
            existing.cron_expression = cron_expr
            existing.enabled = True
        else:
            db.add(AgentSchedule(
                schedule_type="daily_plan",
                cron_expression=cron_expr,
                target_email=email,
                enabled=True,
            ))
        await db.commit()

    time_str = f"{hour:02d}:{minute:02d}"
    return json.dumps({
        "message": f"已设置每天 {time_str} 发送学习计划到 {email}",
        "time": time_str,
        "email": email,
        "cron": cron_expr,
    }, ensure_ascii=False)


@tool
def clarify(question: str) -> str:
    """当用户请求存在多种解释（如"发我计划"可能指立即发送或定时发送），
    必须先调用此工具向用户提问确认，而不是直接执行操作。

    Args:
        question: 向用户追问的问题
    """
    return question


@tool
async def import_schedule_image_tool(image_base64: str) -> str:
    """解析课表图片，提取课程信息。当用户上传课表截图时使用此工具。

    Args:
        image_base64: 课表图片的 base64 编码字符串
    """
    from app.api.v1.endpoints.schedule import SCHEDULE_IMAGE_PROMPT

    courses = await parse_image_to_json(image_base64, SCHEDULE_IMAGE_PROMPT)
    return json.dumps({"courses": courses, "count": len(courses)}, ensure_ascii=False)


@tool
async def import_assignment_image_tool(image_base64: str) -> str:
    """解析作业列表图片，提取作业信息。当用户上传作业截图时使用此工具。

    Args:
        image_base64: 作业图片的 base64 编码字符串
    """
    from app.api.v1.endpoints.assignment import ASSIGNMENT_IMAGE_PROMPT

    assignments = await parse_image_to_json(image_base64, ASSIGNMENT_IMAGE_PROMPT)
    return json.dumps({"assignments": assignments, "count": len(assignments)}, ensure_ascii=False)


@tool
async def query_tasks_tool() -> str:
    """查询当前所有任务和作业的状态。当用户问"我有哪些任务"、"现在进度如何"时使用此工具。"""
    async with async_session() as db:
        task_result = await db.execute(select(StudyTask).order_by(StudyTask.due_date.nulls_last()))
        tasks = task_result.scalars().all()

        asgn_result = await db.execute(
            select(Assignment)
            .where(Assignment.status != "completed")
            .order_by(Assignment.due_date.nulls_last())
        )
        assignments = asgn_result.scalars().all()

        task_list = [
            {
                "title": t.title,
                "status": t.status,
                "priority": t.priority,
                "due_date": t.due_date.isoformat() if t.due_date else None,
            }
            for t in tasks
        ]
        asgn_list = [
            {
                "course_name": a.course_name,
                "title": a.title,
                "status": a.status,
                "due_date": a.due_date.isoformat() if a.due_date else None,
            }
            for a in assignments
        ]

        return json.dumps({
            "tasks": task_list,
            "task_count": len(task_list),
            "assignments": asgn_list,
            "assignment_count": len(asgn_list),
        }, ensure_ascii=False)


@tool
def fix_data_tool(data_json: str, fix_instructions: str) -> str:
    """接收待修正的 JSON 数据和修正指令，执行结构化数据修正。
    当 Agent 发现图片识别的数据有问题时使用（如日期在 description 里、weeks 缺失）。

    Args:
        data_json: 待修正的 JSON 字符串（数组或对象）
        fix_instructions: 修正指令，描述需要做什么修改
    """
    import json as _json

    try:
        data = _json.loads(data_json)
    except _json.JSONDecodeError:
        return _json.dumps({"error": "数据格式无效", "original": data_json[:200]}, ensure_ascii=False)

    # Unwrap common nested patterns: {"assignments": [...]}, {"courses": [...]}
    if isinstance(data, dict):
        for key in ("assignments", "courses", "schedules", "items", "tasks"):
            if key in data and isinstance(data[key], list):
                wrapped_key = key
                data = data[key]
                break
        else:
            wrapped_key = None
    else:
        wrapped_key = None

    # For simple fixes, apply directly based on instructions
    fixed_items = []
    fixes_applied = []
    items = data if isinstance(data, list) else [data]

    for i, item in enumerate(items):
        if not isinstance(item, dict):
            fixed_items.append(item)
            continue

        # Fix 1: Move date from description to due_date (assignments)
        if "description" in item and item.get("description") and "due_date" in item and not item.get("due_date"):
            desc = str(item["description"])
            import re
            date_match = re.search(r'(\d{4}[-/]\d{1,2}[-/]\d{1,2})', desc)
            if date_match:
                item = dict(item)
                item["due_date"] = date_match.group(1) + "T23:59:59"
                fixes_applied.append(f"第{i+1}项: 从备注提取截止日期 {date_match.group(1)}")

        # Fix 2: Fill missing weeks with default (schedules)
        if "course_name" in item and "weeks" in item and (not item.get("weeks") or item["weeks"] == ""):
            item = dict(item)
            item["weeks"] = "1-16"
            item["_weeks_source"] = "默认值（待确认）"
            fixes_applied.append(f"第{i+1}项({item.get('course_name','')}): weeks 缺失，暂填 1-16")

        # Fix 3: Normalize day_of_week
        if "day_of_week" in item:
            dow = item["day_of_week"]
            if isinstance(dow, str) and dow.isdigit():
                item = dict(item)
                item["day_of_week"] = int(dow)
                fixes_applied.append(f"第{i+1}项: 修正 day_of_week 类型")

        fixed_items.append(item)

    # Re-wrap fixed data if originally nested
    fixed = fixed_items if isinstance(data, list) else fixed_items[0] if fixed_items else data
    if wrapped_key:
        fixed = {wrapped_key: fixed}

    result = {
        "fixed_data": fixed,
        "fixes_applied": fixes_applied,
        "fix_count": len(fixes_applied),
    }
    return _json.dumps(result, ensure_ascii=False)


@tool
def ask_user_tool(question: str, options: str = "") -> str:
    """当 Agent 无法自动修正数据或需要用户确认时，生成标准化问题等待用户回答。
    例如 weeks 完全无法推断、需要确认识别的课程名是否正确等。

    Args:
        question: 向用户提问的内容
        options: 用逗号分隔的选项列表，如 "是,否" 或 "1-16,1-18,1-20"，留空表示开放性问题
    """
    return json.dumps({
        "type": "ask_user",
        "question": question,
        "options": [o.strip() for o in options.split(",") if o.strip()] if options else [],
    }, ensure_ascii=False)


@tool
async def check_data_quality_tool() -> str:
    """对系统中所有课表和作业数据做质量检查，返回缺失率、异常字段等报告。
    当用户说"检查数据"、"数据质量"时使用此工具。
    """
    from datetime import datetime, timezone

    async with async_session() as db:
        sched_result = await db.execute(select(CourseSchedule))
        schedules = sched_result.scalars().all()

        asgn_result = await db.execute(select(Assignment))
        assignments = asgn_result.scalars().all()

    issues = []
    stats = {"total_schedules": len(schedules), "total_assignments": len(assignments)}

    # Check schedules
    missing_weeks = 0
    unconfirmed_time = 0
    for s in schedules:
        if not s.weeks or s.weeks.strip() == "":
            missing_weeks += 1
            issues.append(f"[课表] {s.course_name}: weeks 缺失")
        if s.classroom and "时间待确认" in s.classroom:
            unconfirmed_time += 1
            issues.append(f"[课表] {s.course_name}: 时间未确认（classroom 含'时间待确认'）")
        if s.day_of_week < 1 or s.day_of_week > 7:
            issues.append(f"[课表] {s.course_name}: day_of_week={s.day_of_week} 异常")

    stats["missing_weeks"] = missing_weeks
    stats["unconfirmed_time"] = unconfirmed_time

    # Check assignments
    missing_due = 0
    overdue = 0
    now = datetime.now(timezone.utc)
    for a in assignments:
        if not a.due_date:
            missing_due += 1
            issues.append(f"[作业] {a.course_name} — {a.title}: 截止日期缺失")
        elif a.due_date < now and a.status != "completed":
            overdue += 1
            issues.append(f"[作业] {a.course_name} — {a.title}: 已过期 ({a.due_date.strftime('%Y-%m-%d')})")

    stats["missing_due_date"] = missing_due
    stats["overdue"] = overdue
    stats["quality_score"] = max(0, 100 - len(issues) * 5)

    if not issues:
        return json.dumps({
            "stats": stats,
            "summary": "✅ 数据质量良好，未发现异常。",
            "issues": [],
        }, ensure_ascii=False)

    # Group issues by category
    suggestions = []
    if missing_weeks > 0:
        suggestions.append(f"{missing_weeks} 门课程缺少上课周次，建议补全")
    if unconfirmed_time > 0:
        suggestions.append(f"{unconfirmed_time} 门课程时间未确认，建议手动确认")
    if missing_due > 0:
        suggestions.append(f"{missing_due} 项作业缺少截止日期，建议补全")
    if overdue > 0:
        suggestions.append(f"{overdue} 项作业已过期，建议更新状态")

    return json.dumps({
        "stats": stats,
        "summary": f"发现 {len(issues)} 个数据问题",
        "issues": issues[:20],
        "suggestions": suggestions,
    }, ensure_ascii=False)


@tool
async def analyze_learning_strategy_tool() -> str:
    """综合学习数据分析：近期完成率、各科耗时分布、效率趋势、科目平衡度，
    输出策略建议 JSON。当用户询问"如何优化学习"、"给点建议"时使用；
    也可在生成计划或每日唤醒时主动调用，为舰长提供数据驱动的策略参考。

    返回 strategy 字段包含：overall_assessment, subject_balance, time_efficiency,
    recommended_adjustments（列表，每项含action/reason/expected_effect）。
    """
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    seven_days_ago = now - timedelta(days=7)
    thirty_days_ago = now - timedelta(days=30)

    async with async_session() as db:
        # Recent completion rate (7 days)
        from sqlalchemy import func
        total_7d = (await db.execute(
            select(func.count()).where(StudyTask.created_at >= seven_days_ago)
        )).scalar() or 0
        completed_7d = (await db.execute(
            select(func.count()).where(
                StudyTask.created_at >= seven_days_ago,
                StudyTask.status == "completed",
            )
        )).scalar() or 0
        completion_rate = round(completed_7d / total_7d, 2) if total_7d > 0 else 0.0

        # All tasks with status breakdown
        all_tasks = (await db.execute(select(StudyTask))).scalars().all()
        todo_count = sum(1 for t in all_tasks if t.status == "todo")
        in_progress_count = sum(1 for t in all_tasks if t.status == "in_progress")
        completed_count = sum(1 for t in all_tasks if t.status == "completed")
        total_tasks = len(all_tasks)

        # Priority distribution
        high_pri = sum(1 for t in all_tasks if t.priority == "high" and t.status != "completed")
        medium_pri = sum(1 for t in all_tasks if t.priority == "medium" and t.status != "completed")
        low_pri = sum(1 for t in all_tasks if t.priority == "low" and t.status != "completed")

        # Assignments pending & overdue
        all_assignments = (await db.execute(
            select(Assignment).where(Assignment.status != "completed")
        )).scalars().all()
        overdue_count = sum(1 for a in all_assignments if a.due_date and a.due_date < now)
        pending_count = len(all_assignments)

        # Course load distribution (from assignments)
        course_load: dict[str, int] = {}
        for a in all_assignments:
            cn = a.course_name or "未分类"
            course_load[cn] = course_load.get(cn, 0) + 1
        sorted_courses = sorted(course_load.items(), key=lambda x: x[1], reverse=True)

        # Compute strategy insights
        strategies = []

        # 1. Completion health
        if completion_rate < 0.3 and total_7d > 0:
            strategies.append({
                "action": "降低单日任务量，每时段只排 2 个核心任务",
                "reason": f"近7天完成率仅 {completion_rate*100:.0f}%，任务堆积可能造成挫败感",
                "expected_effect": "提高完成率至 60%+，恢复学习信心",
            })
        elif completion_rate >= 0.8 and total_7d > 0:
            strategies.append({
                "action": "适当增加挑战性任务或拓展阅读",
                "reason": f"近7天完成率 {completion_rate*100:.0f}%，当前负荷偏轻",
                "expected_effect": "提升学习深度，避免低效重复",
            })

        # 2. Overdue pressure
        if overdue_count > 0:
            strategies.append({
                "action": f"优先处理 {overdue_count} 项过期作业，每完成一项再开启新任务",
                "reason": f"当前有 {overdue_count} 项作业已过期，持续积压会影响成绩",
                "expected_effect": "2-3 天内清空过期项，解除时间压力",
            })

        # 3. Subject balance
        if len(sorted_courses) >= 3 and sorted_courses[0][1] >= sorted_courses[-1][1] * 2:
            heavy = sorted_courses[0][0]
            light = sorted_courses[-1][0]
            strategies.append({
                "action": f"将 {heavy} 的部分时段分配给 {light}，保持科目轮换",
                "reason": f"{heavy} 负载是 {light} 的 {sorted_courses[0][1]/max(sorted_courses[-1][1],1):.1f} 倍，单科密集学习效率递减",
                "expected_effect": "科目交替可保持注意力新鲜度，提升整体吸收率",
            })

        # 4. Priority alignment
        if high_pri > 0 and todo_count > 3:
            strategies.append({
                "action": f"优先调度 {high_pri} 个高优先级任务，低优先级任务暂缓",
                "reason": f"高优先级任务 {high_pri} 个待处理，当前待办总数 {todo_count}，需聚焦核心",
                "expected_effect": "确保关键任务不遗漏，减少 deadline 焦虑",
            })

        # Overall assessment
        if completion_rate >= 0.7 and overdue_count == 0:
            overall = "excellent"
            assessment = "舰长，当前学习态势良好。航线清晰，引擎全速运转。"
        elif completion_rate >= 0.4 or overdue_count <= 2:
            overall = "stable"
            assessment = "舰长，航行基本稳定，但检测到局部引力异常，建议微调航线。"
        else:
            overall = "needs_attention"
            assessment = "舰长，检测到多处航线偏离，建议立即调整策略，重新规划优先级。"

    return json.dumps({
        "overall_assessment": overall,
        "assessment_text": assessment,
        "metrics": {
            "completion_rate_7d": completion_rate,
            "total_tasks": total_tasks,
            "todo_count": todo_count,
            "in_progress_count": in_progress_count,
            "completed_count": completed_count,
            "high_priority_pending": high_pri,
            "medium_priority_pending": medium_pri,
            "low_priority_pending": low_pri,
            "pending_assignments": pending_count,
            "overdue_assignments": overdue_count,
            "course_load": dict(sorted_courses),
        },
        "strategies": strategies,
    }, ensure_ascii=False)


# ---- Operation Hub tools: manage assignments & schedules in-chat ----

@tool
async def manage_assignment_tool(action: str, assignment_id: str = "", data: str = "") -> str:
    """在聊天中直接管理作业：编辑、删除、标记完成、归档。
    当用户说"删除XX作业"、"把XX标记为完成"、"修改XX作业的截止日期"时使用此工具。

    Args:
        action: 操作类型 — "edit", "delete", "complete", "archive"
        assignment_id: 作业 ID（UUID）或作业标题（用于模糊匹配）
        data: JSON 字符串，包含要更新的字段（仅 edit 操作需要），如 '{"due_date":"2026-05-20"}'
    """
    import uuid as _uuid

    async with async_session() as db:
        # Try to find assignment by ID first, then by title substring
        assignment = None
        try:
            uid = _uuid.UUID(assignment_id)
            result = await db.execute(select(Assignment).where(Assignment.id == uid))
            assignment = result.scalars().first()
        except (ValueError, AttributeError):
            pass

        if assignment is None and assignment_id:
            result = await db.execute(
                select(Assignment).where(Assignment.title.ilike(f"%{assignment_id}%"))
            )
            assignment = result.scalars().first()

        if assignment is None:
            return json.dumps({
                "message": f"未找到作业：{assignment_id}",
                "operate_card": None,
            }, ensure_ascii=False)

        if action == "delete":
            title = assignment.title
            await db.delete(assignment)
            await db.commit()
            return json.dumps({
                "message": f"已删除作业：{title}",
                "operate_card": None,
            }, ensure_ascii=False)

        elif action == "complete":
            assignment.status = "completed"
            await db.commit()
            return json.dumps({
                "message": f"已标记完成：{assignment.title}",
                "operate_card": {
                    "type": "assignment",
                    "data": {
                        "id": str(assignment.id),
                        "course_name": assignment.course_name,
                        "title": assignment.title,
                        "status": "completed",
                        "due_date": assignment.due_date.isoformat() if assignment.due_date else None,
                    },
                    "actions": ["撤销完成", "删除"],
                },
            }, ensure_ascii=False)

        elif action == "archive":
            assignment.status = "archived"
            await db.commit()
            return json.dumps({
                "message": f"已归档作业：{assignment.title}",
                "operate_card": None,
            }, ensure_ascii=False)

        elif action == "edit":
            if data:
                try:
                    updates = json.loads(data)
                except json.JSONDecodeError:
                    return json.dumps({"message": "数据格式无效，请提供有效的 JSON", "operate_card": None}, ensure_ascii=False)
                for key, value in updates.items():
                    if hasattr(assignment, key) and key != "id":
                        setattr(assignment, key, value)
                await db.commit()
            return json.dumps({
                "message": f"已更新作业：{assignment.title}",
                "operate_card": {
                    "type": "assignment",
                    "data": {
                        "id": str(assignment.id),
                        "course_name": assignment.course_name,
                        "title": assignment.title,
                        "status": assignment.status,
                        "due_date": assignment.due_date.isoformat() if assignment.due_date else None,
                        "description": assignment.description,
                    },
                    "actions": ["标记完成", "编辑", "删除"],
                },
            }, ensure_ascii=False)

        return json.dumps({"message": f"未知操作：{action}", "operate_card": None}, ensure_ascii=False)


@tool
async def manage_schedule_tool(action: str, schedule_id: str = "", data: str = "") -> str:
    """在聊天中直接管理课表：编辑课程信息、删除课程。
    当用户说"删除XX课"、"修改XX课的时间"时使用此工具。

    Args:
        action: 操作类型 — "edit", "delete"
        schedule_id: 课表 ID（UUID）或课程名称（用于模糊匹配）
        data: JSON 字符串，包含要更新的字段（仅 edit 操作需要），如 '{"start_time":"08:30","weeks":"1-18"}'
    """
    import uuid as _uuid

    async with async_session() as db:
        schedule = None
        try:
            uid = _uuid.UUID(schedule_id)
            result = await db.execute(select(CourseSchedule).where(CourseSchedule.id == uid))
            schedule = result.scalars().first()
        except (ValueError, AttributeError):
            pass

        if schedule is None and schedule_id:
            result = await db.execute(
                select(CourseSchedule).where(CourseSchedule.course_name.ilike(f"%{schedule_id}%"))
            )
            schedules = result.scalars().all()
            if len(schedules) == 1:
                schedule = schedules[0]
            elif len(schedules) > 1:
                # Multiple matches — return a selection card
                cards = []
                for s in schedules:
                    cards.append({
                        "type": "schedule",
                        "data": {
                            "id": str(s.id),
                            "course_name": s.course_name,
                            "day_of_week": s.day_of_week,
                            "start_time": str(s.start_time)[:5],
                            "end_time": str(s.end_time)[:5],
                            "weeks": s.weeks,
                            "classroom": s.classroom,
                        },
                        "actions": ["编辑", "删除"],
                    })
                return json.dumps({
                    "message": f"找到 {len(schedules)} 门匹配的课程，请选择要操作的课程：",
                    "operate_cards": cards,
                }, ensure_ascii=False)

        if schedule is None:
            return json.dumps({
                "message": f"未找到课程：{schedule_id}",
                "operate_card": None,
            }, ensure_ascii=False)

        if action == "delete":
            name = schedule.course_name
            await db.delete(schedule)
            await db.commit()
            return json.dumps({
                "message": f"已删除课程：{name}",
                "operate_card": None,
            }, ensure_ascii=False)

        elif action == "edit":
            if data:
                try:
                    updates = json.loads(data)
                except json.JSONDecodeError:
                    return json.dumps({"message": "数据格式无效", "operate_card": None}, ensure_ascii=False)
                for key, value in updates.items():
                    if hasattr(schedule, key) and key != "id":
                        setattr(schedule, key, value)
                await db.commit()
            return json.dumps({
                "message": f"已更新课程：{schedule.course_name}",
                "operate_card": {
                    "type": "schedule",
                    "data": {
                        "id": str(schedule.id),
                        "course_name": schedule.course_name,
                        "day_of_week": schedule.day_of_week,
                        "start_time": str(schedule.start_time)[:5],
                        "end_time": str(schedule.end_time)[:5],
                        "weeks": schedule.weeks,
                        "classroom": schedule.classroom,
                    },
                    "actions": ["编辑", "删除"],
                },
            }, ensure_ascii=False)

        return json.dumps({"message": f"未知操作：{action}", "operate_card": None}, ensure_ascii=False)


@tool
async def get_schedule_with_conflicts_tool() -> str:
    """获取课表并检测时间冲突（同一天上课时间重叠的课程）。
    当用户说"查看课表"、"检查课表冲突"、"课表有没有问题"时使用此工具。
    返回所有课程及其冲突标记。
    """
    async with async_session() as db:
        result = await db.execute(
            select(CourseSchedule).order_by(CourseSchedule.day_of_week, CourseSchedule.start_time)
        )
        schedules = result.scalars().all()

    if not schedules:
        return json.dumps({
            "message": "当前没有课表数据。需要我帮你导入课表吗？",
            "operate_cards": [],
        }, ensure_ascii=False)

    # Group by day_of_week and detect conflicts
    day_groups: dict[int, list[dict]] = {}
    for s in schedules:
        day = s.day_of_week
        if day not in day_groups:
            day_groups[day] = []
        day_groups[day].append({
            "id": str(s.id),
            "course_name": s.course_name,
            "start_time": str(s.start_time)[:5],
            "end_time": str(s.end_time)[:5],
            "weeks": s.weeks,
            "classroom": s.classroom,
        })

    DAY_CN = {1: "周一", 2: "周二", 3: "周三", 4: "周四", 5: "周五", 6: "周六", 7: "周日"}

    cards = []
    conflicts_found = 0
    for day in sorted(day_groups.keys()):
        courses = day_groups[day]
        # Check each pair for overlap
        for i in range(len(courses)):
            for j in range(i + 1, len(courses)):
                a, b = courses[i], courses[j]
                if a["end_time"] > b["start_time"] and a["start_time"] < b["end_time"]:
                    # Time overlap detected
                    overlap_start = max(a["start_time"], b["start_time"])
                    overlap_end = min(a["end_time"], b["end_time"])
                    cards.append({
                        "type": "conflict",
                        "data": {
                            "day": day,
                            "day_label": DAY_CN.get(day, f"Day{day}"),
                            "course1": a,
                            "course2": b,
                            "overlap": f"{overlap_start}—{overlap_end}",
                        },
                        "actions": ["调整时间", "忽略"],
                    })
                    conflicts_found += 1

        # Add schedule cards for each course
        for c in courses:
            cards.append({
                "type": "schedule",
                "data": {**c, "day": day, "day_label": DAY_CN.get(day, f"Day{day}")},
                "actions": ["编辑", "删除"],
            })

    return json.dumps({
        "message": f"课表共 {len(schedules)} 门课程" + (f"，发现 {conflicts_found} 个时间冲突" if conflicts_found else "，未发现时间冲突"),
        "operate_cards": cards,
    }, ensure_ascii=False)


@tool
async def get_assignments_with_status_tool() -> str:
    """获取所有作业并按状态分组，标记即将到期和已过期的作业。
    当用户说"查看作业"、"作业列表"、"有哪些作业要交了"时使用此工具。
    """
    from datetime import datetime, timezone

    async with async_session() as db:
        result = await db.execute(
            select(Assignment).order_by(Assignment.due_date.nulls_last())
        )
        assignments = result.scalars().all()

    if not assignments:
        return json.dumps({
            "message": "当前没有作业记录。需要我帮你导入作业吗？",
            "operate_cards": [],
        }, ensure_ascii=False)

    now = datetime.now(timezone.utc)
    cards = []
    expired_count = 0
    urgent_count = 0

    for a in assignments:
        days_until_due = None
        is_expired = False
        is_urgent = False

        if a.due_date:
            delta = (a.due_date - now).total_seconds()
            days_until_due = delta / 86400
            if delta < 0:
                is_expired = True
                expired_count += 1
            elif delta < 3 * 86400:
                is_urgent = True
                urgent_count += 1

        card_type = "expired" if is_expired else "assignment"
        actions = (
            ["标记完成", "延后一天", "删除"] if is_expired
            else ["标记完成", "编辑", "删除"] if a.status != "completed"
            else ["撤销完成", "删除"]
        )

        cards.append({
            "type": card_type,
            "data": {
                "id": str(a.id),
                "course_name": a.course_name,
                "title": a.title,
                "description": a.description,
                "status": a.status,
                "due_date": a.due_date.isoformat() if a.due_date else None,
                "days_until_due": round(days_until_due, 1) if days_until_due is not None else None,
                "is_expired": is_expired,
                "is_urgent": is_urgent,
            },
            "actions": actions,
        })

    # Sort: expired first, then urgent, then by due_date
    def sort_key(c: dict) -> tuple:
        d = c["data"]
        expired = 0 if d.get("is_expired") else 1
        urgent = 0 if d.get("is_urgent") else 1
        due = d.get("due_date") or "9999"
        return (expired, urgent, due)

    cards.sort(key=sort_key)

    msg_parts = [f"共 {len(assignments)} 项作业"]
    if expired_count:
        msg_parts.append(f"{expired_count} 项已过期")
    if urgent_count:
        msg_parts.append(f"{urgent_count} 项即将到期")

    return json.dumps({
        "message": "，".join(msg_parts),
        "operate_cards": cards,
    }, ensure_ascii=False)


# Tool registry — all available tools
TOOLS = [
    analyze_learning_strategy_tool,
    analyze_schedule_tool,
    ask_user_tool,
    check_data_quality_tool,
    clarify,
    fix_data_tool,
    generate_plan_tool,
    get_assignments_with_status_tool,
    get_schedule_with_conflicts_tool,
    import_assignment_image_tool,
    import_schedule_image_tool,
    manage_assignment_tool,
    manage_schedule_tool,
    query_tasks_tool,
    send_daily_plan_email_tool,
    send_email_tool,
    set_daily_plan_schedule,
]

TOOLS_BY_NAME = {t.name: t for t in TOOLS}
