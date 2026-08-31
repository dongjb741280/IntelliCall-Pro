Type: task
Status: resolved

## 问题

里程碑 2 需要 RAG 知识库：让 LLM 回复基于知识库而非自由发挥。issue 11 决策：LlamaIndex + BGE-small-zh 嵌入 + pgvector。本 ticket 建立 RAG 模块最小骨架：依赖 + BGE 嵌入 + LlamaIndex 索引 + 检索。

## Spec 依据

> **issue 11**：向量库 pgvector；RAG 层 LlamaIndex（文档加载/切分、嵌入、索引、检索）；嵌入模型自建 BGE-small-zh（CPU），知识库文本不出境。

## 现状

- 无 LlamaIndex / sentence-transformers 依赖。
- 无 rag 模块。
- pgvector 未装、PG 需密码（本 ticket 用内存向量库，pgvector 见 #03）。

## 验收标准

- 新增 `llama-index-core`、`llama-index-embeddings-huggingface`、`sentence-transformers` 依赖。
- 新增 `rag.py`：加载 BGE-small-zh 嵌入，提供索引构建 + `retrieve(query, top_k)`。
- 一份示例语料（FAQ markdown）能被切分 + 索引 + 检索。

## 建议方向

LlamaIndex `HuggingFaceEmbedding(model_name="BAAI/bge-small-zh")` + `VectorStoreIndex`（内存）+ `as_retriever`。BGE 模型首次加载从 HuggingFace 下载（~100MB）。

## 边界

- 本 ticket 用内存向量库，不接 pgvector（见 #03）。
- 检索结果接入 LLM 回复见 #02。

## 实现记录

- 依赖：`llama-index-core` 0.14.24、`llama-index-embeddings-huggingface` 0.7.0、`sentence-transformers` 5.7.0。
- `rag.py`：`HuggingFaceEmbedding("BAAI/bge-small-zh")` + `SentenceSplitter(chunk_size=100)` + `VectorStoreIndex`（内存）+ `retrieve(query, top_k)`。
- 示例语料 `data/faq.md`。
- 模型从 ModelScope 下载到 `third_party/pretrained_models/bge-small-zh`（HF 经代理下载大文件卡死，改用 ModelScope），`rag.py` 本地路径优先加载（环境变量 `INTELLICALL_EMBED_MODEL` 可覆盖）。

**验证**：检索返回相关段落（chunk 数 3，top-1 对「退货/发货/人工」均命中）。**注**：BGE 检索 top-1 分数对相关/不相关区分度低（0.60-0.78 重叠），故 #02 改用「让 LLM 判断相关性」而非分数阈值。
