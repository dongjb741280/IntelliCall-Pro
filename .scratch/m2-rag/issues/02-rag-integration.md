Type: task
Status: resolved

Blocked by: 01

## 问题

RAG 检索结果尚未接入回复生成。需让 ClaudeLLM 在生成回复前先检索知识库，把相关片段拼进上下文并引用来源；检索相关性低时兜底（超出知识库 → 拒答/转人工）。

## Spec 依据

> **issue 11**：可控/可追溯——回复引用来源、兜底话术、超出知识库时拒答/转人工。

## 现状

- `ClaudeLLM.generate`（adapters.py）直接构造 messages 调 LLM，无检索步骤。

## 验收标准

- `ClaudeLLM.generate` 里，用户 transcript 先检索知识库 top-k 片段。
- 检索片段拼进 system prompt（带来源标注）。
- 检索相关性低于阈值时，回复走兜底话术（而非硬答）。

## 建议方向

在 generate 里注入 rag retriever；检索结果拼成「参考知识：…（来源：…）」塞进 SystemMessage。相关性阈值用检索分数判断。

## 边界

- 意图路由（业务工具查订单/办业务）属里程碑 2 后续，本 ticket 只做开放问答的 RAG 检索。
- pgvector 替换见 #03。

## 实现记录

- `ClaudeLLM` 加 `rag` 参数（`main.py` 注入 `RAG()`）；`generate` 里先检索 top-3，拼进 system prompt（带来源标注）。
- **兜底方案变更**：原定「分数阈值兜底」实测不可靠——BGE 检索分数对相关/不相关区分度低（0.60-0.78 重叠，见 #01），改为「让 LLM 自行判断相关性：相关则据此回答，无关则忽略，无把握建议转人工」。

**验证**：`_build_system` 三条路径——带 rag 拼参考知识+来源+判断提示，无 rag 等于原 prompt。**未验证**：真实 Claude 基于知识库回答 + 引用来源的效果（需 API key 拨测）。
