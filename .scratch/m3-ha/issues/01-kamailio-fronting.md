Type: task
Status: resolved

## 问题

里程碑 3「企业化/高可用」的 Kamailio 前置项（spec §3.1 + issue 10）：运营商 trunk 终止在 Kamailio，dispatcher 做 Call-ID hash 路由 + OPTIONS 健康检查 + 新呼叫故障转移，再代理到 FreeSWITCH 池。目前无 Kamailio 配置/部署文档。

## Spec 依据

> **issue 10**：SIP 前置 Kamailio（active-active，dispatcher + Call-ID hash + OPTIONS 健康检查 + 故障转移）；PSTN/SIP 中继终止在 Kamailio。
> **spec §3.1**：Kamailio 前置（active-active），dispatcher 模块做 Call-ID hash 路由 + OPTIONS 健康检查 + 新呼叫故障转移。

## 现状

- 无 Kamailio 配置、无部署文档。
- 编排层 `esl.py` 连单台 FS（127.0.0.1:8022），未池化。

## 验收标准

- 交付 `kamailio.cfg`：dispatcher（Call-ID hash 算法 0）+ OPTIONS 健康检查（ds_ping）+ failure_route `ds_next_dst()` 故障转移 + PSTN trunk 终止。
- 交付部署文档：dispatcher 表结构/种子、每节点占位符替换、active-active（共享 DB）说明、验证步骤、限制。

## 建议方向

Kamailio 5.x + postgres；`record_route()` 保持 in-dialog 经代理；两节点同配置 + 共享 dispatcher DB 实现 active-active；媒体默认直连、NAT 时再上 rtpengine（`WITH_NAT`）。

## 边界

- 仅新呼叫级 failover；进行中呼叫恢复靠 track-calls 兜底（后续项）。
- FS 池化（编排层多连接）属后续「FreeSWITCH 池」项，本项只做信令前置。
- rtpengine（媒体锚定）默认不启用，仅 NAT/WebRTC 时按需加。

## 实现记录

- 新增 `configs/kamailio/kamailio.cfg`：dispatcher 组 1、算法 0（hash over Call-ID）、`ds_ping_interval=10` + `ds_probing_threshold/inactive_threshold=3`、`failure_route` 对 5xx/408 `ds_next_dst()`、`record_route()`、本机 OPTIONS 应答、REGISTER 拒绝。
- 新增 `configs/kamailio/README.md`：拓扑、dispatcher 表 schema + FS 种子、每节点 `MY_IP`/`ALIAS`/`DBURL` 替换、active-active（共享 DB + VIP/DNS）说明、`kamcmd` 验证步骤、限制。

**验证**：`kamailio.cfg` 为静态模板，未在真实 Kamailio 上跑通（本项目单机未装 Kamailio）；生产前需 `kamailio -c` 语法检查 + `kamcmd dispatcher.list` + 实拨验证 hash 分散/摘除/failover。
