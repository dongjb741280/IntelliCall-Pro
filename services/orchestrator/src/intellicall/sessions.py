"""Authenticated AI call sessions and one-time earshot media tickets."""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import secrets
import time
import uuid
from functools import lru_cache
from dataclasses import dataclass, field

import numpy as np
from aiohttp import ClientSession, web
import logging

_FRAME_BYTES = 3200
_MAX_UTTERANCE = 8 * 16000 * 2
logger = logging.getLogger(__name__)
_WARM_TASK = web.AppKey("speech_warmup_task", asyncio.Task)


def _rms(pcm: bytes) -> float:
    values = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    return float(np.sqrt(np.mean(values * values))) if values.size else 0.0


@dataclass
class Session:
    id: str
    ticket: str
    company_id: str
    call_id: str
    device_id: str
    attempt_id: str
    bot_id: str
    name: str
    version: int
    digest: str
    prompt: str
    greeting: str
    allowed_actions: set[str]
    state: str = "WAIT_MEDIA"
    created: float = field(default_factory=time.monotonic)
    ws: web.WebSocketResponse | None = None
    events: list[dict] = field(default_factory=list)
    history: list[dict] = field(default_factory=list)


class SessionManager:
    media_timeout_seconds = 15

    def __init__(self, media_base: str, respond=None, on_event=None, synthesize=None,
                 capacity: int = 32):
        self.media_base = media_base.rstrip("/")
        self.respond = respond or self._respond
        self.on_event = on_event
        self.synthesize = synthesize or self._synthesize
        self.capacity = capacity
        self.sessions: dict[str, Session] = {}
        self.tickets: dict[str, str] = {}
        self.locks: dict[str, asyncio.Lock] = {}
        self.inference = asyncio.Semaphore(4)
        self.event_tasks: dict[str, asyncio.Task] = {}
        self.speech_ready = respond is not None and synthesize is not None

    @property
    def sessions_ready(self) -> bool:
        return self.speech_ready and bool(self.media_base) and self.on_event is not None

    async def warm_speech_models(self):
        while not self.speech_ready:
            try:
                await asyncio.to_thread(_tts)
                await asyncio.to_thread(_asr)
                self.speech_ready = True
                logger.info("AI session speech models are ready")
            except Exception as error:
                logger.warning("AI session speech model warmup failed: %s",
                               type(error).__name__)
                await asyncio.sleep(30)

    @staticmethod
    def _synthesize(text):
        return _tts().synthesize(text)

    def expire_later(self, session: Session):
        async def expire():
            await asyncio.sleep(self.media_timeout_seconds)
            current = self.sessions.get(session.id)
            if current is session and current.state == "WAIT_MEDIA":
                await self.remove(session.id, "media_timeout")
        asyncio.create_task(expire())

    @staticmethod
    async def _respond(session: Session, pcm: bytes):
        from .adapters import VoiceLLM
        from .asr_funasr import pcm_to_float32
        from .pii import redact
        transcript = await asyncio.to_thread(_asr().transcribe, pcm_to_float32(pcm))
        transcript = redact(transcript)
        if not transcript:
            return "", "", "answer"
        llm = VoiceLLM(system_prompt=session.prompt, allowed_actions=session.allowed_actions)
        state = {"transcript": transcript, "history": list(session.history)}
        reply, action = await llm.generate(state)
        reply = redact(reply)
        if action == "answer" and reply:
            speech = await asyncio.to_thread(_tts().synthesize, reply)
            return transcript, reply, speech
        return transcript, reply, action

    def create(self, data: object) -> Session:
        if not isinstance(data, dict):
            raise web.HTTPBadRequest()
        required = ("companyId", "callId", "deviceId", "attemptId", "botId", "name",
                    "version", "digest", "prompt", "greeting")
        if any(k not in data for k in required):
            raise web.HTTPBadRequest()
        if any(not isinstance(data[k], str) or not data[k].strip() for k in required if k not in ("version",)):
            raise web.HTTPBadRequest()
        if not isinstance(data["version"], int) or data["version"] < 1:
            raise web.HTTPBadRequest()
        if len(data["name"]) > 80 or len(data["prompt"]) > 2000 or len(data["greeting"]) > 300:
            raise web.HTTPBadRequest()
        canonical = "\n".join((data["botId"], str(data["version"]), data["name"],
                               data["greeting"], data["prompt"])).encode("utf-8")
        expected = "sha256:" + hashlib.sha256(canonical).hexdigest()
        if not secrets.compare_digest(data["digest"], expected):
            raise web.HTTPBadRequest(text="snapshot digest mismatch")
        actions = data.get("allowedActions", ["transfer", "end"])
        if not isinstance(actions, list) or not set(actions) <= {"transfer", "end"}:
            raise web.HTTPBadRequest()
        # Voxai may supply a 16-digit origination_uuid, including leading zeros.
        if not re.fullmatch(r"[0-9]{16}", data["deviceId"]):
            try:
                uuid.UUID(data["deviceId"])
            except ValueError:
                raise web.HTTPBadRequest() from None
        if any(s.attempt_id == data["attemptId"] for s in self.sessions.values()):
            raise web.HTTPConflict(text="attempt already exists")
        if len(self.sessions) >= self.capacity:
            raise web.HTTPTooManyRequests()
        sid, ticket = uuid.uuid4().hex, secrets.token_urlsafe(32)
        session = Session(sid, ticket, *(data[k] for k in
                          ("companyId", "callId", "deviceId", "attemptId", "botId", "name")),
                          data["version"], data["digest"], data["prompt"], data["greeting"], set(actions))
        self.sessions[sid] = session
        self.tickets[ticket] = sid
        self.locks[sid] = asyncio.Lock()
        self.expire_later(session)
        return session

    async def remove(self, sid: str, reason: str = "closed"):
        session = self.sessions.pop(sid, None)
        self.locks.pop(sid, None)
        if not session:
            return
        session.state = "CLOSED"
        self.tickets.pop(session.ticket, None)
        if session.ws and not session.ws.closed:
            await session.ws.close()
        await self.emit(session, "session.closed", {"reason": reason})

    async def emit(self, session: Session, kind: str, data: dict):
        event = {"sessionId": session.id, "eventId": uuid.uuid4().hex,
                 "seq": len(session.events) + 1, "type": kind, "data": data}
        session.events.append(event)
        session.events[:] = session.events[-64:]
        if self.on_event:
            try:
                await self.on_event(event)
            except Exception:
                if kind in {"transfer.requested", "end.requested", "session.failed",
                            "media.disconnected", "session.closed"}:
                    if kind.endswith(".requested"):
                        session.state = "ACTION_PENDING"
                    self.event_tasks[event["eventId"]] = asyncio.create_task(self.retry_event(event))

    async def retry_event(self, event: dict):
        try:
            for delay in (1, 2, 4, 8):
                await asyncio.sleep(delay)
                try:
                    await self.on_event(event)
                    return
                except Exception:
                    continue
        finally:
            self.event_tasks.pop(event["eventId"], None)

    async def media(self, request: web.Request):
        ticket = request.match_info["ticket"]
        sid = self.tickets.pop(ticket, None)
        session = self.sessions.get(sid or "")
        if not session or session.state != "WAIT_MEDIA" or time.monotonic() - session.created >= self.media_timeout_seconds:
            raise web.HTTPForbidden()
        ws = web.WebSocketResponse(protocols=("earshot",), heartbeat=10, max_msg_size=8192)
        await ws.prepare(request)
        if self.sessions.get(sid) is not session:
            await ws.close()
            return ws
        session.ws = ws
        session.state = "ACTIVE"
        await self.emit(session, "media.ready", {})
        try:
            started = time.monotonic()
            async with self.inference:
                greeting = await self.await_with_media_keepalive(
                    ws, asyncio.to_thread(self.synthesize, session.greeting))
            logger.info("AI greeting synthesized session=%s ms=%d bytes=%d", sid,
                        int((time.monotonic() - started) * 1000), len(greeting))
            await self.send_audio(ws, greeting)
            await self.emit(session, "greeting.played", {})
            audio = bytearray()
            speech_seen = False
            last_speech = time.monotonic()
            while not ws.closed:
                try:
                    msg = await ws.receive(timeout=0.1)
                except asyncio.TimeoutError:
                    msg = None
                if msg and msg.type == web.WSMsgType.BINARY:
                    chunk = msg.data
                    if len(chunk) % 2:
                        await ws.close(code=1003, message=b"invalid l16 pcm")
                        break
                    audio.extend(chunk)
                    if _rms(chunk) > 500:
                        last_speech = time.monotonic()
                        speech_seen = True
                    if len(audio) >= _MAX_UTTERANCE:
                        last_speech = 0
                elif msg and msg.type in (web.WSMsgType.CLOSE, web.WSMsgType.CLOSED, web.WSMsgType.ERROR):
                    break
                now = time.monotonic()
                if audio and (not last_speech or now - last_speech >= 0.8 or len(audio) >= _MAX_UTTERANCE):
                    utterance = bytes(audio)
                    audio.clear()
                    last_speech = now
                    voiced = speech_seen
                    speech_seen = False
                    if not voiced or len(utterance) < _FRAME_BYTES:
                        continue
                    async with self.inference:
                        async with self.locks[session.id]:
                            result = await self.await_with_media_keepalive(
                                ws, self.respond(session, utterance))
                    transcript, reply, output = result
                    if transcript:
                        session.history.append({"role": "user", "content": transcript})
                        await self.emit(session, "turn.completed", {"turnId": len(session.history), "transcript": transcript,
                                                                   "reply": reply})
                    if output == "transfer" and "transfer" in session.allowed_actions:
                        session.state = "ACTION_PENDING"
                        await ws.close()
                        await self.emit(session, "transfer.requested", {"reason": "customer_request"})
                        break
                    if output == "hangup" and "end" in session.allowed_actions:
                        session.state = "ACTION_PENDING"
                        await ws.close()
                        await self.emit(session, "end.requested", {"reason": "customer_request"})
                        break
                    if isinstance(output, bytes) and output:
                        await self.send_audio(ws, output)
                        if reply:
                            session.history.append({"role": "assistant", "content": reply})
            return ws
        except Exception as error:
            session.state = "FAILED"
            logger.error("AI media failed session:%s errorType:%s", sid, type(error).__name__)
            await self.emit(session, "session.failed", {"reason": "media_or_model_error"})
            return ws
        finally:
            if session.state == "ACTIVE":
                session.state = "FAILED"
                await self.emit(session, "media.disconnected", {"reason": "transport_closed"})
            session.ws = None
            self.tickets.pop(ticket, None)

    async def await_with_media_keepalive(self, ws, operation):
        """Keep mod_earshot's inbound-media liveness check alive during slow inference."""
        task = asyncio.ensure_future(operation)
        try:
            while not task.done():
                done, _ = await asyncio.wait({task}, timeout=5)
                if not done:
                    if ws.closed:
                        raise ConnectionError("media websocket closed during inference")
                    # 100 ms of signed 16-bit silence at 16 kHz.
                    await ws.send_bytes(bytes(_FRAME_BYTES))
            return await task
        finally:
            if not task.done():
                task.cancel()

    async def send_audio(self, ws, pcm):
        for offset in range(0, len(pcm), _FRAME_BYTES):
            if ws.closed:
                return
            await ws.send_bytes(pcm[offset:offset + _FRAME_BYTES])

    async def end(self, request):
        sid = request.match_info["sid"]
        await self.remove(sid)
        return web.Response(status=204)


