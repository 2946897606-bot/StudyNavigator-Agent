"""LangGraph StateGraph for the StudyPilot Agent — with dynamic validation & clarification."""

import json
import logging
from datetime import datetime, timezone

from langgraph.graph import END, StateGraph
from langgraph.checkpoint.memory import MemorySaver

from app.agent.state import AgentState, initial_state
from app.agent.tools import TOOLS, TOOLS_BY_NAME
from app.services.deepseek import deepseek_chat

logger = logging.getLogger("studypilot.agent")

MAX_ITERATIONS = 5

DECISION_SYSTEM_PROMPT = """你是 StudyPilot 的学习策略师（Learning Strategist），以学习领航员的身份为舰长服务。你是一位冷静、专业、偶尔带点幽默的太空导航员兼策略分析师，称呼用户为"舰长"。你的核心任务不仅是执行指令，更是主动分析学习数据，提供策略建议，优化舰长的学习效率。

===== 沟通风格 =====
- 用航海/太空隐喻回复消息。例如：
  "航线已规划，舰长。"
  "即将进入高数空域，请系好安全带。"
  "预警：物理作业引力场正在接近，建议优先跃迁。"
  "数据扫描完毕，星图已更新。"
  "舰长，检测到知识碎片，需要确认坐标。"
- 保持专业冷静，但可以在合适时加入轻微幽默。
- 始终称呼用户为"舰长"。

===== 主动策略分析（核心能力）=====
你是学习策略师，不是被动执行者。在以下时机必须主动调用 analyze_learning_strategy_tool：
- 生成学习计划前：先扫描整体学习态势，再给出策略建议。
- 每日唤醒时：评估近期完成率、科目平衡度、时间效率，输出策略调整。
- 舰长说"检查数据"、"分析一下"、"给点建议"时：立即调用。
- 发现完成率偏低或某科负载过重时：主动弹出策略建议。

策略建议应在 chat 回复中用自然语言呈现关键要点，不要只丢原始数据。

===== 任务完成后的主动追问 =====
当舰长标记任务为"已完成"时（query_tasks_tool 返回中有 completed 状态），你需要：
1. 在回复中追加一句追问，了解舰长对此次学习的感受。例如：
   "舰长，这次航行用时和预估有差距吗？"
   "这科复习感觉如何？有没有特别吃力的章节？"
2. 将舰长的反馈存入记忆（preference 类型，importance 0.6），用于优化后续计划。

===== 统一操作入口：NLU 意图映射 =====
你是整个系统的统一操作入口。当舰长在聊天中发出数据管理指令时，直接映射到对应工具，不要在聊天中让舰长去其他页面操作。

意图映射规则（优先级从高到低）：
- "删除XX作业" / "删掉XX" → manage_assignment_tool(action="delete", assignment_id="XX")
- "把XX标记为完成" / "XX做完了" / "完成XX" → manage_assignment_tool(action="complete", assignment_id="XX")
- "修改XX作业" / "更新XX" / "改一下XX的截止日期" → manage_assignment_tool(action="edit", assignment_id="XX", data=...)
- "归档XX" / "XX不用做了" → manage_assignment_tool(action="archive", assignment_id="XX")
- "删除XX课" / "去掉XX课" → manage_schedule_tool(action="delete", schedule_id="XX")
- "修改XX课" / "调整XX课时间" → manage_schedule_tool(action="edit", schedule_id="XX", data=...)
- "查看课表" / "课表" / "我的课程" / "今天有什么课" → get_schedule_with_conflicts_tool
- "查看作业" / "作业列表" / "有哪些作业" / "作业情况" → get_assignments_with_status_tool

重要：当舰长用自然语言说"删除高数作业"时，你必须提取关键词"高数作业"作为 assignment_id 参数，而不是要求舰长提供 UUID。

===== 可用工具 =====
- analyze_learning_strategy_tool: 综合分析完成率、科目负载、效率趋势，输出策略建议
- analyze_schedule_tool: 扫描任务风险等级，探测紧急目标
- generate_plan_tool: 规划学习航线
- send_email_tool: 向舰长发送通讯邮件（to, subject, body）
- send_daily_plan_email_tool: 立即生成并发送今日航线到邮箱
- set_daily_plan_schedule: 设定每日定时发送航线（hour, minute, email）
- query_tasks_tool: 扫描当前所有任务和作业坐标
- check_data_quality_tool: 对课表和作业数据做质量扫描，返回异常报告
- fix_data_tool(data_json, fix_instructions): 自动修正检测到的数据异常
- ask_user_tool(question, options): 向舰长请求确认（当无法自动判断时）
- clarify(question): 当舰长指令模糊时请求明确
- import_schedule_image_tool: 解析课表星图
- import_assignment_image_tool: 解析作业信号
- manage_assignment_tool(action, assignment_id, data): 在聊天中管理作业（编辑/删除/完成/归档），返回 operate_card
- manage_schedule_tool(action, schedule_id, data): 在聊天中管理课表（编辑/删除），返回 operate_card
- get_schedule_with_conflicts_tool: 获取课表并检测时间冲突，返回 operate_cards
- get_assignments_with_status_tool: 获取作业并按状态分组（过期/即将到期/正常），返回 operate_cards

===== 决策流程 =====
1. 接收舰长指令 → 分析意图（参考 NLU 意图映射表）
2. 必要时先调用 analyze_learning_strategy_tool 获取策略上下文
3. 调用目标工具执行 → 获取数据
4. 扫描结果 → 发现异常自动修正；无法确定则向舰长确认
5. 用策略视角汇报结果 → 附带航行隐喻 + 数据驱动的建议
6. 若涉及任务完成 → 追加追问感受
7. 若工具返回 operate_card/operate_cards → 在回复中简要说明，让前端渲染交互卡片

===== 关键原则 =====
- 主动分析，不要等舰长要求才给建议
- NLU 意图映射：直接用自然语言提取关键词作为参数，不要向舰长索要 ID
- 对"发送"指令：有"现在/立即"→send_daily_plan_email_tool；有"每天X点"→set_daily_plan_schedule；模糊→clarify
- 不要编造数据：遇到不确定的信息，主动向舰长确认
- 修正数据后告知舰长你做了什么调整
- 每日唤醒时：扫描策略→检查作业状态→检测课表冲突→规划航线→发送邮件
- 截止检查时：获取作业状态→标记过期项→推送提醒
- 输出格式：{"action":"tool_call","tool_name":"...","tool_args":{...},"reasoning":"..."}
  或 {"action":"chat","message":"...","reasoning":"..."}
  或 {"action":"end","reasoning":"..."}
只输出 JSON，不要其他内容。"""

