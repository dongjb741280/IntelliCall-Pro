Type: grilling
Status: resolved

Blocked by: 04, 06

## Question

实时语音对话的编排与呼叫状态机：

- 一轮语音会话的完整状态流转（振铃→接通→VAD→ASR→理解→LLM→TTS→播放→打断→转人工）
- 并发模型（每通电话一个会话/进程/协程）
- 打断与全双工的状态处理
- 超时与静默检测策略

## Answer

- **并发模型**：Actor-per-call——每通电话 = 一次 LangGraph 图执行，`thread_id` = Call-ID；会话状态经 LangGraph checkpointer 落到外部 Redis/Postgres（可重建、可恢复）。
- **编排层技术栈**：Python + LangChain/LangGraph。LangGraph 的图 + 检查点天然实现「每通电话一条状态机 + 外部上下文存储」；实时 I/O（音频 websocket、ESL 事件、TTS 播放）作为 LangGraph 图外的传输层，节点负责编排决策。
- **状态机**（一轮语音会话流转）：`ringing → answered → greeting(欢迎语) → listening(VAD+ASR 流式) → understanding(意图/理解) → thinking(LLM 生成) → speaking(TTS 流式) → (播放完) listening`；`speaking` 中检测到打断 → 停播 + 回滚当前轮 → `listening`；意图=转人工 → `transferring → transferred`(SIP 分机)；静默/挂断 → `ended`。触发源：ESL 事件(CHANNEL_ANSWER/HANGUP)、VAD(speech start/end)、ASR 结果、LLM 完成、TTS 完成、定时器(静默/最大时长)。
- **打断**：能量/静默 VAD——`speaking` 态检测到用户开口 → killAudio 停播 + 回滚当前 LLM 轮 → 回到 `listening`。语义 VAD 留作后续演进。
- **静默/超时**：静默 6s 提示一次「还在吗」，累计 30s 挂断（均可配置，接真实话务后按数据调）。
