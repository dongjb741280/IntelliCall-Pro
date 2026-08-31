from __future__ import annotations

import os
from pathlib import Path

from llama_index.core import Settings, SimpleDirectoryReader, VectorStoreIndex
from llama_index.core.node_parser import SentenceSplitter
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.vector_stores.postgres import PGVectorStore

_HF_MODEL = "BAAI/bge-small-zh"
# 本地下载路径（gitignored，首次用 ModelScope 下载）
_LOCAL_MODEL = (
    Path(__file__).resolve().parents[4] / "third_party" / "pretrained_models" / "bge-small-zh"
)
# 语料目录：services/orchestrator/data/
_DEFAULT_CORPUS_DIR = Path(__file__).resolve().parents[2] / "data"

EMBED_DIM = 512  # BGE-small-zh 嵌入维度


def _embed_model_path() -> str:
    env = os.environ.get("INTELLICALL_EMBED_MODEL")
    if env:
        return env
    if _LOCAL_MODEL.exists():
        return str(_LOCAL_MODEL)
    return _HF_MODEL


def _pg_store() -> PGVectorStore | None:
    password = os.environ.get("INTELLICALL_PG_PASSWORD", "")
    if not password:
        return None
    return PGVectorStore.from_params(
        host=os.environ.get("INTELLICALL_PG_HOST", "localhost"),
        port=os.environ.get("INTELLICALL_PG_PORT", "5432"),
        database=os.environ.get("INTELLICALL_PG_DB", "postgres"),
        user=os.environ.get("INTELLICALL_PG_USER", "postgres"),
        password=password,
        table_name="intellicall_embeddings",
        embed_dim=EMBED_DIM,
    )


class RAG:
    """知识库检索：LlamaIndex + BGE-small-zh 嵌入。

    配置 `INTELLICALL_PG_PASSWORD` 时用 pgvector 持久化（重启不丢索引），
    否则回退内存向量索引。
    """

    def __init__(self, corpus_dir: Path | str | None = None):
        self._corpus_dir = Path(corpus_dir) if corpus_dir else _DEFAULT_CORPUS_DIR
        self._index = None

    def _load_nodes(self):
        docs = SimpleDirectoryReader(input_dir=str(self._corpus_dir)).load_data()
        splitter = SentenceSplitter(chunk_size=100, chunk_overlap=10)
        return splitter.get_nodes_from_documents(docs)

    def _ensure_index(self):
        if self._index is None:
            Settings.embed_model = HuggingFaceEmbedding(model_name=_embed_model_path())
            store = _pg_store()
            if store:
                index = VectorStoreIndex.from_vector_store(store)
                if not index.docstore.docs:
                    index.insert_nodes(self._load_nodes())
                self._index = index
            else:
                self._index = VectorStoreIndex(self._load_nodes())
        return self._index

    def retrieve(self, query: str, top_k: int = 3) -> list[dict]:
        """返回 top-k 相关片段：[{text, source, score}]，按相关度降序。"""
        index = self._ensure_index()
        retriever = index.as_retriever(similarity_top_k=top_k)
        nodes = retriever.retrieve(query)
        return [
            {
                "text": node.get_content().strip(),
                "source": node.metadata.get("file_name", ""),
                "score": float(node.score or 0.0),
            }
            for node in nodes
        ]
