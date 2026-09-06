#!/usr/bin/env python3
"""第 7 课配套：完整呼叫——INVITE → 200 → ACK → BYE → 200。

用法：python3 send-call.py [号码]
号码默认 9196（FreeSWITCH echo，立刻 200）；也可用 81000（需 user 在线才接）。

对比 send-invite.py：那只是「一个事务」。这个脚本走完整「对话」（dialog）：
  1. 发 INVITE（带 SDP offer）
  2. 收 200 OK（FreeSWITCH 的 SDP answer）
  3. 发 ACK —— 新事务、新 Via branch，但 CSeq 仍是 1
  4. 发 BYE  —— 新事务，CSeq 变成 2，按 Route 集回经 Kamailio
  5. 收 200 OK（BYE 的应答），对话结束

依赖：Kamailio 跑 dispatch.cfg（带 loose_route 的 in-dialog 处理 + record_route）。
"""
import socket, sys, time

HOST = "127.0.0.1"         # Kamailio 监听地址（一切消息都先发给它）
DOMAIN = "192.168.1.4"     # FreeSWITCH 的域
PORT = 5060                # Kamailio 监听端口
CLIENT_PORT = 5090

target = sys.argv[1] if len(sys.argv) > 1 else "9196"
call_id = "call-1@127.0.0.1"
from_tag = "alice-tag"
branch_inv = "z9hG4bK-inv1"
branch_ack = "z9hG4bK-ack1"
branch_bye = "z9hG4bK-bye1"

sdp_offer = (
    "v=0\r\n"
    "o=alice 2890844526 2890844526 IN IP4 127.0.0.1\r\n"
    "s=-\r\n"
    "c=IN IP4 127.0.0.1\r\n"
    "t=0 0\r\n"
    "m=audio 40000 RTP/AVP 0 8\r\n"
    "a=rtpmap:0 PCMU/8000\r\n"
    "a=rtpmap:8 PCMA/8000\r\n"
)


def invite():
    return (
        f"INVITE sip:{target}@{DOMAIN} SIP/2.0\r\n"
        f"Via: SIP/2.0/UDP {HOST}:{CLIENT_PORT};branch={branch_inv}\r\n"
        f"From: <sip:alice@{DOMAIN}>;tag={from_tag}\r\n"
        f"To: <sip:{target}@{DOMAIN}>\r\n"
        f"Call-ID: {call_id}\r\n"
        f"CSeq: 1 INVITE\r\n"
        f"Contact: <sip:alice@{HOST}:{CLIENT_PORT}>\r\n"
        "Max-Forwards: 70\r\n"
        "Content-Type: application/sdp\r\n"
        f"Content-Length: {len(sdp_offer)}\r\n"
        "\r\n" + sdp_offer
    )


def parse_headers(raw):
    """把原始 SIP 消息拆成 (状态行, {头名: 值列表})。"""
    head, _, _ = raw.partition("\r\n\r\n")
    lines = head.split("\r\n")
    status = lines[0]
    headers = {}
    for line in lines[1:]:
        if ":" in line:
            name, _, value = line.partition(":")
            headers.setdefault(name.strip().lower(), []).append(value.strip())
    return status, headers


def recv_until(sock, want_cseq):
    """读响应，直到收到匹配指定 CSeq 的 2xx 最终应答。返回 (status, headers, raw)。"""
    while True:
        data, _ = sock.recvfrom(65535)
        raw = data.decode()
        status, headers = parse_headers(raw)
        cseq = headers.get("cseq", [""])[0]
        print(f"[收到] {status}   (CSeq: {cseq})")
        # 1xx（100/180）是临时应答，CSeq 跟最终 200 一样，必须靠 2xx 区分
        if status.startswith("SIP/2.0 2") and want_cseq in cseq:
            return status, headers, raw


s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind((HOST, CLIENT_PORT))
s.settimeout(4)

print(f"=== 完整呼叫 sip:{target}@{DOMAIN}（经 Kamailio → FreeSWITCH）===\n")

# 1. INVITE（一个新事务，CSeq 1）
print("[发送] INVITE  (CSeq: 1 INVITE)")
s.sendto(invite().encode(), (HOST, PORT))

# 2. 收 200（FreeSWITCH 应答，同时给了 To-tag 和 SDP answer）
status, h200, raw200 = recv_until(s, "1 INVITE")
print(f"  通话建立！To-tag = {h200.get('to', [''])[0]}\n")

# 从 200 里取 in-dialog 请求要用的三样东西
to_header = h200["to"][0]
to_tag = to_header.split("tag=")[-1].split(";")[0].split(">")[0]
record_routes = h200.get("record-route", [])            # 正序
routes = list(reversed(record_routes))                  # Route 集 = 反序
contact = h200["contact"][0].strip("<>").split(";")[0]  # 远端 Contact（后续 Request-URI）

print("  对话三要素（唯一标识一个 dialog）：")
print(f"    Call-ID   = {call_id}")
print(f"    From-tag  = {from_tag}")
print(f"    To-tag    = {to_tag}")
print(f"  Route 集（来自 200 的 Record-Route，反序）：{routes or '(无，直连)'}")
print(f"  远端 Contact（后续 Request-URI）= {contact}\n")

route_lines = "".join(f"Route: {r}\r\n" for r in routes)   # Record-Route 值已含 <>，直接原样放进 Route

# 3. ACK —— 确认 200。注意：ACK 到 2xx 是「新事务」，用新 branch，但 CSeq 仍是 1
ack = (
    f"ACK sip:{contact} SIP/2.0\r\n"
    f"Via: SIP/2.0/UDP {HOST}:{CLIENT_PORT};branch={branch_ack}\r\n"
    f"{route_lines}"
    f"From: <sip:alice@{DOMAIN}>;tag={from_tag}\r\n"
    f"To: <sip:{target}@{DOMAIN}>;tag={to_tag}\r\n"
    f"Call-ID: {call_id}\r\n"
    f"CSeq: 1 ACK\r\n"
    "Max-Forwards: 70\r\n"
    "Content-Length: 0\r\n"
    "\r\n"
)
print("[发送] ACK  (CSeq: 1 ACK，新 branch，带 Route 集回经 Kamailio)")
s.sendto(ack.encode(), (HOST, PORT))
time.sleep(0.5)   # 给 FreeSWITCH 处理 ACK 的时间，再挂断

# 4. BYE —— 挂断。CSeq 递增到 2，仍按 Route 集走
bye = (
    f"BYE sip:{contact} SIP/2.0\r\n"
    f"Via: SIP/2.0/UDP {HOST}:{CLIENT_PORT};branch={branch_bye}\r\n"
    f"{route_lines}"
    f"From: <sip:alice@{DOMAIN}>;tag={from_tag}\r\n"
    f"To: <sip:{target}@{DOMAIN}>;tag={to_tag}\r\n"
    f"Call-ID: {call_id}\r\n"
    f"CSeq: 2 BYE\r\n"
    "Max-Forwards: 70\r\n"
    "Content-Length: 0\r\n"
    "\r\n"
)
print("[发送] BYE  (CSeq: 2 BYE，对话结束)")
s.sendto(bye.encode(), (HOST, PORT))

# 5. 收 BYE 的 200
status, _, _ = recv_until(s, "2 BYE")
print("\n=== 通话完整生命周期结束 ===")
