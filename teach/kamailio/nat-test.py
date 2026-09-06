#!/usr/bin/env python3
"""第 10 课配套：模拟 NAT 客户端，演示 rport / received。

NAT 的核心症状：客户端在 Via/Contact 里写的是私网 IP（这里用 10.0.0.5 假装），
但包实际从另一个地址发出来（这里是 127.0.0.1:5090）。服务器若照 Via 里写的
地址回包，就回到一个根本不存在的地方，客户端「石沉大海」。

用法：python3 nat-test.py
  - 跑在「无 NAT 处理」的配置（如 minimal.cfg）下 → 超时，收不到响应
  - 跑在 nat.cfg（nathelper 的 force_rport + add_rcv_param）下 → 收到 200，
    且 Via 被补上了 received=<真实源> / rport=<真实源端口>
"""
import socket

HOST = "127.0.0.1"          # Kamailio 监听地址
PORT = 5060                 # Kamailio 监听端口
CLIENT_PORT = 5090          # 我们实际发包的源端口
FAKE_PRIVATE = "10.0.0.5"   # 假装是「客户端在 NAT 后面的私网 IP」
FAKE_PORT = 5099            # 假装是「客户端在 Via 里写的端口」

# OPTIONS：Via 和 Contact 都写「假私网 IP」，但实际从 127.0.0.1:5090 发出
msg = (
    f"OPTIONS sip:{HOST}:{PORT} SIP/2.0\r\n"
    f"Via: SIP/2.0/UDP {FAKE_PRIVATE}:{FAKE_PORT};branch=z9hG4bK-nat1\r\n"
    f"From: <sip:alice@{FAKE_PRIVATE}>;tag=nat1\r\n"
    f"To: <sip:kamailio@{HOST}>\r\n"
    f"Call-ID: nat-test@127.0.0.1\r\n"
    f"CSeq: 1 OPTIONS\r\n"
    f"Contact: <sip:alice@{FAKE_PRIVATE}:{FAKE_PORT}>\r\n"
    "Max-Forwards: 70\r\n"
    "Content-Length: 0\r\n"
    "\r\n"
)

s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind((HOST, CLIENT_PORT))
s.settimeout(3)

print(f"Via/Contact 里写的是 {FAKE_PRIVATE}:{FAKE_PORT}（假装私网）")
print(f"但包实际从 {HOST}:{CLIENT_PORT} 发出\n")
s.sendto(msg.encode(), (HOST, PORT))

try:
    data, _ = s.recvfrom(65535)
    print("[收到响应！] —— 服务器把响应发回了真实源地址，而不是 Via 里的假地址\n")
    for line in data.decode().split("\r\n"):
        if line.startswith(("SIP/2.0", "Via", "Contact")):
            print("  " + line)
except socket.timeout:
    print("（超时，收不到响应）")
    print("原因：服务器照 Via 里的 10.0.0.5:5099 回包，回到一个不存在的地方。")
    print("这正是不做 NAT 处理时的症状——客户端石沉大海。")
