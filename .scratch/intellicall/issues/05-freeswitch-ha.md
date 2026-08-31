Type: research
Status: resolved

## Question

FreeSWITCH 高可用与集群的成熟做法：

- 单机 FreeSWITCH 的故障域
- 用 Kamailio/OpenSIPS 做 SIP 前置负载均衡/故障转移的模式
- FreeSWITCH 自身的高可用方案（mod_sangoma、数据库共享注册、HA 对等）
- 媒体（RTP）与会话状态在故障切换时如何保持/重建

给出生产可用的拓扑选型依据。

## Answer

### 1. 单机 FreeSWITCH 的故障域

FreeSWITCH 是**有状态的 B2BUA / 媒体服务器**：每通电话的 dialog、channel、DSP/编解码、RTP socket、会议/队列/录音状态全部存在于**单个进程内存**中，开源核心不做跨节点的会话复制。因此单机故障域 = 整个进程及其全部本地状态：

- 进程崩溃/被 kill → **所有进行中的通话瞬间丢失**（对端只会等到静音 + RTP 超时）。
- 注册（sofia registration）默认存内存，除非显式共享到数据库。
- 录音、提示音、voicemail 文件若存本地磁盘，随机器一起成为单点。
- 它还承载 PSTN/SIP trunk 出口、以及本项目里的 ASR/TTS/LLM 媒体通路，任何一处中断都影响整机。

结论：单机 FreeSWITCH 只能靠“外部”手段（前置代理 + 共享状态 + 快速恢复）来提高可用性，它自身不提供真正的 active-active 集群。

### 2. Kamailio / OpenSIPS 作为 SIP 前置（负载均衡 + 故障转移）

这是业界最成熟的模式：**SIP 代理层负责信令路由/注册/NAT/拓扑隐藏，后面挂一个 FreeSWITCH 媒体服务器池**，代理用健康检查把失效节点摘除。

**Kamailio**（dispatcher 模块）：
- 目标集放数据库，用 `ds_ping` 定时发 SIP OPTIONS 探测；`ds_probing_threshold`（默认 3 次失败）标记 INACTIVE，`ds_inactive_threshold`（默认 3 次成功）恢复 ACTIVE；默认探测间隔 10s，检出时间约 30s（可调小）。
- 算法选 **hash over Call-ID（算法 0）**，保证同一通电话的 re-INVITE/BYE 落到同一台 FreeSWITCH；也可用 call-load/最少连接（算法 9/11）做负载均衡。
- 新 INVITE 收到 5xx/408 时走 `failure_route` → `ds_next_dst()` 换下一台（**只对新呼叫生效**）。

**OpenSIPS**：
- `dispatcher`（用于 REGISTER 分发，按权重）+ `load_balancer`（用于 INVITE，按每节点 channel 占用/相对负载选最空闲节点），二者都用 OPTIONS 探测摘除失效节点。
- LB 层自身做 **active-passive + VIP**（heartbeat/keepalived 双通道防脑裂，`net.ipv4.ip_nonlocal_bind=1`）。
- `dialog` 模块写共享数据库（MySQL Cluster 等），让**代理层**切换时 UDP 通话可继续路由（TCP 通话无法优雅迁移）。

**关键限制**：代理层的 failover 只保证“新呼叫”被路由到存活节点；**已建立的呼叫若其 FreeSWITCH 崩溃，代理无法接管**——呼叫状态在 FreeSWITCH 上，不在代理上。

### 3. FreeSWITCH 自身的 HA 方案

- **Call Recovery（track-calls）—— 唯一能“恢复进行中通话”的开源原生机制**：在 sofia profile 开启 `track-calls`，每次 channel 状态变化就把会话状态写入 core DB；配合共享数据库（ODBC/PostgreSQL 的 `core-db-dsn` + profile DSN），备用节点用**相同的 `switchname`** 执行 `fsctl recover` / `sofia recover` 即可续接通话。代价是约 **3–5 秒音频中断**（非 hitless），且需共享录音/voicemail 文件存储。这是开源 FreeSWITCH 里“会话状态重建”的上限。
- **数据库共享注册**：把 sofia 注册数据放到共享 SQL（realtime），让所有 FS 节点看到同一份注册联系人；只解决“注册在谁那”，**不保留通话**。
- **mod_sangoma**：这是 Sangoma 电话硬件卡（T1/E1/PRI/SS7）的 endpoint 模块，它的 HA 指 **TDM 中继（span）层面的主备冗余/自动切换**（sangoma_pbx 命令集），是 PSTN 接入层冗余，**不是通用 SIP 会话 HA**；只有走 Sangoma TDM 硬件时才相关。
- **HA 对 / 浮动 IP**：FreeSWITCH 没有内置 active-active 集群，“HA 对”通常由外部手段拼装：Keepalived/Heartbeat/ucarp/Pacemaker 维护 VIP + 共享存储 + 上面的 track-calls 恢复。文档里给出的“Floating IP”方法本质就是主备 VIP + `fsctl recover`。
- 商业版（FreeSWITCH Enterprise / SignalWire）提供更强的 session recovery，但本项目是**自托管优先**，选型不应依赖商业特性。

