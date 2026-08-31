Type: task
Status: resolved

## 问题

里程碑 3「企业化/高可用」的 FreeSWITCH 池项（spec §3.2）：多台 FS 无本地长态，编排层需连多台并做连接/路由。当前 `esl.py`/`main.py` 单连一台 FS（127.0.0.1:8022）。

## Spec 依据

> **spec §3.2**：FreeSWITCH 池 ×N，无本地长态。
> **issue 05**：多台 FS 池 + OPTIONS 健康检查 + 摘除/回填 + 滚动升级；FS 自身无 active-active 集群，靠外部手段。

## 现状

- `esl.py` 单 ESL 连接；`main.py` 用 `self.esl`（事件）+ `self._esl_api`（命令）连单节点。
- `earshot` 命令媒体回连地址硬编码 `127.0.0.1:8087`（多机时错误）。

## 验收标准

- 新增 `fs_pool.py`：`FSPool` 连多节点、合并事件流、按 call_id 路由 API 命令。
- 配置 env：`INTELLICALL_FS_NODES`（host:port 逗号分隔）。
- `earshot` 媒体回连地址可配（多机时指编排层 IP）。

## 建议方向

每节点两条 ESL 连接（事件 + 命令，避免帧竞争）；事件泵 per 节点 → `asyncio.Queue` 合并；`CHANNEL_ANSWER` 来源维护 `call_id→节点`，挂断清理；`api(call_id, cmd)` 路由到所属节点。

## 边界

- 单节点掉线只影响其通话，其余节点继续（与 Kamailio OPTIONS 摘除配合；已建立呼叫恢复靠 track-calls 兜底）。
- 编排层自身水平扩展 / 媒体服务器 HA 属后续；checkpointer 仍 InMemorySaver（call_id 全局唯一，跨节点不冲突，Redis 持久化属后续）。

## 实现记录

- 新增 `fs_pool.py`：`parse_nodes` + `FSPool`（`connect`/`events` 合并/`_pump`/`api` 路由）。
- `main.py` 接线：`self.fs = FSPool(...)` 替换 `self.esl` + `self._esl_api`；`earshot`/`uuid_transfer` 走 `self.fs.api(call_id, ...)`；新增 `self.media_host`（`INTELLICALL_MEDIA_HOST`）。
- `recording.start_recording` 签名改 `(api 回调, call_id)`（去 ESL 耦合，由 `self.fs.api` 注入）。

**验证**：`parse_nodes` 解析/报错、FSPool 事件合并 + call_id 路由 + 未知通话报错（fake ESL 实测）。**未验证**：真实多 FS 连接与实机拨测。
