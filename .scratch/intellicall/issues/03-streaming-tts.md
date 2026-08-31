Type: research
Status: resolved

## Question

自托管、可流式、中文普通话的 TTS 引擎现状：对比 piper、CosyVoice（阿里）、其他（VITS、ChatTTS、edge-tts 的自托管替代等）。

给出：流式首包延迟、自然度、是否支持流式合成（边生成边播）、硬件资源、部署复杂度、许可证。

## Answer

### 结论（TL;DR）

在「自托管 + 可流式 + 中文普通话」三个约束下：

- **首选 CosyVoice（阿里 FunAudioLLM，Apache-2.0）**：唯一官方支持「文本流入 + 音频流出」双向流式（CosyVoice 3 首包低至 ~150ms）、中文自然度最好、支持零样本音色克隆；代价是需要 GPU，部署复杂度中等。
- **CPU 轻量兜底 Piper（VITS 架构）**：原生支持流式合成、树莓派 4 即可实时、部署极简；缺点是自然度一般、单音色，且上游 rhasspy/piper 已归档（后继 piper1-gpl 改为 GPL，音色权重另有各自授权）。
- **Kokoro-82M（Apache-2.0）与 MeloTTS（MIT）**：Apache/MIT 许可、CPU 即可实时、含普通话音色，但均**非原生流式**（非自回归，整段生成后播放），适合能接受几百 ms 整段缓冲的 IVR 场景。
- **ChatTTS** 自然度好但**无流式**，且**代码 AGPLv3+ / 模型 CC BY-NC 4.0**，商用自托管不宜。
- **VITS（原版）**无官方中文模型、无流式；**edge-tts** 本身是对微软 Edge 在线 TTS 的封装（非自托管、依赖外网、有数据出境风险），不能作为「数据不出境」的自托管方案。

### 对比表

| 引擎 | 首包延迟 / RTF | 自然度 | 流式合成（边生成边播） | 硬件资源 | 部署复杂度 | 许可证 |
|---|---|---|---|---|---|---|
| CosyVoice 2 / 3（阿里） | 流式首包 ~150ms（v3 官方标注）；kv-cache/sdpa 优化 RTF | 最高（test-zh CER ~1.2–1.45%，18+ 中文方言，零样本克隆、指令控制） | **是**（双向流式：文本流入 + 音频流出） | GPU（NVIDIA；TensorRT-LLM 提速约 4x）；模型 0.3B（v1）/0.5B（v2/v3） | 中：Python + webui/gRPC/FastAPI/Docker，可选 Triton+TRT-LLM、vLLM | Apache-2.0 |
| Piper（rhasspy） | CPU 实时（树莓派 4 即可，RTF<1）；无官方首包数字，首个 chunk 通常 <100ms | 一般（单音色、韵律偏机械） | **是**（`--output-raw` 流式 / C API / Wyoming 协议） | 纯 CPU，模型约 50–100MB | 极简（单二进制） | 代码 MIT；上游已归档，后继 piper1-gpl 为 GPL；音色权重各自授权 |
| Kokoro-82M | 非自回归，RTF<1（Apple NE ~0.7 RTFx）；非流式，整段输出 | 较好（8 个普通话音色：zf_xiaobei、zm_yunjian 等） | 否（原生）；可分段拼接模拟 | 纯 CPU 即可，82M 参数 | 极简（torch/onnx/GGUF） | Apache-2.0 |
| MeloTTS（MyShell） | VITS 系，CPU 实时；非原生流式 | 中文较好 | 否（句级合成，可分段） | 纯 CPU，模型小 | 极简（pip） | MIT |
| ChatTTS | RTF ~0.3（RTX 4090，约 3 倍实时）；无流式 | 好（对话韵律、笑声/停顿/语气词） | 否（仅在 roadmap） | GPU ≥4GB（30s 音频） | 中（Python） | 代码 AGPLv3+；模型 CC BY-NC 4.0 |
| VITS（原版） | 非流式，CPU 可跑 | 单/多说话人尚可，中文需第三方微调 | 否 | 纯 CPU（~30M） | 中（需自训中文） | 代码 MIT；官方模型仅英文（LJ/VCTK） |
| MMS-TTS（Meta，可作 edge-tts 替代） | VITS 系，CPU 实时 | 一般 | 否 | 纯 CPU | 简单 | CC BY-NC（非商用） |

### 建议

1. **有 GPU（推荐路径）**：投入 1 张推理级/消费级 GPU（T4/L4/4090 等）时选 **CosyVoice 2（或 3）**，用其流式接口边生成边播，与 FreeSWITCH 的音频回放桥接（`mod_tts_commandline` 或自建 gRPC/FastAPI 桥），可把首包延迟压到 ~150ms 级别；Apache-2.0 无商用障碍，最适合 IntelliCall-Pro 的「FreeSWITCH + LLM」实时客服链路。
2. **仅 CPU / 极低资源**：选 **Piper（zh_CN-huayan）**做真流式，或 **Kokoro-82M / MeloTTS** 做「整段缓冲播放」（客服 IVR 通常可接受数百 ms 缓冲）。注意 Piper 后继已改 GPL，需评估许可与音色权重授权。
3. **不建议生产采用**：ChatTTS（无流式 + 双非商用许可）、edge-tts（依赖微软外网、非自托管、存在数据出境/合规风险）。

### 来源

- CosyVoice 官方仓库（FunAudioLLM/CosyVoice，Apache-2.0、双向流式、150ms 首包、0.3B/0.5B 模型、CER 基准）：https://github.com/FunAudioLLM/CosyVoice
- 阿里云 CosyVoice Python SDK（双向流式说明）：https://www.alibabacloud.com/help/en/model-studio/cosyvoice-python-sdk
- Piper 官方仓库（rhasspy/piper，MIT，已归档）：https://github.com/rhasspy/piper
- Piper 后继仓库（OHF-Voice/piper1-gpl）：https://github.com/OHF-Voice/piper1-gpl
- ChatTTS 官方仓库（2noise/ChatTTS，AGPLv3+ / CC BY-NC 4.0，流式未支持）：https://github.com/2noise/ChatTTS
- VITS 官方仓库（jaywalnut310/vits，MIT）：https://github.com/jaywalnut310/vits
- Kokoro-82M（hexgrad/Kokoro-82M，Apache-2.0）：https://huggingface.co/hexgrad/Kokoro-82M
- Kokoro 普通话音色清单（Soniqo 文档）：https://soniqo.audio/guides/kokoro
- MeloTTS（MyShell，MIT，中文）：https://github.com/myshell-ai/MeloTTS
