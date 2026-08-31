Type: grilling
Status: resolved

Blocked by: 05

## Question

高可用与信令拓扑决策：是否引入 Kamailio/OpenSIPS 前置；FreeSWITCH 与各 AI 组件（ASR/TTS/LLM）的故障转移与水平扩展方式；单地域起步下的可用性目标（如 99.9%）与对应架构。

## Answer

- **SIP 前置**：Kamailio（active-active，dispatcher + Call-ID hash + OPTIONS 健康检查 + 故障转移）。
- **可用性目标**：99.9%（单地域，新呼叫级 failover + track-calls 兜底）。
- **AI 组件 HA**：FunASR/CosyVoice 各多副本 + 前置负载均衡/K8s 水平扩展；LLM 走 Claude（自身可用性）+ 可替换接口留国内云兜底。
- **PSTN/SIP 中继**：终止在 Kamailio（运营商 trunk 接代理，再路由到 FS 池）。
