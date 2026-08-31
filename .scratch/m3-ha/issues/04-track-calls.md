Type: task
Status: resolved

## 问题

里程碑 3「企业化/高可用」的 track-calls 兜底项（spec §3.2 + issue 05）：进行中呼叫若其 FS 崩溃，Kamailio 只能保新呼叫 failover，需靠 track-calls + 共享 core DB 在存活节点恢复。目前无 track-calls 配置/文档。

## Spec 依据

> **issue 05**：Call Recovery（track-calls）是开源 FS 唯一能恢复进行中通话的机制——sofia profile 开 track-calls + 共享 core-db-dsn + 相同 switchname，备用节点 `fsctl recover` 续接，约 3–5s 音频中断。
> **spec §3.2**：可用性目标 99.9%（新呼叫级 failover + track-calls 兜底）。

## 现状

- 无 track-calls 配置、无共享 core DB 文档、无恢复流程文档。

## 验收标准

- 交付 track-calls 配置文档：`core-db-dsn`（共享 PG）+ 统一 `switchname` + sofia profile `track-calls` 参数 + `fsctl recover` 恢复流程。

## 建议方向

配置模板（同 Kamailio 风格）+ 恢复流程 + 与编排层关系 + 限制；未实机跑通（单机单 FS）。

## 边界

- 非 hitless（约 3–5s 音频中断）。
- 强依赖共享 core DB + 共享文件存储。
- 「检测崩溃 → 自动触发恢复」属监控/运维职责，本项目不实现（可经 ESL `fsctl recover` 手动/外部触发）。

## 实现记录

- 新增 `configs/freeswitch/track-calls.md`：机制、共享 core DB / switchname / track-calls 配置片段、`fsctl recover` 恢复流程、与编排层关系、限制。

**验证**：文档/配置模板，未在真实 FS 池跑通（单机单 FS）。
