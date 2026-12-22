import asyncio
import unittest

from translate_game.live import Live


class TestPace(unittest.IsolatedAsyncioTestCase):
    async def test_only_newest(self) -> None:
        calls: list[str] = []

        async def translate(line: str) -> str:
            calls.append(line)
            return "OK"

        live = Live(translate, interval=0.15)
        self.addAsyncCleanup(live.close)
        for word in ("first", "second", "third"):
            live.feed(word)
            live.feed(word)
            await asyncio.sleep(0)
        self.assertEqual(calls, ["first"])
        await asyncio.sleep(0.23)
        self.assertEqual(calls, ["first", "third"])
