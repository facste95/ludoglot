import unittest
from translate_game.providers import Remote


class TestVision(unittest.IsolatedAsyncioTestCase):
    async def test_images(self):
        for name in ("gemini", "claude", "openai", "compatible"):
            sent = []

            async def request(url, headers, body):
                sent.append(body)
                return {
                    "candidates": [{"content": {"parts": [{"text": "ok"}]}}],
                    "choices": [{"message": {"content": "ok"}}],
                    "content": [{"type": "text", "text": "ok"}],
                }

            client = Remote(
                name,
                "fake",
                "https://example.org/v1" if name == "compatible" else "",
                request=request,
            )
            image = b"\x89PNG\r\n\x1a\n" + bytes(32)
            self.assertEqual(await client.generate("test", "Inspect", image), "ok")
            self.assertIn("iVBOR", str(sent[0]))
            self.assertIn("Inspect", str(sent[0]))
            await client.generate("test", "Test")
            self.assertNotIn("iVBOR", str(sent[1]))
            with self.assertRaises(ValueError):
                await client.generate("test", "Inspect", b"")
            self.assertEqual(len(sent), 2)
