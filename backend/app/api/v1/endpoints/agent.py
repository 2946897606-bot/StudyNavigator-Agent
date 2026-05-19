"""Agent API endpoint — conversational interface to StudyPilot Agent."""

import json
import logging
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import create_agent_graph
from app.agent.memory_manager import (
    compute_completion_rate,
    get_preferences,
    get_recent_memories,
    save_memory,
)
from app.agent.state import initial_state
from app.services.deepseek import deepseek_chat
from app.agent.tools import TOOLS
from app.api.deps import get_db
from app.models.assignment import Assignment
from app.models.schedule import CourseSchedule
from app.models.study_task import StudyTask
from app.services.deepseek import DeepSeekError, deepseek_chat
from app.services.email_service import send_daily_plan

router = APIRouter(tags=["agent"])
logger = logging.getLogger("studypilot.agent")


# ---- Tool result summarizers ----

async def _summarize_tool_result(tool_name: str, raw_result: str) -> str:
    """Parse tool result JSON and generate a natural-language Chinese summary."""
    # Strip reflection appendix
    clean = raw_result.split("\n\n[反思]")[0] if "[反思]" in raw_result else raw_result

    # Tools that return plain text (not JSON)
    if tool_name in ("clarify", "send_email_tool", "send_daily_plan_email_tool"):
        return clean

    try:
        data = json.loads(clean)
    except (json.JSONDecodeError, TypeError):
        # Not valid JSON — use LLM fallback or return raw
        return await _llm_summarize(tool_name, clean)

    if tool_name == "query_tasks_tool":
        return _summarize_query_tasks(data)
    elif tool_name == "analyze_schedule_tool":
        return _summarize_analyze(data)
    elif tool_name == "generate_plan_tool":
        return _summarize_plan(data)
    elif tool_name == "set_daily_plan_schedule":
        return _summarize_schedule_set(data) if isinstance(data, dict) else str(data)
    elif tool_name == "ask_user_tool":
        return _summarize_ask_user(data)
    elif tool_name == "check_data_quality_tool":
        return _summarize_data_quality(data)
    elif tool_name == "fix_data_tool":
        return _summarize_fix(data)
    elif tool_name == "analyze_learning_strategy_tool":
        return _summarize_strategy(data)
    elif tool_name in ("manage_assignment_tool", "manage_schedule_tool"):
        return _summarize_manage(data)
    elif tool_name == "get_schedule_with_conflicts_tool":
        return _summarize_schedule_conflicts(data)
    elif tool_name == "get_assignments_with_status_tool":
        return _summarize_assignments_status(data)
    else:
        return await _llm_summarize(tool_name, clean)


def _summarize_query_tasks(data: dict) -> str:
    tasks = data.get("tasks", [])
    assignments = data.get("assignments", [])
    task_count = data.get("task_count", len(tasks))
    asgn_count = data.get("assignment_count", len(assignments))

    lines = []

    # Tasks section
    if task_count == 0 and asgn_count == 0:
        return "当前没有待完成的任务或作业，太棒了！🎉"

    if task_count > 0:
        lines.append(f"你目前有 **{task_count}** 项学习任务：")
        for i, t in enumerate(tasks, 1):
            status_map = {"todo": "待办", "in_progress": "进行中", "completed": "已完成"}
            pri_map = {"high": "⚠️高", "medium": "中", "low": "低"}
            status = status_map.get(t.get("status", ""), t.get("status", ""))
            pri = pri_map.get(t.get("priority", ""), t.get("priority", ""))
            due = ""
            if t.get("due_date"):
                match = re.match(r"(\d{4}-\d{2}-\d{2})", t["due_date"])
                due = f"，截止 {match.group(1)}" if match else ""
            lines.append(f"  {i}. **{t['title']}** [{status}·{pri}优先级{due}]")

    # Assignments section
    if asgn_count > 0:
        pending = [a for a in assignments if a.get("status") != "completed"]
        lines.append(f"\n你目前有 **{len(pending)}** 项待完成作业：")
        for i, a in enumerate(pending, 1):
            due = ""
            if a.get("due_date"):
                match = re.match(r"(\d{4}-\d{2}-\d{2})", a["due_date"])
                due = f"，截止 {match.group(1)}" if match else ""
            lines.append(f"  {i}. **{a.get('course_name', '')}** — {a['title']}{due}")

    # Urgency hint
    now = datetime.now(timezone.utc)
    urgent: list[str] = []
    for a in assignments:
        if a.get("due_date"):
            try:
                match = re.match(r"(\d{4}-\d{2}-\d{2})", a["due_date"])
                if match:
                    due_dt = datetime.strptime(match.group(1), "%Y-%m-%d").replace(tzinfo=timezone.utc)
                    if (due_dt - now).total_seconds() < 3 * 24 * 3600:
                        urgent.append(a["title"])
            except Exception:
                pass

    if urgent:
        lines.append(f"\n> ⚡ **紧急提醒**：{', '.join(urgent)} 即将到期，建议优先处理！")

    lines.append("\n需要我帮你生成今日学习计划吗？")
    return "\n".join(lines)


