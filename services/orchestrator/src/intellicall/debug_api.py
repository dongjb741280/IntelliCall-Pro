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


from .chat import build_chat, chat_model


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


async def infer(kind, value, prompt=None):
    if kind == "chat":
        from .adapters import _text_of
        from .pii import redact
        chat = build_chat(debug=True)
        messages = [("human", redact(value))]
        if prompt:
            messages.insert(0, ("system", prompt))
        return redact(_text_of((await chat.ainvoke(messages)).content))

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

    @web.middleware
    async def authenticate(request, handler):
        if not secrets.compare_digest(request.headers.get("Authorization", "").encode(),
                                      ("Bearer " + token).encode()):
            raise web.HTTPUnauthorized()
        return await handler(request)

    async def capabilities(request):
        models = {"chat": chat_model(), "asr": "FunASR / paraformer-zh", "tts": "CosyVoice2-0.5B"}
        for kind in ("asr", "tts"):
            urls = os.getenv(f"INTELLICALL_{kind.upper()}_URLS", "")
            if any(url.strip() for url in urls.split(",")):
                models[kind] = "HTTP"
        return web.json_response({
            "version": 1,
            "models": {kind: {"name": name, "busy": kind in busy}
                       for kind, name in models.items()}
        }, headers={"Cache-Control": "no-store"})

    async def debug(request):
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
        prompt = data.get("prompt")
        if prompt is not None and (kind != "chat" or not isinstance(prompt, str)
                                   or not prompt.strip() or len(prompt) > 2000):
            raise web.HTTPBadRequest()
        if kind in busy:
            raise web.HTTPTooManyRequests()
        busy.add(kind)
        try:
            result = await backend(kind, value, prompt) if prompt else await backend(kind, value)
            payload = {"audio": write_audio(result)} if kind == "tts" else {"text": result}
            return web.json_response(payload, headers={"Cache-Control": "no-store"})
        except Exception:
            raise web.HTTPServiceUnavailable() from None
        finally:
            busy.discard(kind)

    app = web.Application(client_max_size=920000, middlewares=[authenticate])
    app.router.add_get("/v1/capabilities", capabilities)
    app.router.add_post("/v1/{kind:asr|tts|chat}", debug)
    return app


if __name__ == "__main__":
    from .config import load_dotenv
    load_dotenv()
    web.run_app(create_app(os.environ["INTELLICALL_TOKEN"]),
                host=os.getenv("INTELLICALL_BIND", "127.0.0.1"), port=8088, access_log=None)
