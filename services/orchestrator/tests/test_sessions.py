import unittest
import asyncio
import hashlib
import uuid
from aiohttp import WSMsgType
from aiohttp.test_utils import TestClient, TestServer
from intellicall.debug_api import create_app
from intellicall.sessions import SessionManager


def payload():
    data = {
        "companyId": "1", "callId": "call-100", "deviceId": str(uuid.uuid4()),
        "attemptId": "attempt-100", "botId": "bot-100", "name": "测试助手", "version": 2,
        "prompt": "你是测试机器人", "greeting": "您好",
        "allowedActions": ["transfer", "end"],
    }
    canonical = "\n".join((data["botId"], str(data["version"]), data["name"],
                            data["greeting"], data["prompt"])).encode()
    data["digest"] = "sha256:" + hashlib.sha256(canonical).hexdigest()
    return data

class SessionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        async def respond(session, pcm):
            return "你好", "请问有什么可以帮您", bytes([1, 0]) * 1600

        async def on_event(event):
            return None

        self.manager = SessionManager("ws://media", respond=respond,
                                      synthesize=lambda text: bytes([2, 0]) * 1600,
                                      on_event=on_event)
        self.client = TestClient(TestServer(create_app("token", session_manager=self.manager)))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)
        self.headers = {"Authorization": "Bearer token"}

    async def create(self, data=None):
        return await self.client.post("/v1/sessions", json=data or payload(),
                                      headers=self.headers)

    async def test_voxai_device_id(self):
        for invalid in ("1002", "1" * 15, "1" * 17, "１" * 16, "1" * 16 + "\n"):
            response = await self.create(dict(payload(), deviceId=invalid))
            self.assertEqual(response.status, 400)
        device = "0952256288025174"
        response = await self.create(dict(payload(), deviceId=device))
        self.assertEqual(response.status, 201)
        sid = (await response.json())["sessionId"]
        self.assertEqual(self.manager.sessions[sid].device_id, device)

    async def test_session_media_turn_and_cleanup(self):
        response = await self.create()
        self.assertEqual(response.status, 201)
        info = await response.json()
        path = info["mediaUrl"].replace("ws://media", "")
        ws = await self.client.ws_connect(path, protocols=("earshot",))
        self.assertEqual(ws.protocol, "earshot")
        self.assertEqual((await ws.receive()).type, WSMsgType.BINARY)
        pcm = bytearray(3200)
        for i in range(0, len(pcm), 2):
            pcm[i] = 0x7F
            pcm[i + 1] = 0x7F
        await ws.send_bytes(pcm)
        turn_audio = await ws.receive(timeout=3)
        self.assertEqual(turn_audio.type, WSMsgType.BINARY)
        state = await (await self.client.get("/v1/sessions/" + info["sessionId"],
                                              headers=self.headers)).json()
        self.assertEqual(state["state"], "ACTIVE")
        self.assertEqual(state["events"][-1]["type"], "turn.completed")
        end = await self.client.delete("/v1/sessions/" + info["sessionId"], headers=self.headers)
        self.assertEqual(end.status, 204)
        self.assertEqual((await ws.receive()).type, WSMsgType.CLOSE)

    async def test_short_silence_does_not_invoke_asr(self):
        calls = []

        async def respond(session, pcm):
            calls.append(pcm)
            return "", "", "answer"

        self.manager.respond = respond
        info = await (await self.create()).json()
        path = info["mediaUrl"].replace("ws://media", "")
        ws = await self.client.ws_connect(path, protocols=("earshot",))
        await ws.receive()
        await ws.send_bytes(bytes(640))
        await asyncio.sleep(1)
        self.assertEqual(calls, [])
        self.assertEqual(self.manager.sessions[info["sessionId"]].state, "ACTIVE")
        await self.client.delete("/v1/sessions/" + info["sessionId"], headers=self.headers)
        await ws.close()

    async def test_duplicate_attempt_and_validation(self):
        self.assertEqual((await self.create()).status, 201)
        self.assertEqual((await self.create()).status, 409)
        bad = payload()
        bad["allowedActions"] = ["transfer", "uuid_kill"]
        self.assertEqual((await self.create(bad)).status, 400)
        bad = payload()
        bad["deviceId"] = "caller-id"
        self.assertEqual((await self.create(bad)).status, 400)
        bad = payload()
        bad["digest"] = "sha256:" + "0" * 64
        self.assertEqual((await self.create(bad)).status, 400)

    async def test_session_create_waits_for_speech_models(self):
        async def on_event(event):
            return None

        manager = SessionManager("", respond=lambda session, pcm: ("", "", "answer"),
                                 synthesize=lambda text: b"\0\0", on_event=on_event)
        manager.speech_ready = False
        client = TestClient(TestServer(create_app("token", session_manager=manager)))
        await client.start_server()
        self.addAsyncCleanup(client.close)
        headers = {"Authorization": "Bearer token"}

        readiness = await client.get("/readyz")
        self.assertEqual(readiness.status, 503)
        self.assertEqual((await readiness.json())["sessionsReady"], False)
        self.assertEqual((await client.post("/v1/sessions", json=payload(),
                                            headers=headers)).status, 503)

        manager.media_base = "ws://media"
        manager.speech_ready = True
        readiness = await client.get("/readyz")
        self.assertEqual(readiness.status, 200)
        self.assertEqual((await readiness.json())["sessionsReady"], True)
        response = await client.post("/v1/sessions", json=payload(), headers=headers)
        self.assertEqual(response.status, 201)

    async def test_session_create_requires_platform_event_callback(self):
        manager = SessionManager("ws://media", respond=lambda session, pcm: ("", "", "answer"),
                                 synthesize=lambda text: b"\0\0")
        client = TestClient(TestServer(create_app("token", session_manager=manager)))
        await client.start_server()
        self.addAsyncCleanup(client.close)

        readiness = await client.get("/readyz")
        self.assertEqual(readiness.status, 503)
        self.assertFalse((await readiness.json())["sessionsReady"])
        self.assertEqual((await client.post("/v1/sessions", json=payload(),
                                            headers=self.headers)).status, 503)

    async def test_media_timeout_releases_capacity_and_notifies_platform(self):
        events = asyncio.Queue()
        self.manager.on_event = events.put
        self.manager.capacity = 1
        self.manager.media_timeout_seconds = 0.05
        info = await (await self.create()).json()
        self.assertEqual(info["expiresInSeconds"], 0.05)
        event = await asyncio.wait_for(events.get(), timeout=2)
        self.assertEqual(event["sessionId"], info["sessionId"])
        self.assertEqual(event["type"], "session.closed")
        self.assertEqual(event["data"], {"reason": "media_timeout"})
        self.assertFalse(self.manager.sessions)
        self.assertFalse(self.manager.tickets)
        self.assertFalse(self.manager.locks)
        self.assertEqual((await self.create()).status, 201)

    async def test_one_time_ticket(self):
        info = await (await self.create()).json()
        path = info["mediaUrl"].replace("ws://media", "")
        first = await self.client.ws_connect(path, protocols=("earshot",))
        self.assertEqual((await first.receive()).type, WSMsgType.BINARY)
        with self.assertRaises(Exception):
            await self.client.ws_connect(path, protocols=("earshot",))
        await self.manager.remove(info["sessionId"])

    async def test_transfer_action_is_emitted_after_media_disconnect(self):
        async def transfer(session, pcm):
            return "转人工", "", "transfer"

        async def on_event(event):
            return None

        manager = SessionManager("ws://media", respond=transfer,
                                 synthesize=lambda text: bytes([2, 0]) * 1600,
                                 on_event=on_event)
        client = TestClient(TestServer(create_app("token", session_manager=manager)))
        await client.start_server()
        self.addAsyncCleanup(client.close)
        response = await client.post("/v1/sessions", json=payload(),
                                    headers=self.headers)
        info = await response.json()
        ws = await client.ws_connect(info["mediaUrl"].replace("ws://media", ""),
                                     protocols=("earshot",))
        await ws.receive()
        pcm = bytearray(3200)
        pcm[:] = b"\x7f\x7f" * 1600
        await ws.send_bytes(pcm)
        closed = await ws.receive(timeout=3)
        self.assertEqual(closed.type, WSMsgType.CLOSE)
        status = await (await client.get("/v1/sessions/" + info["sessionId"],
                                         headers=self.headers)).json()
        self.assertEqual(status["state"], "ACTION_PENDING")
        self.assertEqual(status["events"][-1]["type"], "transfer.requested")
        self.assertEqual(status["events"][-1]["seq"], 4)

    async def test_action_callback_retries_same_event_id(self):
        attempts = {}
        accepted = []

        async def on_event(event):
            if event["type"] == "transfer.requested":
                count = attempts.get(event["eventId"], 0) + 1
                attempts[event["eventId"]] = count
                if count == 1:
                    raise RuntimeError("temporary callback failure")
                accepted.append(event["eventId"])

        async def transfer(session, pcm):
            return "转人工", "", "transfer"

        manager = SessionManager("ws://media", respond=transfer,
                                 synthesize=lambda text: bytes([2, 0]) * 1600,
                                 on_event=on_event)
        client = TestClient(TestServer(create_app("token", session_manager=manager)))
        await client.start_server()
        self.addAsyncCleanup(client.close)
        info = await (await client.post("/v1/sessions", json=payload(),
                                        headers=self.headers)).json()
        ws = await client.ws_connect(info["mediaUrl"].replace("ws://media", ""),
                                     protocols=("earshot",))
        await ws.receive()
        pcm = bytearray(3200)
        pcm[:] = b"\x7f\x7f" * 1600
        await ws.send_bytes(pcm)
        self.assertEqual((await ws.receive(timeout=3)).type, WSMsgType.CLOSE)
        await asyncio.sleep(1.1)
        self.assertEqual(len(accepted), 1)
        self.assertEqual(attempts[accepted[0]], 2)
