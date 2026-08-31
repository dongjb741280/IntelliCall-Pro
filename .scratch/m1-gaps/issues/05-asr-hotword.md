Type: task
Status: resolved

## 问题

issue 07 要求「启用 hotword（公司名/产品名/专有名词，词 + 权重偏置）」。当前 `asr_funasr.py:29-34` 构造 `AutoModel` 时未传任何 hotword 参数，热词能力被静默丢弃。

## Spec 依据

> **issue 07**：热词：启用 hotword（公司名/产品名/专有名词，词 + 权重偏置）。

## 现状

- `asr_funasr.py:29-34` `AutoModel(model=..., vad_model="fsmn-vad", punc_model="ct-punc", device=...)` —— 无 hotword

## 验收标准

- FunASR 构造时传入热词（词表 + 权重偏置）。
- 热词列表可配置（从 config / `.env` 或常量读入），不硬编码在识别器内部。

## 建议方向

FunASR `AutoModel` 支持 hotword 参数（`hotword=...`）；提供默认热词占位（空表或少数占位词）并留出配置入口，业务方后续填入公司名/产品名。

## 边界

- 热词具体内容待业务方提供，本 ticket 只做机制接入 + 配置入口。

## 实现记录

- `asr_funasr.py` `FunASR.__init__` 加 `hotwords` 参数，默认读环境变量 `INTELLICALL_HOTWORDS`（逗号分隔）。
- `transcribe` 在热词非空时传 `hotword=" ".join(hotwords)` 给 `model.generate`（FunASR 标准 API，`auto_model.py` docstring 明确 `hotword (str/list)`）。

**验证**：mock 确认——环境变量逗号分隔解析、显式参数优先、无热词时不传 `hotword` key。**未验证**：真实 FunASR 模型下载后热词对专有名词识别率的提升（需接真实音频）。**注**：issue 07 的「权重偏置」未做——FunASR `generate` 的 `hotword` 是词表（无权重字段），权重偏置需另议。
