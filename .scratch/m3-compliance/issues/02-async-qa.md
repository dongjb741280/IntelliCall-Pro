Type: task
Status: resolved

## 问题

里程碑 3 的「录音/异步质检」剩余一半：spec §3.8 质检 = 通话结束后异步后处理（转写→关键词命中→情感→合规检查）。issue 01 只做了录音留存 + PII 脱敏 + 加密 + 审计，质检未实现。

## Spec 依据

> **issue 12**：质检异步后处理（通话结束后批量：转写→关键词命中→情感→合规检查）；实时告警作后续演进。
> **spec §3.8**：质检异步后处理（转写→关键词命中→情感→合规检查）。

## 现状

- 无质检：挂断后只加密录音 + 审计，未对通话内容做关键词/情感/合规分析。
- 通话文本散在 `_handle_call` 任务的局部 `state["history"]`，挂断（在 `start()` 事件循环）拿不到。

## 验收标准

- 新增 `qa.py`：`run_qa(turns)` 做关键词命中 / 情感 / 合规检查，返回报告 dict。
- 挂断后异步执行质检，报告落 `{call_id}.qa.json`，审计写 `QA_COMPLETED` / `QA_FLAGGED`。
- 通话文本在挂断时可拿到（跨 task → 事件循环桥接）。

## 建议方向

在 `VoiceCallCenter` 加 `self._qa_transcripts` 字典（同 `_buffers`/`_tasks` 模式）在 speaking 阶段镜像 turns；挂断时 `asyncio.to_thread(run_qa_and_report, ...)`。

## 边界

- 质检转写复用通话中 ASR 结果（已脱敏），非对录音重转写；全量录音重转写 + 双声道分离 + 情感模型属后续。
- 关键词表为示例（可扩展），非生产词库。
- 实时告警属后续演进（spec 明确）。

## 实现记录

- 新增 `qa.py`：`run_qa(turns)`（投诉词/负向词/转人工诉求/索要敏感信息/辱骂词/AI 回复 PII 泄露回检）+ `run_qa_and_report` + `_write_report`。
- `main.py` 接线：`__init__` 加 `self._qa_transcripts`；speaking 阶段镜像 turns；挂断后 `asyncio.to_thread(run_qa_and_report, uuid, turns)`。
- 配置 env：`INTELLICALL_QA_ENABLED`（默认关）。

**验证**：合成通话（投诉+退款+索要验证码）→ `negative`、投诉命中、合规 flag `索要敏感信息：验证码`，报告落盘 + `QA_FLAGGED` 审计；干净通话不告警。**未验证**：真实通话挂断后质检全链路（需实机拨测）。
