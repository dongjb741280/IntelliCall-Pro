"""Single-turn model diagnostics, independent of ESL and live calls."""
import asyncio
import base64
import binascii
import io
import os
import secrets
import wave
from functools import lru_cache

from aiohttp import web


def read_audio(value):
    try:
        with wave.open(io.BytesIO(base64.b64decode(value, validate=True))) as wav:
            if (wav.getnchannels(), wav.getframerate(), wav.getsampwidth()) != (1, 16000, 2):
                raise ValueError
            frames = wav.getnframes()
            pcm = wav.readframes(320001)
            if not 0 < frames <= 320000 or len(pcm) != frames * 2:
                raise ValueError
            return pcm
    except (wave.Error, EOFError, ValueError, binascii.Error):
        raise web.HTTPBadRequest() from None


def write_audio(pcm):
    if not pcm or len(pcm) % 2 or len(pcm) > 32000 * 60:
        raise ValueError("Invalid synthesis output")
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", ""))
        wav.writeframes(pcm)
    return base64.b64encode(output.getvalue()).decode()


@lru_cache(maxsize=2)
def speech(kind):
    from .speech_clients import build_asr, build_tts
    return build_asr() if kind == "asr" else build_tts()


async def infer(kind, value):
    if kind == "chat":
        from .adapters import ChatAnthropic, _text_of
        from .pii import redact
        chat = ChatAnthropic(model=os.getenv("INTELLICALL_LLM_MODEL", "claude-opus-4-7-cc"),
                             max_tokens=256, timeout=50, max_retries=0)
        return redact(_text_of((await chat.ainvoke(redact(value))).content))

    def run():
        if kind == "tts":
            return speech(kind).synthesize(value)
        from .asr_funasr import pcm_to_float32
        from .pii import redact
        return redact(speech(kind).transcribe(pcm_to_float32(value)))
    return await asyncio.to_thread(run)


def create_app(token, backend=infer):
    if not token.strip():
        raise ValueError("Missing INTELLICALL_TOKEN")
    busy = set()

    async def debug(request):
        if not secrets.compare_digest(request.headers.get("Authorization", "").encode(),
                                      ("Bearer " + token).encode()):
            raise web.HTTPUnauthorized()
        kind = request.match_info["kind"]
        try:
            data = await request.json()
        except ValueError:
            raise web.HTTPBadRequest() from None
        audio = kind == "asr"
        value = data.get("audio" if audio else "text") if isinstance(data, dict) else None
        if not isinstance(value, str) or not value.strip() or (not audio and len(value) > 500):
            raise web.HTTPBadRequest()
        if audio:
            value = read_audio(value)
        if kind in busy:
            raise web.HTTPTooManyRequests()
        busy.add(kind)
        try:
            result = await backend(kind, value)
            payload = {"audio": write_audio(result)} if kind == "tts" else {"text": result}
            return web.json_response(payload, headers={"Cache-Control": "no-store"})
        except Exception:
            raise web.HTTPServiceUnavailable() from None
        finally:
            busy.discard(kind)

    app = web.Application(client_max_size=920000)
    app.router.add_post("/v1/{kind:asr|tts|chat}", debug)
    return app


if __name__ == "__main__":
    from .config import load_dotenv
    load_dotenv()
    web.run_app(create_app(os.environ["INTELLICALL_TOKEN"]),
                host=os.getenv("INTELLICALL_BIND", "127.0.0.1"), port=8088, access_log=None)
