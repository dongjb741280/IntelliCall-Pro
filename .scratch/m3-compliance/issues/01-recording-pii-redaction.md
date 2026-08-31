Type: task
Status: resolved

## 问题

里程碑 3「企业化/高可用」的录音合规 + PII 脱敏项（spec §3.8 + issue 12）：送 LLM 前对文本做 PII 脱敏（手机号/身份证/卡号掩码）、通话录音（record_session/uuid_record + 留存）、录音加密存储 + 访问审计。

## Spec 依据

> **issue 12**：原生 record_session 录音（90 天可配，NAS+冷备）；异步质检；送 LLM 前 PII 脱敏 + 录音加密 + 审计。
> **spec §3.8**：录音 FreeSWITCH 原生 record_session，16k WAV，90 天可配；送 LLM 前对文本做 PII 脱敏（手机号/身份证/卡号掩码）+ 录音加密存储 + 访问审计。

## 现状

- 无 PII 脱敏：ASR 转写原文直接进 `state["transcript"]`，且 `print` 到 stdout（合规漏点）。
- 无录音：ESL 控制面只做 earshot 抓/放音频，未发 `uuid_record`。
- 无加密 / 审计 / 留存清理。

## 验收标准

- 新增 `pii.redact(text)`：掩码手机号/身份证/银行卡号。
- 转写在进 LLM（含 RAG）前脱敏，stdout 不打印原文。
- 录音开启（可配）：接通发 `uuid_record`，挂断后 Fernet 加密为 `.wav.enc` 并删明文。
- 追加式 JSONL 审计日志：记录录音开始 / 加密（或未加密）/ 留存清理 / PII 脱敏事件。
- 留存清理：删除超期录音（不动 audit.log）。

## 建议方向

`uuid_record <uuid> start <path>`（record_session 的控制面等价，随挂断自动停）；Fernet 对称加密（`cryptography`，密钥 `INTELLICALL_RECORD_KEY`）；审计 JSONL 落录音目录 `audit.log`；留存清理启动时执行。

## 边界

- 录音加密用环境变量密钥（Fernet）；生产 KMS / 密钥轮换属后续。
- 质检（转写→关键词→情感→合规检查）异步后处理属后续，本 ticket 只做录音留存 + 脱敏 + 加密 + 审计。
- 录音目录需 FreeSWITCH 进程可写；生产指向共享 NAS 时需确认 FS 用户权限。

## 实现记录

- 新增 `pii.py`：`redact(text)` 按 身份证→手机号→银行卡 顺序掩码（保首 3 尾 4，短数字不误掩）。
- 新增 `recording.py`：`start_recording` / `encrypt_recording` / `purge_expired` / `audit`，配置走 env（`INTELLICALL_RECORD_ENABLED` / `_DIR` / `_RETENTION_DAYS` / `_KEY`）。
- `main.py` 接线：启动 `purge_expired`；接通 `start_recording`；挂断 `encrypt_recording`（`asyncio.to_thread`）；转写后 `redact` 再进 state，stdout 改打脱敏文本，命中 PII 时写 `PII_REDACTED` 审计。
- 依赖：`pyproject.toml` 显式加 `cryptography>=42.0`；`.gitignore` 忽略 `services/orchestrator/recordings/`。

**验证**：脱敏单元用例（手机号/身份证/银行卡掩码、短数字不误掩）、Fernet 加解密回环、审计日志追加，均实测通过；三个改动文件 byte-compile 通过。**未验证**：真实 FreeSWITCH 上 `uuid_record` 落盘与挂断后文件已关闭的时序（需实机拨测）。
