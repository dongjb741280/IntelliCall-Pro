"""Standalone P0 loopback. No ESL, model loading or recording."""
import asyncio
import os
import secrets
from aiohttp import web, WSMsgType


def create_app(token, media_base, ttl=15, max_duration=60):
    if not token or not media_base.startswith(("ws://", "wss://")):
        raise ValueError("Set probe token and media base")
    sessions = {}
    tickets = {}

    def authorize(request):
        if not secrets.compare_digest(request.headers.get("Authorization", "").encode(),
                                      ("Bearer " + token).encode()):
            raise web.HTTPUnauthorized()

    async def remove(sid):
        entry = sessions.pop(sid, None)
        if entry:
            tickets.pop(entry["ticket"], None)
            entry["timer"].cancel()
            if entry.get("ws") is not None:
                await entry["ws"].close()

    def expiry(sid, seconds):
        loop = asyncio.get_running_loop()
        return loop.call_later(seconds, lambda: loop.create_task(remove(sid)))

    async def create(request):
        authorize(request)
        if len(sessions) >= 8:
            raise web.HTTPTooManyRequests()
        sid = secrets.token_hex(16)
        ticket = secrets.token_urlsafe(32)
        tickets[ticket] = sid
        sessions[sid] = {"ticket": ticket, "timer": expiry(sid, ttl)}
        return web.json_response({"sessionId": sid, "expiresInSeconds": ttl,
                                  "mediaUrl": media_base.rstrip("/") + "/m/" + ticket},
                                 status=201, headers={"Cache-Control": "no-store"})

    async def stop(request):
        authorize(request)
        await remove(request.match_info["sid"])
        return web.Response(status=204)

    async def echo(request):
        ws = web.WebSocketResponse(protocols=("earshot",), max_msg_size=65536, heartbeat=10)
        if not ws.can_prepare(request).ok:
            raise web.HTTPBadRequest()
        sid = tickets.pop(request.match_info["ticket"], None)
        if not sid:
            raise web.HTTPForbidden()
        entry = sessions[sid]
        entry["timer"].cancel()
        entry.update(ws=ws, timer=expiry(sid, max_duration))
        try:
            await ws.prepare(request)
            async for msg in ws:
                if msg.type == WSMsgType.BINARY:
                    if len(msg.data) % 2:
                        await ws.close(code=1003)
                        break
                    for offset in range(0, len(msg.data), 3200):
                        await ws.send_bytes(msg.data[offset:offset + 3200])
        finally:
            await remove(sid)
        return ws

    async def shutdown(app):
        for sid in list(sessions):
            await remove(sid)

    app = web.Application()
    app.router.add_post("/probe/sessions", create)
    app.router.add_delete("/probe/sessions/{sid}", stop)
    app.router.add_get("/m/{ticket}", echo)
    app.on_shutdown.append(shutdown)
    return app


if __name__ == "__main__":
    web.run_app(create_app(os.environ["PROBE_TOKEN"], os.environ["PROBE_MEDIA_BASE"]),
                host=os.getenv("PROBE_BIND", "127.0.0.1"), port=8087, access_log=None)
