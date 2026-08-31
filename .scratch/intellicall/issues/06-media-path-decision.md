Type: grilling
Status: resolved

Blocked by: 01, 04

## Question

选定 FreeSWITCH 与 ASR/TTS/大模型管线之间的音频接入路径。基于 01-freeswitch-media-path 和 04-realtime-voice-latency 的事实，决定用哪条路径（MRCP / 应用层音频流 / ESL+外部媒体），并明确对实时流式、全双工、打断的支撑方式。

## Answer

- **路径**：应用层 websocket 流（media bug 类模块抓取 PCM 实时推送），ESL 仅作控制/编排面（发起、转接、挂断、结果回传）。mod_unimrcp/MRCP 仅留作对接传统 MRCP 厂商的备选通道，不作 LLM 流式主通道。
- **模块**：`mod_audio_fork`（drachtio）起步，之上封装一层统一协议（上行流 / 下行播放 / 打断控制 / 结果回传），隔离第三方模块的差异。不选 mod_audio_stream 免费版（10 并发上限与「百级并发」基线冲突）。
- **双工**：半双工级联起步（听→识别→LLM→播），打断（barge-in）由服务端 VAD 触发停播 + 回滚当前轮；全双工作为后续演进目标。
- **采样率**：统一 16k PCM（从 8k PSTN 重采样），匹配 FunASR 主流的 16k 输入，规避 8k mu-law 对 VAD/断句的干扰。

## Revision（2026-08-30，实测后修正）

`mod_audio_fork` 实测为坏模块：每次挂 media bug 都段错误崩溃 FreeSWITCH（loopback 与 sofia/opus 均崩，崩溃点随机 → 内存破坏），无法使用。

**改用 `mod_earshot`**（原生 `earshot` 命令，`proto=native`）：

```
earshot <uuid> start ws://<host>:<port>/<call_id> codec=l16 rate=16000 proto=native vad=on vad_barge=on
```

- 上游 = 主叫 L16 16k 二进制（默认只抓近端，ASR 干净）
- 播放 = 服务器回二进制帧（回显）
- 内置 `vad_barge=on` 打断、`dir=in|out|both`、`commands=true` 呼叫控制、`metrics` 延迟指标
- call_id 经 URL 路径传递（不发 metadata）

三模块实测对比：`mod_audio_fork`（崩）、`mod_audio_stream`（可用但 `mixed` 混入回放污染 ASR）、`mod_earshot`（最佳，read/write 分离）。

> **2026-08-31 修正**：`dir` 参数默认 `both`（read + write 分离），`dir=in` 是 read-only fork（只有抓取、无播放，见 `mod_earshot.c` 的 `SMBF_READ_STREAM`/`SMBF_WRITE_REPLACE`）。抓+播场景**不加 `dir`** 即可，无需 `dir=in`。曾误加 `dir=in` 导致播放被禁（拨 5000 听不到声音），已回退。
