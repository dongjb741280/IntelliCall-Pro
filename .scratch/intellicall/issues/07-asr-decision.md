Type: grilling
Status: resolved

Blocked by: 02

## Question

选定自托管流式 ASR 引擎（或明确「某引擎为主 + 国内云 API 兜底」），作为可替换接口的第一个实现。

## Answer

- **主引擎**：FunASR/Paraformer，流式模型用 `paraformer-zh-streaming`（220M，chunk 480–600ms）。
- **部署形态**：`funasr-server` 独立 Python 服务（官方 Docker，WebSocket + OpenAI 兼容流式接口）。
- **热词**：启用 hotword（公司名/产品名/专有名词，词 + 权重偏置）。
- **精度兜底（可选，后续）**：SenseVoice 作「话轮结束后的最终重转写」，不在本次主链路。
- **可替换接口**：ASR 接口按厂商中立设计（OpenAI 兼容流式），未来切讯飞/阿里只换实现，不换编排。
