Type: research
Status: resolved

## Question

语音 LLM 实时对话的延迟预算与打断机制最佳实践：

- 端到端各环节（VAD、ASR 首字、LLM 首 token、TTS 首包、网络/RTP）的延迟量级
- 人机语音对话可接受的总响应延迟
- 打断（barge-in）与全双工（听的同时说）的常见实现方式
- 实时语音 LLM 方案（如 GPT-4o Realtime、国内实时语音模型的架构思路）可借鉴的设计

## Answer

### 1. 端到端各环节延迟量级（P50 参考，生产环境以 P95/P99 为准）

| 环节 | 延迟量级 | 说明 |
|---|---|---|
| 网络接入（RTP/WebRTC/SIP）单程 | 20–80ms | WebRTC/UDP 通常 <100ms；SIP 每跳 +20–50ms；跨地域 +60–140ms；抖动缓冲（jitter buffer/NetEQ）+30–120ms |
| VAD 帧判定 | 10–50ms | 持续运行，Silero 等开源模型 |
| 端点检测 / 话轮判定（endpointing） | 150–800ms | 静音阈值法 300–800ms（固定静音超时是最大可省项）；激进端点 50–200ms 尾音；语义级判停可压缩到 ~300ms |
| ASR/STT 首字（first partial） | 90–300ms | 流式首结果 ~90–100ms 起，通常 100–300ms；最终转写落后语音结束 50–100ms（流式时 partial 已先行下发） |
| LLM 首 token（TTFT） | 150–800ms | 典型 200–800ms，p95 可达 2.2s；是"最大的单点可控成本"，常占总延迟 70%；流式架构预算给 ~250ms |
| TTS 首包（TTFB/first chunk） | 75–300ms | 首句边界即开播，不必等整句；预算给 ~100–200ms |
| PSTN/运营商链路（拨打/接听座席线） | 600ms+ | 走 PSTN 时在模型之前就有运营商固有延迟，须单独预留 |

关键认知：**流式流水线里总延迟趋近于 `max(各阶段)` 而非各阶段之和**——ASR partial 边说话边喂 LLM、TTS 首句边界即开播，各阶段重叠并行。

### 2. 人机语音对话可接受的总响应延迟

- 人类自然话轮间隔（transition relevance place）：约 **200–250ms**。
- **<500ms**：感觉"像人在对话"。
- **~600–800ms（P95）**：可接受的实用起点（good）。
- **>800ms**：开始显得机械。
- **>1500ms**：体验"坏掉"。
- 激进目标 / 2026 年可达到的极限：端到端 **~300ms**（Realtime API + 边缘推理 + 激进端点检测）。
- 经验法则：**用 P95/P99 而非 P50 评估**——P50=1.4s 的系统可能在 P95=3.4s 时体验很差；P99 才是最差用户所感受到的。

### 3. 打断（barge-in）与全双工的常见实现方式

**（A）级联式（cascaded：ASR→LLM→TTS）——本质是半双工，由运行时确定性控制**
- 话轮检测在"系统正在说话时"保持激活：用户音轨触发 VAD → 运行时 **取消正在进行的 TTS 流** → **回滚被打断的 LLM 话轮** → 重新进入 STT。
- 传输层上 **WebRTC(UDP) 比 WebSocket 更适合处理打断**（避免丢包时的队头阻塞 head-of-line blocking）。

**（B）端点检测两种路线**
1. **静音阈值（server VAD）**：按静音时长切分。OpenAI Realtime `server_vad` 默认走此路线，可调 `silence_duration_ms` / `threshold`；弊端是"句中停顿"和"话轮结束"分不清，需长静音超时，会额外拖慢。
2. **语义 VAD / 学习式话轮判定（semantic turn detection）**：读 partial 转写、预测"语义完整性"，在尾音静音之前提前判停。OpenAI Realtime 的 `semantic_vad` 用分类器给"用户是否说完"打分（低置信度等待、高置信度立即结束话轮），有 `eagerness`（low/medium/high）调节激进程度；开源侧有 ~135M 参数的话轮判定器在 CPU 上几十毫秒可跑。收益：话轮间隔收敛到 ~300ms 且不打断用户。

