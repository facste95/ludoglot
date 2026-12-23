"""Drive the style analysis through scripted layouts and a held model reply."""

import asyncio
import contextlib
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from translate_game.styles import (
    MAX_LAYOUTS,
    Styles,
    corrected,
    read_styles,
    style_profile,
    write_styles,
)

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

    async def test_failed_edit_is_not_applied_or_saved_by_the_next_analysis(self) -> None:
        styles = self.styles("auto", "save", path=self.path)
        styles.offer(b"name", "a")
        await settle()
        with (
            patch("translate_game.styles.save_private", side_effect=OSError),
            self.assertRaises(OSError),
        ):
            styles.replace([{"kind": "choice", "box": BOX}])
        self.assertEqual(self.kinds(styles), ["name"])
        styles.offer(b"tooltip", "b")
        await settle()
        self.assertEqual(read_styles(self.path)["a"][0]["kind"], "name")

    async def test_unreadable_file_does_not_block_the_session(self) -> None:
        self.path.parent.mkdir()
        for raw in ("{", "[" * 200_000):
            with self.subTest(length=len(raw)):
                self.path.write_text(raw)
                styles = self.styles("auto", "save", path=self.path)
                self.assertTrue(styles.warning)
                styles.offer(b"name", "a")
                await settle()
                self.assertEqual(self.kinds(styles), ["name"])
                self.assertEqual(self.path.read_text(), raw)
                self.assertTrue(styles.warning)

    async def test_removing_a_region_does_not_confirm_uncertain_neighbours(self) -> None:
        items = corrected(
            [
                {"kind": "name", "box": BOX, "confidence": 0.3},
                {"kind": "choice", "box": BOX, "confidence": 0.2},
                {"kind": "description", "box": BOX, "confidence": 0.1},
            ]
        )
        write_styles(self.path, {"a": items})
        styles = self.styles("save", path=self.path)
        styles.offer(b"", "a")
        styles.replace([{**items[1], "size": 37}, items[2]])
        self.assertEqual([r["confidence"] for r in read_styles(self.path)["a"]], [1, 0.1])

    async def test_independent_visual_estimates_do_not_invalidate_each_other(self) -> None:
        styles = self.styles("auto", "save", "size", path=self.path)
        self.model.answer = json.dumps(
            {
                "regions": [
                    {"box": BOX, "kind": "menu", "confidence": 0.84},
                    {"box": BOX, "kind": "description", "size": 5},
                    {"box": [0.8, 0.2, 0.4, 0.2], "kind": "choice"},
                    {"box": BOX, "kind": "name", "color": "invalid"},
                    {"box": BOX, "kind": "tooltip", "text": "not stored", "confidence": 0.95},
                ]
            }
        )
        styles.offer(b"screen", "a")
        await settle()
        self.assertEqual(self.kinds(styles), ["menu", "tooltip"])
        self.assertEqual(read_styles(self.path)["a"], styles.regions)
        self.assertNotIn("not stored", self.path.read_text())
        self.model.answer = json.dumps({"regions": [{"box": BOX, "size": 4}]})
        styles.request()
        styles.offer(b"invalid", "a")
        await settle()
        self.assertTrue(styles.warning)
        self.assertEqual(self.kinds(styles), ["menu", "tooltip"])
        self.assertEqual(read_styles(self.path)["a"], styles.regions)

    async def test_visual_model_one_region_over_limit_keeps_the_first_valid_regions(self) -> None:
        styles = self.styles("auto", "save", path=self.path)
        self.model.answer = json.dumps(
            {
                "regions": [
                    *(
                        {"kind": "menu", "confidence": 0.88, "box": [0, i / 40, 0.5, 0.02]}
                        for i in range(32)
                    ),
                    {"kind": "tooltip", "box": BOX},
                ]
            }
        )
        styles.offer(b"screen", "a")
        await settle()
        self.assertEqual(self.kinds(styles), ["menu"] * 32)
        saved = read_styles(self.path)["a"]
        self.assertEqual(saved, styles.regions)
        with self.assertRaises(ValueError):
            styles.replace(saved + [saved[0]])

    async def test_disk_failure_keeps_estimates_in_memory_for_reuse(self) -> None:
        styles = self.styles("auto", "save", path=self.path)
        with patch("translate_game.styles.save_private", side_effect=OSError):
            for layout in ("a", "b", "a", "b"):
                styles.offer(b"name", layout)
                await settle()
                self.assertEqual(self.kinds(styles), ["name"])
        self.assertEqual(len(self.model.calls), 2)
        self.assertTrue(styles.warning)

    async def test_new_estimates_without_reuse_do_not_erase_a_saved_correction(self) -> None:
        styles = Styles(
            ["auto", "save", "types", "areas"], "replace", 0, TIMEOUT, self.model, self.path
        )
        self.addAsyncCleanup(styles.close)
        styles.offer(b"name", "a")
        await settle()
        styles.replace([{"kind": "menu", "box": BOX}])
        for layout in ("b", "a"):
            styles.offer(b"choice", layout)
            await settle()
            self.assertEqual(self.kinds(styles), ["choice"])
        self.assertEqual(read_styles(self.path)["a"][0]["kind"], "menu")
        self.assertEqual(read_styles(self.path)["b"][0]["kind"], "choice")

    async def test_edit_from_previous_analysis_cannot_replace_the_new_regions(self) -> None:
        styles = self.styles("auto", "save", path=self.path)

        def estimates(v: float) -> str:
            return json.dumps(
                {"regions": [{"kind": k, "box": BOX, "confidence": v} for k in ("menu", "name")]}
            )

        self.model.answer = estimates(0.3)
        styles.offer(b"first", "a")
        await settle()
        original = styles.regions.copy()
        self.model.answer = estimates(0.4)
        styles.request()
        styles.offer(b"second", "a")
        await settle()
        with self.assertRaises(ValueError):
            styles.replace([{**original[0], "font": "mono"}, original[1]], previous=original)
        self.assertEqual([r["confidence"] for r in read_styles(self.path)["a"]], [0.4, 0.4])

    async def test_partial_analysis_cannot_replace_a_complete_layout(self) -> None:
        styles = self.styles("auto", "save", path=self.path)
        styles.offer(b"name", "a")
        await settle()
        styles.replace([{"kind": "menu", "box": BOX}])
        self.model.answer = json.dumps(
            {"regions": [{"kind": "name", "box": BOX, "confidence": 0.1}, {"box": [0, 0, 2, 2]}]}
        )
        styles.request()
        styles.offer(b"second", "a")
        await settle()
        self.assertTrue(styles.warning)
        self.assertEqual(self.kinds(styles), ["menu"])
        self.assertEqual(read_styles(self.path)["a"], styles.regions)

    async def test_cancelled_automatic_analysis_does_not_schedule_a_manual_overwrite(self) -> None:
        styles = self.styles("auto", "save", path=self.path)
        styles.offer(b"menu", "b")
        await settle()
        styles.replace([{"kind": "choice", "box": BOX}])

        async def interrupted(prompt: str, image: bytes) -> str:
            raise asyncio.CancelledError

        with patch.object(Model, "__call__", side_effect=interrupted):
            styles.offer(b"name", "a")
            await settle()
        self.assertFalse(styles.manual)
        styles.offer(b"name", "b")
        await settle()
        self.assertEqual(self.kinds(styles), ["choice"])
        self.assertEqual(read_styles(self.path)["b"], styles.regions)

        with patch.object(Model, "__call__", side_effect=interrupted):
            styles.request()
            styles.offer(b"name", "b")
            await settle()
        self.assertTrue(styles.manual)

    async def test_edit_cancels_pending_request_and_protects_partial_estimate(self) -> None:
        styles = self.styles("auto", "save", path=self.path)
        partial = json.loads(reply("menu"))["regions"] + [{"box": [2, 0, 1, 1]}]
        self.model.answer = json.dumps({"regions": partial})
        styles.offer(b"name", "a")
        await settle()
        styles.request()
        styles.replace([{"kind": "name", "box": BOX}])
        self.assertFalse(styles.manual)
        styles.offer(b"name", "a")
        await settle()
        self.assertEqual(len(self.model.calls), 1)
        self.model.answer = json.dumps({"regions": partial + [{"kind": "check", "box": BOX}]})
        styles.request()
        styles.offer(b"name", "a")
        await settle()
        self.assertEqual(self.kinds(styles), ["name"])
        self.assertEqual(read_styles(self.path)["a"], styles.regions)

    async def test_new_partial_estimate_can_be_completed_with_reuse_off(self) -> None:
        styles = Styles(
            ["auto", "save", "types", "areas"], "replace", 0, TIMEOUT, self.model, self.path
        )
        self.addAsyncCleanup(styles.close)
        menu = json.loads(reply("menu"))["regions"]
        for extra in [{"box": [2, 0, 1, 1]}, {"kind": "check", "box": BOX}]:
            self.model.answer = json.dumps({"regions": menu + [extra]})
            styles.request()
            styles.offer(b"screen", "a")
            await settle()
            self.assertEqual(read_styles(self.path)["a"], styles.regions)
        self.assertEqual(self.kinds(styles), ["menu", "check"])
        self.assertFalse(styles.warning)

    async def test_partial_estimates_recover_and_preserve_saved_styles_without_reuse(self) -> None:
        partial = json.loads(reply("menu"))["regions"] + [{"box": [2, 0, 1, 1]}]
        self.model.answer = json.dumps({"regions": partial})
        styles = self.styles("auto", "save", path=self.path)
        styles.offer(b"name", "a")
        await settle()
        self.assertEqual(self.kinds(styles), ["menu"])
        self.model.answer = json.dumps({"regions": partial + [{"kind": "check", "box": BOX}]})
        styles.request()
        styles.offer(b"name", "a")
        await settle()
        self.assertEqual(self.kinds(styles), ["menu", "check"])
        styles.replace([{"kind": "dialogue", "box": BOX}])
        fresh = Styles(
            ["auto", "save", "types", "areas"], "replace", 0, TIMEOUT, self.model, self.path
        )
        self.addAsyncCleanup(fresh.close)
        fresh.offer(b"name", "a")
        await settle()
        self.assertEqual(self.kinds(fresh), ["menu", "check"])
        self.assertEqual(read_styles(self.path)["a"][0]["kind"], "dialogue")

    async def test_empty_reply_is_not_stored_and_only_a_request_retries(self) -> None:
        styles = self.styles("auto", "save", path=self.path)
        self.model.answer = json.dumps({"regions": []})
        for _ in range(2):
            styles.offer(b"name", "a")
            await settle()
        self.assertEqual(self.model.calls, ["name"])
        self.assertTrue(styles.warning)
        self.assertFalse(self.path.exists())
        self.model.answer = ""
        later = self.styles("auto", "save", path=self.path)
        for session in (styles, later):
            session.request()
            session.offer(b"menu", "a")
            await settle()
            self.assertEqual(self.kinds(session), ["menu"])

    async def test_empty_reply_keeps_the_previous_correction(self) -> None:
        styles = self.styles("auto", "save", path=self.path)
        styles.offer(b"name", "a")
        await settle()
        styles.replace([{"kind": "check", "box": BOX}])
        self.model.answer = json.dumps({"regions": []})
        styles.request()
        styles.offer(b"name", "a")
        await settle()
        self.assertEqual(len(self.model.calls), 2)
        self.assertEqual(self.kinds(styles), ["check"])
        self.assertEqual(read_styles(self.path)["a"], styles.regions)

    async def test_stored_empty_layout_is_analyzed_again(self) -> None:
        write_styles(self.path, {"a": [], "b": corrected([{"kind": "check", "box": BOX}])})
        styles = self.styles("auto", "save", path=self.path)
        for layout, kind in (("a", "name"), ("b", "check")):
            styles.offer(b"name", layout)
            await settle()
            self.assertEqual(self.kinds(styles), [kind])
        self.assertEqual(self.model.calls, ["name"])
        self.assertEqual(read_styles(self.path).keys(), {"a", "b"})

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

    def test_profile_hides_stored_empty_layouts_without_rewriting_the_file(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "styles.json"
            valid = corrected([{"box": BOX}])
            write_styles(path, {"a": [], "b": valid})
            stored = path.read_bytes()
            self.assertEqual(style_profile(Path(root)), {"styles": {"b": valid}})
            self.assertEqual(path.read_bytes(), stored)

    def test_stored_empty_layouts_are_still_validated(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "12.json"
            invalid: list[dict[str, object]] = [
                {"Hello there": []},
                {"a": {}},
                {f"l{index}": [] for index in range(MAX_LAYOUTS + 1)},
            ]
            for layouts in invalid:
                with self.subTest(count=len(layouts)), self.assertRaises(ValueError):
                    path.write_text(json.dumps(layouts))
                    read_styles(path)
