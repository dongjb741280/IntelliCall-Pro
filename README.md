# IntelliCall-Pro

语音优先的智能客服系统：AI 全自动处理为主，无法解决时无感转人工。FreeSWITCH 管呼叫/信令，大模型管理解/回复，私有化 ASR/TTS 管语音双向。

**当前状态**：里程碑 1–3 已完成。里程碑 1（MVP 语音闭环）已实测跑通「呼入 → ASR → LLM → TTS → 播放」半双工全链路；里程碑 2（RAG 知识库 + 业务工具）、里程碑 3（录音合规 / PII 脱敏 / 异步质检 / 高可用前置）已交付，其中合规与池化、Kamailio / 语音服务器 / track-calls 配置未实机拨测。详见 [`docs/architecture-spec.md`](docs/architecture-spec.md) §9 实施状态。

## 技术栈

| 层 | 选型 |
|---|---|
| 信令/呼叫 | Kamailio（前置 HA）→ FreeSWITCH 池（ESL 控制面，`mod_earshot` 抓/放音频） |
| 编排 | Python + LangGraph 状态机（actor-per-call，`thread_id` = Call-ID） |
| ASR | FunASR（`paraformer-zh`，整句转写 + 标点，可多副本） |
| TTS | CosyVoice2-0.5B 零样本合成（24k → 16k 重采样，可多副本） |
| LLM | Claude（LangChain `ChatAnthropic`，可替换为通义/DeepSeek 等） |
| 知识库 | LlamaIndex + pgvector（BGE-small-zh 嵌入，示例语料 `data/faq.md`） |

完整架构决策见 [`docs/architecture-spec.md`](docs/architecture-spec.md)。

## 目录结构

```
IntelliCall-Pro/
├── services/orchestrator/   编排层（Python + uv），见「编排层结构」
│   ├── src/intellicall/     state / graph / adapters / esl / fs_pool / media / asr / tts / rag / pii / qa / recording / speech_clients / main
│   └── data/faq.md          RAG 示例知识语料
├── scripts/                 语音栈安装、自检 + ASR/TTS HTTP 参考服务器
│   ├── install_voice_stack.sh   克隆 CosyVoice 源码 + 装依赖
│   ├── check_voice_stack.py     验证 torch/funasr/cosyvoice 可导入
│   ├── asr_server.py            FunASR 转写 HTTP 服务（多副本）
│   └── tts_server.py            CosyVoice 合成 HTTP 服务（多副本）
├── configs/                 部署配置模板
│   ├── kamailio/             Kamailio 前置（kamailio.cfg + README，模板未实测）
│   └── freeswitch/track-calls.md  track-calls 兜底（配置模板，未实测）
├── docs/                    架构规格 + agent 协作文档
├── third_party/             CosyVoice 源码、预训练模型（gitignored）
└── .scratch/                issue / spec（issue tracker，见 docs/agents/issue-tracker.md）
```

## 快速开始
### FreeSWITCH 拨号计划

本机 FreeSWITCH 的拨号计划目录：

```text
/Users/dongjb/soft/freeswitch/etc/freeswitch/dialplan
```

在 `default` context 中添加以下分机配置，使拨打 **5000** 的呼叫接通并保持媒体通道，供 AI 语音服务处理：

```xml
<extension name="ai_voice">
  <condition field="destination_number" expression="^5000$">
    <action application="answer"/>
    <action application="playback" data="silence_stream://-1"/>
  </condition>
</extension>
```

保存配置后，在 `fs_cli` 中执行：

```text
reloadxml
```

启动 `uv run intellicall` 后，使用软电话拨打 **5000**。

```bash
cd services/orchestrator
uv sync
uv run intellicall        # 语音主程序：呼入 → ASR → LLM → TTS → 播放
```

前提：

- FreeSWITCH 运行中，ESL 端口 **8022**、密码 `ClueCon`
- 拨号计划有分机 **5000**（answer + silence_stream，承接 AI 对话）
- `.env` 里已配 Anthropic 凭据（`ANTHROPIC_API_KEY` / `ANTHROPIC_BASE_URL`）

然后软电话拨 **5000**，走：呼入 → `mod_earshot` 抓音频(16k L16) → FunASR 转写 → Claude 回复 → CosyVoice 合成 → 回放。

## 编排层结构

