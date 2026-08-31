Type: task
Status: resolved

## 问题

spec §4 定义了完整的呼叫状态机（`ringing → answered → greeting → listening → understanding → thinking → speaking → listening`，转人工、静默挂断各有终态），issue 09 也逐条列明。但当前实现里 `stage` 字段是**写入即弃**：`graph.py` 的 `think`/`transfer`/`end` 节点写入了 `"speaking"`/`"transfer"`/`"ended"`，却没有任何地方读取它；`voice.py:81-93` 用一个裸 `while True` 驱动整个会话循环。状态机只是名义上的。

## Spec 依据

> **issue 09**：`ringing → answered → greeting(欢迎语) → listening(VAD+ASR 流式) → understanding(意图/理解) → thinking(LLM 生成) → speaking(TTS 流式) → (播放完) listening`；意图=转人工 → `transferring → transferred`(SIP 分机)；静默/挂断 → `ended`。

> **architecture-spec §4**：同上，且列出触发源：ESL 事件、VAD、ASR 结果、LLM 完成、TTS 完成、定时器。

## 现状

- `graph.py:22` `think` 返回 `{"reply": ..., "stage": "speaking"}`
- `graph.py:35` `transfer` 返回 `{"stage": "transfer"}`
- `graph.py:36` `end` 返回 `{"stage": "ended"}`
- `state.py:14` `stage: str  # greeting / listening / thinking / speaking / transfer / ended`
- `voice.py:81-93` `while True:` 逐轮调 `_listen` → `ainvoke` → `_speak`，从不读 `stage`

## 验收标准

- `stage` 字段被实际读取并驱动控制流，不再是 write-only。
- `voice.py` 的主循环由状态/阶段驱动，而非裸 `while True`。
- 状态流转与 spec §4 对齐：至少覆盖 `greeting → listening ⇄ (understand/think → speaking)` 的循环，以及 `transfer`/`hangup` 正确进入各自终态。
- 现有行为不回归：半双工「听→识别→LLM→播」链路仍跑通。

## 建议方向

把每轮「听 → 理解 → 生成 → 播」收敛为一个可重复进入的阶段循环，`stage` 作为循环变量或被 graph 输出驱动下一步。保持 M1 半双工级联，不做全双工。

## 边界

- 全双工、语义 VAD 属里程碑 4，不在范围。
- 静默/超时计时（6s/30s）由 #02 单独做；转人工落分机由 #03 单独做。

## 实现记录

- `voice.py:_handle_call` 由裸 `while True` 改为读 `stage` 分派的显式阶段循环：`greeting → listening → understanding(ainvoke) → speaking → listening`，`transfer`/`ended` 为终态。
- `state.py` 的 `stage` 注释 `thinking` → `understanding`，对齐 spec §4。
- `graph.py` 未改（`think`/`transfer`/`end` 节点本就在写 `stage`）。

**验证**：`py_compile` 通过；用 FakeLLM 跑 graph 确认 `ainvoke` 后 `stage` 分别为 `transfer`/`ended`/`speaking`；`voice` 模块完整 import 通过。**未验证**：真实 FreeSWITCH/ASR/TTS/Claude 全链路回归（需语音栈环境，待环境就绪后回归）。