def _summarize_analyze(data: dict) -> str:
    health = data.get("overall_health", "")
    risk_summary = data.get("risk_summary", {})
    top_risks = data.get("top_risks", [])

    health_map = {"CRITICAL": "⚠️ 严重风险", "AT_RISK": "⚡ 有一定风险", "HEALTHY": "✅ 状态良好"}
    lines = [f"任务分析完成，整体状态：{health_map.get(health, health)}"]

    if risk_summary:
        lines.append(f"风险分布 — 严重:{risk_summary.get('critical', 0)} 高:{risk_summary.get('high', 0)} 中:{risk_summary.get('medium', 0)} 低:{risk_summary.get('low', 0)}")

    if top_risks:
        lines.append("\n需要优先关注：")
        for r in top_risks:
            action_map = {"IMMEDIATE": "立即处理", "FOCUS": "集中精力", "PLAN": "计划安排", "MAINTAIN": "保持关注"}
            lines.append(f"  • **{r['title']}** — {action_map.get(r.get('recommended_action', ''), '')}")

    return "\n".join(lines)


def _summarize_plan(data: dict) -> str:
    plan_name = data.get("plan_name", "学习计划")
    motivation = data.get("motivation", "")
    summary = data.get("summary", "")
    total = data.get("total_tasks_scheduled", 0)
    schedule_days = len(data.get("daily_schedule", []))

    lines = [f"📋 **{plan_name}** 已生成（为期 {schedule_days} 天）"]
    if total:
        lines.append(f"共安排 {total} 个任务时段")

    if motivation:
        lines.append(f"\n> 📌 **为什么要做这个计划：**{motivation}")

    if summary:
        lines.append(f"\n{summary}")

    lines.append("\n需要调整计划吗？可以告诉我你的偏好（如'少安排一点'或'重点复习数学'）。")
    return "\n".join(lines)


def _summarize_schedule_set(data: dict) -> str:
    msg = data.get("message", "")
    time_str = data.get("time", "")
    email = data.get("email", "")
    if msg:
        return f"⏰ {msg}\n\n如需修改邮箱或时间，请告诉我。"
    return f"⏰ 已设置每天 {time_str} 发送学习计划到 {email}。\n\n如需修改邮箱或时间，请告诉我。"


def _summarize_ask_user(data: dict) -> str:
    """Return the question text and options for frontend rendering."""
    question = data.get("question", "")
    options = data.get("options", [])
    lines = [f"❓ {question}"]
    if options:
        lines.append("")
        lines.append("请选择一个选项：")
    return "\n".join(lines)


def _summarize_data_quality(data: dict) -> str:
    """Format data quality report into a readable summary."""
    stats = data.get("stats", {})
    summary = data.get("summary", "")
    issues = data.get("issues", [])
    suggestions = data.get("suggestions", [])

    lines = [f"📊 数据质量检查完成 — {summary}"]
    lines.append("")
    lines.append(f"课表 {stats.get('total_schedules', 0)} 条 | 作业 {stats.get('total_assignments', 0)} 条")
    qs = stats.get("quality_score", 100)
    lines.append(f"质量评分：{qs}/100")

    if issues:
        lines.append("")
        lines.append("**发现的问题：**")
        for issue in issues[:10]:
            lines.append(f"  • {issue}")

    if suggestions:
        lines.append("")
        lines.append("**建议：**")
        for s in suggestions:
            lines.append(f"  • {s}")

    if not issues:
        lines.append("")
        lines.append("数据状态良好，无需修正。")

    return "\n".join(lines)