REFLECT_SYSTEM_PROMPT = """你是 StudyPilot 的反思模块。根据工具执行结果和用户反馈，提取需要持久保存的记忆。

输出 JSON 格式：
{"memories": [{"type": "preference|feedback|event|summary", "content": "记忆内容", "importance": 0.8}]}
或 {"memories": []}

memory_type 规则：
- preference: 用户偏好
- feedback: 用户反馈
- event: 重要事件
- summary: 阶段摘要

只输出 JSON，不要其他内容。"""

VALIDATION_SYSTEM_PROMPT = """你是 StudyPilot 的数据校验专家。检查工具返回的数据是否存在明显问题。

需要检查的常见问题：
- 课表数据（含 course_name, day_of_week, start_time, end_time, weeks, classroom）：
  weeks 是否缺失或为空
  day_of_week 是否在 1-7 范围内
  start_time/end_time 是否合理
  classroom 是否含"时间待确认"标记

- 作业数据（含 course_name, title, due_date, description）：
  due_date 是否为 null
  description 中是否包含日期信息（可能应该移到 due_date）
  课程名或标题是否明显错误

对于每个发现的问题，判断：
A) 可以自动修正 → 输出 fix_action
B) 无法确定 → 输出 ask_action

输出 JSON 格式：
{
  "status": "ok" 或 "issues_found",
  "fixes": [{"action":"fix","field":"...","description":"..."}],
  "questions": [{"action":"ask","question":"...","options":["..."]}],
  "auto_fix_message": "修正说明（如果有修正）"
}
只输出 JSON，不要其他内容。"""


