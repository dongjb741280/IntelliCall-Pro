from __future__ import annotations

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from .adapters import LLM
from .state import CallState

def build_graph(llm: LLM):
    async def decide(state: CallState) -> dict:
        reply, action = await llm.generate(state)
        if action == "transfer":
            return {"transfer": True, "hangup": False, "stage": "transfer"}
        if action == "hangup":
            return {"transfer": False, "hangup": True, "stage": "ended"}
        return {"transfer": False, "hangup": False, "reply": reply, "stage": "speaking"}

    g = StateGraph(CallState)
    g.add_node("decide", decide)
    g.add_edge(START, "decide")
    g.add_edge("decide", END)
    return g.compile(checkpointer=InMemorySaver())
