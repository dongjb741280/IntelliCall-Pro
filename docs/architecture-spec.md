# 智能客服系统架构规格 + 构建路线图

> IntelliCall-Pro · 由 wayfinder 决策地图收束而来（`.scratch/intellicall/`）。本文是可交接的架构规格 + 分阶段构建路线图，供后续构建会话/人员执行。

## 1. 目标与范围

**目标**：一个语音优先的智能客服系统，AI 全自动处理为主、无法解决时无感转人工。FreeSWITCH 管呼叫/信令，大模型管理解/回复，ASR/TTS 管语音双向。

**基线约束**：单地域起步、百级并发、可水平扩展、音频不出境（文本可上云 LLM）、多租户待定、呼入为主、中文普通话为主、私有化 ASR/TTS。

**范围外**：文本渠道（网页聊天/IM/企微）、AI 外呼、坐席工作台 UI、方言/多语言。

## 2. 架构总览

```
运营商 PSTN trunk
      │ SIP
      ▼
[ Kamailio ×2 ]  active-active，dispatcher(Call-ID hash) + OPTIONS 健康检查
      │ INVITE/REGISTER 分发
      ▼
[ FreeSWITCH 池 ×N ]  （N≥2，无本地长态）
      │  media bug → WSS 16k PCM
      ▼
[ 编排层 ]  Python + LangChain/LangGraph，actor-per-call（thread_id = Call-ID）
      │
      ├─→ [ FunASR ]  funasr-server（多副本，WebSocket/OpenAI 兼容）
      ├─→ [ CosyVoice ]  GPU 流式 TTS（多副本）
      ├─→ [ Claude API ]  LLM（文本上云，LangChain ChatAnthropic）
      └─→ [ pgvector + LlamaIndex ]  RAG 检索
      │
[ 共享状态层 ]
  PostgreSQL（注册 + track-calls + CDR + pgvector）
  Redis（LangGraph checkpointer，按 Call-ID 键控）
  共享存储 NAS（录音/提示音） + 对象存储冷备
```

## 3. 组件与决策

### 3.1 信令与入口
- **Kamailio** 前置（active-active），dispatcher 模块做 Call-ID hash 路由 + OPTIONS 健康检查 + 新呼叫故障转移。
- **PSTN/SIP 中继终止在 Kamailio**，代理再路由到 FS 池。
- **可用性目标**：99.9%（新呼叫级 failover + track-calls 兜底）。

### 3.2 呼叫与媒体
- **FreeSWITCH** 池 ×N，无本地长态。
- **媒体路径**：`mod_earshot`（`earshot` 命令，`proto=native`，L16 16k）把主叫音频以 WSS 推给编排层、回显二进制做播放；**ESL 仅作控制面**（发起/转接/挂断、事件与结果回传）。
- **mod_unimrcp/MRCP** 仅留作对接传统 MRCP 厂商的备选通道，不作 LLM 流式主通道。

### 3.3 编排层（状态机）
- **Python + LangChain/LangGraph**，actor-per-call：每通电话 = 一次图执行，`thread_id` = Call-ID，会话状态经 checkpointer 落 Redis/Postgres。
- **半双工级联**起步（听→识别→LLM→播），打断靠能量/静默 VAD 停播 + 回滚当前轮；全双工作后续演进。
- 实时 I/O（音频 websocket、ESL、TTS 播放）在图外做传输层，图节点负责编排决策。

### 3.4 ASR
- **FunASR `paraformer-zh-streaming`**（220M，chunk 480–600ms），部署为 `funasr-server`（Docker，WebSocket + OpenAI 兼容流式接口）。
- **启用热词**（公司名/产品名/专有名词）。
- 可选精度兜底：SenseVoice 作「话轮结束后最终重转写」。

### 3.5 TTS
- **CosyVoice 2/3 + GPU**（官方 text-in + audio-out 双向流式，首包 ~150ms），**固定预设音色**。
- 暂不引入 Piper 降级（无 GPU 场景目前不成立）。

### 3.6 LLM
- **Claude API**（LangChain `ChatAnthropic`），不自建、不用 GPU，支持流式 + tool use + RAG。
- 数据边界：**音频自建不出境，仅对话文本上云**。

### 3.7 知识层
- **向量库**：pgvector（复用共享 Postgres）。
- **RAG**：LlamaIndex（文档加载/切分、嵌入、索引、检索、查询引擎）。
- **意图/流程**：LangGraph 混合——意图路由节点 → 结构化流程子图（工具调用：查订单/办业务）或 LlamaIndex RAG（开放问答）。
- **嵌入模型**：自建 BGE-small-zh（CPU），知识库文本不出境。

### 3.8 录音与合规
- **录音**：FreeSWITCH 原生 `record_session`，16k WAV，90 天可配（热存储 NAS + 冷备对象存储）。
- **质检**：异步后处理（转写→关键词命中→情感→合规检查）。
- **脱敏与安全**：送 LLM 前对文本做 PII 脱敏（手机号/身份证/卡号掩码）+ 录音加密存储 + 访问审计。

### 3.9 可替换接口（组件抽象）
- LLM：LangChain 模型抽象（BaseChatModel），换通义/DeepSeek 只换集成。
- ASR/TTS：OpenAI 兼容流式接口，换厂商只换实现。
- 音频/ESL 传输协议：统一封装（上行流 / 下行播放 / 打断控制 / 结果回传）。

## 4. 呼叫生命周期状态机

```
ringing → answered → greeting(欢迎语) → listening(VAD+ASR 流式)
                                        ↓
                                  understanding(意图/理解)
                                        ↓
                                  thinking(LLM 生成)
                                        ↓
                                  speaking(TTS 流式)
                                    ├─ 播放完 → listening
                                    └─ 检测到打断 → 停播+回滚当前轮 → listening
意图=转人工 → transferring → transferred(坐席 SIP 分机)
静默 6s → 提示「还在吗」；累计 30s → hangup → ended
```

