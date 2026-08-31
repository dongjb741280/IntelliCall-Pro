from __future__ import annotations

import asyncio
from typing import AsyncIterator


class ESL:
    """Minimal inbound ESL client (FreeSWITCH Event Socket).

    Connects to FreeSWITCH's mod_event_socket (this install: port 8022),
    authenticates, subscribes to channel events, and runs API commands.
    """

    def __init__(self, host: str = "127.0.0.1", port: int = 8022, password: str = "ClueCon"):
        self.host = host
        self.port = port
        self.password = password
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None

    async def connect(self) -> None:
        self._reader, self._writer = await asyncio.open_connection(self.host, self.port)
        # FreeSWITCH greets with an auth/request frame on connect.
        await self._read_frame()
        self._writer.write(f"auth {self.password}\n\n".encode())
        await self._writer.drain()
        headers, _ = await self._read_frame()
        if "+OK" not in headers.get("Reply-Text", ""):
            raise RuntimeError(f"ESL auth failed: {headers}")

    async def subscribe(self, *event_names: str) -> None:
        self._writer.write(("event plain " + " ".join(event_names) + "\n\n").encode())
        await self._writer.drain()
        await self._read_frame()  # consume "+OK event listener enabled" reply

    async def api(self, command: str) -> str:
        self._writer.write(f"api {command}\n\n".encode())
        await self._writer.drain()
        _, body = await self._read_frame()
        return body.decode(errors="replace")

    async def events(self) -> AsyncIterator[dict]:
        """Yield events. In `event plain` mode the body is `Key: Value` lines
        (Event-Name, Unique-ID, ...), so parse the body into the dict."""
        buf = b""
        while True:
            chunk = await self._reader.read(65536)
            if not chunk:
                return
            buf += chunk
            while b"\n\n" in buf:
                headers_raw, buf = buf.split(b"\n\n", 1)
                headers = self._parse_headers(headers_raw)
                body_len = int(headers.get("Content-Length", 0))
                while len(buf) < body_len:
                    buf += await self._reader.read(65536)
                body = buf[:body_len]
                buf = buf[body_len:]
                event = self._parse_headers(body)
                event["Body"] = body.decode(errors="replace")
                yield event

    async def _read_frame(self) -> tuple[dict, bytes]:
        buf = b""
        while b"\n\n" not in buf:
            chunk = await self._reader.read(4096)
            if not chunk:
                break
            buf += chunk
        if b"\n\n" not in buf:
            return {}, buf
        headers_raw, body = buf.split(b"\n\n", 1)
        headers = self._parse_headers(headers_raw)
        content_len = int(headers.get("Content-Length", 0))
        while len(body) < content_len:
            body += await self._reader.read(4096)
        return headers, body[:content_len]

    @staticmethod
    def _parse_headers(raw: bytes) -> dict:
        out: dict = {}
        for line in raw.decode(errors="replace").splitlines():
            if ":" in line:
                k, _, v = line.partition(":")
                out[k.strip()] = v.strip()
        return out
