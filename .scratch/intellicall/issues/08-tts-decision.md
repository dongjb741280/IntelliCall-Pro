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
