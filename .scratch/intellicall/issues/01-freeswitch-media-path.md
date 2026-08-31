Type: research
Status: resolved

## Question

FreeSWITCH 如何把通话音频流交给外部的 ASR/TTS/大模型管线？对比并给出事实依据：

- (a) mod_unimrcp（MRCP 协议）接入 ASR/TTS
- (b) 应用层音频流（websocket/verto/audio socket、mod_audio_fork 等）
- (c) ESL 事件 + 外部媒体

重点：各自对实时流式、双向全双工、打断（barge-in）、延迟的影响，以及现代生产环境的主流做法与维护现状。

## Answer

### 结论（TL;DR）

- **首选：应用层音频流（websocket / media bug 类模块）**，即方案 (b) 的 `mod_audio_fork` 或 `mod_audio_stream` 之类，把通话音频以 PCM 实时推给自建的 ASR/TTS/LLM 服务（websocket 或 gRPC）。这是现代 LLM 语音客服/外呼的主流做法：实时流式、可全双工、延迟最低，且与 Deepgram / OpenAI Realtime / FunASR / 讯飞 / 阿里等流式 ASR/TTS 的接入方式天然契合。
- **MRCP（mod_unimrcp）只在必须对接传统 MRCP 厂商（如 Nuance）或需要标准语法式 IVR barge-in 时用**。它是面向"语法 + 整句结果"的传统 IVR 形态，对 LLM 式连续流式识别支持弱，且已进入维护模式。
- **ESL 永远是控制面（信令/事件/命令），不传媒体**。方案 (c) 不能独立实现实时音频流，只能作为控制层与 (a)/(b) 配合使用。
- **澄清**：`verto`（mod_verto）是浏览器/WebRTC 端点通过 WebSocket JSON-RPC 接入 FreeSWITCH 的信令协议，不是"把音频导出给 ASR"的通道；不要把它当作媒体交接方案。

---

### 逐项对比

| 维度 | (a) mod_unimrcp / MRCP | (b) 应用层音频流（websocket/media bug） | (c) ESL 事件 + 外部媒体 |
|---|---|---|---|
| 媒体传输 | RTP 到 MRCP server（UniMRCP / 厂商网关） | WebSocket（WSS），PCM L16 8k/16k，mono/mixed/stereo | ESL 本身**不传媒体**；需另加 media bug / 录音 / 外部 RTP 端点 |
| 实时流式 | 协议层支持 interim results（MRCPv2），但 FreeSWITCH `asr_tts` 接口按"整段结束返回单结果"设计，interim/部分假设不原生暴露给应用 | 原生流式，逐帧推流，适合 LLM 连续识别/字幕 | 录音回读是文件级、秒级延迟，非实时 |
| 全双工 | 理论可（speak + detect_speech 交替），但为回合制（turn-based）模型 | 可全双工：上行 caller→server 与下行 server→caller 两路并存（如 mod_audio_stream v1.0.3 起） | 依赖所搭配的媒体模块 |
| barge-in（打断） | **原生支持**：`play_and_detect_speech` + MRCP `BARGE-IN-OCCURRED`；UniMRCP 1.6.0 修复了 barge-in 竞态 | 无原生 barge-in，需应用层实现（server 发 stop/killAudio，或应用主动停播） | 无 |
| 延迟 | 低（RTP 直连），但多一跳 UniMRCP server，且受限于整句返回 | 最低（直连 websocket，逐帧） | 最高（录音再识别） |
| 维护现状 | **维护模式**：mod_unimrcp 已于 2022-08-29 移出 FreeSWITCH 源码树（独立仓库）；UniMRCP 最新 1.6.0（站点版权至 2023） | 活跃：mod_audio_stream v1.0.3（2025-02）；drachtio/deepgram 系模块由厂商维护 | ESL 本身是 FreeSWITCH 核心、长期稳定 |
| 是否核心模块 | 否（已移出树） | 否（第三方，需自行编译，依赖 libwebsockets 等） | ESL 是核心 |

---

### 关键事实依据

**关于 (a) mod_unimrcp / MRCP**
- MRCPv1 走 RTSP、MRCPv2 走 SIP 协商，音频走 RTP；FreeSWITCH 内通过 `speak`（TTS）、`detect_speech`（ASR）、`play_and_detect_speech`（ASR+TTS+barge-in）驱动。
- MRCP 协议/服务器层面支持 barge-in（`BARGE-IN-OCCURRED`）；UniMRCP 1.6.0 修复了合成器状态机的 barge-in 竞态（issue #203）。
- 但 FreeSWITCH 的 `asr_tts` 接口形态是"检测到一段语音后返回一个结果"，不适合"说话过程中持续吐 interim 结果"的 LLM 式流式识别（2016 年邮件列表中 Dave Horton 明确讨论过该架构不匹配）。
- 维护信号偏弱：mod_unimrcp 已于 2022-08-29 从 FreeSWITCH 源码树移除、改独立仓库维护；UniMRCP 官网最新发布 1.6.0、版权停在 2023。

