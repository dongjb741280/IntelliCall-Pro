# FreeSWITCH 三道防线：鉴权 / ACL / context（打通 INVITE 排障）

让 Kamailio 转发的 INVITE 打通 200，需依次越过 FreeSWITCH 三道默认防线：① `auth-calls`（407 鉴权）② `apply-inbound-acl`（403，检查**源 IP** 而非域名——domains ACL 扫描 directory 用户的 `cidr=` 标签）③ `context`（480 拨号计划隔离）。核心架构结论是「**鉴权上移**」：Kamailio 前置统一鉴权，FreeSWITCH 退居内网只信 Kamailio。

**Why:** 这是 HA 前置上线时必然遇到的坑。`apply-inbound-acl`「检查源 IP 而非 SIP 域」是易误解点——曾误改脚本域无效，查日志才定位。三道防线分属「认证 / 授权 / 路由」三个层面，排障需先分清。

**How to apply:** 后续教学以「鉴权上移」为生产形态主线；FreeSWITCH 三处改动与重启命令已记录在 [[NOTES.md]]。