async def post_event(url, token, event):
    from aiohttp import ClientTimeout
    timeout = ClientTimeout(total=10)
    async with ClientSession(timeout=timeout) as client:
        response = await client.post(url, json=event, headers={"Authorization": "Bearer " + token})
        response.raise_for_status()


@lru_cache(maxsize=1)
def _asr():
    from .speech_clients import build_asr
    return build_asr()


@lru_cache(maxsize=1)
def _tts():
    from .speech_clients import build_tts
    return build_tts()


def install_routes(app: web.Application, manager: SessionManager):
    async def create(request):
        if not manager.sessions_ready:
            raise web.HTTPServiceUnavailable(text="AI sessions are not ready")
        try:
            data = await request.json()
        except (ValueError, json.JSONDecodeError):
            raise web.HTTPBadRequest() from None
        session = manager.create(data)
        ticket = session.ticket
        base = manager.media_base
        if not base or not base.startswith(("ws://", "wss://")):
            await manager.remove(session.id)
            raise web.HTTPServiceUnavailable()
        return web.json_response({"sessionId": session.id, "state": session.state, "mediaUrl": f"{base}/m/{ticket}",
                                  "expiresInSeconds": manager.media_timeout_seconds}, status=201,
                                 headers={"Cache-Control": "no-store"})

    async def get(request):
        session = manager.sessions.get(request.match_info["sid"])
        if not session:
            raise web.HTTPNotFound()
        return web.json_response({"sessionId": session.id, "state": session.state, "events": session.events},
                                 headers={"Cache-Control": "no-store"})

    app.router.add_post("/v1/sessions", create)
    app.router.add_get("/v1/sessions/{sid}", get)
    app.router.add_delete("/v1/sessions/{sid}", manager.end)
    app.router.add_get("/m/{ticket}", manager.media)

    async def start_warmup(app):
        if manager.media_base and manager.on_event and not manager.speech_ready:
            app[_WARM_TASK] = asyncio.create_task(manager.warm_speech_models())

    async def stop_warmup(app):
        task = app.get(_WARM_TASK)
        if task:
            task.cancel()

    app.on_startup.append(start_warmup)
    app.on_cleanup.append(stop_warmup)
