import asyncio
import unittest

from translate_game.styles import Styles, corrected


class TestStyles(unittest.IsolatedAsyncioTestCase):
    async def test_manual(self) -> None:
        calls: list[bytes] = []

        async def generate(prompt: str, image: bytes) -> str:
            calls.append(image)
            return '{"regions":[{"kind":"name","box":[0,0,0.8,0.2],"confidence":0.95}]}'

        styles = Styles(["types", "areas"], "adaptive", 0, 2, generate, None)
        self.assertFalse(styles.wanted)
        styles.request()
        self.assertTrue(styles.wanted)
        styles.offer(b"synthetic", "layout1")
        for _ in range(5):
            await asyncio.sleep(0)
        self.assertEqual(len(calls), 1)
        self.assertEqual(styles.regions[0]["kind"], "name")
        self.assertFalse(styles.wanted)
        self.assertEqual(styles.layout, "layout1")
        styles.replace([])
        self.assertFalse(styles.regions)
        await styles.close()

    def test_bad_region(self) -> None:
        with self.assertRaises(ValueError):
            corrected([{"box": [0, 0, -1, 3], "color": "url(https://example.org)"}])
