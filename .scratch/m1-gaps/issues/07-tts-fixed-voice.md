Type: task
Status: resolved

## 问题

issue 08 决策「固定预设音色…不做声音克隆」，但当前 TTS 实现用 `inference_zero_shot` + 固定参考音频 `zero_shot_prompt.wav` 做零样本克隆，与决策文字冲突。§9 已把这条记为 MVP 偏差，但决策记录与实现仍未对齐。

## Spec 依据

> **issue 08**：音色：固定预设音色（专业、稳定的客服音色），不做声音克隆。

> **architecture-spec §9**（MVP 差异表）：TTS 规格目标「CosyVoice 2/3 + GPU + 预设音色」，MVP 实现「CosyVoice2-0.5B 零样本（CPU，`inference_zero_shot` + `zero_shot_prompt.wav` 克隆音色）」。

## 现状

- `tts_cosyvoice.py:6` `PROMPT_TEXT = "希望你以后能够做的比我还好呦。"`
- `tts_cosyvoice.py:28` `self._model.inference_zero_shot(text, PROMPT_TEXT, prompt_path, stream=False)`

## 待消除的冲突

二选一，默认推荐 **A**（改文档），因为零样本 + 固定参考音频在 MVP 已跑通，且参考音频固定 → 音色固定，功能目标「固定音色」实际已达成；改回预设音色需重新选型，无明确收益。

- **A（更新决策记录）**：修订 issue 08 的 Answer 与 §9，明确「MVP 用零样本 + 固定参考音频达成固定音色；生产切预设音色/GPU 流式」。
- **B（改实现）**：把 `inference_zero_shot` 换成 CosyVoice2 的预设音色推理（如 `inference_sft` 或内置 speaker），真正落实「预设音色」决策。

## 验收标准

- issue 08 与 §9 的表述和当前 `tts_cosyvoice.py` 实现不再冲突（A：文档承认零样本方案；B：代码改用预设音色）。
- 无论 A/B，都保留「固定、稳定、专业的客服音色」这一功能目标。

## 边界

- CPU TTS 慢（RTF≈2.3）属性能问题，本 ticket 不要求解决；仅消除「音色实现方式」层面的决策冲突。

## 实现记录

选择方案 A（改文档，保留代码）：
- `issue 08`（`.scratch/intellicall/issues/08-tts-decision.md`）追加 `## Revision`，承认 MVP 用「零样本 + 固定参考音频」达成固定音色。
- `architecture-spec.md` §9 差异表后加注：零样本是接受的 MVP 实现，非待修正偏差。

代码未改——`tts_cosyvoice.py` 的 `inference_zero_shot` + 固定参考音频方案保留，因为参考音频固定 → 音色固定，已满足「固定、稳定客服音色」目标；改回预设音色需重新选型，无明确收益。
