# dispatcher 故障转移需 flags=2 显式启用

dispatcher 模块的 `ds_next_dst`（故障转移）默认关闭，必须 `modparam("dispatcher", "flags", 2)` 才能工作，否则日志报 `ds_update_dst(): failover support disabled`、最终回 408。同时确认健康检查（ds_ping 摘除坏目标）与故障转移（ds_next_dst 换台）是「预防 vs 兜底」的互补关系。

**Why:** 这是配 dispatcher HA 最容易踩的坑（社区高频提问），且项目 `configs/kamailio/kamailio.cfg` 恰好漏了 `flags=2`——照模板上线，故障转移会静默失效。

**How to apply:** 任何 dispatcher 配置（含项目生产模板）都要检查 `flags=2`；项目模板需补一行 `modparam("dispatcher", "flags", 2)`（实测 6.1.4 行为，5.x 大概率一致，上线前在目标版本验证）。用户已理解 dispatcher 三能力（负载均衡 / 健康检查 / 故障转移）及算法差异（round-robin vs Call-ID hash）。
