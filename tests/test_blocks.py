"""Drive the translation of several screen blocks through scripted readings."""

import asyncio
import unittest
from collections.abc import Callable
from typing import Any
from unittest.mock import patch

from support import settled
from translate_game import live
from translate_game.cli import CliError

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

    async def test_replacement_waits_for_the_last_row_and_keeps_duplicate_positions(self) -> None:
        blocks = self.session(together=True)
        door = self.hold(DOOR)
        blocks.feed([block(KEYS, LEFT), block(KEYS, RIGHT), block(DOOR, BOTTOM)], snapshot=True)
        await self.requested(blocks, DOOR)
        self.assertEqual(blocks.items, [])
        self.assertEqual(blocks.outcome(3, 3)["phase"], "translating")
        door.set()
        await settled(blocks)
        self.assertEqual(self.calls, [KEYS, DOOR])
        self.assertEqual(
            blocks.items,
            [translated(KEYS, LEFT), translated(KEYS, RIGHT), translated(DOOR, BOTTOM)],
        )
        self.assertEqual(blocks.outcome(3, 3)["shown"], 3)

    async def test_an_entry_that_comes_back_asks_for_one_more_reading(self) -> None:
        blocks = self.session()
        close, load, new = block("Close", LEFT), block("Load", RIGHT), block("New", RIGHT)
        self.confirm(blocks, close, load)
        await settled(blocks)
        self.assertFalse(blocks.news)
        self.confirm(blocks, close, new)
        blocks.feed([close, load])
        self.assertTrue(blocks.news)
        blocks.feed([close, load])
        await self.shown(blocks, translated("Close", LEFT), translated("Load", RIGHT))
        blocks.feed([close])  # One reading that misses it does not make it new again.
        blocks.feed([close, load])
        self.assertFalse(blocks.news)
        self.assertEqual(len(blocks.items), 2)

    async def test_automatic_page_does_not_wait_for_a_slow_or_a_late_line(self) -> None:
        blocks = self.session(together=True)
        door = self.hold(DOOR)
        page = block("Save", LEFT), block("Load", RIGHT), block(DOOR, BOTTOM)
        self.confirm(blocks, *page)
        await self.requested(blocks, DOOR)
        self.assertEqual(blocks.items, [])
        with patch("translate_game.live.PAGE_WAIT", 0):
            self.assertEqual(blocks.items, [translated("Save", LEFT), translated("Load", RIGHT)])
        door.set()
        await settled(blocks)
        self.assertEqual(blocks.outcome(3, 3)["shown"], 3)
        # One more line on a page that is already on screen.
        quit_line = self.hold("Quit")
        self.confirm(blocks, *page, block("Quit", TOP))
        await self.requested(blocks, "Quit")
        self.assertEqual(blocks.outcome(4, 4)["shown"], 3)
        quit_line.set()
        await settled(blocks)
        self.assertEqual(blocks.outcome(4, 4)["shown"], 4)

    async def test_delayed_batch_uses_only_current_rows_and_positions(self) -> None:
        started, release = asyncio.Event(), asyncio.Event()

        async def batch(lines: list[str]) -> dict[str, str]:
            started.set()
            await release.wait()
            return {line: f"[{line}]" for line in lines}

        blocks = self.session(together=True, translate_page=batch)
        self.confirm(
            blocks, block(KEYS, TOP), block(DOOR, LEFT), block("Save", RIGHT), block("Load", BOTTOM)
        )
        await asyncio.wait_for(started.wait(), TIMEOUT)
        self.confirm(blocks, block(DOOR, TOP), block("Quit", RIGHT))
        release.set()
        await settled(blocks)
        self.assertEqual(self.calls, ["Quit"])
        self.assertEqual(blocks.items, [translated(DOOR, TOP), translated("Quit", RIGHT)])

    async def test_cached_menu_batches_two_new_lines_and_skips_unchanged_ones(self) -> None:
        requests = []

        async def batch(lines: list[str]) -> dict[str, str]:
            requests.append(lines)
            return {line: f"[{line}]" for line in lines}

        blocks = self.session(together=True, translate_page=batch)
        for a, b in [("Hint", "More"), ("New hint", "Next"), ("Hint", "More")]:
            blocks.feed(
                [block("Continue", TOP), block("Load", LEFT), block(a, RIGHT), block(b, BOTTOM)],
                snapshot=True,
            )
            await settled(blocks)
            self.assertEqual(len(blocks.items), 4)
            blocks.pause()
        self.assertEqual(requests, [["Continue", "Load", "Hint", "More"], ["New hint", "Next"]])
        self.assertFalse(self.calls)

    async def test_large_invalid_batch_retries_smaller_groups(self) -> None:
        sizes = []

        async def batch(lines: list[str]) -> dict[str, str]:
            sizes.append(len(lines))
            return {} if len(lines) > 24 else {line: f"[{line}]" for line in lines}

        blocks = self.session(together=True, translate_page=batch, allow_numbers=False)
        lines = [block(f"Item {i}", TOP) for i in range(40)]
        blocks.feed(lines, snapshot=True)
        await settled(blocks)
        self.assertEqual(sizes, [40, 24, 16])
        self.assertEqual(len(blocks.items), 40)
        self.assertFalse(self.calls)

    async def test_page_limit_counts_source_characters(self) -> None:
        sizes = []

        async def batch(lines: list[str]) -> dict[str, str]:
            sizes.append(sum(map(len, lines)))
            return {line: f"[{line}]" for line in lines}

        blocks = self.session(together=True, translate_page=batch, allow_numbers=False)
        lines = [block(str(i).zfill(400), TOP) for i in range(16)]
        blocks.feed(lines, snapshot=True)
        await settled(blocks)
        self.assertEqual(sizes, [3200, 3200])
        self.assertEqual(len(blocks.items), 16)
        self.assertFalse(self.calls)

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

    async def test_a_reading_from_before_a_pause_confirms_nothing(self) -> None:
        blocks = self.session()
        blocks.feed([block(KEYS, TOP)])
        blocks.feed([block(DOOR, TOP)])
        blocks.pause()
        blocks.feed([block(KEYS, TOP)])
        await self.settled(blocks)
        self.assertEqual(self.calls, [])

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
        self.assertGreaterEqual(self.starts[1] - self.starts[0], SHORT * 0.9 - 1e-6)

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

    async def test_a_command_shows_each_block_as_soon_as_it_is_ready(self) -> None:
        blocks = self.session(workers=2)
        keys = self.hold(KEYS)
        blocks.feed([block(KEYS, TOP), block(DOOR, BOTTOM)], snapshot=True)
        await self.shown(blocks, translated(DOOR, BOTTOM))
        self.assertEqual(self.calls, [KEYS, DOOR])
        keys.set()
        await self.shown(blocks, translated(KEYS, TOP), translated(DOOR, BOTTOM))

    async def test_a_command_does_not_wait_for_the_automatic_interval(self) -> None:
        blocks = self.session(interval=TIMEOUT * 10)
        blocks.feed([block(KEYS, TOP), block(DOOR, BOTTOM)], snapshot=True)
        await self.shown(blocks, translated(KEYS, TOP), translated(DOOR, BOTTOM))

    async def test_a_new_page_takes_the_place_of_requests_nobody_will_read(self) -> None:
        blocks = self.session()
        self.hold(KEYS)
        blocks.feed([block(KEYS, TOP)], snapshot=True)
        await self.requested(blocks, KEYS)
        blocks.feed([block(DOOR, TOP)], snapshot=True)
        await self.shown(blocks, translated(DOOR, TOP))
        await self.settled(blocks)
        self.assertEqual(self.cancelled, [KEYS])

    async def test_a_failed_command_explains_itself_and_can_be_repeated(self) -> None:
        for error in (ValueError("private"), CliError("Usage limit reached.")):
            with self.subTest(error=type(error).__name__):
                replies: list[Any] = [error, error, "[ok]"]

                async def translate(_: str, replies: list[Any] = replies) -> str:
                    reply = replies.pop(0)
                    if isinstance(reply, Exception):
                        raise reply
                    return str(reply)

                blocks = live.Blocks(translate)
                self.addAsyncCleanup(blocks.close)
                page = [block(KEYS, TOP)]
                blocks.feed(page, snapshot=True)
                await settled(blocks)
                self.assertEqual(blocks.items, [])
                self.assertEqual(blocks.outcome(1, 1)["phase"], "failed")
                self.assertTrue(blocks.problem)
                self.assertNotIn("private", blocks.problem)
                blocks.pause()
                del replies[:-1]
                blocks.feed(page, snapshot=True)
                await settled(blocks)
                self.assertEqual(blocks.items, [block("[ok]", TOP)])
                self.assertFalse(blocks.problem)

    async def test_cancelled_error_cannot_refuse_the_replacement_request(self) -> None:
        started = asyncio.Event()

        async def late(_: str) -> str:
            if started.is_set():
                await asyncio.sleep(0)
                return "new"
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                raise CliError("Old refusal") from None
            raise AssertionError

        blocks = live.Blocks(late)
        self.addAsyncCleanup(blocks.close)
        blocks.feed([block(KEYS, TOP)], snapshot=True)
        await asyncio.wait_for(started.wait(), TIMEOUT)
        blocks.pause()
        blocks.feed([block(KEYS, TOP)], snapshot=True)
        await settled(blocks)
        self.assertFalse(blocks.problem)
        self.assertEqual(blocks.items, [block("new", TOP)])

    async def test_failed_snapshot_can_be_repeated_without_a_pause(self) -> None:
        attempts = 0

        async def translate(_: str) -> str:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise CliError("Temporary failure")
            return "OK"

        blocks = live.Blocks(translate)
        self.addAsyncCleanup(blocks.close)
        blocks.feed([block(KEYS, TOP)], snapshot=True)
        await settled(blocks)
        self.assertTrue(blocks.problem)
        blocks.feed([block(KEYS, TOP)], snapshot=True)
        await settled(blocks)
        self.assertEqual(blocks.items, [block("OK", TOP)])
        self.assertFalse(blocks.problem)

    async def test_unexpected_page_error_falls_back_once(self) -> None:
        attempts = 0

        async def batch(lines: list[str]) -> dict[str, str]:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise KeyError("private")
            return {}

        blocks = self.session(translate_page=batch, page_from=2)
        blocks.feed([block(KEYS, TOP), block(DOOR, LEFT)], snapshot=True)
        await settled(blocks)
        self.assertEqual(attempts, 1)
        self.assertEqual(blocks.items, [translated(KEYS, TOP), translated(DOOR, LEFT)])

    async def test_cancelled_batch_cannot_block_a_new_snapshot(self) -> None:
        started = asyncio.Event()

        async def batch(lines: list[str]) -> dict[str, str]:
            if started.is_set():
                await asyncio.sleep(0)
                return {line: "new" for line in lines}
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                raise CliError("Old refusal") from None
            raise AssertionError

        blocks = self.session(translate_page=batch, page_from=2)
        page = [block(KEYS, TOP), block(DOOR, LEFT)]
        blocks.feed(page, snapshot=True)
        await asyncio.wait_for(started.wait(), TIMEOUT)
        blocks.pause()
        blocks.feed(page, snapshot=True)
        await settled(blocks)
        self.assertFalse(blocks.problem)
        self.assertEqual(blocks.items, [block("new", TOP), block("new", LEFT)])
