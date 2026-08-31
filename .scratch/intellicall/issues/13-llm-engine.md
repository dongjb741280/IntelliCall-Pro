Type: grilling
Status: resolved

## Question

大模型引擎选型：自建开源 LLM（Qwen/DeepSeek 等）vs 国内云 API vs 混合，以及「可替换接口」抽象（统一的 LLM 接口层）如何设计。

需要考虑：中文能力、延迟、私有化部署可行性、成本、RAG/工具调用支持。

（解决本票时可能需要派生一个研究子代理去查自托管 LLM 现状。）

## Answer

- **LLM 引擎**：Claude API（Anthropic），经 LangChain `ChatAnthropic` 接入；不自建、不用 GPU。
- **数据边界**：ASR/TTS 自建（音频不出境），仅对话文本上 Claude（文本可上云 LLM）。
- **可替换接口**：以 LangChain 模型抽象（BaseChatModel）作统一 LLM 接口层；未来切通义/DeepSeek 等只换集成，不换编排。
- **能力**：Claude API 支持流式、tool use（查订单等）与 RAG，满足 11-rag-intent-flow 的需求。
- **延迟风险（记录在案）**：国内直连 Claude 的跨国延迟可能突破 04 定的语音延迟预算，demo 可接受，生产需评估或切国内低延迟方案。