### 4. 媒体（RTP）与会话状态在故障切换时如何保持/重建

- **媒体在 FreeSWITCH 上**（默认 B2BUA）：节点崩溃 → RTP 流立即中断，端点听静音直到 RTP 超时；开源版**没有**内核级/无中断的会话迁移。
- **媒体锚定在 rtpengine**（Sipwise 媒体代理，由 Kamailio/OpenSIPS 控制）：媒体路径锚在 rtpengine 而非 FreeSWITCH，天然适合做 NAT/拓扑隐藏和 WebRTC；但 rtpengine 的 RTP 状态也是**每呼叫本地的**，某台 rtpengine 崩溃该媒体仍丢，且 rtpengine 之间不做 mid-call 迁移。好处是它把“媒体面”和“信令面”解耦，便于 FreeSWITCH 池的水平伸缩与滚动升级。
- **信令会话（dialog）在代理层**：可持久化到共享 DB，使**代理**自身切换时 UDP 呼叫不断（TCP 不行）；这只覆盖“代理挂了”，不覆盖“FS 挂了”。
- **FS 上的会话状态**：只能靠 track-calls + 共享 DB 的 `fsctl recover` 重建；RTP socket 会重新建立，所以是“秒级音频缺口恢复”，不是无损切换。

一句话总结：**开源 FreeSWITCH 没有 hitless mid-call 故障转移**。实际可达成的是两档：① 新呼叫级 failover（存活节点接管新流量，已建立呼叫丢弃）——最常用；② 呼叫级快速恢复（track-calls，3–5s 音频缺口）——作为兜底。

### 5. 拓扑选型与建议（针对本项目：自托管、国内合规、LLM/ASR/TTS）

**推荐：分层水平扩展拓扑**

```
客户端/座席
   │ SIP (信令)
   ▼
[ SIP 代理层 ×2  ]  Kamailio(active-active, 共享 usrloc/dialog)
 或 OpenSIPS(active-passive + VIP)   ← 健康检查 + 负载均衡 + failover
   │
   ├─ INVITE/REGISTER 分发（Call-ID hash / 最空闲）
   ▼
[ FreeSWITCH 媒体池 ×N ]  （N≥2，无本地长态）
   │  RTP（或经 rtpengine 锚定）
   ▼
[ 共享状态层 ]  PostgreSQL 主从/HA（注册 + track-calls 恢复 + CDR）
               共享存储（NAS/NFS/对象存储：录音、提示音）
               控制面 DB/Redis（LLM 会话历史、ASR 上下文，按 Call-ID 键控）
```

**推理依据**：
1. **真正的 HA 由代理层提供**：多台 FS 池 + OPTIONS 健康检查 + 摘除/回填 + 滚动升级（先摘除 → 排空呼叫 → 升级 → 恢复），这是成熟且可运维的路径。
2. **FreeSWITCH 原生 HA 只作兜底**：开启 `track-calls` + 共享 core DB + 相同 `switchname`，让备用节点能 `fsctl recover` 恢复在途通话（接受 3–5s 音频缺口）；把它当“二道防线”，不要当成 SLA 的主机制。
3. **mod_sangoma 仅当使用 Sangoma TDM 硬件接 PSTN 时才考虑**，与本项目的 SIP/LLM 场景基本无关，可忽略。
4. **应用层幂等比传输层无损更重要**：LLM/ASR/TTS 的会话状态（对话历史、ASR 上下文、意图状态）应放在外部冗余控制面（App DB/Redis），按 Call-ID 关联。这样即使某通电话因 FS 崩溃而断开，重试/新腿也能在应用层重建上下文——对客服系统而言，这比追求 hitless RTP 更现实、也更便宜。
5. 若媒体面需要 NAT 穿越或 WebRTC，再引入 rtpengine 锚定媒体，进一步解耦信令与媒体，利于 FS 池伸缩。

**来源**：
- FreeSWITCH High Availability（track-calls / call recovery / 浮动 IP）：https://rts.cn/freeswitch/FreeSWITCH-Explained/Configuration/High-Availability/ （FreeSWITCH 官方文档镜像）
- FreeSWITCH Enterprise deployment OpenSIPS：https://rts.cn/freeswitch/FreeSWITCH-Explained/Enterprise-Deployment/Enterprise-deployment-OpenSIPS_13173169/
- Kamailio + FreeSWITCH Load Balancing & High Availability（dispatcher 算法/OPTIONS 探测/RTPEngine 实践）：https://dev.to/moisi_trungu_31647b7ac300/kamailio-freeswitch-load-balancing-high-availability-4df7
- Kamailio dispatcher 模块文档（探测阈值/failover/算法）：https://www.kamailio.org/docs/modules/stable/modules/dispatcher.html
- OpenSIPS Load Balancing 教程：https://docs.opensips.org/tutorials/loadbalancing/
- OpenSIPS dispatcher / load_balancer 模块文档：https://docs.opensips.org/manual/3-6/modules/dispatcher/ 与 https://docs.opensips.org/manual/3-0/modules/load_balancer/
- rtpengine（Sipwise 媒体代理）文档：https://rtpengine.readthedocs.io/
