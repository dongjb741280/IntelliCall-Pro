#!/usr/bin/env python
"""CosyVoice 合成服务（参考实现）：把进程内 CosyVoice 暴露为 HTTP。

多副本：起多个进程、各配不同 --port，编排层用 INTELLICALL_TTS_URLS 指过来。
协议：POST /synthesize，body = {"text": "..."}，返回 16k int16 PCM 字节。

运行（需已 uv sync）：
    services/orchestrator/.venv/bin/python scripts/tts_server.py --port 8002
"""
import argparse
import json
import threading
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from intellicall.tts_cosyvoice import CosyVoice


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8002)
    ap.add_argument(
        "--model-dir", default="third_party/pretrained_models/CosyVoice2-0.5B"
    )
    args = ap.parse_args()

    tts = CosyVoice(model_dir=args.model_dir)
    cache = OrderedDict()
    cache_lock = threading.Lock()
    cache_limit = 128

    def synthesize_cached(text, target_rate):
        key = (text, target_rate)
        with cache_lock:
            if key in cache:
                cache.move_to_end(key)
                return cache[key]
        pcm = tts.synthesize(text, target_rate)
        with cache_lock:
            cache[key] = pcm
            cache.move_to_end(key)
            while len(cache) > cache_limit:
                cache.popitem(last=False)
        return pcm

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path != "/synthesize":
                self.send_error(404)
                return
            data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            request = json.loads(data.decode("utf-8"))
            text = request.get("text", "")
            target_rate = int(request.get("targetRate", 16000))
            pcm = synthesize_cached(text, target_rate)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(pcm)))
            self.end_headers()
            self.wfile.write(pcm)

        def log_message(self, *args):
            pass

    print(f"[tts-server] CosyVoice 监听 :{args.port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
