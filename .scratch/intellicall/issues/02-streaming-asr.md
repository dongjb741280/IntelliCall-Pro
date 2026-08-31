Type: research
Status: resolved

## Question

自托管、可流式、中文普通话的 ASR 引擎现状：对比 whisper（含 faster-whisper / whisper.cpp 流式方案）、FunASR/Paraformer（阿里）、其他（sherpa-onnx、WeNet 等）。

给出：流式延迟（首字 / 中间结果）、中文准确率、硬件资源需求（CPU/GPU）、部署复杂度、是否支持热词、许可证。

## Answer

### 结论先行（Recommendation）

针对本项目（自托管、流式、中文普通话、数据不出境、对接 FreeSWITCH / LLM 客服场景），推荐：

1. **首选 FunASR（Paraformer-zh-streaming / SenseVoice）**：中文准确率最高、原生流式（chunk 级 WebSocket）、内置热词（hotword）、CPU 即可跑通（GPU 更佳）、提供 Docker 与 OpenAI 兼容 API，部署最省事。
2. **轻量 / 边缘 / 与 C/C++ 服务深度内嵌时选 sherpa-onnx**：Apache-2.0、无 Python 依赖、C API 可直接嵌进 FreeSWITCH 模块，流式 Zipformer + 热词（Aho-Corasick），资源占用极小。
3. **whisper 系（faster-whisper / whisper.cpp）不建议作为中文流式主引擎**：whisper 本身是离线（non-streaming）模型，中文 CER 明显差于 Paraformer/SenseVoice，无原生热词；流式只能靠 wrapper 的“chunk + local agreement”两遍式方案拼出来，延迟和复杂度都吃亏。

### 对比表

| 维度 | whisper（faster-whisper / whisper.cpp） | FunASR / Paraformer（阿里） | sherpa-onnx（k2-fsa） | WeNet |
|---|---|---|---|---|
| 流式能力 | 非原生；靠 wrapper（whisper_streaming / whisper-live / whisper.cpp 实时示例）用 chunk + local agreement 两遍式模拟 | 原生流式：paraformer-zh-streaming（220M），chunk 送音频、cache 带上下文，WebSocket/OpenAI 兼容 API | 原生流式：online Zipformer-transducer，多语言绑定 | 原生流式：U2/U2++ 统一两遍（第一遍流式 + 第二遍重打分） |
| 首字/中间延迟 | 确认结果约 3.3s（whisper_streaming 论文，长语音无切分）；首字随 chunk（典型 1s）而定 | 官方未给单点数字；chunk 可配 480–600ms，社区实测“延迟 <300ms / 600ms 实时响应”，首字≈一个 chunk | 官方无单点数字；transducer 逐帧出字，典型百毫秒级、RTF 极低 | 官方 README 无单点数字；U2++ 以低延迟流式著称，首字数百毫秒级 |
| 中文准确率 | 弱于中文专用模型：FunASR 基准里 Whisper-large-v3 中文 CER ≈ 20.02% | 最强：SenseVoice-Small CER 7.81%、Paraformer-Large 10.18%（同基准） | 好（可加载 Paraformer/SenseVoice/Zipformer-zh 模型） | 强（AISHELL 上 U2++ 接近 SOTA） |
| 硬件需求 | CPU 可跑（whisper.cpp 量化后近实时）；GPU 建议用于大模型/低延迟（faster-whisper CTranslate2 + CUDA） | CPU 可跑（Paraformer-Large ~15x 实时、SenseVoice ~17x 实时，CPU）；流式/LLM-ASR 建议 GPU；提供 CPU Docker 镜像 | CPU 优先、占用极小；可选 CUDA；支持 NPU（QNN/rknn/Ascend）与嵌入式/移动端 | CPU/GPU 均可（PyTorch/libtorch runtime），比 sherpa-onnx 重 |
| 部署复杂度 | 中高：需自行搭流式 wrapper；whisper.cpp 单二进制但流式是 hack | 中低：funasr-server / Docker / Kubernetes 模板 / GGUF 边缘二进制，较开箱即用 | 低：自包含、无 Python、单库多语言绑定，但推理服务需自己写 | 中高：训练+导出+libtorch runtime，工具链完整但上手重 |
| 热词 | 无原生支持（无 contextual biasing） | 支持：`hotword` 参数（词+权重）解码偏置；WebSocket 另有后处理热词纠错 | 支持：Aho-Corasick 上下文偏置（bpe / cjkchar / cjkchar+bpe） | 非主打；可借 LM/TLG 重打分间接实现 |
| 许可证 | MIT（whisper.cpp / faster-whisper / whisper_streaming；模型权重 MIT） | 工具链 MIT；模型多为 Apache-2.0（paraformer-zh-streaming 为 Apache-2.0），部分模型另附 FunASR Model License，需按模型逐个确认 | Apache-2.0 | Apache-2.0 |

### 补充说明

- **Whisper 流式的本质代价**：Whisper 是 encoder-decoder 离线模型，没有增量解码。whisper_streaming（ufal）的 LocalAgreement 思路是“连续 n 个更新对同一前缀达成一致才确认输出”，换来的是确认延迟（论文报告 ~3.3s）和重复计算开销；whisper.cpp 的“实时示例”只是每 0.5s 重跑一次整段转录。中文场景下这三点叠加（准确率、延迟、无热词）不划算。
- **FunASR 生态点**：`paraformer-zh-streaming` 的 `chunk_size=[0,10,5]` 即 600ms、`[0,8,4]` 即 480ms，直接决定首字延迟下限；SenseVoice 适合多语/情感/事件检测但主推离线，流式仍以 Paraformer-zh-streaming 为主。Fun-ASR-Nano 是 LLM-based ASR（需 GPU、vLLM）。
- **sherpa-onnx 的定位**：更适合当“推理运行时”而非“完整服务”——它把 Paraformer/SenseVoice/Zipformer 等模型转成 ONNX 跑，C API 对 FreeSWITCH（C 模块）集成最顺；但要自建 WebSocket/服务层。
- **许可注意**：FunASR 代码 MIT，但模型权重许可要按模型卡逐项核对（多数 Apache-2.0，个别受 FunASR Model License 约束），商用落地前需确认；sherpa-onnx / WeNet / whisper 系均为宽松许可。

### Sources

- FunASR GitHub: https://github.com/modelscope/FunASR
- FunASR Benchmark: https://modelscope.github.io/FunASR/ko/benchmark.html
- paraformer-zh-streaming (Hugging Face): https://huggingface.co/funasr/paraformer-zh-streaming
- whisper.cpp: https://github.com/ggerganov/whisper.cpp
- faster-whisper: https://github.com/SYSTRAN/faster-whisper
- whisper_streaming (WhisperStreaming, ufal): https://github.com/ufal/whisper_streaming
- WhisperStreaming 论文（IJCNLP 2023 demo）: https://aclanthology.org/2023.ijcnlp-demo.3.pdf
- sherpa-onnx 文档: https://k2-fsa.github.io/sherpa/onnx/
- WeNet: https://github.com/wenet-e2e/wenet
- U2++ 论文（arXiv 2106.05642）: https://arxiv.org/abs/2106.05642
