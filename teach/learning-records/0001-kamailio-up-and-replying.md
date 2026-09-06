# Kamailio 环境就绪 + 掌握「响应沿 Via 反向路由」

用户已在 macOS arm64 裸机源码编译安装 Kamailio 6.1.4，并用最小配置成功让 Kamailio 应答了第一条 OPTIONS（返回 200 OK）。过程中通过踩坑（客户端未 bind Via 端口导致收不到响应）理解了 SIP 响应沿 Via 头反向路由这一非显然机制。

**Why:** 这是从「SIP 零基础」到「跑通第一个 SIP 闭环」的里程碑。环境（安装路径、启动参数、探测脚本）已固化到 `teach/kamailio/`，后续课程可直接在真实环境上叠加路由逻辑，用户对 SIP 消息流有了实际体感。

**How to apply:** 下一课可跳过环境搭建，直接假设「启动 / OPTIONS 探测」已熟练；聚焦 `t_relay`/`forward` 与有状态代理（HA 分流的起点）；讲解路由时可用「Via 反向路由」作锚点类比。
