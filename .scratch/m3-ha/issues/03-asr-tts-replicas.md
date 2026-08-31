Type: task
Status: resolved

## 问题

里程碑 3「企业化/高可用」的 ASR/TTS 多副本项（spec §3.4/§3.5）：ASR/TTS 从进程内直调迁移到客户端-服务器多副本，可横向扩展。当前 `asr_funasr.py`/`tts_cosyvoice.py` 进程内直调，`main.py` 用 `to_thread` 包裹，无多副本概念。

## Spec 依据

> **spec §3.4**：FunASR 部署为 funasr-server（多副本）。
> **spec §3.5**：CosyVoice 2/3 + GPU 流式（多副本）。
> **issue 07/08**：接口厂商中立，云 API / 其他实现可替换。

## 现状

- `FunASR.transcribe(samples)` / `CosyVoice.synthesize(text)` 进程内直调（阻塞，`to_thread` 包裹）。
- 无网络端点、无多副本、无故障转移。

## 验收标准

- 新增 `speech_clients.py`：`AsrHttpClient` / `TtsHttpClient`，多副本轮询 + 失败换下一个。
- 配置 env：`INTELLICALL_ASR_URLS` / `INTELLICALL_TTS_URLS`；未配置时退回进程内（零行为变更）。
- 参考服务器 `scripts/asr_server.py` / `tts_server.py`（把进程内模型包装为 HTTP，起多副本）。

## 建议方向

HTTP 整句（非流式，流式属里程碑 4）；`urllib` 同步 + `to_thread`（与进程内路径统一，`main.py` 调用点不变）；轮询 + 失败换下一个副本。

## 边界

- 流式/WebSocket 属里程碑 4（延迟优化）。
- 参考服务器是单机 MVP 包装，非生产 funasr-server / CosyVoice GPU 流式；生产切换只换客户端 URL。
- 单服务器内模型并发未加锁，靠多副本横向扩展（每副本单模型实例）。

## 实现记录

- 新增 `speech_clients.py`：`_Replicas`（轮询 + 失败换下一个）+ `AsrHttpClient`（POST /transcribe，float32 body）+ `TtsHttpClient`（POST /synthesize，返回 16k PCM）+ `build_asr`/`build_tts`（env 驱动，无 URL 退回进程内）。
- 新增 `scripts/asr_server.py`（FunASR→HTTP）、`scripts/tts_server.py`（CosyVoice→HTTP），`--port` 区分副本。
- `main.py` 接线：`__init__` 用 `build_asr()`/`build_tts()` 替换 `FunASR()`/`CosyVoice()`；`_listen`/`_speak` 调用点不变（两者皆同步 + `to_thread`）。

**验证**：mock 服务器实测——ASR 轮询（1→2→1）、失败切换（坏副本→好副本）、全挂报错；TTS 轮询正确返回。**未验证**：真实 FunASR/CosyVoice 服务器 + 模型加载（本机未跑模型）。
