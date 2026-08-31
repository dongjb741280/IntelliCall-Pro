Type: task
Status: resolved

## 问题

earshot 命令未传 `dir=in`，默认抓取可能把回放（播放给用户的 TTS）回声混入上行流，污染 ASR 转写。issue 06 明确「`dir=in` 只抓主叫」，并把回放污染列为 `mod_audio_stream mixed` 的失败原因——当前实现恰好复现了这个风险。

## Spec 依据

> **issue 06**（实测后修正）：改用 `mod_earshot`…… 内置 `vad_barge=on` 打断、`dir=in|out|both`…… 三模块实测对比：`mod_audio_stream`（可用但 `mixed` 混入回放污染 ASR）、`mod_earshot`（最佳，`dir=in` 只抓主叫）。

## 现状

- `main.py:75-76`：
  ```
  earshot {call_id} start ws://127.0.0.1:8087/{call_id}
  codec=l16 rate=16000 proto=native vad=on vad_barge=on
  ```
  无 `dir=` 参数，依赖模块默认值。

## 验收标准

- earshot 命令显式带上 `dir=in`，只抓主叫音频。
- 播放给用户的 TTS 不再进入 ASR 上行流（可用回声/回放测试验证）。

## 建议方向

在 `main.py:75-76` 的 earshot 命令串后追加 `dir=in`。一行改动，但需在真实 FreeSWITCH 环境验证 `dir=in` 语义（只抓近端主叫）。

## 边界

- 只改媒体抓取方向，不涉及断句、VAD、转写逻辑。

## 实现记录

- 结论：**不加 `dir` 参数**（用 mod_earshot 默认 `dir=both`），read/write 分离，既抓主叫又播放，不回放污染。

**根因（实测 bug）**：曾加 `dir=in`，但 mod_earshot 源码（`mod_earshot.c:944-945`）显示 `dir=in` 是 read-only fork，只有 `SMBF_READ_STREAM` 无 `SMBF_WRITE_REPLACE`，导致拨 5000 听不到声音。已回退为默认（无 `dir=`）。
