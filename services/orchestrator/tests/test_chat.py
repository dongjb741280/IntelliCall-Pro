import os
import unittest
from unittest.mock import patch
from intellicall.chat import build_chat, chat_model


class ChatTests(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    def test_default(self):
        self.assertEqual(chat_model(), "claude-opus-4-7-cc")

    @patch.dict(os.environ, {"INTELLICALL_LLM_PROVIDER": "openai",
                             "INTELLICALL_GPT_KEY": "fake",
                             "INTELLICALL_LLM_MODEL": "demo"})
    def test_base(self):
        for suffix in ("", "/v1/"):
            os.environ["INTELLICALL_GPT_BASE"] = "https://example.invalid/proxy" + suffix
            client = build_chat()
            self.assertEqual(client.model_name, "demo")
            self.assertEqual(client.openai_api_base, "https://example.invalid/proxy/v1")
        os.environ["INTELLICALL_GPT_BASE"] = "http://example.invalid"
        with self.assertRaises(ValueError):
            build_chat()
