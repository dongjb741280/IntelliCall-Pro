# FreeSWITCH track-calls 兜底（进行中呼叫恢复）

里程碑 3「企业化/高可用」的二道防线：Kamailio 只保证**新呼叫级** failover，进行中的呼叫若其 FreeSWITCH 崩溃，靠 track-calls + 共享 core DB 在存活节点上恢复（约 3–5s 音频中断，**非 hitless**）。

对应架构决策：`docs/architecture-spec.md` §3.2，`.scratch/intellicall/issues/05-freeswitch-ha.md`。

## 机制

- sofia profile 开 `track-calls`，每次 channel 状态变化把会话状态写入共享 core DB。
- 池内所有节点用**相同 `switchname`** + 同一 `core-db-dsn`。
- 某节点崩溃后，存活节点（相同 switchname）执行 `fsctl recover`，从 DB 重建崩溃节点的通话。
- 代价：RTP 重建 → 约 3–5s 音频中断；录音/提示音需在共享存储上，否则恢复后丢失。

## 前提

- 共享 PostgreSQL（core DB）。
- 共享文件存储（NAS/NFS）：录音、提示音、voicemail。

## 配置

### 1. 共享 core DB（`conf/autoload_configs/switch.conf.xml`）

```xml
<configuration name="switch.conf" description="Core Configuration">
  <settings>
    <!-- DSN 格式以所用驱动为准：ODBC（odbc://dsn）或 pgsql（pgsql://...） -->
    <param name="core-db-dsn"
           value="pgsql://hostaddr=10.0.0.20 dbname=freeswitch user=fs password=CHANGE_ME" />
  </settings>
</configuration>
```

### 2. 池内统一 switchname（`conf/vars.xml`）

所有池节点用同一个 switchname（track-calls 按 switchname 归属通话）：

```xml
<X-PRE-PROCESS cmd="set" data="switchname=fs-pool"/>
```

### 3. sofia profile 开 track-calls

承接 AI 通话的 profile（如 `conf/sip_profiles/external.xml`）：

```xml
<profile name="external">
  <settings>
    <param name="track-calls" value="true"/>
  </settings>
</profile>
```

## 恢复流程

节点 A 崩溃后，在存活节点（相同 switchname）执行：

```bash
fs_cli -x "fsctl recover"
# 或按 profile：fs_cli -x "sofia recover external"
```

也可经 ESL 触发（编排层 `FSPool.api` 可下发 `fsctl recover`），但「检测节点崩溃 → 自动触发恢复」属监控/运维职责，本项目未实现。

## 与编排层的关系

- 编排层 `FSPool` 已连多节点（issue `m3-ha/02`）：节点崩溃时该节点的 ESL 连接断开、其余节点继续服务新呼叫。
- 恢复后的通话按 Call-ID 关联，编排层会话状态在 checkpointer（`thread_id`=Call-ID），应用层上下文可重建；具体恢复后的事件时序需实机验证。

## 已知限制

- 非 hitless：约 3–5s 音频中断（开源 FreeSWITCH 会话恢复的上限）。
- 强依赖共享 core DB + 共享文件存储；单节点本地录音不满足。
- 本配置为模板，未在真实 FS 池上跑通（本项目单机单 FS）。
