from __future__ import annotations

import json
import os
import urllib.request

import numpy as np

from .asr_funasr import FunASR
from .tts_cosyvoice import CosyVoice

_TIMEOUT = 60  # 秒（CPU TTS 单句可达 15-20s）


def _env_list(key: str) -> list[str]:
    return [u.strip() for u in os.environ.get(key, "").split(",") if u.strip()]


def build_asr():
    """无 INTELLICALL_ASR_URLS 时退回进程内 FunASR，否则多副本 HTTP 客户端。"""
    urls = _env_list("INTELLICALL_ASR_URLS")
    return AsrHttpClient(urls) if urls else FunASR()


def build_tts():
    """无 INTELLICALL_TTS_URLS 时退回进程内 CosyVoice，否则多副本 HTTP 客户端。"""
    urls = _env_list("INTELLICALL_TTS_URLS")
    return TtsHttpClient(urls) if urls else CosyVoice()


class _Replicas:
    """多副本轮询 + 失败换下一个（同步阻塞，由调用方放入线程）。"""

    def __init__(self, urls: list[str]):
        if not urls:
            raise ValueError("副本列表为空")
        self._urls = urls
        self._i = 0

    def call(self, path: str, data: bytes, content_type: str) -> bytes:
        last: Exception | None = None
        for _ in range(len(self._urls)):
            url = self._urls[self._i % len(self._urls)] + path
            self._i += 1
            try:
                req = urllib.request.Request(
                    url, data=data, headers={"Content-Type": content_type}
                )
                with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
                    return resp.read()
            except Exception as e:  # 换下一个副本
                last = e
        raise RuntimeError("所有副本均失败") from last


class AsrHttpClient:
    """远程 ASR：POST /transcribe，body=float32 小端 mono 16k，返回 {"text": ...}。"""

    def __init__(self, urls: list[str]):
        self._replicas = _Replicas(urls)

    def transcribe(self, samples: np.ndarray) -> str:
        data = np.ascontiguousarray(samples, dtype=np.float32).tobytes()
        body = self._replicas.call("/transcribe", data, "application/octet-stream")
        return json.loads(body.decode("utf-8")).get("text", "").strip()


class TtsHttpClient:
    """远程 TTS：POST /synthesize，body={"text": ...}，返回 16k int16 PCM 字节。"""

    def __init__(self, urls: list[str]):
        self._replicas = _Replicas(urls)

    def synthesize(self, text: str, target_sr: int = 16000) -> bytes:
        data = json.dumps({"text": text, "targetRate": target_sr}).encode("utf-8")
        return self._replicas.call("/synthesize", data, "application/json")