触发源：ESL 事件（CHANNEL_ANSWER/HANGUP）、VAD（speech start/end）、ASR 结果、LLM 完成、TTS 完成、定时器（静默/最大时长）。

## 5. 数据流

**音频（不出境）**：PSTN → Kamailio → FreeSWITCH → `mod_audio_fork`(WSS 16k) → 编排层 → FunASR（转写）/ CosyVoice（合成回注）。

**文本（可上云）**：ASR 转写 → [PII 脱敏] → Claude（理解/生成）→ 回复文本 → CosyVoice 合成 → 回注通话。

**知识（不出境）**：企业文档 → LlamaIndex 索引（BGE-small-zh 嵌入）→ pgvector；查询时检索 → 拼入 Claude 上下文。

## 6. 安全与合规

- 音频全程私有化（FunASR/CosyVoice 自建），不离开自建环境。
- 文本送 Claude 前做 PII 脱敏。
- 录音加密存储 + 访问审计。
- 商用前核对 FunASR/CosyVoice 模型权重许可（多数宽松，逐个确认）。

## 7. 构建路线图

**里程碑 1 — MVP 语音闭环**（单机，可跑通）
单机 FreeSWITCH + `mod_audio_fork` + LangGraph 编排 + FunASR + CosyVoice + Claude，跑通「呼入→ASR→LLM→TTS→播放」半双工闭环，含能量 VAD 打断。

**里程碑 2 — 知识/意图**
pgvector + LlamaIndex RAG + BGE-small-zh 嵌入 + LangGraph 意图路由/流程子图 + 工具调用 + 兜底话术/拒答/转人工。

**里程碑 3 — 企业化/高可用**
Kamailio 前置 + FreeSWITCH 池 + ASR/TTS 多副本 + 录音/异步质检 + PII 脱敏 + 加密审计 + track-calls 兜底。

**里程碑 4 — 生产打磨**
延迟优化（语义 VAD、全链路流式）、可观测/监控告警、冷备与合规闭环、百级并发压测。

## 8. 关键技术风险

1. **`mod_earshot` 为第三方模块**（非核心树，需自编译/维护）。原选 `mod_audio_fork` 实测必崩（挂 media bug 段错误、内存破坏，loopback 与 sofia 均崩），已弃用。
2. **Claude API 跨国延迟**可能突破语音延迟预算（总 <500ms 会话感），demo 可接受、生产需评估或切国内低延迟方案。
3. **barge-in 由 `mod_earshot` 内置 `vad_barge=on` 处理**，无需应用层自封装（原 `mod_audio_fork` 需自封装打断）。
4. **FreeSWITCH 无 hitless mid-call 故障转移**：节点崩溃时已建立通话会断，需接受秒级缺口或依赖应用层重建上下文。
5. **8k PSTN mu-law 需重采样到 16k + 回声消除**，否则影响 VAD/断句。
6. **模型许可**：FunASR/CosyVoice 商用前逐项核对权重许可。

## 9. 实施状态（2026-08-30 更新）

**里程碑 1（语音闭环）已完成并实测验证**：呼入 → ASR → LLM → TTS → 播放全链路跑通（多轮对话实测）。

### 与规格的差异（MVP 简化）

| 项 | 规格目标 | MVP 实现 |
|---|---|---|
| 媒体模块 | mod_earshot | mod_earshot（`earshot` 命令，`proto=native`，L16 16k） |
| ASR | paraformer-zh-streaming + funasr-server | `paraformer-zh`（SeacoParaformer，非流式，FunASR Python 库直调，整句转写 + ct-punc 标点） |
| TTS | CosyVoice 2/3 + GPU + 预设音色 | CosyVoice2-0.5B 零样本（CPU，`inference_zero_shot` + `zero_shot_prompt.wav` 克隆音色） |
| 采样率 | 16k 统一 | TTS 输出 24k → torchaudio 重采样到 16k |

> 注：TTS「零样本」是**接受的 MVP 实现**——`inference_zero_shot` + 固定参考音频 `zero_shot_prompt.wav`，参考音频固定 → 音色固定，满足「固定、稳定客服音色」目标，实现路径由「预设音色」改为「零样本克隆固定参考音色」（见 issue 08 Revision）。生产切 GPU 流式时再评估预设音色。

### 关键环境事实

- FreeSWITCH ESL 端口 **8022**（非默认 8021），密码 ClueCon
- 机器有 HTTP_PROXY（127.0.0.1:7890），本地连接需 `NO_PROXY=127.0.0.1,localhost`
- 单一 `.venv`（Python 3.10.18），core + 语音栈合并
- 拨号计划分机 **5000**（answer + silence_stream）承接 AI 对话

### 依赖 pin（避免冲突，全部在 `services/orchestrator/pyproject.toml`）

`numpy==1.26.4`（onnxruntime 1.18 按 1.x 编译）、`setuptools<81`（提供 pkg_resources）、`transformers==4.51.3`（配 torch 2.3.1）、`onnxruntime==1.18.0`、`torch==2.3.1`、`funasr==1.4.7` 等。

### 已知问题

1. **CPU TTS 慢**：CosyVoice2 在 M2 Pro CPU 上 RTF≈2.3，一句回复约 15-20s。生产需 GPU（官方 CUDA Docker）或换 Piper。
2. **非流式**：ASR/TTS 均为整句处理，延迟偏高；流式属里程碑 4 打磨项。
3. **静音误识别**：`_listen` 的能量 VAD 阈值可能把回放余音/环境噪声误转写（多轮对话时出现过 "Ok一一…" 类噪声）。
