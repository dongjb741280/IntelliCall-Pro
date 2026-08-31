from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from .adapters import LLM
from .state import CallState

# Milestone 1 heuristic; Milestone 2 replaces this with LLM intent routing.
_TRANSFER_WORDS = ("转人工", "人工", "真人", "客服人员")
_HANGUP_WORDS = ("再见", "拜拜", "挂断", "挂了", "没事了", "就这样", "不用了")


def build_graph(llm: LLM):
    async def understand(state: CallState) -> dict:
        transcript = state.get("transcript", "")
        transfer = any(w in transcript for w in _TRANSFER_WORDS)
        hangup = any(w in transcript for w in _HANGUP_WORDS)
        intent = "transfer" if transfer else "hangup" if hangup else "answer"
        return {"intent": intent, "transfer": transfer, "hangup": hangup}

    async def think(state: CallState) -> dict:
        reply = await llm.generate(state)
        return {"reply": reply, "stage": "speaking"}

    def route_after_understand(state: CallState) -> str:
        if state.get("hangup"):
            return "end"
        if state.get("transfer"):
            return "transfer"
        return "think"

    g = StateGraph(CallState)
    g.add_node("understand", understand)
    g.add_node("think", think)
    g.add_node("transfer", lambda s: {"stage": "transfer"})
    g.add_node("end", lambda s: {"stage": "ended"})
    g.add_edge(START, "understand")
    g.add_conditional_edges(
        "understand",
        route_after_understand,
        {"think": "think", "transfer": "transfer", "end": "end"},
    )
    g.add_edge("think", END)
    g.add_edge("transfer", END)
    g.add_edge("end", END)
    return g.compile()
