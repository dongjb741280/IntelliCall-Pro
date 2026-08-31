#!/usr/bin/env python
"""FunASR 转写服务（参考实现）：把进程内 FunASR 暴露为 HTTP。

多副本：起多个进程、各配不同 --port，编排层用 INTELLICALL_ASR_URLS 指过来。
协议：POST /transcribe，body = float32 小端 mono 16k 采样，返回 {"text": "..."}。

运行（需已 uv sync）：
    services/orchestrator/.venv/bin/python scripts/asr_server.py --port 8001
"""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np

from intellicall.asr_funasr import FunASR


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8001)
    ap.add_argument("--model", default="paraformer-zh")
    ap.add_argument("--device", default="cpu")
    args = ap.parse_args()

    asr = FunASR(model=args.model, device=args.device)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path != "/transcribe":
                self.send_error(404)
                return
            data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            samples = np.frombuffer(data, dtype=np.float32)
            text = asr.transcribe(samples)
            body = json.dumps({"text": text}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    print(f"[asr-server] FunASR({args.model}) 监听 :{args.port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
