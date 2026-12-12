"""Researcher: a ReAct agent on LangGraph.

    agent --(tool_calls?)--> tools --> agent ... --> answer --> verify --(bad citations,
                                                                       once)--> answer
                                                                --> END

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

from src.agents.contracts import AnswerDraft
from src.agents.prompts import ANSWER_PROMPT, RETRY_PROMPT, SYSTEM_PROMPT
from src.agents.state import ResearchState
from src.agents.verify import check, current_turn, finalize, seen_ids
from src.config.settings import Settings
from src.core.interfaces import VectorRepository

MAX_TOOL_ROUNDS = 6  # soft cap: after this many tool rounds the agent must answer
MAX_REWRITES = 1  # answer rewrites allowed when citations are invalid


def build_researcher(llm: BaseChatModel, tools: list[BaseTool], repo: VectorRepository,
                     checkpointer: BaseCheckpointSaver | None = None):
    model = llm.bind_tools(tools)
    writer = llm.with_structured_output(AnswerDraft, include_raw=True)

    def agent(state: ResearchState) -> dict:
        reply = model.invoke([SystemMessage(SYSTEM_PROMPT), *state["messages"]])
        return {"messages": [reply]}

    def after_agent(state: ResearchState) -> str:
        last = state["messages"][-1]
        if not getattr(last, "tool_calls", None):
            return "answer"
        rounds = sum(1 for m in current_turn(state["messages"])
                     if isinstance(m, AIMessage) and m.tool_calls)
        return "tools" if rounds <= MAX_TOOL_ROUNDS else "answer"

    def answer(state: ResearchState) -> dict:
        messages = [m for m in state["messages"]]
        if getattr(messages[-1], "tool_calls", None):
            messages = messages[:-1]  # tool cap hit: unanswered tool calls are invalid input
        prompt = ANSWER_PROMPT
        if state.get("feedback"):
            prompt += "\n\n" + state["feedback"]
        out = writer.invoke([SystemMessage(SYSTEM_PROMPT), *messages, HumanMessage(prompt)])
        draft = out["parsed"] or _fallback(messages)
        usage = getattr(out["raw"], "usage_metadata", None) or {}
        return {"draft": draft.model_dump(), "usage": dict(usage)}

    def verify(state: ResearchState) -> dict:
        draft = AnswerDraft(**state["draft"])
        result = check(draft, repo, seen_ids(state["messages"]))
        attempts = state.get("attempts") or 0
        if not result.ok and attempts < MAX_REWRITES:
            problems = "; ".join(f"{k} ({v})" for k, v in result.problems.items())
            return {"attempts": attempts + 1,
                    "feedback": RETRY_PROMPT.format(problems=problems), "answer": None}
        final = finalize(draft, result)
        return {"answer": final.model_dump(), "feedback": None,
                "messages": [AIMessage(final.tom_tat)]}

    def after_verify(state: ResearchState) -> str:
        return END if state.get("answer") else "answer"

    graph = StateGraph(ResearchState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(tools))
    graph.add_node("answer", answer)
    graph.add_node("verify", verify)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", after_agent, ["tools", "answer"])
    graph.add_edge("tools", "agent")
    graph.add_edge("answer", "verify")
    graph.add_conditional_edges("verify", after_verify, ["answer", END])
    return graph.compile(checkpointer=checkpointer)


def new_turn(question: str, history: list | None = None) -> dict:
    """Input for one user question (resets per-turn fields when a checkpointer is used).

    `history` seeds earlier turns (question + short answer) when the checkpointer has no
    state for this thread, e.g. a conversation reopened after the app restarted.
    """
    return {"messages": [*(history or []), HumanMessage(question)], "draft": None,
            "answer": None, "attempts": 0, "feedback": None, "usage": None}


def _fallback(messages) -> AnswerDraft:
    """The model returned unparsable output: keep its plain text, cite nothing."""
    text = next((m.content for m in reversed(messages)
                 if isinstance(m, AIMessage) and m.content), "")
    return AnswerDraft(tom_tat=str(text) or "Không tạo được câu trả lời.", theo_van_ban=[],
                       nhan_dinh=[], can_them_nguon=[], cau_hoi_goi_y=[])


def build_default_researcher(settings: Settings, checkpointer: BaseCheckpointSaver | None = None,
                             repo: VectorRepository | None = None, k: int | None = None):
    """Wire the real adapters (OpenAI + MongoDB). Raises MissingConfig if .env is incomplete.

    `repo` reuses an open connection (the UI keeps one); `k` overrides settings.top_k.
    """
    from src.ingestion.embedder import BatchEmbedder
    from src.llm.factory import get_embeddings, get_llm
    from src.retrieval.mongo_repository import MongoVectorRepository
    from src.tools.document_service import DocumentService
    from src.tools.langchain_tools import make_tools

    repo = repo or MongoVectorRepository.connect(settings)
    embedder = BatchEmbedder(get_embeddings(settings), settings.embed_batch_size)
    service = DocumentService(repo, embedder, k or settings.top_k)
    return build_researcher(get_llm(settings), make_tools(service), repo, checkpointer)