**（C）打断语义区分（避免"假打断"）**
- 论文（LLM-Enhanced Dialogue Management for Full-Duplex，arXiv 2502.14145）用 **0.5B 的语义 VAD 小模型做专用对话管理器**，输出四个控制 token：`<Continue-Listening>`（还没说完，容忍停顿）、`<Start-Speaking>`（说完，开始回复）、`<Start-Listening>`（有意打断，停下听）、`<Continue-Speaking>`（假打断/backchannel，继续说）。真实录音上语义 VAD 准确率 >93.5%。
- 小红书 FireRedChat 用 **目标说话人条件化的 pVAD（ECAPA-TDNN 说话人嵌入 + 10ms 因果卷积流式 GRU）** 只做时间戳/打断控制，抑制噪声与旁人的"假打断"，同时 EoT 用 BERT 分类器做语义级"continue/stop"判定。

**（D）全双工（听的同时说）——端到端 speech-to-speech（S2S）**
- 单一模型直接吃音频帧、吐音频帧，天然双工：Moshi（叠加流+Inner Monologue）、dGSLM（双流+cross-attention）、字节 Seeduplex（原生端到端，联合声学+语义建模）。
- 字节 Seeduplex 实测：话轮结束延迟比半双工 **-250ms**、被打断响应延迟 **-300ms**、抢话率 -40%，复杂场景误答/误打断率减半；靠"流式感知 + 干扰抑制"实现边说边听，能容忍犹豫/改口，也能在"等一下"这类话语上即时停下。
- 折中：**半级联（semi-cascaded，FireRedChat）**——AudioLLM 取代 ASR+LLM（直接吃音频出文本），TTS 再以用户音频为上下文；相比纯端到端保留了模块可替换性与可控性。

### 4. 可借鉴的设计（面向本项目：FreeSWITCH + LLM + ASR/TTS，自托管）

1. **流式贯穿全链路**：ASR partial 边说话边喂 LLM，LLM token 流式，TTS 首句边界即开播——把"各阶段之和"压成"最慢单阶段"。
2. **端点检测优先优化**：把固定静音阈值换成语义/学习式话轮判定（或用 Realtime 的 `semantic_vad`），是省 250–350ms 的最大杠杆；LLM TTFT 用非推理小模型 + prompt 缓存 + 少 tool call 作为第二杠杆。
3. **打断语义化**：识别"有意打断"与"假打断/backchannel"，避免用户嗯嗯啊啊时误停；自托管可借鉴 0.5B 语义 VAD DM 或 pVAD+EoT 分类器路线。
4. **传输与部署**：ASR/LLM/TTS 与媒体边缘同地域共置，RTP/UDP 优于 WebSocket；以 P95/P99 为口径做分阶段埋点告警，而非只看端到端。
5. **FreeSWITCH/PSTN 特有注意点（本项目重点）**：走 PSTN/SIP 时先预留运营商 ~600ms 地板；**8kHz mu-law 会破坏 VAD 与话轮判定**（文档明确记录的 S2S 失败模式），需在入站做重采样/去抖/回声消除（AEC）后再进 VAD；RTP 抖动缓冲 30–120ms 要纳入预算。
6. **架构选型**：自托管 + 数据不出境 + 可审计（本项目约束）下，**级联式（cascaded）是 2026 年企业生产默认**（可替换 ASR/TTS 供应商、可审计、tool calling 深）；追求自然度可上**半级联或端到端全双工**，代价是可控性/可调试性下降、token 成本随通话时长增长。

### 5. 参考来源

- [Production Voice Agent Latency Budget (AlterSquare)](https://altersquare.io/blog/production-voice-agent-latency-budget)
- [Sub-500ms Turn-Around: AI Voice Latency Budget Breakdown (CallSphere, 2026)](https://callsphere.ai/blog/vw8c-sub-500ms-turn-around-latency-budget-breakdown-2026)
- [Real-Time Voice Agents — AI System Design Guide](https://github.com/ombharatiya/ai-system-design-guide/blob/main/18-voice-and-audio-agents/01-realtime-voice-agents.md)
- [OpenAI Realtime API — VAD / Turn Detection（server_vad 与 semantic_vad）](https://developers.openai.com/api/docs/guides/realtime-vad)
- [Continuous Voice Interaction with GPT-Live (OpenAI)](https://openai.com/index/continuous-voice-interaction-with-gpt-live/)
- [LLM-Enhanced Dialogue Management for Full-Duplex Spoken Dialogue Systems (arXiv 2502.14145)](https://huggingface.co/papers/2502.14145)
- [FireRedChat: A Pluggable, Full-Duplex Voice Interaction System (arXiv 2509.06502)](https://huggingface.co/papers/2509.06502)
- [Seed 全双工语音大模型（字节跳动 Seeduplex）](https://seed.bytedance.com/zh/blog/introducing-seed-full-duplex-speech-llm-attentive-listening-robust-interference-suppression-enabling-more-natural-interaction)
