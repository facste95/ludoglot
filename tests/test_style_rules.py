"""Drive the style analysis through scripted layouts and a held model reply."""

import asyncio
import contextlib
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from translate_game.styles import MAX_LAYOUTS, Styles, corrected, read_styles, write_styles

BOX = [0.1, 0.2, 0.5, 0.25]
FIELDS = ["areas", "types", "color", "reuse"]
SETTLE_STEPS = 10
TIMEOUT = 5  # Only bounds a failing test. No assertion depends on elapsed time.


def reply(kind: str, **extra: Any) -> str:
    return json.dumps({"regions": [{"kind": kind, "box": BOX, "confidence": 0.9, **extra}]})


async def settle() -> None:
    for _ in range(SETTLE_STEPS):
        await asyncio.sleep(0)


class Model:
    """Answers with the image as region kind, after the gate opens or despite a cancellation."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.prompt = ""
        self.gate = asyncio.Event()
        self.gate.set()
        self.answer = ""

    async def __call__(self, prompt: str, image: bytes) -> str:
        self.prompt = prompt
        self.calls.append(image.decode())
        with contextlib.suppress(asyncio.CancelledError):
            await self.gate.wait()
        return self.answer or reply(image.decode())


class StylesTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "styles" / "12.json"
        self.model = Model()

    def styles(
        self,
        *flags: str,
        mode: str = "adaptive",
        interval: float = 0,
        path: Path | None = None,
    ) -> Styles:
        styles = Styles([*FIELDS, *flags], mode, interval, TIMEOUT, self.model, path)
        self.addAsyncCleanup(styles.close)
        return styles

    def kinds(self, styles: Styles) -> list[str]:
        return [region["kind"] for region in styles.regions]

    async def test_auto_analyzes_each_layout_once(self) -> None:
        styles = self.styles("auto")
        for kind, layout in [("name", "a"), ("name", "a"), ("choice", "b"), ("choice", "b")]:
            self.assertTrue(styles.wanted)
            styles.offer(kind.encode(), layout)
            await settle()
            self.assertEqual(self.kinds(styles), [kind])
        self.assertEqual(self.model.calls, ["name", "choice"])

    async def test_interval_delays_automatic_and_manual_requests(self) -> None:
        styles = self.styles("auto", interval=60)
        styles.offer(b"name", "a")
        await settle()
        styles.request()
        self.assertFalse(styles.wanted)
        styles.offer(b"choice", "b")
        await settle()
        self.assertEqual(self.model.calls, ["name"])

    async def test_reply_for_a_previous_layout_is_kept_but_not_shown(self) -> None:
        self.model.gate.clear()
        styles = self.styles("auto")
        styles.offer(b"name", "a")
        await settle()
        styles.offer(b"choice", "b")
        self.model.gate.set()
        await settle()
        self.assertEqual((styles.layout, styles.regions), ("b", []))
        styles.offer(b"tooltip", "a")
        self.assertEqual(self.kinds(styles), ["name"])
        self.assertEqual(self.model.calls, ["name"])

    async def test_pause_discards_the_reply_and_auto_asks_again(self) -> None:
        self.model.gate.clear()
        styles = self.styles("auto")
        styles.offer(b"name", "a")
        await settle()
        styles.pause()
        await settle()
        self.assertTrue(styles.wanted)
        self.assertEqual(styles.regions, [])
        self.model.gate.set()
        styles.offer(b"choice", "a")
        await settle()
        self.assertEqual(self.kinds(styles), ["choice"])

    async def test_correction_wins_over_a_running_analysis(self) -> None:
        self.model.gate.clear()
        styles = self.styles("auto")
        styles.offer(b"name", "a")
        await settle()
        styles.replace([{"kind": "check", "box": BOX}])
        self.model.gate.set()
        await settle()
        self.assertEqual(self.kinds(styles), ["check"])

    async def test_pause_keeps_a_known_layout_when_another_is_running(self) -> None:
        write_styles(self.path, {"b": corrected([{"kind": "check", "box": BOX}])})
        self.model.gate.clear()
        styles = self.styles("auto", path=self.path)
        styles.offer(b"name", "a")
        await settle()
        styles.offer(b"choice", "b")
        styles.pause()
        await settle()
        self.model.gate.set()
        styles.offer(b"choice", "b")
        await settle()
        self.assertEqual(self.kinds(styles), ["check"])

    async def test_request_made_while_paused_is_served_on_resume(self) -> None:
        styles = self.styles()
        styles.request()
        styles.pause()
        self.assertTrue(styles.wanted)
        styles.offer(b"name", "a")
        await settle()
        self.assertEqual(self.kinds(styles), ["name"])

    async def test_failure_warns_without_content_and_only_a_request_retries(self) -> None:
        styles = self.styles("auto")
        self.model.answer = reply("secret line")
        styles.offer(b"name", "a")
        await settle()
        self.assertTrue(styles.warning)
        self.assertNotIn("secret", styles.warning)
        self.model.answer = ""
        styles.offer(b"name", "a")
        await settle()
        self.assertEqual(len(self.model.calls), 1)
        styles.request()
        styles.offer(b"name", "a")
        await settle()
        self.assertEqual((self.kinds(styles), styles.warning), (["name"], ""))

    async def test_disabled_fields_are_neither_requested_nor_used(self) -> None:
        self.model.answer = reply("name", font="serif", color="#AABBCC", text="Hello")
        styles = self.styles("auto")
        styles.offer(b"name", "a")
        await settle()
        self.assertNotIn('"font"', self.model.prompt)
        self.assertIn('"color"', self.model.prompt)
        region = styles.regions[0]
        self.assertEqual((region["font"], region["color"]), ("sans", "#aabbcc"))
        self.assertNotIn("text", region)

    async def test_classic_display_never_asks_for_an_image(self) -> None:
        styles = self.styles("auto", mode="classic")
        styles.request()
        self.assertFalse(styles.wanted)
        styles.offer(b"name", "a")
        await settle()
        self.assertEqual(self.model.calls, [])

    async def test_saved_corrections_are_reused_and_reset(self) -> None:
        first = self.styles("auto", "save", path=self.path)
        first.offer(b"name", "a")
        await settle()
        first.replace([{"kind": "check", "box": BOX}])

        second = self.styles("auto", "save", path=self.path)
        second.offer(b"name", "a")
        await settle()
        self.assertEqual(self.kinds(second), ["check"])
        self.assertEqual(self.model.calls, ["name"])
        second.replace([])
        self.assertEqual(read_styles(self.path), {})

    async def test_nothing_is_written_without_the_save_flag(self) -> None:
        styles = self.styles("auto", path=self.path)
        styles.offer(b"name", "a")
        await settle()
        self.assertEqual(self.kinds(styles), ["name"])
        self.assertFalse(self.path.exists())

    async def test_saved_layouts_are_bounded_and_drop_the_oldest(self) -> None:
        region = corrected([{"box": BOX}])
        write_styles(self.path, {f"old-{index}": region for index in range(MAX_LAYOUTS)})
        styles = self.styles("auto", "save", path=self.path)
        styles.offer(b"name", "new")
        await settle()
        saved = read_styles(self.path)
        self.assertEqual(len(saved), MAX_LAYOUTS)
        self.assertNotIn("old-0", saved)
        self.assertIn("new", saved)

    async def test_unreadable_file_does_not_block_the_session(self) -> None:
        self.path.parent.mkdir()
        self.path.write_text("{", encoding="utf-8")
        styles = self.styles("auto", "save", path=self.path)
        self.assertTrue(styles.warning)
        styles.offer(b"name", "a")
        await settle()
        self.assertEqual(self.kinds(styles), ["name"])

    async def test_malformed_layout_is_rejected(self) -> None:
        styles = self.styles("auto")
        for layout in ["", "../a", "Hello there", "a" * 1000]:
            with self.subTest(layout=layout[:20]), self.assertRaises(ValueError):
                styles.offer(b"name", layout)
        self.assertEqual(self.model.calls, [])


class StoredStylesTest(unittest.TestCase):
    def test_invalid_regions(self) -> None:
        changes: list[dict[str, object]] = [
            {"kind": "Hello"},
            {"box": [0.6, 0, 0.5, 1]},
            {"box": [0, 0, float("nan"), 1]},
            {"box": [0, 0, True, 1]},
            {"font": "Arial, url(x)"},
            {"size": 10_000},
            {"color": "red"},
            {"background": "#fff;x"},
            {"align": ["left"]},
            {"confidence": 2},
            {"text": "Hello"},
        ]
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ValueError):
                corrected([{"box": BOX, **change}])

    def test_invalid_write_preserves_the_previous_file(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "12.json"
            valid = {"a": corrected([{"box": BOX}])}
            write_styles(path, valid)
            for layouts in [{"Hello there": []}, {"a": [{"box": BOX, "text": "Hello"}]}, []]:
                with self.subTest(layouts=layouts), self.assertRaises(ValueError):
                    write_styles(path, layouts)
            self.assertEqual(read_styles(path), valid)
