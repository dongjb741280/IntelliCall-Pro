#!/usr/bin/env python3
"""第 5 课配套：发一个带 SDP 的 INVITE，打印响应里的关键头。

用法：python3 send-invite.py [号码]
号码示例：81000（FreeSWITCH intercom 自动接听扩展：拨 8+分机 1000~1019）。
注意：internal profile 默认 auth-calls=true，未鉴权时拨任何号码都会先被 407 挡下。
"""
import socket, sys

HOST = "127.0.0.1"         # Kamailio 监听地址（发送目标）
DOMAIN = "192.168.1.4"     # FreeSWITCH 的域（SIP URI 域部分，须匹配 FreeSWITCH domains ACL）
PORT = 5060          # Kamailio 监听端口
CLIENT_PORT = 5090

target = sys.argv[1] if len(sys.argv) > 1 else "81000"

sdp = (
    "v=0\r\n"
    "o=alice 2890844526 2890844526 IN IP4 127.0.0.1\r\n"
    "s=-\r\n"
    "c=IN IP4 127.0.0.1\r\n"
    "t=0 0\r\n"
    "m=audio 40000 RTP/AVP 0 8\r\n"
    "a=rtpmap:0 PCMU/8000\r\n"
    "a=rtpmap:8 PCMA/8000\r\n"
)

invite = (
    f"INVITE sip:{target}@{DOMAIN} SIP/2.0\r\n"
    f"Via: SIP/2.0/UDP {HOST}:{CLIENT_PORT};branch=z9hG4bK-inv1\r\n"
    f"From: <sip:alice@{DOMAIN}>;tag=inv1\r\n"
    f"To: <sip:{target}@{DOMAIN}>\r\n"
    "Call-ID: inv-1@127.0.0.1\r\n"
    "CSeq: 1 INVITE\r\n"
    f"Contact: <sip:alice@{HOST}:{CLIENT_PORT}>\r\n"
    "Max-Forwards: 70\r\n"
    "Content-Type: application/sdp\r\n"
    f"Content-Length: {len(sdp)}\r\n"
    "\r\n" + sdp
)

s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind((HOST, CLIENT_PORT))
s.settimeout(4)

print(f"=== 已发 INVITE sip:{target}@{DOMAIN}（经 Kamailio → FreeSWITCH）===\n")
s.sendto(invite.encode(), (HOST, PORT))

# 收前 3 个响应，打印关键头
KEY = ("SIP/2.0", "Record-Route", "Route", "Contact", "User-Agent",
       "Server", "WWW-Authenticate", "Allow")
received = 0
while received < 3:
    try:
        data, _ = s.recvfrom(65535)
    except socket.timeout:
        print("（等待响应超时）")
        break
    received += 1
    lines = data.decode().split("\r\n")
    print(f"--- 响应 {received} ---")
    for line in lines:
        if line.startswith(KEY):
            print("  " + line)
    print()
    if lines[0].startswith("SIP/2.0 200"):
        break