def _summarize_fix(data: dict) -> str:
    """Format auto-fix result into a brief notification."""
    fixes = data.get("fixes_applied", [])
    fix_count = data.get("fix_count", len(fixes))
    if not fixes and fix_count == 0:
        return "数据检查完成，未发现需要修正的问题。"
    lines = [f"🔧 已自动修正 {fix_count} 处数据问题："]
    for f in fixes:
        lines.append(f"  • {f}")
    return "\n".join(lines)


def _summarize_strategy(data: dict) -> str:
    """Format learning strategy analysis into a concise summary with strategy card data."""
    assessment = data.get("assessment_text", "")
    metrics = data.get("metrics", {})
    strategies = data.get("strategies", [])

    lines = []
    if assessment:
        lines.append(assessment)

    # Key metrics snapshot
    cr = metrics.get("completion_rate_7d", 0)
    overdue = metrics.get("overdue_assignments", 0)
    lines.append(f"近7天完成率 {cr*100:.0f}% | 过期作业 {overdue} 项")

    if strategies:
        lines.append("")
        for s in strategies[:3]:
            lines.append(f"  💡 {s.get('action', '')}")

    return "\n".join(lines)


def _summarize_manage(data: dict) -> str:
    """Format manage_assignment/manage_schedule result."""
    return data.get("message", "操作完成。")


def _summarize_schedule_conflicts(data: dict) -> str:
    """Format schedule conflict check result into summary."""
    message = data.get("message", "")
    cards = data.get("operate_cards", [])
    conflict_cards = [c for c in cards if c.get("type") == "conflict"]
    schedule_cards = [c for c in cards if c.get("type") == "schedule"]

    lines = [f"📅 {message}"]
    if conflict_cards:
        lines.append("")
        lines.append("**时间冲突：**")
        for c in conflict_cards:
            d = c["data"]
            lines.append(
                f"  ⚠️ {d['day_label']} {d['overlap']}："
                f"{d['course1']['course_name']} vs {d['course2']['course_name']}"
            )

    if schedule_cards:
        DAY_ORDER = {"周一": 1, "周二": 2, "周三": 3, "周四": 4, "周五": 5, "周六": 6, "周日": 7}
        schedule_cards.sort(key=lambda c: (DAY_ORDER.get(c["data"].get("day_label", ""), 99), c["data"].get("start_time", "")))
        lines.append("")
        lines.append("**课程列表：**")
        current_day = ""
        for c in schedule_cards:
            d = c["data"]
            day = d.get("day_label", "")
            if day != current_day:
                current_day = day
                lines.append(f"  *{day}*")
            lines.append(f"    {d['start_time']}—{d['end_time']} {d['course_name']}")

    return "\n".join(lines)


def _summarize_assignments_status(data: dict) -> str:
    """Format assignment status overview into summary."""
    message = data.get("message", "")
    cards = data.get("operate_cards", [])
    expired = [c for c in cards if c.get("type") == "expired"]
    pending = [c for c in cards if c.get("type") == "assignment" and c["data"].get("status") != "completed"]
    completed = [c for c in cards if c.get("type") == "assignment" and c["data"].get("status") == "completed"]

    lines = [f"📋 {message}"]
    if expired:
        lines.append("")
        lines.append("**已过期：**")
        for c in expired:
            d = c["data"]
            days = abs(d.get("days_until_due", 0))
            lines.append(f"  🔴 {d['course_name']} — {d['title']}（超期 {days:.0f} 天）")
    if pending:
        lines.append("")
        lines.append("**待完成：**")
        for c in pending:
            d = c["data"]
            due_info = ""
            if d.get("days_until_due") is not None and d["days_until_due"] >= 0:
                due_info = f"（剩余 {d['days_until_due']:.0f} 天）"
            urgent_mark = " ⚡" if d.get("is_urgent") else ""
            lines.append(f"  {urgent_mark} {d['course_name']} — {d['title']}{due_info}")
    if completed:
        lines.append("")
        lines.append(f"**已完成：** {len(completed)} 项")

    return "\n".join(lines)


