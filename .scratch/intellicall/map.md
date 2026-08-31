## Destination

一份可交接的《智能客服系统架构规格 + 构建路线图》：语音优先，AI 全自动为主 + 无感转人工。FreeSWITCH 管呼叫/信令，大模型管理解/回复，ASR/TTS 管语音双向。单地域起步、百级并发、可水平扩展、音频不出境（文本可上云 LLM）、多租户待定。

## Notes

- 领域：电话（FreeSWITCH/SIP/RTP）、语音（ASR/TTS）、大模型、企业客服
- 每会话应咨询的 skill：grilling、domain-modeling
- 交付物：`docs/architecture-spec.md`（架构规格 + 构建路线图，已生成）
- 里程碑 1（语音闭环）已完成：呼入→ASR→LLM→TTS→播放全链路实测通过（见 architecture-spec §9 实施状态）
- 既定偏好：
  - ASR/TTS 自建（音频不出境），LLM 走 Claude API（文本上云）；关键组件做成可替换接口
  - 中文普通话为主
  - 回复基于 RAG 知识库 + 结构化意图/业务流程，非纯自由发挥
  - 转人工 = 转到坐席 SIP 分机
  - 呼入为主
  - 录音留存 + 基础质检纳入基线

## Decisions so far

- [01-freeswitch-media-path](issues/01-freeswitch-media-path.md): 音频走应用层 websocket 流（mod_audio_fork / mod_audio_stream），ESL 只做控制面；mod_unimrcp 仅留作老 MRCP 互通
- [02-streaming-asr](issues/02-streaming-asr.md): FunASR/Paraformer 为主；sherpa-onnx 适合 C 原生嵌入；whisper 系不推荐中文流式
- [03-streaming-tts](issues/03-streaming-tts.md): CosyVoice 2/3 为主（GPU），Piper 轻量 CPU 兜底；排除 ChatTTS / edge-tts
- [04-realtime-voice-latency](issues/04-realtime-voice-latency.md): 总延迟目标 <500ms 会话感、~600–800ms P95 达标；语义 VAD 是关键杠杆；级联式是企业自托管默认
- [05-freeswitch-ha](issues/05-freeswitch-ha.md): 分层拓扑——2× SIP 代理 + N≥2 无状态 FS 池 + 共享 PG/存储；track-calls 只作兜底
- [06-media-path-decision](issues/06-media-path-decision.md): 音频走 mod_earshot（earshot 命令，proto=native，16k L16），ESL 只做控制面（原 mod_audio_fork 实测崩溃，已修正）
- [09-realtime-orchestration](issues/09-realtime-orchestration.md): actor-per-call，Python + LangChain/LangGraph 编排（thread_id=Call-ID，checkpointer 存外部）；状态机 ringing→listening→thinking→speaking→…；能量 VAD 打断；6s 提示/30s 挂断
- [07-asr-decision](issues/07-asr-decision.md): FunASR paraformer-zh-streaming + funasr-server（WebSocket/OpenAI 兼容），启用热词；接口厂商中立，云 API 可替换
- [08-tts-decision](issues/08-tts-decision.md): CosyVoice 2/3 + GPU，固定预设音色；暂不引入 Piper；接口厂商中立
- [13-llm-engine](issues/13-llm-engine.md): Claude API（LangChain ChatAnthropic），不自建、无 GPU；音频自建不出境、文本上云；接口=LangChain 模型抽象
- [11-rag-intent-flow](issues/11-rag-intent-flow.md): pgvector + LlamaIndex RAG + LangGraph 意图路由/流程子图；自建 BGE-small-zh 嵌入；引用来源+兜底+拒答/转人工全纳入
- [12-recording-compliance](issues/12-recording-compliance.md): 原生 record_session 录音（90 天可配，NAS+冷备）；异步质检；送 LLM 前 PII 脱敏 + 录音加密 + 审计
- [10-ha-topology](issues/10-ha-topology.md): Kamailio 前置（active-active）+ 99.9% 目标 + FS 池 + ASR/TTS 多副本；PSTN 中继终止在 Kamailio

## Not yet specified

- 多租户隔离设计（多租户待定，方向定了再做）

## Out of scope

- 文本渠道（网页聊天/IM/企微）
- AI 外呼（回访/营销/催收）
- 坐席工作台 UI
- 方言/多语言
