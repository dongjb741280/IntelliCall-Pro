from __future__ import annotations

import asyncio
import json
from typing import Awaitable, Callable

import websockets
from websockets import WebSocketServerProtocol

# mod_earshot's `native` protocol clamps each inbound binary frame to
# SWITCH_RECOMMENDED_BUFFER_SIZE (8192 bytes), so a whole utterance sent as one
# frame is truncated to ~256 ms. Chunk to 100 ms of 16 kHz int16 L16.
_FRAME_BYTES = 3200


class MediaServer:
    """WebSocket server that mod_earshot (proto=native) connects to.

    mod_earshot streams L16 PCM upstream as binary frames and plays back any
    binary frames the server sends. The call_id is carried in the URL path
    (`ws://host:port/<call_id>`). A JSON metadata text frame (mod_audio_stream
    style) is accepted as a fallback.
    """

    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = 8087,
        on_audio: Callable[[str, bytes], Awaitable[None]] | None = None,
    ):
        self.host = host
        self.port = port
        self.on_audio = on_audio
        self._server: websockets.Server | None = None
        self._sockets: dict[str, WebSocketServerProtocol] = {}

    async def start(self) -> None:
        self._server = await websockets.serve(self._handler, self.host, self.port)

    async def _handler(self, ws: WebSocketServerProtocol) -> None:
        path = getattr(getattr(ws, "request", None), "path", "") or ""
        call_id = path.strip("/") or None
        if call_id:
            self._sockets[call_id] = ws
        try:
            async for message in ws:
                if isinstance(message, bytes):
                    if call_id and self.on_audio:
                        await self.on_audio(call_id, message)
                elif call_id is None:
                    # fallback: JSON metadata text frame (mod_audio_stream style)
                    try:
                        meta = json.loads(message)
                        call_id = meta.get("call_id") or meta.get("uuid")
                    except json.JSONDecodeError:
                        call_id = message.strip("/") or None
                    if call_id:
                        self._sockets[call_id] = ws
        finally:
            if call_id:
                self._sockets.pop(call_id, None)

    def get_socket(self, call_id: str) -> WebSocketServerProtocol | None:
        return self._sockets.get(call_id)

    async def send_audio(self, call_id: str, pcm: bytes) -> bool:
        ws = self._sockets.get(call_id)
        if ws is None:
            return False
        for i in range(0, len(pcm), _FRAME_BYTES):
            await ws.send(pcm[i : i + _FRAME_BYTES])  # binary echo = playback
        return True