async def _llm_summarize(tool_name: str, content: str) -> str:
    """Fallback: use LLM to summarize unstructured tool results."""
    try:
        from app.services.deepseek import deepseek_chat as _chat
        prompt = [
            {
                "role": "system",
                "content": (
                    "你是学习领航员（Navigator）。将工具执行结果总结为自然、友好的简体中文回复，适当使用航行隐喻。"
                    "要求：包含具体数据（任务名、数量、时间等），用引导性语句。"
                    "若结果为空则回复'当前没有待完成任务，太棒了！'。"
                ),
            },
            {"role": "user", "content": f"工具：{tool_name}\n返回内容：{content[:1500]}"},
        ]
        reply = await _chat(prompt, temperature=0.3, max_tokens=400)
        return reply.strip().strip('"')
    except Exception:
        return f"工具 {tool_name} 执行完成，结果如下：\n\n{content[:800]}"


class ChatRequest(BaseModel):
    message: str = Field(..., description="用户对 Agent 说的话")
    user_feedback: str | None = Field(None, description="用户对上次操作的反馈")


class ChatResponse(BaseModel):
    reply: str
    action_taken: str
    tool_results: list[str]
    memories_saved: int
    pending_question: str = ""
    pending_options: list[str] = []
    auto_fix_message: str = ""
    strategy_suggestion: str = ""  # JSON strategy card data for frontend
    operate_card: str = ""  # JSON single operate card
    operate_cards: str = ""  # JSON array of operate cards


class WakeupRequest(BaseModel):
    trigger: str = Field(
        default="daily_wakeup",
        description="唤醒来源: daily_wakeup / scheduled_daily_plan / deadline_check / manual"
    )
    target_email: str | None = Field(
        None,
        description="定时任务指定的目标邮箱（来自 agent_schedules 表）"
    )


