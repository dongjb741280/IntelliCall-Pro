Type: task
Status: resolved

Blocked by: 01

## 问题

MVP 用内存向量库，重启即丢索引。issue 11 决策向量库为 pgvector（Postgres 扩展），需接入以持久化。

## Spec 依据

> **issue 11**：向量库 pgvector（Postgres 扩展，复用 05 高可用拓扑里的共享 PG）。

## 现状

- pgvector 扩展未装（brew 只有 postgresql@14）。
- PG 连接需密码（未知）。
- rag.py 用内存向量库（见 #01）。

## 验收标准

- 安装 pgvector 扩展（`CREATE EXTENSION vector`）。
- rag.py 支持 pgvector 持久化索引（LlamaIndex `PGVectorStore`）。
- 重启后检索无需重建索引。

## 建议方向

`brew install pgvector` → 建库/建扩展 → LlamaIndex `PGVectorStore` + `psycopg`。需要 PG 连接凭据。

## 边界

- 属里程碑 2 持久化，MVP 跑通后可延后。
- PG 高可用/共享（多副本）属里程碑 3。

## 实现记录

- **pgvector 编译安装**：EnterpriseDB PG 17.6 的 `pg_config` 能报告开发文件路径（`include/postgresql/server/`、`lib/postgresql/pgxs/`），但 `Makefile.global` 硬编码了不存在的 `MacOSX15.2.sdk`；用 `PG_SYSROOT=MacOSX15.4.sdk` 覆盖后编译 + `sudo make install` 成功。
- `CREATE EXTENSION vector` → 0.8.6。
- 依赖：`psycopg[binary]`、`llama-index-vector-stores-postgres`。
- `rag.py`：配置 `INTELLICALL_PG_PASSWORD` 时用 `PGVectorStore`（表 `data_intellicall_embeddings`），首次 `insert_nodes` 建索引，之后 `from_vector_store` 直接加载；无密码回退内存。

**验证**：首次建索引 1.2s（嵌入+写入 PG），二次新实例加载 0.1s（从 PG 读、未重新嵌入），两次检索结果一致；PG 表 6 行向量。
