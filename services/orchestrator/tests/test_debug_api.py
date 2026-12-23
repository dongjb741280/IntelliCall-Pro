import asyncio
from unittest import IsolatedAsyncioTestCase
from aiohttp.test_utils import TestClient, TestServer
from intellicall.debug_api import create_app, read_audio


class DebugTest(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.pending = asyncio.Event()
        self.release = asyncio.Event()

        async def backend(kind, value):
            if kind == "tts":
                return bytes(640)
            if kind == "asr":
                return str(len(value))
            if value == "hold":
                self.pending.set()
                await self.release.wait()
            return value

        self.client = TestClient(TestServer(create_app("test", backend)))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)

    async def post(self, kind, **kwargs):
        return await self.client.post("/v1/" + kind, json=kwargs,
                                      headers={"Authorization": "Bearer test"})

    async def test_audio(self):
        wav = await (await self.post("tts", text="你好")).json()
        self.assertEqual(read_audio(wav["audio"]), bytes(640))
        self.assertEqual(await (await self.post("asr", **wav)).json(), {"text": "640"})

    async def test_limits(self):
        self.assertEqual((await self.client.post("/v1/chat")).status, 401)
        self.assertEqual((await self.post("chat", text="a"*501)).status, 400)
        self.assertEqual((await self.post("asr", audio="invalid")).status, 400)

    async def test_readiness_is_public_and_reports_warmup(self):
        response = await self.client.get("/readyz")
        self.assertEqual(response.status, 503)
        self.assertFalse((await response.json())["sessionsReady"])

    async def capabilities(self):
        response = await self.client.get("/v1/capabilities", headers={"Authorization": "Bearer test"})
        self.assertEqual(response.status, 200)
        return (await response.json())["models"]

    async def test_capabilities(self):
        from unittest.mock import patch
        self.assertEqual((await self.client.get("/v1/capabilities")).status, 401)
        with patch.dict("os.environ", {"INTELLICALL_TTS_URLS": "http://private", "INTELLICALL_LLM_MODEL": "demo"}):
            models = await self.capabilities()
            self.assertEqual(models["chat"]["name"], "demo")
            self.assertEqual(models["tts"], {"name": "HTTP", "busy": False})
            self.assertNotIn("private", str(models))

    async def test_busy(self):
        first = asyncio.create_task(self.post("chat", text="hold"))
        await asyncio.wait_for(self.pending.wait(), 2)
        try:
            self.assertTrue((await self.capabilities())["chat"]["busy"])
            self.assertEqual((await self.post("chat", text="hello")).status, 429)
        finally:
            self.release.set()
        self.assertEqual(await (await first).json(), {"text": "hold"})
        self.assertFalse((await self.capabilities())["chat"]["busy"])