@router.post("/chat", response_model=ChatResponse)
async def agent_chat(
    body: ChatRequest,
    db: AsyncSession = Depends(get_db),
) -> ChatResponse:
    """与 StudyPilot Agent 对话。Agent 会根据你的消息自主决定调用哪些工具。"""
    # Load user context from memory
    preferences = await get_preferences(db)
    completion_rate = await compute_completion_rate(db)
    recent = await get_recent_memories(db, limit=5)
    summary = "；".join(m.content[:100] for m in recent[:3]) if recent else ""

    # Build initial state
    state = initial_state()
    state["user_preferences"] = preferences
    state["conversation_summary"] = summary
    state["recent_completion_rate"] = completion_rate
    state["user_feedback"] = body.user_feedback
    state["messages"] = [HumanMessage(content=body.message)]

    # Run agent graph
    graph = create_agent_graph()
    config = {"configurable": {"thread_id": "api_chat"}}

    final_state = None
    async for event in graph.astream(state, config):
        for node_name, node_output in event.items():
            if node_output is None:
                continue
            logger.debug("Node %s output keys: %s", node_name, list(node_output.keys()))
            if node_name != "__interrupt__":
                final_state = {**state, **node_output}
                state.update(node_output)

    if final_state is None:
        final_state = state

    # ---- Check for pending question from validate_and_fix ----
    # If pending_question is not set yet, check if the last tool result contains ask_user data
    if not final_state.get("pending_question") and not final_state.get("pending_options"):
        last_tool = final_state.get("last_tool", "")
        tool_result = final_state.get("tool_result", "")
        if last_tool == "ask_user_tool" and tool_result:
            clean = tool_result.split("\n\n[反思]")[0] if "[反思]" in tool_result else tool_result
            try:
                data = json.loads(clean)
                if isinstance(data, dict) and data.get("type") == "ask_user":
                    if not final_state.get("pending_question"):
                        final_state["pending_question"] = data.get("question", "")
                    if not final_state.get("pending_options"):
                        final_state["pending_options"] = json.dumps(data.get("options", []))
            except (json.JSONDecodeError, TypeError):
                pass

    # Extract auto_fix_message from fix_data_tool results if not already set
    if not final_state.get("auto_fix_message"):
        last_tool = final_state.get("last_tool", "")
        tool_result = final_state.get("tool_result", "")
        if last_tool == "fix_data_tool" and tool_result:
            clean = tool_result.split("\n\n[反思]")[0] if "[反思]" in tool_result else tool_result
            try:
                data = json.loads(clean)
                if isinstance(data, dict) and data.get("fixes_applied"):
                    final_state["auto_fix_message"] = "；".join(data["fixes_applied"])
            except (json.JSONDecodeError, TypeError):
                pass

    # Save important memories
    memories_saved = 0
    tool_result = final_state.get("tool_result", "")
    if tool_result and "反思" in tool_result:
        try:
            reflect_part = tool_result.split("[反思] ", 1)[1] if "[反思] " in tool_result else ""
            if reflect_part:
                reflection = json.loads(reflect_part)
                for mem in reflection.get("memories", []):
                    await save_memory(
                        db,
                        memory_type=mem.get("type", "event"),
                        content=mem.get("content", ""),
                        importance=mem.get("importance", 0.5),
                    )
                    memories_saved += 1
        except (json.JSONDecodeError, IndexError):
            pass

    # Generate a user-friendly reply
    reply = "我已收到你的消息。"
    msgs = final_state.get("messages", [])
    # Check for assistant messages (added when action=chat)
    for m in reversed(msgs):
        if hasattr(m, "content") and hasattr(m, "type") and m.type == "ai":
            reply = m.content
            break
        elif isinstance(m, dict) and m.get("role") == "assistant":
            reply = m.get("content", reply)
            break

    # If a tool was executed but no chat reply, summarize the tool result
    last_tool = final_state.get("last_tool", "")
    tool_result = final_state.get("tool_result", "")
    if last_tool and not any(
        hasattr(m, "type") and getattr(m, "type", None) == "ai" for m in msgs
    ):
        reply = await _summarize_tool_result(last_tool, tool_result)

    # Prepend auto-fix notification to reply (only when not already from fix_data_tool)
    auto_fix_msg = final_state.get("auto_fix_message", "")
    if auto_fix_msg and final_state.get("last_tool", "") != "fix_data_tool":
        reply = f"🔧 {auto_fix_msg}\n\n{reply}"

    # Parse pending_options from JSON string
    pending_options_raw = final_state.get("pending_options", "")
    pending_options: list[str] = []
    if pending_options_raw:
        try:
            pending_options = json.loads(pending_options_raw)
        except (json.JSONDecodeError, TypeError):
            pending_options = []

    # Extract strategy_suggestion from analyze_learning_strategy_tool results
    strategy_suggestion = final_state.get("strategy_suggestion", "")
    if not strategy_suggestion:
        last_tool = final_state.get("last_tool", "")
        tool_result = final_state.get("tool_result", "")
        if last_tool == "analyze_learning_strategy_tool" and tool_result:
            clean = tool_result.split("\n\n[反思]")[0] if "[反思]" in tool_result else tool_result
            try:
                data = json.loads(clean)
                if isinstance(data, dict) and data.get("strategies"):
                    strategy_suggestion = json.dumps({
                        "assessment": data.get("assessment_text", ""),
                        "strategies": data["strategies"],
                    }, ensure_ascii=False)
            except (json.JSONDecodeError, TypeError):
                pass

    # Extract operate_card / operate_cards from tool results
    operate_card = ""
    operate_cards = ""
    if last_tool in (
        "manage_assignment_tool", "manage_schedule_tool",
        "get_schedule_with_conflicts_tool", "get_assignments_with_status_tool",
    ) and tool_result:
        clean = tool_result.split("\n\n[反思]")[0] if "[反思]" in tool_result else tool_result
        try:
            data = json.loads(clean)
            if isinstance(data, dict):
                if data.get("operate_card"):
                    operate_card = json.dumps(data["operate_card"], ensure_ascii=False)
                if data.get("operate_cards"):
                    operate_cards = json.dumps(data["operate_cards"], ensure_ascii=False)
        except (json.JSONDecodeError, TypeError):
            pass

    return ChatResponse(
        reply=reply,
        action_taken=final_state.get("last_tool", "chat"),
        tool_results=[final_state.get("tool_result", "")] if final_state.get("tool_result") else [],
        memories_saved=memories_saved,
        pending_question=final_state.get("pending_question", ""),
        pending_options=pending_options,
        auto_fix_message=auto_fix_msg,
        strategy_suggestion=strategy_suggestion,
        operate_card=operate_card,
        operate_cards=operate_cards,
    )


