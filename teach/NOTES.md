# Notes

- 语言偏好：中文（课程、参考文档、讲解均用中文）
- 使命：Kamailio 作为 FreeSWITCH 的 HA 前置
- 基础：SIP 零基础，需从协议补起
- 练习：有环境，偏好动手（后续确认环境细节：容器 vs 裸机、已有实例 vs 从零搭）
- 位置：教学文件统一放在 `teach/` 目录下（MISSION/NOTES/RESOURCES.md + lessons/ reference/ assets/）。教学空间根 = `teach/`，而非项目根。

## 环境（2026-09-01 建立）

- macOS 26.6.2 arm64，**裸机源码编译**安装 Kamailio **6.1.4**（官方 Homebrew tap 已下线）
- 二进制 `/opt/homebrew/sbin/kamailio`；模块 `/opt/homebrew/lib64/kamailio/modules`（138 个）；配置默认 `/opt/homebrew/etc/kamailio/`；源码 `~/kamailio`
- 编译依赖：GNU bison 3.8.2 + flex 2.6.4（均为 keg-only，编译时 `PATH` 前置 `/opt/homebrew/opt/{bison,flex}/bin`）
- 运行要点：`-Y /tmp/kamailio-run` 指运行目录（`/var/run` 无权限）；`-DD -E` 前台+stderr；配置里 `mpath="/opt/homebrew/lib64/kamailio/modules"`（否则默认找 `/usr/local/lib64`）
- 课程运行文件在 `teach/kamailio/`（minimal.cfg、forward.cfg、dispatch.cfg、register.cfg、nat.cfg、dispatcher.list、send-options.py、send-invite.py、send-call.py、register.py、nat-test.py）

## FreeSWITCH 测试环境改动（2026-09-01，为打通 INVITE 测试）

FreeSWITCH 在 `/Users/dongjb/soft/freeswitch/`（配置 `etc/freeswitch/`），为让 Kamailio 转发的 INVITE 打通 200，改了三处：
1. `vars.xml`：`internal_auth_calls=true` → `false`（否则 INVITE 回 407）
2. `sip_profiles/internal.xml`：注释掉 `apply-inbound-acl value="domains"`（否则回 403，该 ACL 只信 directory 里 cidr=192.0.2.0/24 的源 IP）
3. `sip_profiles/internal.xml`：`context=public` → `default`（否则回 480，9196 echo 等测试号在 default context）

打通后可用号码：9196=echo（直接 200）、81000~81019=intercom（需 user 在线）。重启 FreeSWITCH：`kill -9 $(pgrep -f bin/freeswitch) && sleep 5 && /Users/dongjb/soft/freeswitch/bin/freeswitch -c`（macOS 启动约 20-30s；sofia bind 失败会每 5s 重试最终成功；TCP 5060 TIME_WAIT 来自 Zoiper5/linphone，等重试即可）。
