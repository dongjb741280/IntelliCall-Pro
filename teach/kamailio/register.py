#!/usr/bin/env python3
"""第 8 课配套：REGISTER 注册 + lookup 路由。

流程：
  1. 以 alice 身份发 REGISTER，把 alice@域 绑定到 Contact <sip:alice@127.0.0.1:5090>
  2. 收 Kamailio 的 200 OK（注册成功）
  3. 以 bob 身份发 INVITE 到 alice@域
  4. 收这个 INVITE —— 它回到我们自己的 socket，证明 Kamailio 用 lookup()
     按注册的 contact 把呼叫路由给了 alice（而不是发去 FreeSWITCH）

依赖：Kamailio 跑 register.cfg（registrar + usrloc，内存模式）。
"""
import socket

HOST = "127.0.0.1"         # Kamailio 监听地址
DOMAIN = "192.168.1.4"     # 域（AoR 的 @ 后面部分）
PORT = 5060                # Kamailio 监听端口
CLIENT_PORT = 5090         # 我们自己的 socket（既是 alice 的话机，也是 bob 的话机）

AOR = f"alice@{DOMAIN}"
CONTACT = f"sip:alice@{HOST}:{CLIENT_PORT}"

s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind((HOST, CLIENT_PORT))
s.settimeout(4)


def show(raw):
    """打印一条 SIP 消息的关键行（跳过 SDP）。"""
    for line in raw.decode().split("\r\n"):
        if line and not line.startswith(("v=", "o=", "s=", "c=", "t=", "m=", "a=")):
            print("  " + line)


# 1. REGISTER —— 注意：Request-URI 是「域」本身，不是 user@域；AoR 在 To 里
register = (
    f"REGISTER sip:{DOMAIN} SIP/2.0\r\n"
    f"Via: SIP/2.0/UDP {HOST}:{CLIENT_PORT};branch=z9hG4bK-reg1\r\n"
    f"From: <sip:{AOR}>;tag=reg1\r\n"
    f"To: <sip:{AOR}>\r\n"
    f"Call-ID: reg-1@127.0.0.1\r\n"
    f"CSeq: 1 REGISTER\r\n"
    f"Contact: <{CONTACT}>\r\n"
    "Max-Forwards: 70\r\n"
    "Expires: 300\r\n"
    "Content-Length: 0\r\n"
    "\r\n"
)
print(f"[发送] REGISTER  {AOR}\n       Contact = {CONTACT}\n")
s.sendto(register.encode(), (HOST, PORT))

# 收 200（注册成功的最终应答）
while True:
    data, _ = s.recvfrom(65535)
    raw = data.decode()
    if raw.startswith("SIP/2.0 200"):
        print("[收到] 200 OK —— 注册成功，Kamailio 已存下这个绑定\n")
        show(raw)
        break
    show(raw)

print()

# 2. INVITE bob → alice（发给同一个域，Kamailio 会 lookup 到 alice 的注册 contact）
invite = (
    f"INVITE sip:{AOR} SIP/2.0\r\n"
    f"Via: SIP/2.0/UDP {HOST}:{CLIENT_PORT};branch=z9hG4bK-bob-inv1\r\n"
    f"From: <sip:bob@{DOMAIN}>;tag=bob1\r\n"
    f"To: <sip:{AOR}>\r\n"
    f"Call-ID: bob-to-alice@127.0.0.1\r\n"
    f"CSeq: 1 INVITE\r\n"
    f"Contact: <sip:bob@{HOST}:{CLIENT_PORT}>\r\n"
    "Max-Forwards: 70\r\n"
    "Content-Length: 0\r\n"
    "\r\n"
)
print(f"[发送] INVITE  bob → {AOR}\n")
s.sendto(invite.encode(), (HOST, PORT))

# 3. 收被 lookup 路由回来的 INVITE（注意 Request-URI 已被改写成 contact）
while True:
    data, _ = s.recvfrom(65535)
    raw = data.decode()
    if raw.startswith("INVITE"):
        print("[收到] INVITE 回到我们自己的 socket（5090）！")
        print("       —— 若没注册，它会发去 FreeSWITCH；现在 Kamailio 按注册的 contact 送回了 alice\n")
        show(raw)
        break
    show(raw)

print("\n=== 注册路由验证成功：lookup() 按注册的 contact 路由了 INVITE ===")
