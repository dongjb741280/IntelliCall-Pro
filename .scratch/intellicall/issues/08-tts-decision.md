Type: grilling
Status: resolved

Blocked by: 03

## Question

选定自托管流式 TTS 引擎（或「某引擎为主 + 国内云 API 兜底」），作为可替换接口的第一个实现。

## Answer

- **主引擎**：CosyVoice 2/3 + GPU（官方「text-in + audio-out」双向流式，首包 ~150ms，中文自然度最佳）。
- **降级**：暂不引入 Piper（无 GPU 场景目前不成立，YAGNI；真遇到再评估）。
- **音色**：固定预设音色（专业、稳定的客服音色），不做声音克隆。
- **可替换接口**：TTS 接口厂商中立，未来切阿里/讯飞只换实现，不换编排。

## Revision（2026-08-31，MVP 实现后修正）

「预设音色」在 MVP 落地为「零样本 + 固定参考音频」：`inference_zero_shot` + CosyVoice 自带 `zero_shot_prompt.wav`。参考音频固定 → 音色固定，功能目标「固定、稳定的客服音色」仍达成，实现路径由「模型内置预设音色」改为「零样本克隆固定参考音色」。生产切 GPU 流式时再评估是否回到预设音色。