**关于 (b) 应用层音频流**
- `mod_audio_fork`（drachtio，第三方，非核心树）：通过 media bug 抓取双向原始音频，以 WSS 推 L16 PCM（8k/16k），支持 mono/mixed/stereo；server 可通过 JSON 回 `playAudio`（base64 写临时文件再触发事件，由应用播放）和 `killAudio`（停止当前播放）——即双向是"事件驱动、间接"的，播放与流时机不紧耦合。
- `mod_audio_stream`（amigniter）：同类 media bug + websocket，v1.0.3（2025-02-22）起宣称"full-duplex audio streaming（caller ↔ WebSocket）"，下行播放可独立进行、可跟踪/暂停/恢复；MIT 社区版免费但限 10 并发流，商业版支持更高并发。
- 这一路线与主流云/自建流式 ASR-TTS（Deepgram、OpenAI Realtime、FunASR、讯飞、阿里）的 websocket/gRPC 接口一致，是实现"ASR 流式→LLM→TTS 流式"闭环最直接的方式；barge-in 由应用层自己控制（你同时掌握上下行，天然可做打断）。
- 代价：这些模块都不是 FreeSWITCH 核心，需自行编译/维护，且下行播放（往通话里注入 TTS）要么靠应用侧 `uuid_broadcast` 等、要么靠模块的 playAudio 机制，工程上要自己封装。

**关于 (c) ESL + 外部媒体**
- ESL（Event Socket Library）是 TCP 控制面：发命令、收事件（CHANNEL_*、DETECTED_SPEECH 等），**不承载音频**。
- "外部媒体"若指 `record_session` 后读文件，是文件级、非实时；若指把音频路由到外部 RTP 端点/媒体服务器，本质又回到了需要一块"抓媒体"的模块，等于落回 (b) 或 (a)。FreeSWITCH 核心没有 Asterisk AudioSocket 那种内置"音频套接字"出口。
- 因此 ESL 的正确定位是：**控制与编排层**（发起/转接/挂断、接收识别结果事件），与 (a) 或 (b) 的媒体通道配合，而不是媒体交接方案本身。

---

### 推荐（针对本项目：自托管、中文、数据不出境、LLM 深度集成）

1. **媒体路径选 (b)**：用 media bug 类模块（`mod_audio_fork` 或 `mod_audio_stream`）把 8k/16k 线性 PCM 以 WSS 推给自建的流式 ASR（FunASR / Whisper streaming 等）与 TTS/LLM 网关；下行 TTS 由应用层经 `uuid_broadcast`/模块 playAudio 注入。这样实时流式、全双工、低延迟、可做 barge-in，且数据全在国内自托管。
2. **控制面用 ESL**（方案 c 的正确用法）：所有呼叫编排、事件监听、结果回传都走 ESL；它不负责媒体。
3. **仅当**需要对接传统 MRCP ASR/TTS 厂商、或复用已有 MRCP 语法/质检基础设施时，才引入 mod_unimrcp 作为补充通道；不要作为 LLM 流式主通道。
4. 落地前需自研/封装一层：统一"上行流、下行播放、打断控制、结果回传"的协议（参考 `mod_audio_fork`/`mod_audio_stream` 的 JSON 消息约定），并对其并发、稳定性做验证（社区版/第三方模块的并发与维护是主要风险点）。

### Sources

- FreeSWITCH mod_unimrcp 文档（含 2022-08-29 移出源码树说明）：https://rts.cn/freeswitch/FreeSWITCH-Explained/Modules/mod_unimrcp_6586728/
- mod_unimrcp 移出 FreeSWITCH 树（Seven Du / 官方博客）：https://freeswitch.org.cn/blog/2022/09/unimrcp/
- UniMRCP 1.6.0 发布公告（含 barge-in 竞态修复、版权至 2023）：https://unimrcp.org/61-announcements/releases/unimrcp-releases/143-unimrcp-1-6-0-released
- drachtio-freeswitch-modules mod_audio_fork README：https://raw.githubusercontent.com/creatorip1/drachtio-freeswitch-modules/master/modules/mod_audio_fork/README.md
- mod_audio_stream（amigniter，full-duplex）：https://github.com/amigniter/mod_audio_stream
- deepgram/freeswitch_modules（mod_audio_fork 依赖、流式转写模块）：https://github.com/deepgram/freeswitch_modules/blob/main/README.md
- FreeSWITCH mod_verto / WebRTC（澄清 verto 定位）：https://developer.signalwire.com/freeswitch/users-and-endpoints/verto/
- 邮件列表《Achieving streaming ASR》（asr_tts 接口与流式/interim 的架构不匹配）：http://lists.freeswitch.org/pipermail/freeswitch-users/2016-October/123096.html
- Voicegain《MRCP integration with FreeSWITCH》：https://support.voicegain.ai/hc/en-us/articles/360058702212-MRCP-integration-with-FreeSWITCH