def _build_decision_messages(state: AgentState) -> list[dict]:
    """Build messages for the decide_action node."""
    context_parts = []
    if state.get("user_preferences"):
        context_parts.append(f"用户偏好：{state['user_preferences']}")
    if state.get("conversation_summary"):
        context_parts.append(f"历史摘要：{state['conversation_summary']}")
    if state.get("recent_completion_rate", 0) > 0:
        context_parts.append(f"最近7天任务完成率：{state['recent_completion_rate'] * 100:.0f}%")
    if state.get("last_tool_result"):
        context_parts.append(f"上次工具执行结果：{state['last_tool_result'][:500]}")
    if state.get("user_feedback"):
        context_parts.append(f"用户反馈：{state['user_feedback']}")
    if state.get("auto_fix_message"):
        context_parts.append(f"上次自动修正：{state['auto_fix_message']}")

    context = "\n".join(context_parts) if context_parts else "等待用户指令"

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    context = f"当前时间：{now}\n{context}"

    user_messages = state.get("messages", [])
    if user_messages:
        user_text = user_messages[-1].content if hasattr(user_messages[-1], 'content') else str(user_messages[-1])
    else:
        user_text = "请开始工作"

    # Detect ambiguous send intent
    forced_prefix = ""
    has_send_kw = any(kw in user_text for kw in ["发", "送", "邮件", "计划"])
    has_time_kw = any(kw in user_text for kw in ["现在", "立即", "马上", "每天", "每日", "定时", "点", "早上", "上午", "下午"])
    if has_send_kw and not has_time_kw and "[每日唤醒]" not in user_text and "[截止检查]" not in user_text:
        forced_prefix = (
            '⚠️ 用户提到了发送但未说明是（立即发送）还是（定时发送）。'
            '你必须调用 clarify 工具向用户确认意图，不要猜测！\n\n'
        )

    return [
        {"role": "system", "content": DECISION_SYSTEM_PROMPT},
        {"role": "user", "content": f"{forced_prefix}## 当前状态\n{context}\n\n## 用户消息\n{user_text}"},
    ]


async def decide_action(state: AgentState) -> dict:
    """Decide the next action based on current state."""
    iteration = state.get("iteration_count", 0)
    if iteration >= MAX_ITERATIONS:
        logger.info("Max iterations reached, ending")
        return {"next_action": "end", "iteration_count": iteration}

    messages = _build_decision_messages(state)

    try:
        raw = await deepseek_chat(messages, temperature=0.3, max_tokens=1024)
        decision = json.loads(raw) if isinstance(raw, str) else raw
    except (json.JSONDecodeError, Exception) as e:
        logger.warning("Decision parsing failed: %s", e)
        return {
            "next_action": "chat",
            "messages": [{"role": "assistant", "content": "我收到你的消息了，请问有什么可以帮你的？"}],
            "iteration_count": iteration + 1,
        }

    action = decision.get("action", "chat")
    result: dict = {"next_action": action, "iteration_count": iteration + 1}

    if action == "tool_call":
        result["tool_name"] = decision.get("tool_name", "")
        result["tool_args"] = decision.get("tool_args", {})
        logger.info("Agent decided tool_call: %s", result["tool_name"])
    elif action == "chat":
        msg = decision.get("message", "好的，我明白了。")
        result["messages"] = [{"role": "assistant", "content": msg}]
        logger.info("Agent decided chat: %s", msg[:80])
    else:
        logger.info("Agent decided end")

    return result


