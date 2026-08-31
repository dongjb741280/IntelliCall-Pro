Type: task
Status: resolved

Blocked by: 01

## 问题

issue 09 与 spec §4 要求「静默 6s 提示一次「还在吗」，累计 30s 挂断（均可配置）」。当前 `voice.py` 只有**断句级**静默检测：`_listen`（97-114）用 `SILENCE_SECS=0.8` 判断一句话说完、`MAX_UTTERANCE_SECS=8.0` 限制单句最长，没有任何**会话级** 6s/30s 计时器。

## Spec 依据

> **issue 09**：静默 6s 提示一次「还在吗」，累计 30s 挂断（均可配置，接真实话务后按数据调）。

> **architecture-spec §4**：静默 6s → 提示「还在吗」；累计 30s → hangup → ended。

## 现状

- `main.py` 常量 `SILENCE_SECS = 0.8`、`MAX_UTTERANCE_SECS = 8.0`
- `main.py` `_listen` 内联静默检测，仅在单句内部生效
- 全仓库无任何 6s / 30s 会话级计时逻辑

## 验收标准

- 用户静默（无有效语音）达 6s 时，播放一次提示「还在吗」。
- 累计静默达 30s 时，主动挂断（ESL `hangup` / earshot 停止）并结束会话。
- 两个阈值均可配置（常量或配置项），而非硬编码死在流程里。
- 检测到用户有效语音时，静默计时重置。

## 建议方向

在 #01 落地的状态循环里挂会话级计时（每轮 `_listen` 结束即累计），检测到有效语音时清零。提示文本先用固定值「还在吗」。

## 边界

- 语义 VAD 不属于本 ticket；本 ticket 用现有的能量 VAD 判定「有效语音」。
- 计时策略的最终数值调优属里程碑 4，本 ticket 只要求阈值可配置。

## 实现记录

- `main.py` 新增常量 `SILENCE_POLL_SECS=1.0` / `PROMPT_SILENCE_SECS=6.0` / `MAX_SILENCE_SECS=30.0` / `PROMPT_TEXT="还在吗"`。
- `_listen` 加「完全静默 1s 返回空」——原来用户不说话会无限阻塞。
- `_handle_call` listening 阶段累计静默：6s 播放一次「还在吗」，30s 挂断（`stage="ended"`），检测到有效语音时清零。

**验证**：mock 隔离 I/O 确认——greeting → 静默 6s 提示「还在吗」→ 静默 30s 挂断；用户说话后静默计时重置（「还在吗」在说话后第 6s 触发，而非累计 5s 后立即触发）。**未验证**：真实 FreeSWITCH 音频流下的静默检测（需语音栈环境回归）。