@router.post("/wakeup")
async def agent_wakeup(body: WakeupRequest = WakeupRequest()) -> dict:
    """Agent 自主唤醒入口（供 APScheduler 调用）。Agent 自主决策今天需要做什么。"""
    from app.database import async_session

    async with async_session() as db:
        preferences = await get_preferences(db)
        completion_rate = await compute_completion_rate(db)

        email_hint = ""
        if body.target_email:
            email_hint = f"\n目标邮箱：{body.target_email}（发送邮件时必须使用此地址）"

        # Build wakeup prompt based on trigger type
        if body.trigger == "daily_wakeup":
            user_message = (
                "[每日唤醒] 早上好！现在是每日计划时间。"
                f"最近7天任务完成率 {completion_rate*100:.0f}%。"
                "请按以下步骤操作："
                "1. 调用 get_assignments_with_status_tool 检查作业状态，发现过期或即将到期的作业；"
                "2. 调用 get_schedule_with_conflicts_tool 检查今日课表有无冲突；"
                "3. 如有异常，主动推送给舰长；"
                "4. 调用 analyze_learning_strategy_tool 评估学习态势；"
                "5. 生成今日学习计划并发送邮件。"
                f"{email_hint}"
            )
        elif body.trigger == "scheduled_daily_plan":
            user_message = (
                "[定时发送] 现在是学习计划的定时发送时间。"
                f"最近7天任务完成率 {completion_rate*100:.0f}%。"
                "请生成最新的学习计划并立即发送邮件。"
                f"{email_hint}"
            )
        elif body.trigger == "deadline_check":
            user_message = (
                "[截止检查] 请调用 get_assignments_with_status_tool 检查作业截止日期，"
                "重点标记已过期和24小时内到期的作业。"
                "如有紧急项：1) 推送 operate_card 提醒舰长；2) 发送提醒邮件。"
            )
        else:
            user_message = (
                "[手动唤醒] 请调用 get_assignments_with_status_tool 和 "
                "get_schedule_with_conflicts_tool 评估当前状态并给出建议。"
            )

        state = initial_state()
        state["user_preferences"] = preferences
        state["recent_completion_rate"] = completion_rate
        state["messages"] = [HumanMessage(content=user_message)]

        graph = create_agent_graph()
        config = {"configurable": {"thread_id": f"wakeup_{body.trigger}"}}

        final_state = state
        async for event in graph.astream(state, config):
            for node_name, node_output in event.items():
                if node_output is None:
                    continue
                if node_name != "__interrupt__":
                    final_state.update(node_output)

        # Save event memory
        await save_memory(
            db,
            memory_type="event",
            content=f"Agent 被触发：{body.trigger}，执行工具：{final_state.get('last_tool', 'none')}",
            importance=0.6,
        )
        await db.commit()

        return {
            "trigger": body.trigger,
            "action": final_state.get("last_tool", "none"),
            "result_preview": final_state.get("tool_result", "")[:500],
        }


@router.get("/tools")
async def list_tools() -> dict:
    """列出 Agent 可用的所有工具。"""
    return {
        "tools": [
            {
                "name": t.name,
                "description": t.description,
            }
            for t in TOOLS
        ]
    }