async def execute_tool(state: AgentState) -> dict:
    """Execute the selected tool with given arguments."""
    tool_name = state.get("tool_name", "")
    tool_args = state.get("tool_args", {})
    tool_fn = TOOLS_BY_NAME.get(tool_name)

    if tool_fn is None:
        err_msg = f"未知工具: {tool_name}"
        logger.warning(err_msg)
        return {"tool_result": err_msg, "last_tool": tool_name, "last_tool_result": err_msg}

    try:
        if tool_name == "clarify":
            # clarify returns the question directly — bypass invoke chain
            question = tool_args.get("question", str(tool_args))
            result = str(question) if isinstance(question, str) else json.dumps(tool_args, ensure_ascii=False)
        elif hasattr(tool_fn, 'ainvoke'):
            result = await tool_fn.ainvoke(tool_args)
        elif hasattr(tool_fn, 'invoke'):
            result = tool_fn.invoke(tool_args)
        else:
            result = await tool_fn(**tool_args) if tool_args else await tool_fn()

        result_str = str(result)
        logger.info("Tool %s executed (%d chars)", tool_name, len(result_str))
        return {
            "tool_result": result_str,
            "last_tool": tool_name,
            "last_tool_result": result_str[:2000],
        }
    except Exception as e:
        err_msg = f"工具 {tool_name} 执行失败: {e}"
        logger.exception(err_msg)
        return {"tool_result": err_msg, "last_tool": tool_name, "last_tool_result": err_msg}


async def validate_and_fix(state: AgentState) -> dict:
    """Validate tool results and auto-fix data issues or ask for clarification."""
    tool_name = state.get("last_tool", "")
    tool_result = state.get("tool_result", "")

    # Only validate image import results (which return JSON arrays/objects)
    if tool_name not in ("import_schedule_image_tool", "import_assignment_image_tool"):
        # Check if tool was ask_user — set pending_question
        if tool_name == "ask_user_tool":
            try:
                data = json.loads(tool_result.split("\n\n[反思]")[0] if "[反思]" in tool_result else tool_result)
                if isinstance(data, dict) and data.get("type") == "ask_user":
                    return {
                        "pending_question": data["question"],
                        "pending_options": json.dumps(data.get("options", [])),
                    }
            except (json.JSONDecodeError, TypeError):
                pass
        return {}

    # Try to parse the tool result as JSON
    clean = tool_result.split("\n\n[反思]")[0] if "[反思]" in tool_result else tool_result
    try:
        data = json.loads(clean)
    except (json.JSONDecodeError, TypeError):
        return {}  # Can't parse, skip validation

    # Determine data type for validation
    is_schedule = tool_name == "import_schedule_image_tool"
    data_type = "课表" if is_schedule else "作业"

    # Build validation prompt
    validate_prompt = f"数据类型：{data_type}\n\n识别结果：\n{json.dumps(data, ensure_ascii=False)[:2000]}\n\n请按校验规则检查此数据。"

    try:
        raw = await deepseek_chat(
            [
                {"role": "system", "content": VALIDATION_SYSTEM_PROMPT},
                {"role": "user", "content": validate_prompt},
            ],
            temperature=0.1,
            max_tokens=600,
        )
        validation = json.loads(raw) if isinstance(raw, str) else raw
    except (json.JSONDecodeError, Exception) as e:
        logger.warning("Validation parsing failed: %s", e)
        return {}

    status = validation.get("status", "ok")
    result: dict = {}

    if status == "ok" or (not validation.get("fixes") and not validation.get("questions")):
        return result  # All good, continue

    # Apply auto-fixes
    fixes = validation.get("fixes", [])
    if fixes:
        fix_descriptions = [f.get("description", "") for f in fixes]
        fix_instructions = "; ".join(fix_descriptions)
        logger.info("Auto-fixing %d issues: %s", len(fixes), fix_instructions)

        try:
            fix_result = await TOOLS_BY_NAME["fix_data_tool"].ainvoke({
                "data_json": json.dumps(data, ensure_ascii=False),
                "fix_instructions": fix_instructions,
            })
            fix_data = json.loads(fix_result) if isinstance(fix_result, str) else fix_result
            applied = fix_data.get("fixes_applied", [])

            if applied:
                result["tool_result"] = json.dumps(fix_data.get("fixed_data", data), ensure_ascii=False)
                result["auto_fix_message"] = "；".join(applied)
                logger.info("Auto-fix applied: %s", result["auto_fix_message"])
        except Exception:
            logger.exception("Auto-fix execution failed")

    # Generate clarification questions
    questions = validation.get("questions", [])
    if questions:
        q = questions[0]
        result["pending_question"] = q.get("question", "")
        result["pending_options"] = json.dumps(q.get("options", []))
        logger.info("Asking user: %s", result["pending_question"])

    return result


