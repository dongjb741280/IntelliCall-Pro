# Mission: Kamailio 作为 FreeSWITCH 的高可用前置

## Why
在 IntelliCall-Pro 语音客服系统中，用 Kamailio 作为 SIP 信令代理 / 负载均衡器，放在 FreeSWITCH 集群前面，实现注册路由、故障转移与无状态转发，从而支撑当前「高可用」里程碑。学成后能独立搭建并运维「Kamailio → FreeSWITCH 集群」的接入层。

## Success looks like
- 能解释 SIP 消息结构，并手写/修改一个 Kamailio 路由脚本处理注册与呼叫
- 能部署一套 Kamailio + 多台 FreeSWITCH 的 HA 架构，做负载均衡与故障转移
- 能定位并修复常见 SIP 路由/转发问题（NAT、超时、无响应）

## Constraints
- 用中文学习（课程、参考文档、讲解均用中文）
- 有（或愿意搭）Kamailio + FreeSWITCH 环境，偏好动手实践
- 目前 SIP 协议零基础，需从协议基础补起

## Out of scope
- FreeSWITCH 内部媒体处理、ESL、Lua 脚本（除非与 Kamailio 联动相关）
- RTP 媒体转发与转码（Kamailio 通常只碰信令，媒体由 FreeSWITCH 处理）
- 非 FreeSWITCH 场景（如纯粹做软交换 / IMS）
