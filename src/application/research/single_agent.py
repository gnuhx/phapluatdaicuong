"""Researcher: a ReAct agent on LangGraph.

    agent --(tool_calls?)--> tools --> agent ... --> answer --> verify --(bad citations,
      ^                                                            |     once)--> answer
      +--(source missing but store / web not searched yet, once)---+---> END

`agent` decides which tool to call next (Thought -> Action), `tools` runs it (Observation).
When the model stops calling tools, `answer` turns the conversation into a LegalAnswer and
`verify` checks every citation in code before anything reaches the user.
"""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from src.application.research.gaps import next_step
from src.application.research.personas import answer_note, research_note
from src.application.research.prompts import ANSWER_PROMPT, RETRY_PROMPT, SYSTEM_PROMPT
from src.application.research.state import ResearchState
from src.application.research.verify import current_turn, seen_ids, seen_pages, today
from src.domain.citations import check, finalize
from src.domain.contracts import AnswerDraft
from src.domain.ports import ChunkStore

MAX_TOOL_ROUNDS = 6  # soft cap: after this many tool rounds the agent must answer
MAX_REWRITES = 1  # answer rewrites allowed when citations are invalid


def build_researcher(llm: BaseChatModel, tools: list[BaseTool], chunks: ChunkStore,
                     checkpointer: BaseCheckpointSaver | None = None):
    model = llm.bind_tools(tools)
    writer = llm.with_structured_output(AnswerDraft, include_raw=True)
    tool_names = {t.name for t in tools}

    def agent(state: ResearchState) -> dict:
        system = SYSTEM_PROMPT + research_note(state.get("vai")) + (state.get("hint") or "")
        reply = model.invoke([SystemMessage(system), *state["messages"]])
        return {"messages": [reply]}

    def answer(state: ResearchState) -> dict:
        messages = without_pending_calls(state["messages"])
        prompt = ANSWER_PROMPT + answer_note(state.get("vai"))
        if state.get("feedback"):
            prompt += "\n\n" + state["feedback"]
        out = writer.invoke([SystemMessage(SYSTEM_PROMPT), *messages, HumanMessage(prompt)])
        draft = out["parsed"] or _fallback(messages)
        usage = getattr(out["raw"], "usage_metadata", None) or {}
        return {"draft": draft.model_dump(), "usage": dict(usage)}

    def verify(state: ResearchState) -> dict:
        draft = AnswerDraft(**state["draft"])
        if more := next_step(state["messages"], [*draft.can_them_nguon, *draft.van_ban_thieu],
                             tool_names, state.get("asked")):
            return {**more, "answer": None, "feedback": None}
        result = check(draft, chunks, seen_ids(state["messages"]))
        attempts = state.get("attempts") or 0
        if not result.ok and attempts < MAX_REWRITES:
            problems = "; ".join(f"{k} ({v})" for k, v in result.problems.items())
            return {"attempts": attempts + 1,
                    "feedback": RETRY_PROMPT.format(problems=problems), "answer": None,
                    "hint": None}
        final = finalize(draft, result, seen_pages(state["messages"]), today())
        return {"answer": final.model_dump(), "feedback": None, "hint": None,
                "messages": [AIMessage(final.tom_tat)]}

    def after_verify(state: ResearchState) -> str:
        if state.get("answer"):
            return END
        return "agent" if state.get("hint") else "answer"

    graph = StateGraph(ResearchState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(tools))
    graph.add_node("answer", answer)
    graph.add_node("verify", verify)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", route_after_agent("answer"), ["tools", "answer"])
    graph.add_edge("tools", "agent")
    graph.add_edge("answer", "verify")
    graph.add_conditional_edges("verify", after_verify, ["agent", "answer", END])
    return graph.compile(checkpointer=checkpointer)


def route_after_agent(done: str):
    """agent -> tools while it calls tools (at most MAX_TOOL_ROUNDS rounds), else -> done."""

    def route(state) -> str:
        last = state["messages"][-1]
        if not getattr(last, "tool_calls", None):
            return done
        rounds = sum(1 for m in current_turn(state["messages"])
                     if isinstance(m, AIMessage) and m.tool_calls)
        return "tools" if rounds <= MAX_TOOL_ROUNDS else done

    return route


def without_pending_calls(messages: list) -> list:
    """Tool cap hit: a trailing message with unanswered tool calls is invalid model input."""
    return messages[:-1] if getattr(messages[-1], "tool_calls", None) else list(messages)


def new_turn(question: str, history: list | None = None, vai: str | None = None) -> dict:
    """Input for one user question (resets per-turn fields when a checkpointer is used).

    `history` seeds earlier turns (question + short answer) when the checkpointer has no
    state for this thread, e.g. a conversation reopened after the app restarted.
    """
    return {"messages": [*(history or []), HumanMessage(question)], "draft": None,
            "answer": None, "attempts": 0, "feedback": None, "usage": None, "hint": None,
            "asked": None, "vai": vai}


def _fallback(messages) -> AnswerDraft:
    """The model returned unparsable output: keep its plain text, cite nothing."""
    text = next((m.content for m in reversed(messages)
                 if isinstance(m, AIMessage) and m.content), "")
    return AnswerDraft(tom_tat=str(text) or "Không tạo được câu trả lời.", theo_van_ban=[],
                       nhan_dinh=[], can_them_nguon=[], cau_hoi_goi_y=[])

