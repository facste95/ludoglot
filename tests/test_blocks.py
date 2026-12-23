"""Drive the translation of several screen blocks through scripted readings."""

import asyncio
import unittest
from collections.abc import Callable
from typing import Any

from translate_game import live

TIMEOUT = 5  # Only bounds a failing test.
SETTLE_STEPS = 10
SHORT = 0.05
KEYS = "Take two keys."
DOOR = "Open the door."
TOP = [0.1, 0.05, 0.4, 0.1]
LEFT = [0.1, 0.5, 0.3, 0.1]
RIGHT = [0.6, 0.5, 0.3, 0.1]
BOTTOM = [0.1, 0.8, 0.8, 0.15]

Block = dict[str, Any]


def block(text: str, box: list[float]) -> Block:
    return {"text": text, "box": list(box)}


def translated(text: str, box: list[float]) -> Block:
    return block(f"[{text}]", box)


class BlocksTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.calls: list[str] = []
        self.starts: list[float] = []
        self.cancelled: list[str] = []
        self.running = 0
        self.held: dict[str, asyncio.Event] = {}
        self.seen: list[Block] = []

    async def translate(self, text: str) -> str:
        self.calls.append(text)
        self.starts.append(asyncio.get_running_loop().time())
        self.running += 1
        try:
            if text in self.held:
                await self.held[text].wait()
            return f"[{text}]"
        except asyncio.CancelledError:
            for _ in range(3):  # Cancelling a real request takes a few steps too.
                await asyncio.sleep(0)
            self.cancelled.append(text)
            raise
        finally:
            self.running -= 1

    def hold(self, text: str) -> asyncio.Event:
        return self.held.setdefault(text, asyncio.Event())

    def session(self, **options: Any) -> Any:
        blocks = live.Blocks(self.translate, **options)
        self.addAsyncCleanup(blocks.close)
        return blocks

    def confirm(self, blocks: Any, *reading: Block) -> None:
        blocks.feed(list(reading))
        blocks.feed(list(reading))

    async def watch(self, blocks: Any, done: Callable[[], bool], goal: str) -> None:
        """Record the visible blocks at every step of the event loop until done."""
        try:
            async with asyncio.timeout(TIMEOUT):
                while True:
                    self.seen += blocks.items
                    if done():
                        return
                    await asyncio.sleep(0)
        except TimeoutError:
            self.fail(f"{goal} never happened, calls: {self.calls}, items: {blocks.items}")

    async def requested(self, blocks: Any, text: str) -> None:
        await self.watch(blocks, lambda: text in self.calls, f"request for {text!r}")

    async def shown(self, blocks: Any, *expected: Block) -> None:
        def ordered(items: list[Block]) -> list[Block]:
            return sorted(items, key=lambda item: (item["box"], item["text"]))

        goal = ordered(list(expected))
        await self.watch(blocks, lambda: ordered(blocks.items) == goal, f"display of {goal}")

    async def settled(self, blocks: Any) -> None:
        await self.watch(blocks, lambda: self.running == 0, "end of the requests")
        for _ in range(SETTLE_STEPS):
            await asyncio.sleep(0)
            self.seen += blocks.items

    async def test_a_scene_confirmed_twice_is_translated_block_by_block_in_place(self) -> None:
        blocks = self.session()
        scene = (("The vault", TOP), ("Yes", LEFT), ("No", RIGHT), (KEYS, BOTTOM))
        reading = [block(*entry) for entry in scene]
        blocks.feed(reading)
        await self.settled(blocks)
        self.assertEqual(self.calls, [])
        blocks.feed(reading)
        await self.shown(blocks, *(translated(*entry) for entry in scene))

    async def test_still_text_is_requested_once(self) -> None:
        blocks = self.session()
        for _ in range(3):
            self.confirm(blocks, block(KEYS, BOTTOM))
            await self.shown(blocks, translated(KEYS, BOTTOM))
        self.assertEqual(self.calls, [KEYS])

    async def test_equal_texts_in_two_places_share_one_translation(self) -> None:
        blocks = self.session()
        self.confirm(blocks, block("Open", LEFT), block("Open", RIGHT))
        await self.shown(blocks, translated("Open", LEFT), translated("Open", RIGHT))
        self.assertEqual(self.calls, ["Open"])

    async def test_a_moved_block_follows_its_text_without_a_new_request(self) -> None:
        blocks = self.session()
        self.confirm(blocks, block(KEYS, TOP))
        await self.shown(blocks, translated(KEYS, TOP))
        self.confirm(blocks, block(KEYS, BOTTOM))
        await self.shown(blocks, translated(KEYS, BOTTOM))
        self.assertEqual(self.calls, [KEYS])

    async def test_a_block_that_disappears_leaves_the_others_visible(self) -> None:
        blocks = self.session()
        self.confirm(blocks, block(KEYS, TOP), block(DOOR, BOTTOM))
        await self.shown(blocks, translated(KEYS, TOP), translated(DOOR, BOTTOM))
        self.confirm(blocks, block(DOOR, BOTTOM))
        await self.shown(blocks, translated(DOOR, BOTTOM))

    async def test_a_number_changing_at_every_reading_does_not_starve_its_neighbour(self) -> None:
        blocks = self.session()
        for count in range(6):
            blocks.feed([block(f"Gold {count}", TOP), block(KEYS, BOTTOM)])
            await self.settled(blocks)
        self.assertIn(translated(KEYS, BOTTOM), blocks.items)
        self.assertEqual(self.calls, [KEYS])

    async def test_a_newly_confirmed_neighbour_does_not_cancel_a_slow_request(self) -> None:
        blocks = self.session()
        keys = self.hold(KEYS)
        self.confirm(blocks, block("Gold 0", TOP), block(KEYS, BOTTOM))
        await self.requested(blocks, KEYS)
        for count in range(1, 4):
            self.confirm(blocks, block(f"Gold {count}", TOP), block(KEYS, BOTTOM))
            for _ in range(SETTLE_STEPS):
                await asyncio.sleep(0)
        keys.set()
        await self.shown(blocks, translated("Gold 3", TOP), translated(KEYS, BOTTOM))
        self.assertEqual((self.calls.count(KEYS), self.cancelled), (1, []))

    async def test_a_late_answer_is_never_shown_for_a_block_that_changed_or_left(self) -> None:
        for name, following in (("changed", [block(DOOR, BOTTOM)]), ("left", [])):
            with self.subTest(name):
                self.calls.clear()
                self.seen.clear()
                self.held.clear()
                blocks = self.session()
                keys = self.hold(KEYS)
                self.confirm(blocks, block(KEYS, BOTTOM))
                await self.requested(blocks, KEYS)
                self.confirm(blocks, *following)
                keys.set()
                await self.shown(blocks, *(translated(b["text"], b["box"]) for b in following))
                await self.settled(blocks)
                self.assertNotIn(translated(KEYS, BOTTOM), self.seen)

    async def test_pause_hides_everything_and_keeps_only_finished_translations(self) -> None:
        blocks = self.session()
        door = self.hold(DOOR)
        self.confirm(blocks, block(KEYS, TOP))
        await self.shown(blocks, translated(KEYS, TOP))
        self.confirm(blocks, block(KEYS, TOP), block(DOOR, BOTTOM))
        await self.requested(blocks, DOOR)
        self.seen.clear()
        blocks.pause()
        self.assertEqual(blocks.items, [])
        door.set()
        await self.settled(blocks)
        self.assertEqual(self.seen, [])
        self.confirm(blocks, block(KEYS, TOP))
        await self.shown(blocks, translated(KEYS, TOP))
        self.assertEqual(self.calls, [KEYS, DOOR])

    async def test_clear_cache_keeps_visible_text_and_translates_it_again_later(self) -> None:
        blocks = self.session()
        self.confirm(blocks, block(KEYS, BOTTOM))
        await self.shown(blocks, translated(KEYS, BOTTOM))
        blocks.clear_cache()
        self.assertEqual(blocks.items, [translated(KEYS, BOTTOM)])
        self.confirm(blocks)
        self.confirm(blocks, block(KEYS, BOTTOM))
        await self.shown(blocks, translated(KEYS, BOTTOM))
        self.assertEqual(self.calls, [KEYS, KEYS])

    async def test_close_ends_the_running_request_before_returning(self) -> None:
        blocks = self.session()
        self.hold(KEYS)
        self.confirm(blocks, block(KEYS, BOTTOM))
        await self.requested(blocks, KEYS)
        await asyncio.wait_for(blocks.close(), TIMEOUT)
        self.assertEqual((self.running, blocks.items), (0, []))

    async def test_requests_of_one_scene_start_at_least_an_interval_apart(self) -> None:
        blocks = self.session(interval=SHORT)
        self.confirm(blocks, block(KEYS, TOP), block(DOOR, BOTTOM))
        await self.shown(blocks, translated(KEYS, TOP), translated(DOOR, BOTTOM))
        # The event loop may wake a moment before the requested time.
        self.assertGreaterEqual(self.starts[1] - self.starts[0], SHORT * 0.9)

    async def test_manual_retries_only_the_failed_label(self) -> None:
        async def translate(text: str) -> str:
            result = await self.translate(text)
            if text == KEYS and self.calls.count(KEYS) == 1:
                raise ValueError
            return result

        blocks = live.Blocks(translate)
        self.addAsyncCleanup(blocks.close)
        blocks.feed([block(KEYS, TOP), block(DOOR, BOTTOM)], snapshot=True)
        await self.settled(blocks)
        self.assertEqual(self.calls, [KEYS, DOOR, KEYS])
        self.assertEqual(blocks.items, [translated(KEYS, TOP), translated(DOOR, BOTTOM)])

    async def test_one_bad_reply_keeps_other_labels_and_avoids_a_retry_loop(self) -> None:
        async def translate(text: str) -> str:
            result = await self.translate(text)
            if text == "bad":
                raise ValueError
            return result

        blocks = live.Blocks(translate)
        self.addAsyncCleanup(blocks.close)
        page = [block(KEYS, TOP), block("bad", LEFT), block(DOOR, BOTTOM)]
        self.confirm(blocks, *page)
        await self.shown(blocks, translated(KEYS, TOP), translated(DOOR, BOTTOM))
        self.confirm(blocks, *page)
        await self.settled(blocks)
        self.assertEqual(self.calls.count("bad"), 1)
        self.assertTrue(blocks.partial)
        blocks.pause()
        self.assertFalse(blocks.partial)
        blocks.feed(page, snapshot=True)
        await self.settled(blocks)
        self.assertEqual(self.calls.count("bad"), 3)
        self.assertTrue(blocks.partial)

    async def test_ambiguous_numbers_require_translation(self) -> None:
        blocks = self.session()
        for text in ("Kill 2 of 2", "Kill 5 of 9", "Kill 1 of 9"):
            self.confirm(blocks, block(text, TOP))
            await self.shown(blocks, translated(text, TOP))
        self.assertEqual(len(self.calls), 3)

    async def test_a_timeout_is_reported_without_the_screen_text(self) -> None:
        blocks = self.session(timeout=SHORT)
        self.hold(KEYS)
        self.confirm(blocks, block(KEYS, BOTTOM))
        with self.assertRaisesRegex(RuntimeError, "TimeoutError") as failure:
            await self.watch(blocks, lambda: False, "timeout")
        self.assertNotIn(KEYS, str(failure.exception))
