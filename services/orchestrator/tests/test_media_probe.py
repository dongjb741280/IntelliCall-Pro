import asyncio
from unittest import IsolatedAsyncioTestCase
from aiohttp import WSServerHandshakeError, WSMsgType
from aiohttp.test_utils import TestClient, TestServer
from intellicall.media_probe import create_app


class ProbeTest(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = TestClient(TestServer(create_app("test", "ws://local", ttl=0.5)))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)
        self.auth = {"Authorization": "Bearer test"}

    async def allocate(self):
        response = await self.client.post("/probe/sessions", headers=self.auth)
        self.assertEqual(response.status, 201)
        data = await response.json()
        return data["mediaUrl"][len("ws://local"):], "/probe/sessions/" + data["sessionId"]

    async def test_echo_and_stop(self):
        self.assertEqual((await self.client.post("/probe/sessions")).status, 401)
        path, control = await self.allocate()
        ws = await self.client.ws_connect(path)
        with self.assertRaises(WSServerHandshakeError):
            await self.client.ws_connect(path)
        pcm = bytes(range(256)) * 40
        await ws.send_bytes(pcm)
        frames = [await ws.receive_bytes(timeout=2) for _ in range(4)]
        self.assertEqual(b"".join(frames), pcm)
        self.assertLessEqual(max(map(len, frames)), 3200)
        stop = asyncio.create_task(self.client.delete(control, headers=self.auth))
        self.assertEqual((await ws.receive(timeout=2)).type, WSMsgType.CLOSE)
        self.assertEqual((await stop).status, 204)
        self.assertEqual((await self.client.delete(control, headers=self.auth)).status, 204)

    async def test_expired(self):
        path, _ = await self.allocate()
        await asyncio.sleep(0.6)
        with self.assertRaises(WSServerHandshakeError) as error:
            await self.client.ws_connect(path)
        self.assertEqual(error.exception.status, 403)
