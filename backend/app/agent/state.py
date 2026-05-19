"""Agent state definition for LangGraph StateGraph."""

from typing import Annotated, Any, TypedDict

from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    user_preferences: str
    conversation_summary: str
    recent_completion_rate: float
    user_feedback: str | None
    last_tool: str
    last_tool_result: str
    next_action: str          # "chat" | "tool_call" | "end"
    tool_name: str
    tool_args: dict[str, Any]
    tool_result: str
    iteration_count: int
    # Validation & clarification
    pending_question: str             # question waiting for user answer
    pending_options: str              # JSON array of option labels, e.g. '["是","否"]'
    auto_fix_message: str             # auto-fix notification to show user
    # Strategy
    strategy_suggestion: str          # JSON strategy card data for frontend


def initial_state() -> AgentState:
    return {
        "messages": [],
        "user_preferences": "",
        "conversation_summary": "",
        "recent_completion_rate": 0.0,
        "user_feedback": None,
        "last_tool": "",
        "last_tool_result": "",
        "next_action": "chat",
        "tool_name": "",
        "tool_args": {},
        "tool_result": "",
        "iteration_count": 0,
        "pending_question": "",
        "pending_options": "",
        "auto_fix_message": "",
        "strategy_suggestion": "",
    }