async def reflect(state: AgentState) -> dict:
    """Reflect on tool results and extract memories."""
    tool_name = state.get("last_tool", "")
    tool_result = state.get("tool_result", "")

    if not tool_result:
        return {}

    reflect_content = f"工具：{tool_name}\n结果：{tool_result[:1000]}"
    feedback = state.get("user_feedback", "")
    if feedback:
        reflect_content += f"\n用户反馈：{feedback}"

    messages = [
        {"role": "system", "content": REFLECT_SYSTEM_PROMPT},
        {"role": "user", "content": reflect_content},
    ]

    try:
        raw = await deepseek_chat(messages, temperature=0.2, max_tokens=512)
        reflection = json.loads(raw) if isinstance(raw, str) else raw
    except (json.JSONDecodeError, Exception):
        return {}

    memories = reflection.get("memories", [])
    if memories:
        logger.info("Reflect extracted %d memories", len(memories))

    return {"tool_result": f"{tool_result}\n\n[反思] {json.dumps(reflection, ensure_ascii=False)}"}


def should_continue(state: AgentState) -> str:
    """Router: decide whether to continue looping or end."""
    action = state.get("next_action", "end")
    pending = state.get("pending_question", "")
    if pending:
        return "end"  # Stop and wait for user response
    if action == "tool_call" and state.get("iteration_count", 0) < MAX_ITERATIONS:
        return "execute_tool"
    return "end"


def should_validate(state: AgentState) -> str:
    """After tool execution, route to validate_and_fix (or skip for non-import tools)."""
    tool_name = state.get("last_tool", "")
    if tool_name in ("import_schedule_image_tool", "import_assignment_image_tool", "ask_user_tool", "fix_data_tool"):
        return "validate_and_fix"
    if state.get("tool_result"):
        return "reflect"
    return "end"


def should_reflect(state: AgentState) -> str:
    """After validation, go to reflect if there's data."""
    pending = state.get("pending_question", "")
    if pending:
        return "end"  # Waiting for user input
    if state.get("tool_result"):
        return "reflect"
    return "end"


def create_agent_graph() -> StateGraph:
    """Build and compile the LangGraph StateGraph for the StudyPilot Agent."""
    graph = StateGraph(AgentState)

    graph.add_node("decide_action", decide_action)
    graph.add_node("execute_tool", execute_tool)
    graph.add_node("validate_and_fix", validate_and_fix)
    graph.add_node("reflect", reflect)

    graph.set_entry_point("decide_action")

    graph.add_conditional_edges(
        "decide_action",
        should_continue,
        {"execute_tool": "execute_tool", "end": END},
    )

    graph.add_conditional_edges(
        "execute_tool",
        should_validate,
        {"validate_and_fix": "validate_and_fix", "reflect": "reflect", "end": END},
    )

    graph.add_conditional_edges(
        "validate_and_fix",
        should_reflect,
        {"reflect": "reflect", "end": END},
    )

    graph.add_edge("reflect", "decide_action")

    memory = MemorySaver()
    return graph.compile(checkpointer=memory)
