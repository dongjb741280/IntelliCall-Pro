from __future__ import annotations

import asyncio
import os

from .adapters import ClaudeLLM
from .config import load_dotenv
from .graph import build_graph
from .state import CallState

GREETING = "您好，请问有什么可以帮您？"


async def run_loop(graph, state: CallState) -> None:
    print(f"\n[客服] {GREETING}\n")
    while True:
        text = (await asyncio.to_thread(input, "[客户] ")).strip()
        if not text:
            continue
        state["transcript"] = text
        state = await graph.ainvoke(state)
        if state.get("transfer"):
            print("[系统] → 转人工\n")
            return
        if state.get("hangup"):
            print("[系统] → 挂断\n")
            return
        reply = state["reply"]
        print(f"[客服] {reply}\n")
        state.setdefault("history", []).append({"role": "user", "content": text})
        state["history"].append({"role": "assistant", "content": reply})


def main() -> None:
    load_dotenv()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("未找到 ANTHROPIC_API_KEY：请在 services/orchestrator/.env 配置，或 export 该变量。")
        return
    graph = build_graph(ClaudeLLM())
    initial: CallState = {"call_id": "demo-call-1", "history": []}
    asyncio.run(run_loop(graph, initial))


if __name__ == "__main__":
    main()
