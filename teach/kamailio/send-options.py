#!/usr/bin/env python3
"""第 2 课配套：向 Kamailio 发一个 OPTIONS 请求并打印响应。

用法：python3 send-options.py
注意：必须 bind 到 Via 头里写的端口（5090），因为 SIP 响应沿 Via 反向路由，
      Kamailio 会把 200 OK 发回 Via 里的地址端口，而不是包的源地址。
"""
import socket

HOST = "127.0.0.1"
PORT = 5060          # Kamailio 监听端口
CLIENT_PORT = 5090   # 本脚本监听端口（必须与 Via 头一致）

msg = (
    f"OPTIONS sip:1001@{HOST} SIP/2.0\r\n"
    f"Via: SIP/2.0/UDP {HOST}:{CLIENT_PORT};branch=z9hG4bK-test\r\n"
    f"From: <sip:alice@{HOST}>;tag=test1\r\n"
    f"To: <sip:1001@{HOST}>\r\n"
    "Call-ID: test-12345@127.0.0.1\r\n"
    "CSeq: 1 OPTIONS\r\n"
    "Max-Forwards: 70\r\n"
    "Content-Length: 0\r\n\r\n"
)

s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind((HOST, CLIENT_PORT))   # 关键：让响应能按 Via 回来
s.settimeout(2)

s.sendto(msg.encode(), (HOST, PORT))
print("=== 已发送 OPTIONS，等待响应 ===")

try:
    data, addr = s.recvfrom(65535)
    print(data.decode())
except socket.timeout:
    print("超时：未收到响应（检查 Kamailio 是否在跑、端口是否对）")
