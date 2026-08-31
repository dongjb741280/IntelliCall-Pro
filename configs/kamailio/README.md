# Kamailio 前置代理（FreeSWITCH 池）

里程碑 3「企业化/高可用」的 SIP 信令入口：运营商 PSTN/SIP trunk 终止在 Kamailio，由 dispatcher 模块按 Call-ID hash 路由到 FreeSWITCH 池，OPTIONS 健康检查自动摘除/恢复失效节点，新呼叫失败自动换下一台。

对应架构决策：`docs/architecture-spec.md` §3.1，`.scratch/intellicall/issues/05-freeswitch-ha.md`、`10-ha-topology.md`。

## 拓扑

```
运营商 PSTN/SIP trunk
      │ SIP
      ▼
[ Kamailio ×2 ]  active-active（同配置 + 共享 dispatcher DB；运营商侧 VIP/DNS 双活）
      │ INVITE/REGISTER 分发（Call-ID hash / 故障转移）
      ▼
[ FreeSWITCH 池 ×N ]  （N≥2，无本地长态）
```

- **信令** 经 Kamailio（代理 + `record_route()`，保证 BYE/re-INVITE 回经本节点）。
- **媒体** 默认 FS↔运营商直连（RTP 不穿 Kamailio）；需 NAT/拓扑隐藏时加 rtpengine（`WITH_NAT`）。

## 前提

- Kamailio 5.x（`dispatcher`、`tm`、`rr` 模块），PostgreSQL。
- FreeSWITCH 池每台监听 SIP `5060`，且能对本机 OPTIONS 应答（sofia profile 默认会）。

## dispatcher 表

```sql
CREATE TABLE dispatcher (
    id          SERIAL PRIMARY KEY,
    setid       INT DEFAULT 0,
    destination VARCHAR(192) NOT NULL,
    flags       INT DEFAULT 0,      -- 0=active；1=inactive
    priority    INT DEFAULT 0,
    attrs       VARCHAR(128) DEFAULT '',
    description VARCHAR(64) DEFAULT ''
);

-- 种子：FS 池两台（setid=1 对应配置里的 ds_select_dst("1", ...)）
INSERT INTO dispatcher (setid, destination, flags, description)
VALUES
    (1, 'sip:10.0.0.10:5060', 0, 'fs-1'),
    (1, 'sip:10.0.0.11:5060', 0, 'fs-2');
```

健康检查参数（`kamailio.cfg` 内）：每 10s 探测一次，连续 3 次失败摘除、3 次成功恢复；默认约 30s 检出（可调 `ds_ping_interval` / `ds_probing_threshold`）。

## 每节点配置

两个 Kamailio 节点跑**同一份** `kamailio.cfg`，仅替换顶部 `Defined Values`：

| 占位符 | 含义 |
|---|---|
| `MY_IP` | 本节点信令 IP |
| `ALIAS` | 对外身份（trunk 拨入域） |
| `DBURL` | 共享 dispatcher DB（两节点连同一库，共享 FS 池与健康状态） |

active-active 关键：**两节点共享同一 dispatcher DB**，故二者看到同一份 FS 目标集与健康状态；运营商侧用 VIP（keepalived）或 DNS 轮询把流量双活分发到两个 Kamailio。

## 与 FreeSWITCH 的对接

- FS 侧无需改拨号计划；呼叫进来照常 `answer` + 走编排层（`services/orchestrator`）。
- 编排层当前 `esl.py` 连单台 FS（`127.0.0.1:8022`）；FS 池化后需多连接/故障转移——属后续「FreeSWITCH 池」项，本配置只解决信令前置。

## 验证

```bash
kamailio -c -f kamailio.cfg              # 语法检查
kamcmd dispatcher.list                    # 看 FS 目标集与状态（ACTIVE/INACTIVE）
kamcmd dispatcher.ping                    # 手动触发一次 OPTIONS 探测
```

软电话拨 trunk DID → 应路由到某台 FS；反复拨打（不同 Call-ID）验证 hash 分散；停一台 FS 后观察 `dispatcher.list` 摘除，新呼叫自动落到存活节点。

## 已知限制

- **仅新呼叫级 failover**：已建立的呼叫若其 FS 崩溃，代理无法接管（会话状态在 FS 上，不在代理上）。进行中呼叫恢复靠 track-calls 兜底（后续项）。
- 本配置为模板，**未在真实 Kamailio 上跑通**（本项目单机未装 Kamailio）；生产前需按上述「验证」逐项实测。
