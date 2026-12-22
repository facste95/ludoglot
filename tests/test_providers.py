"""Public provider contracts using an in-memory endpoint, never real credentials."""

import json
import unittest
from typing import Any

from translate_game.providers import Remote

KEY = "synthetic-key"


class ProviderTest(unittest.IsolatedAsyncioTestCase):
    async def test_gemini_filters_models_and_uses_header(self) -> None:
        async def request(
            url: str, headers: dict[str, str], body: dict[str, Any] | None
        ) -> dict[str, Any]:
            self.assertNotIn(KEY, url)
            self.assertEqual(headers["x-goog-api-key"], KEY)
            root = "https://generativelanguage.googleapis.com/v1beta/models"
            if body is None:
                self.assertEqual(url.split("?")[0], root)
                return {
                    "models": [
                        {"name": "models/chat", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/vector", "supportedGenerationMethods": ["embedContent"]},
                    ]
                }
            self.assertEqual(url, root + "/chat:generateContent")
            self.assertEqual(body["contents"][0]["parts"][0]["text"], "Hello")
            return {
                "candidates": [
                    {"content": {"parts": [{"thought": True, "text": "hidden"}, {"text": "Ciao"}]}}
                ]
            }

        client = Remote("gemini", KEY, request=request)
        self.assertEqual(await client.models(), ["chat"])
        self.assertEqual(await client.generate("chat", "Hello"), "Ciao")

    async def test_claude_and_openai_protocols(self) -> None:
        for provider, root in [
            ("claude", "https://api.anthropic.com/v1"),
            ("openai", "https://api.openai.com/v1"),
            ("compatible", "https://example.invalid/v1"),
        ]:
            with self.subTest(provider=provider):
                self.provider, self.root = provider, root
                client = Remote(
                    provider, KEY, root if provider == "compatible" else "", request=self.respond
                )
                self.assertEqual(await client.models(), ["selected"])
                self.assertEqual(await client.generate("selected", "Hello"), "Ciao")

    async def respond(
        self, url: str, headers: dict[str, str], body: dict[str, Any] | None
    ) -> dict[str, Any]:
        self.assertNotIn(KEY, url)
        claude = self.provider == "claude"
        if claude:
            self.assertIn("anthropic-version", headers)
            self.assertEqual(headers["x-api-key"], KEY)
        else:
            self.assertEqual(headers["Authorization"], "Bearer " + KEY)
        if body is None:
            self.assertEqual(url.split("?")[0], self.root + "/models")
            return {"data": [{"id": "selected"}]}
        self.assertEqual(body["model"], "selected")
        self.assertNotIn(KEY, json.dumps(body))
        self.assertEqual(body["messages"][-1]["content"], "Hello")
        if claude:
            self.assertEqual(url, self.root + "/messages")
            return {"content": [{"type": "text", "text": "Ciao"}]}
        self.assertEqual(url, self.root + "/chat/completions")
        return {"choices": [{"message": {"content": "Ciao"}}]}

    async def test_invalid_configuration_rejected_before_io(self) -> None:
        for provider, key, base in [
            ("gemini", "", ""),
            ("other", KEY, ""),
            ("openai", KEY, "https://wrong.invalid/v1"),
            ("compatible", KEY, "http://127.0.0.1:8080/v1"),
            ("compatible", "", "http://169.254.169.254/v1"),
            ("compatible", "", "https://2852039166/v1"),
            ("compatible", "", "https://[fd00:ec2::254]/v1"),
            ("compatible", "", "https://[64:ff9b::a9fe:a9fe]/v1"),
            ("compatible", "", "https://user:pass@bad.invalid/v1"),
            ("claude", "bad\nheader", ""),
        ]:
            with self.subTest(provider=provider), self.assertRaises(ValueError):
                Remote(provider, key, base, request=self.respond)
        with self.assertRaises(ValueError):
            await Remote("gemini", KEY, request=self.respond).generate("../x", "secret")

    async def test_local_ollama_no_key_no_error_leak(self) -> None:
        async def request(
            url: str, headers: dict[str, str], body: dict[str, Any] | None
        ) -> dict[str, Any]:
            self.assertNotIn("Authorization", headers)
            self.assertEqual(url, "http://192.168.1.20:11434/v1/chat/completions")
            return {"error": {"message": "private line"}}

        with self.assertRaises(RuntimeError) as err:
            await Remote(
                "compatible", "", "http://192.168.1.20:11434/v1", request=request
            ).generate("org/model:4b", "private line")
        self.assertNotIn("private line", str(err.exception))

    async def test_forbidden_peer_receives_no_headers_or_text(self) -> None:
        import asyncio
        from ipaddress import ip_network
        from unittest.mock import patch

        received: asyncio.Future[bytes] = asyncio.get_running_loop().create_future()

        async def observe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            received.set_result(await reader.read(1024))
            writer.close()

        server = await asyncio.start_server(observe, "127.0.0.1", 0)
        async with server:
            client = Remote(
                "compatible", "", f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/v1"
            )
            with (
                patch("translate_game.providers.FORBIDDEN", (ip_network("127.0.0.0/8"),)),
                self.assertRaises(RuntimeError),
            ):
                await client.generate("test", "private text")
            self.assertEqual(await asyncio.wait_for(received, 2), b"")
