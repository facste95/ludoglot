"""Image requests and timeouts of remote providers, with synthetic data and loopback servers."""

import asyncio
import base64
import json
import unittest
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import patch

from translate_game.providers import Remote

SIGNATURE = b"\x89PNG\r\n\x1a\n"
IMAGE = SIGNATURE + b"private pixels"
ENCODED = base64.b64encode(IMAGE).decode()
PROMPT = "private prompt"
LIMIT = 4 * 1024 * 1024
REPLIES: dict[str, dict[str, Any]] = {
    "gemini": {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]},
    "claude": {"content": [{"type": "text", "text": "ok"}]},
    "openai": {"choices": [{"message": {"content": "ok"}}]},
    "compatible": {"choices": [{"message": {"content": "ok"}}]},
}


class ImageRequestTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.sent: list[dict[str, Any] | None] = []

    def client(self, provider: str) -> Remote:
        async def request(
            url: str, headers: dict[str, str], body: dict[str, Any] | None
        ) -> dict[str, Any]:
            self.sent.append(body)
            return REPLIES[provider]

        base = "https://example.invalid/v1" if provider == "compatible" else ""
        return Remote(provider, "synthetic-key", base, request=request)

    async def test_exact_bodies_with_an_image(self) -> None:
        chat = {
            "model": "test",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{ENCODED}"},
                        },
                        {"type": "text", "text": PROMPT},
                    ],
                }
            ],
        }
        expected = {
            "gemini": {
                "contents": [
                    {
                        "role": "user",
                        "parts": [
                            {"inlineData": {"mimeType": "image/png", "data": ENCODED}},
                            {"text": PROMPT},
                        ],
                    }
                ]
            },
            "claude": {
                "model": "test",
                "max_tokens": 8192,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/png",
                                    "data": ENCODED,
                                },
                            },
                            {"type": "text", "text": PROMPT},
                        ],
                    }
                ],
            },
            "openai": chat,
            "compatible": chat,
        }
        for provider, body in expected.items():
            with self.subTest(provider=provider):
                self.assertEqual(await self.client(provider).generate("test", PROMPT, IMAGE), "ok")
                self.assertEqual(self.sent.pop(), body)

    async def test_exact_bodies_without_an_image(self) -> None:
        chat = {"model": "test", "messages": [{"role": "user", "content": PROMPT}]}
        expected = {
            "gemini": {"contents": [{"role": "user", "parts": [{"text": PROMPT}]}]},
            "claude": {**chat, "max_tokens": 8192},
            "openai": chat,
            "compatible": chat,
        }
        for provider, body in expected.items():
            with self.subTest(provider=provider):
                await self.client(provider).generate("test", PROMPT)
                self.assertEqual(self.sent.pop(), body)

    async def test_only_a_png_within_the_limit_is_sent(self) -> None:
        client = self.client("openai")
        await client.generate("test", PROMPT, SIGNATURE.ljust(LIMIT, b"\0"))
        self.assertEqual(len(self.sent), 1)
        invalid: dict[str, Any] = {
            "too large": SIGNATURE.ljust(LIMIT + 1, b"\0"),
            "jpeg": b"\xff\xd8\xff\xe0 private pixels",
            "truncated signature": SIGNATURE[:-1],
            "encoded text": ENCODED,
            "path": "/private/pixels.png",
        }
        for name, image in invalid.items():
            with self.subTest(image=name):
                with self.assertRaises(ValueError) as error:
                    await client.generate("test", PROMPT, image)
                self.assertNotIn("private", str(error.exception))
        self.assertEqual(len(self.sent), 1)

    async def test_failed_request_hides_image_and_prompt(self) -> None:
        async def request(
            url: str, headers: dict[str, str], body: dict[str, Any] | None
        ) -> dict[str, Any]:
            raise OSError(json.dumps(body))

        with self.assertRaises(RuntimeError) as error:
            await Remote("gemini", "synthetic-key", request=request).generate("test", PROMPT, IMAGE)
        self.assertNotIn(ENCODED, str(error.exception))
        self.assertNotIn(PROMPT, str(error.exception))
        self.assertTrue(error.exception.__suppress_context__)


@asynccontextmanager
async def server(delay: float) -> AsyncIterator[str]:
    """Answer every request after the delay and yield the base address."""
    body = json.dumps(REPLIES["compatible"]).encode()

    async def answer(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await reader.readuntil(b"\r\n\r\n")
        try:
            # Stop waiting when the client aborts. Otherwise listener shutdown waits out the delay.
            await asyncio.wait_for(reader.read(), delay)
        except TimeoutError:
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
        finally:
            writer.close()

    listener = await asyncio.start_server(answer, "127.0.0.1", 0)
    async with listener:
        yield f"http://127.0.0.1:{listener.sockets[0].getsockname()[1]}/v1"


class TimeoutTest(unittest.IsolatedAsyncioTestCase):
    async def test_shorter_timeout_ends_the_request(self) -> None:
        async with server(delay=1) as base:
            with self.assertRaises(RuntimeError):
                await Remote("compatible", "", base, timeout=0.1).generate("test", PROMPT)

    async def test_longer_timeout_outlives_the_default(self) -> None:
        async with server(delay=0.3) as base:
            with patch("translate_game.providers.REPLY_TIMEOUT", 0.05):
                client = Remote("compatible", "", base, timeout=5)
                self.assertEqual(await client.generate("test", PROMPT), "ok")

    def test_timeout_bounds(self) -> None:
        Remote("gemini", "synthetic-key", timeout=180)
        invalid: list[Any] = [0, -1, 180.1, float("inf"), float("nan"), True, "60", None]
        for timeout in invalid:
            with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                Remote("gemini", "synthetic-key", timeout=timeout)
