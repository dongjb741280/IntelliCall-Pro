Type: task
Status: resolved

Blocked by: 01

## 问题

issue 09 要求「会话状态经 LangGraph checkpointer 落到外部 Redis/Postgres（可重建、可恢复），`thread_id` = Call-ID」。当前 `graph.py:46` 是 `g.compile()` 无 checkpointer；`main.py:87` 是 `await self.graph.ainvoke(state)` 传整个 dict，状态只存在于本地变量，通话中断即丢失。`state.py:9` 注释声称「keyed by Call-ID (the LangGraph thread_id)」但并未实现。

## Spec 依据

> **issue 09**：会话状态经 LangGraph checkpointer 落到外部 Redis/Postgres（可重建、可恢复）……每通电话 = 一次 LangGraph 图执行，`thread_id` = Call-ID。

## 现状

- `graph.py:46` `return g.compile()` —— 无 checkpointer
- `main.py:87` `state = await self.graph.ainvoke(state)` —— 传整个 dict，无 `config`
- `state.py:9` 注释与实际不符

## 验收标准

- graph 编译时挂 checkpointer。
- `ainvoke` 时传 `config={"configurable": {"thread_id": call_id}}`，使每通电话的会话状态按 Call-ID 独立持久化。
- 同一 `thread_id` 再次调用能接续历史（状态可跨 ainvoke 恢复）。

## 建议方向

M1 先用进程内/本地 checkpointer（LangGraph `MemorySaver` 或 SQLite `SqliteSaver`）验证 `thread_id` 语义；外部 Redis/Postgres 的**部署**属里程碑 3，本 ticket 不要求接真 Redis。

## 边界

- Redis/Postgres 集群化、故障恢复属里程碑 3，不在范围。
- 本 ticket 只要求接入 checkpointer 机制并正确按 Call-ID 键控。

## 实现记录

- `graph.py` `build_graph` 挂 `InMemorySaver`（进程内 checkpointer）。
- `main.py` `_handle_call` 的 `ainvoke` 传 `config={"configurable": {"thread_id": call_id}}`，按 Call-ID 键控。
- `state.py` docstring 更新为「keyed by Call-ID，persisted via checkpointer」。

**验证**：mock 隔离确认——`aget_state` 能查到保存的状态；两个 thread_id 状态隔离；完整话轮后 checkpoint 的 history 累积（长度 2）、`stage="ended"`。**未验证**：外部 Redis/Postgres checkpointer（属里程碑 3，本 ticket 仅进程内 `InMemorySaver`）。
