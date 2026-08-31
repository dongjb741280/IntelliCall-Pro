Type: task
Status: resolved

Blocked by: 01

## 问题

spec §4 / issue 09 要求「意图=转人工 → `transferring → transferred`(坐席 SIP 分机)」。当前 `graph.py:35` 的 `transfer` 节点只设置 `{"stage": "transfer"}`，`main.py:88-90` 检测到 `transfer` 后仅 `break` 退出循环——**没有执行 ESL `uuid_transfer`**，通话并未真正转到坐席分机。

## Spec 依据

> **issue 09**：意图=转人工 → `transferring → transferred`(SIP 分机)。

> **architecture-spec §4**：意图=转人工 → `transferring → transferred(坐席 SIP 分机)`。

## 现状

- 意图识别已改为 LLM 工具调用：`graph.py` 的 `decide` 节点在 `transfer_to_agent` 工具被调用时返回 `stage="transfer"`。
- `main.py` 循环读 `stage="transfer"` 进入 transfer 分支，当前仅 `print` + `break`，无 `uuid_transfer` 动作。
- `esl.py` 已有 `_esl_api.api(...)` 控制面通路（`main.py` 的 `earshot` 调用）。

## 验收标准

- 检测到转人工意图时，通过 ESL 执行 `uuid_transfer`（或等价 API）把通话转到坐席 SIP 分机。
- 转接成功后进入 `transferred` 终态，并释放当前 AI 会话资源（task 结束、buffer 清理）。
- 坐席分机号可配置，不硬编码。

## 建议方向

在状态循环的 transfer 分支调用 `_esl_api.api("uuid_transfer <uuid> <dest>")`；分机号走配置项（默认可先用占位分机，接真实话务再改）。

## 边界

- 坐席工作台 UI、排队/路由策略属里程碑 3，不在范围；本 ticket 只做「把呼叫转给一个配置的 SIP 分机」。
- 意图识别本身（关键词 vs LLM 路由）属 #01 / 里程碑 2，本 ticket 只负责「识别到转人工后真的转出去」。

## 实现记录

- `main.py` `__init__` 加 `agent_extension` 参数，默认读环境变量 `INTELLICALL_AGENT_EXTENSION`，缺省 `1005`。
- transfer 分支执行 `uuid_transfer <call_id> <agent_extension>`，清理该通话音频 buffer 后 `break`。

**验证**：mock 隔离 I/O 确认 ESL 发出 `uuid_transfer test-call 1005` 且 buffer 清空；分机号三种来源（默认 1005 / 环境变量 1005 / 显式参数 7000）均生效。**未验证**：真实 FreeSWITCH 下 `uuid_transfer` 后坐席分机实际振铃（需软电话拨测）。
