# IntelliCall-Pro

语音优先的智能客服系统：AI 全自动处理为主，无法解决时无感转人工。FreeSWITCH 管呼叫/信令，大模型管理解/回复，私有化 ASR/TTS 管语音双向。

**当前状态**：里程碑 1（MVP 语音闭环）已完成并实测跑通 —— 呼入 → ASR → LLM → TTS → 播放 半双工全链路。

## 技术栈

| 层 | 选型 |
|---|---|
| 信令/呼叫 | FreeSWITCH（ESL 控制面，`mod_earshot` 抓/放音频） |
| 编排 | Python + LangGraph 状态机（actor-per-call，`thread_id` = Call-ID） |
| ASR | FunASR（`paraformer-zh`，整句转写 + 标点） |
| TTS | CosyVoice2-0.5B 零样本合成（24k → 16k 重采样） |
| LLM | Claude（LangChain `ChatAnthropic`，可替换为通义/DeepSeek 等） |

完整架构决策见 [`docs/architecture-spec.md`](docs/architecture-spec.md)。

## 目录结构

```
IntelliCall-Pro/
├── services/orchestrator/   编排层（Python + uv），见「编排层结构」
│   └── src/intellicall/     state / graph / adapters / esl / media / asr / tts / voice / main
├── scripts/                 语音栈安装与自检
│   ├── install_voice_stack.sh   克隆 CosyVoice 源码 + 装依赖
│   └── check_voice_stack.py     验证 torch/funasr/cosyvoice 可导入
├── docs/                    架构规格 + agent 协作文档
├── third_party/             CosyVoice 源码、预训练模型（gitignored）
└── .scratch/                issue / spec（issue tracker，见 docs/agents/issue-tracker.md）
```

## 快速开始

### 1. 文本态 demo（无需语音栈）

```bash
cd services/orchestrator
uv sync
uv run intellicall        # 交互式：输入客户语句，说「转人工」/「再见」触发路由
```

前提：`.env` 里有 `ANTHROPIC_API_KEY` / `ANTHROPIC_BASE_URL`。

### 2. 语音服务（全闭环）

```bash
cd services/orchestrator
uv run intellicall-voice
```

前提：

- FreeSWITCH 运行中，ESL 端口 **8022**、密码 `ClueCon`
- 拨号计划有分机 **5000**（answer + silence_stream，承接 AI 对话）
- `.env` 里已配 Anthropic 凭据

然后软电话拨 **5000**，走：呼入 → `mod_earshot` 抓音频(16k L16) → FunASR 转写 → Claude 回复 → CosyVoice 合成 → 回放。

## 编排层结构

```
src/intellicall/
├── state.py          CallState（per-call 状态）
├── graph.py          LangGraph 状态机：understand → think / transfer / end
├── adapters.py       ASR/TTS/LLM 协议 + ClaudeLLM（真实实现）
├── config.py         .env 加载
├── esl.py            ESL 客户端（inbound 8022）
├── media.py          WebSocket 服务器（mod_earshot proto=native）
├── asr_funasr.py     FunASR 转写（paraformer-zh / SeacoParaformer）
├── tts_cosyvoice.py  CosyVoice2 零样本合成（24k → 16k 重采样）
├── voice.py          语音主循环（ESL + media + ASR + graph + TTS）
└── main.py           文本态 CLI（turn 循环）
```

## 安装语音栈（FunASR + CosyVoice）

```bash
./scripts/install_voice_stack.sh     # 克隆 CosyVoice 源码到 third_party/CosyVoice，装依赖
services/orchestrator/.venv/bin/python scripts/check_voice_stack.py   # 自检导入
```

CosyVoice 模型权重（一次性，约 2GB）：

```bash
services/orchestrator/.venv/bin/python - <<'PY'
from modelscope import snapshot_download
snapshot_download("iic/CosyVoice2-0.5B", local_dir="third_party/pretrained_models/CosyVoice2-0.5B")
PY
```

FunASR 模型（SeacoParaformer + fsmn-vad + ct-punc）首次转写时自动下载。

## 环境要求

- Python 3.10（`>=3.10,<3.11`），依赖用 [uv](https://docs.astral.sh/uv/) 管理
- macOS 本地可跑通（语音栈安装脚本面向 macOS；Linux 用官方 CosyVoice Docker）
- 本机如有 HTTP 代理，本地连接需 `NO_PROXY=127.0.0.1,localhost`

## 已知问题

- **CPU TTS 慢**：CosyVoice2 在 Apple M 系 CPU 上 RTF≈2.3，一句约 15-20s，生产需 GPU 或换 Piper
- **非流式**：ASR/TTS 均为整句处理，延迟偏高
- **静音误识别**：`_listen` 能量 VAD 阈值可能把回放余音/噪声误转写

## 文档

- 架构规格 + 构建路线图：[`docs/architecture-spec.md`](docs/architecture-spec.md)
- 逐条实现依据：[`.scratch/intellicall/issues/`](.scratch/intellicall/issues/)
- Agent 协作（issue tracker / triage / domain）：[`docs/agents/`](docs/agents/)
