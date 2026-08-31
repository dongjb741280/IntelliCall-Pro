Type: task
Status: resolved

## 问题

issue 11 的「意图路由 → 结构化流程子图（工具调用：查订单/办业务）」尚未实现。当前 tool calling 只有 `transfer_to_agent` / `hangup`（转人工/挂断），没有业务工具。需加业务工具（查订单等）+ 工具执行循环（LLM 调用工具 → 执行 → 结果回填 → 生成最终回复）。

## Spec 依据

> **issue 11**：意图路由节点 → 结构化流程子图（工具调用：查订单/办业务）或 LlamaIndex RAG 检索（开放问答）。

## 现状

- `ClaudeLLM.generate`（adapters.py）用 `bind_tools([transfer_to_agent, hangup])`，一次 LLM 调用，只解析 transfer/hangup，不执行业务工具。
- 无业务工具、无工具执行循环（agent loop）。

## 验收标准

- 定义业务工具（如 `query_order` 查订单，mock 数据）。
- `ClaudeLLM` 支持工具执行循环：LLM 调用业务工具 → 执行 → `ToolMessage` 回填 → 再生成最终回复。
- 用户问「查订单 12345」时，LLM 调用 `query_order`，回复订单状态。

## 建议方向

在 `generate` 里加工具循环（最多 N 轮防死循环）；业务工具用 mock 订单表。`ToolMessage` 回填 `tool_call_id`。

## 边界

- 真实订单系统集成属后续，本 ticket 用 mock 数据。
- 多步业务流程（办业务）属后续，本 ticket 只做单步工具调用。

## 实现记录

- `adapters.py` 加 `query_order` 工具（mock 订单表：12345/67890/99999）。
- `ClaudeLLM.generate` 加工具执行循环（最多 `MAX_TOOL_ROUNDS=3` 轮）：LLM 调用业务工具 → `_run_tool` 执行 → `ToolMessage` 回填 → 再生成最终回复。
- `bind_tools` 扩展到 `[transfer_to_agent, hangup, query_order]`。

**验证**：mock 确认——LLM 第一次返回 `query_order` 工具调用，执行后第二次返回文本，最终 `reply="您的订单已发货"`、LLM 调用 2 次。**未验证**：真实 Claude 对「查订单 12345」会否可靠调用 `query_order`（需 API key 拨测）。
