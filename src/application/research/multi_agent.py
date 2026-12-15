"""Multi-agent pipeline: Researcher -> (handoff) -> Writer -> Verify.

    researcher --(tool_calls?)--> tools --> researcher ... --> notes --> writer --> verify
                                                                          ^          |
                                                                          +-- once --+

The graph is the manager: there is no LLM supervisor, the order is fixed in code.
- Researcher: ReAct agent with the tools; its only output is ResearchNotes (`notes` node).
- Writer: no tools; reads the question and ResearchNotes only, never the raw tool output.
- Verify: plain code; invalid citations send the draft back to the Writer at most once.
The `notes` node is the handoff: the UI shows its JSON between the two agents.
"""

from __future__ import annotations

from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from src.application.research.gaps import next_step
from src.application.research.personas import answer_note, research_note
from src.application.research.prompts import (
    NOTES_PROMPT,
    SYSTEM_PROMPT,
    WRITER_PROMPT,
    WRITER_RETRY_PROMPT,
)
from src.application.research.single_agent import (
    MAX_REWRITES,
    route_after_agent,
    without_pending_calls,
)
from src.application.research.state import ResearchState
from src.application.research.verify import current_turn, seen_ids, seen_pages, today
from src.domain.citations import check, finalize
from src.domain.contracts import AnswerDraft, ResearchNotes
from src.domain.ports import ChunkStore


class MultiState(ResearchState):
    notes: dict[str, Any] | None  # ResearchNotes handed from Researcher to Writer


def build_multi_agent(llm: BaseChatModel, tools: list[BaseTool], chunks: ChunkStore,
                      checkpointer: BaseCheckpointSaver | None = None):
    model = llm.bind_tools(tools)
    note_taker = llm.with_structured_output(ResearchNotes, include_raw=True)
    tool_names = {t.name for t in tools}
    writer_model = llm.with_structured_output(AnswerDraft, include_raw=True)

    def researcher(state: MultiState) -> dict:
        system = SYSTEM_PROMPT + research_note(state.get("vai")) + (state.get("hint") or "")
        return {"messages": [model.invoke([SystemMessage(system), *state["messages"]])]}

    def notes(state: MultiState) -> dict:
        messages = without_pending_calls(state["messages"])
        out = note_taker.invoke([SystemMessage(SYSTEM_PROMPT), *messages,
                                 HumanMessage(NOTES_PROMPT)])
        parsed = out["parsed"] or ResearchNotes(findings=[], gaps=["Researcher không tổng "
                                                                   "hợp được ghi chú."])
        more = next_step(state["messages"], [*parsed.gaps, *parsed.van_ban_thieu], tool_names,
                         state.get("asked"))
        return {"notes": parsed.model_dump(), "usage": _usage(out), "hint": None, **more}

    def writer(state: MultiState) -> dict:
        question = _question(state["messages"])
        brief = ResearchNotes(**state["notes"]).model_dump_json(indent=2)
        prompt = f"Câu hỏi của người dùng: {question}\n\nResearchNotes:\n{brief}"
        if state.get("feedback"):
            prompt += "\n\n" + state["feedback"]
        system = WRITER_PROMPT + answer_note(state.get("vai"))
        out = writer_model.invoke([SystemMessage(system), HumanMessage(prompt)])
        draft = out["parsed"] or AnswerDraft(
            tom_tat="Không tạo được câu trả lời.", theo_van_ban=[], nhan_dinh=[],
            can_them_nguon=list(state["notes"].get("gaps", [])),
            van_ban_thieu=list(state["notes"].get("van_ban_thieu", [])),
            tu_web=list(state["notes"].get("web_findings", [])), cau_hoi_goi_y=[])
        return {"draft": draft.model_dump(), "usage": _usage(out)}

    def verify(state: MultiState) -> dict:
        draft = AnswerDraft(**state["draft"])
        result = check(draft, chunks, seen_ids(state["messages"]))
        attempts = state.get("attempts") or 0
        if not result.ok and attempts < MAX_REWRITES:
            problems = "; ".join(f"{k} ({v})" for k, v in result.problems.items())
            return {"attempts": attempts + 1, "answer": None,
                    "feedback": WRITER_RETRY_PROMPT.format(problems=problems)}
        final = finalize(draft, result, seen_pages(state["messages"]), today())
        return {"answer": final.model_dump(), "feedback": None,
                "messages": [AIMessage(final.tom_tat)]}

    graph = StateGraph(MultiState)
    graph.add_node("researcher", researcher)
    graph.add_node("tools", ToolNode(tools))
    graph.add_node("notes", notes)
    graph.add_node("writer", writer)
    graph.add_node("verify", verify)
    graph.add_edge(START, "researcher")
    graph.add_conditional_edges("researcher", route_after_agent("notes"), ["tools", "notes"])
    graph.add_edge("tools", "researcher")
    # A missing source nobody looked for yet goes back to the Researcher, not to the Writer.
    graph.add_conditional_edges("notes", lambda s: "researcher" if s.get("hint") else "writer",
                                ["researcher", "writer"])
    graph.add_edge("writer", "verify")
    graph.add_conditional_edges("verify", lambda s: END if s.get("answer") else "writer",
                                ["writer", END])
    return graph.compile(checkpointer=checkpointer)


def _question(messages) -> str:
    first = current_turn(messages)[0]
    return str(first.content) if isinstance(first, HumanMessage) else ""


def _usage(out: dict) -> dict:
    return dict(getattr(out["raw"], "usage_metadata", None) or {})