```
src/intellicall/
├── state.py          CallState（per-call 状态）
├── graph.py          LangGraph 状态机：decide（一次 LLM 工具调用）
├── adapters.py       ASR/TTS/LLM 协议 + ClaudeLLM（注入 RAG + 业务工具）
├── config.py         .env 加载
├── esl.py            ESL 客户端（单节点，inbound 8022）
├── fs_pool.py        FreeSWITCH 池（多节点 ESL，按 call_id→节点路由）
├── media.py          WebSocket 服务器（mod_earshot proto=native）
├── asr_funasr.py     FunASR 转写（paraformer-zh / SeacoParaformer）
├── tts_cosyvoice.py  CosyVoice2 零样本合成（24k → 16k 重采样）
├── speech_clients.py ASR/TTS 多副本 HTTP 客户端（轮询 + 失败切换）
├── rag.py            RAG 知识库（LlamaIndex + pgvector / 内存回退）
├── pii.py            PII 脱敏（手机号/身份证/银行卡掩码）
├── qa.py             异步质检（关键词 → 情感 → 合规检查）
├── recording.py      录音 + Fernet 加密 + 审计 + 留存清理
└── main.py           语音主循环（ESL + media + ASR + graph + TTS）
```

## 配置（环境变量）

在 `services/orchestrator/.env` 中配置（`config.py` 加载，已有环境变量优先）：

| 变量 | 说明 | 默认 |
|---|---|---|
| `ANTHROPIC_API_KEY` / `ANTHROPIC_BASE_URL` | Claude 凭据 | — |
| `INTELLICALL_FS_NODES` | FreeSWITCH 节点（host:port 逗号分隔） | `127.0.0.1:8022` |
| `INTELLICALL_FS_PASSWORD` | ESL 密码 | `ClueCon` |
| `INTELLICALL_MEDIA_HOST` | earshot 媒体回连地址 | `127.0.0.1` |
| `INTELLICALL_AGENT_EXTENSION` | 转人工分机 | `1005` |
| `INTELLICALL_ASR_URLS` / `INTELLICALL_TTS_URLS` | ASR/TTS 副本 base URL（逗号分隔，缺省退回进程内） | — |
| `INTELLICALL_LLM_MODEL` | LLM 模型 id | `claude-opus-4-7-cc` |
| `INTELLICALL_HOTWORDS` | ASR 热词（逗号分隔） | 空 |
| `INTELLICALL_EMBED_MODEL` | 嵌入模型路径/名 | 本地 BGE-small-zh |
| `INTELLICALL_PG_HOST` / `_PORT` / `_USER` / `_PASSWORD` / `_DB` | pgvector 持久化（配 `_PASSWORD` 才启用） | — |
| `INTELLICALL_RECORD_ENABLED` / `_DIR` / `_RETENTION_DAYS` / `_KEY` | 录音 / 目录 / 留存天数 / 加密密钥（默认关） | 关 |
| `INTELLICALL_QA_ENABLED` | 异步质检（默认关） | 关 |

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

### ASR / TTS 多副本（可选）

```bash
services/orchestrator/.venv/bin/python scripts/asr_server.py --port 8001
services/orchestrator/.venv/bin/python scripts/tts_server.py --port 8002
```

编排层用 `INTELLICALL_ASR_URLS` / `INTELLICALL_TTS_URLS` 指过去（base URL 逗号分隔，轮询 + 失败切换）。

## 环境要求

- Python 3.10（`>=3.10,<3.11`），依赖用 [uv](https://docs.astral.sh/uv/) 管理
- macOS 本地可跑通（语音栈安装脚本面向 macOS；Linux 用官方 CosyVoice Docker）
- 本机如有 HTTP 代理，本地连接需 `NO_PROXY=127.0.0.1,localhost`

## 已知问题

- **CPU TTS 慢**：CosyVoice2 在 Apple M 系 CPU 上 RTF≈2.3，一句约 15-20s，生产需 GPU 或换 Piper
- **非流式**：ASR/TTS 均为整句处理，延迟偏高
- **静音误识别**：`_listen` 能量 VAD 阈值可能把回放余音/噪声误转写

## 文档

- 架构规格 + 构建路线图 + 实施状态：[`docs/architecture-spec.md`](docs/architecture-spec.md)
- 逐条实现依据：[`.scratch/intellicall/issues/`](.scratch/intellicall/issues/)（及各里程碑 `.scratch/m1-gaps/`、`.scratch/m2-rag/`、`.scratch/m3-compliance/`、`.scratch/m3-ha/`）
- Agent 协作（issue tracker / triage / domain）：[`docs/agents/`](docs/agents/)

### OpenAI 兼容代理

在 services/orchestrator 目录运行 `uv sync --locked`。在该目录的本地 .env 设置以下变量，密钥通过服务端环境变量 INTELLICALL_GPT_KEY 注入。重启后，单轮调试和语音对话共用此配置。选择代理时请确认允许向其发送对话内容及检索到的知识。

```dotenv
INTELLICALL_LLM_PROVIDER=openai
INTELLICALL_GPT_BASE=https://mg-new.evolai.cn/codex-proxy
INTELLICALL_LLM_MODEL=gpt-5.6-sol
```

服务自动补齐 /v1，调用 Chat Completions。模型名称以代理支持列表为准。恢复 Claude 时将 provider 改为 anthropic 并移除 GPT 模型名。
