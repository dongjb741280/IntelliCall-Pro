# Kamailio 学习资源

## Knowledge

- [RFC 3261: SIP: Session Initiation Protocol（协议原文）](https://www.rfc-editor.org/rfc/rfc3261.txt)
  SIP 协议的权威规范，所有实现都以它为准。Use for：核实任何 SIP 消息字段、状态码、事务/对话语义。作为"最高权威"引用，不适合从头通读。
- [Kamailio Core Cookbook 5.8.x（官方核心配置手册）](https://www.kamailio.org/wikidocs/cookbooks/5.8.x/core/)
  配置文件的权威参考：全局参数、核心关键字（`forward`/`t_relay`/`route`）、route 块类型。Use for：查任何配置语法/关键字的确切语义。
- [Kamailio 模块文档（dispatcher 等）](https://www.kamailio.org/docs/modules/stable/)
  各模块（dispatcher、registrar、rr、nathelper…）的参数与函数文档。Use for：本使命核心是 dispatcher 模块——负载均衡、故障转移、探测。
- [Kamailio "Kamailio Bytes" 101 教程（nickvsnetworking）](https://github.com/nickvsnetworking/kamailio-101-tutorial)
  面向初学者的系列教程，从零讲配置、事务、无状态/有状态代理。Use for：入门的可读材料，配合官方文档食用。
- [Kamailio World 2020 Workshop PDF（dcm 主讲）](https://www.kamailio.org/events/2020-ClueCon/dcm-kamailio-workshop.pdf)
  官方工作坊幻灯片，覆盖配置文件结构与路由决策。Use for：快速建立"配置文件怎么组织"的全局观。
- [Kamailio + FreeSWITCH Load Balancing & HA（dev.to 实操文）](https://dev.to/moisi_trungu_31647b7ac300/kamailio-freeswitch-load-balancing-high-availability-4df7)
  把 Kamailio 放在 FreeSWITCH 前做负载均衡/高可用的端到端配置示例。Use for：HA 使命的落地参考（注意版本差异）。
- [中文资料：Kamailio 路由块讲解（wdd.js.org）](https://wdd.js.org/zh/kamailio/56/routing-blocks/)
  社区翻译的中文文档，覆盖 request_route / reply_route / branch_route 等路由块。Use for：中文速查（非官方，细节以英文官方文档为准）。

## Wisdom (Communities)

- [sr-users 邮件列表（Kamailio 官方用户群）](https://lists.kamailio.org/mailman3/postorius/lists/sr-users.lists.kamailio.org/)
  最核心的社区，核心维护者（Daniel-Constantin Mierla 等）常驻回答。Use for：遇到真实问题、配置求助、架构评审。
- [Kamailio Matrix 聊天室](https://matrix.to/#/#kamailio:matrix.org)
  实时问答频道。Use for：快问快答、日常讨论。（进入方式见官方 README）
- [Kamailio World 年度大会（历年视频/PPT）](https://www.kamailio.org/events/)
  官方年度会议，含大量生产级架构与调优分享。Use for：开阔思路、看别人怎么在 FreeSWITCH 前用 Kamailio。
- 邮件列表存档：["Using Kamailio in front of Freeswitch for load balancing REG and Calls"](https://kamailio.org/mailman3/hyperkitty/list/sr-users@lists.kamailio.org/thread/3LCIWC3VPPRNEALRKMJEGAG2TFG5OIIC/)
  与本使命几乎完全一致的讨论线程。Use for：直接看真实场景的答疑与坑。

## Gaps

- 尚无"面向 SIP 零基础、中文、且以 FreeSWITCH HA 前置为目标"的成体系教程——这正是本教学空间要填补的空缺。
