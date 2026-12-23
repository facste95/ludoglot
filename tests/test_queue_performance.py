"""Targeted tests and measurable comparisons for local queue scheduling, reuse, fallback and limits."""

import asyncio
import json
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from translate_game import live
from translate_game.assets import Paths
from translate_game.roles import Roles
from translate_game.runtime import (
    GROUP_BYTES,
    GROUP_LINES,
    LocalRuntime,
    _plan_chunks,
)
from translate_game.scene import Scene

PATHS = Paths(Path("unused"), Path("unused"), Path(), Path())


class SlotSimulator:
    """Deterministic virtual-time N-slot server to measure makespan without wall-clock flakiness."""

    def __init__(self, slots: int, *, base_ms: float = 80.0, per_char_ms: float = 6.5) -> None:
        self.slots = slots
        self.base_ms = base_ms
        self.per_char_ms = per_char_ms

    def estimate_ms(self, payload_text: str) -> float:
        return self.base_ms + self.per_char_ms * len(payload_text)

    def schedule_offline(self, durations: list[float]) -> float:
        """Simulate FIFO execution of durations on self.slots parallel slots."""
        free = [0.0] * self.slots
        for dur in durations:
            idx = min(range(self.slots), key=lambda i: free[i])
            free[idx] += dur
        return max(free)


class ChunkPlanningTest(unittest.TestCase):
    def test_story2_nine_lines_fill_all_four_slots_and_cut_peak_batch_weight(self) -> None:
        sizes = [6, 32, 20, 67, 76, 67, 73, 34, 18]
        sources = [chr(65 + i) * n for i, n in enumerate(sizes)]
        chunks = _plan_chunks(sources, slots=4, busy=0)
        self.assertEqual(len(chunks), 4)
        self.assertEqual(sum(len(c) for c in chunks), len(sources))
        self.assertEqual({s for c in chunks for s in c}, set(sources))

        # Baseline (0.4.6): min(4, 9 // 4) = 2 count-sliced groups -> heavy second group (~270B).
        old_groups = [sources[:4], sources[4:]]
        old_peak = max(sum(len(s.encode()) for s in g) for g in old_groups)
        new_peak = max(sum(len(s.encode()) for s in c) for c in chunks)
        self.assertLess(new_peak, old_peak * 0.5)

        # Within each chunk, original screen order is preserved.
        order = {s: i for i, s in enumerate(sources)}
        for chunk in chunks:
            indices = [order[s] for s in chunk]
            self.assertEqual(indices, sorted(indices))

    def test_menu_chunks_balance_bytes_and_align_waves_with_busy_singles(self) -> None:
        short = [
            f"Short item {i}" if i % 3 else f"Longer menu tip number {i:02d} text here"
            for i in range(23)
        ]
        long_ = ["A" * 88, "B" * 91, "C" * 107]
        chunks_idle = _plan_chunks(short, slots=4, busy=0)
        self.assertEqual(len(chunks_idle), 4)
        # Baseline count-slicing puts clustered long tips into the first group.
        n = len(short)
        old_groups = [short[i * n // 4 : (i + 1) * n // 4] for i in range(4)]
        old_peak = max(sum(len(s.encode()) for s in g) for g in old_groups)
        new_peak = max(sum(len(s.encode()) for s in c) for c in chunks_idle)
        self.assertLess(new_peak, old_peak)

        # With 3 concurrent long singles busy on 4 slots, chunks wave-align to 5 (3 + 5 = 8 = 2*4).
        chunks_mixed = _plan_chunks(short, slots=4, busy=len(long_))
        self.assertEqual(len(chunks_mixed), 5)
        for chunk in chunks_mixed:
            self.assertGreaterEqual(len(chunk), 2)
            self.assertLessEqual(len(chunk), GROUP_LINES)
            self.assertLessEqual(sum(len(s.encode()) for s in chunk), GROUP_BYTES)

    def test_single_slot_deck_minimizes_batch_count_and_respects_bounds(self) -> None:
        items = [f"Option label number {i:02d} with description" for i in range(40)]
        chunks = _plan_chunks(items, slots=1, busy=0)
        self.assertEqual(len(chunks), 3)  # 40 lines / 16 lines per group -> 3 minimal batches
        self.assertEqual({s for c in chunks for s in c}, set(items))
        for chunk in chunks:
            self.assertGreaterEqual(len(chunk), 2)
            self.assertLessEqual(len(chunk), GROUP_LINES)
            self.assertLessEqual(sum(len(s.encode()) for s in chunk), GROUP_BYTES)

    def test_oversize_and_non_ascii_items_respect_utf8_byte_limit(self) -> None:
        oversize = "è" * (GROUP_BYTES // 2 + 10)  # > 640 UTF-8 bytes even though len < 640
        normal = [f"Voce città {i}" for i in range(10)]
        chunks = _plan_chunks([oversize, *normal], slots=4, busy=0)
        packed = [s for c in chunks for s in c]
        self.assertNotIn(oversize, packed)
        self.assertEqual(set(packed), set(normal))
        for chunk in chunks:
            self.assertLessEqual(sum(len(s.encode()) for s in chunk), GROUP_BYTES)

    def test_dense_eighty_lines_wave_align_without_serial_tail(self) -> None:
        items = [f"Menu option item number {i:02d} with extra" for i in range(80)]
        chunks = _plan_chunks(items, slots=4, busy=0)
        # 80 * 40B = 3200B -> min 5 chunks, rounded up to 2 full waves of 4 = 8 chunks.
        self.assertEqual(len(chunks), 8)
        self.assertEqual(len(chunks) % 4, 0)
        for chunk in chunks:
            self.assertGreaterEqual(len(chunk), 2)
            self.assertLessEqual(len(chunk), GROUP_LINES)
            self.assertLessEqual(sum(len(s.encode()) for s in chunk), GROUP_BYTES)


class BlocksSchedulingAndReuseTest(unittest.IsolatedAsyncioTestCase):
    async def test_dialogue_lpt_starts_long_paragraph_first_and_beats_fifo_makespan(self) -> None:
        texts = ["a" * 65, "b" * 76, "c" * 68, "d" * 71, "e" * 33, "f" * 292, "g" * 8]
        longest = max(texts, key=len)

        started_order: list[str] = []
        # Tiny real delays proportional to text length (100x faster than real model, same ratio).
        scale = 0.00015
        base = 0.004

        async def timed_translate(text: str) -> str:
            started_order.append(text)
            await asyncio.sleep(base + len(text) * scale)
            return f"[{text}]"

        blocks = live.Blocks(timed_translate, workers=4, together=True, page_text=80)
        self.addAsyncCleanup(blocks.close)
        reading = [{"text": t, "box": [0.1, i / 10, 0.8, 0.08]} for i, t in enumerate(texts)]
        blocks.feed(reading, snapshot=True)
        await blocks.wait_for_labels()

        # Longest paragraph MUST be dispatched first (t=0), not stuck behind 4 shorter lines.
        self.assertEqual(started_order[0], longest)
        self.assertEqual([b["text"] for b in blocks.items], [f"[{t}]" for t in texts])

        # Exact deterministic makespan comparison on 4 slots:
        sim = SlotSimulator(slots=4)
        fifo_ms = sim.schedule_offline([sim.estimate_ms(t) for t in texts])
        lpt_ms = sim.schedule_offline([sim.estimate_ms(t) for t in started_order])
        self.assertLess(lpt_ms, fifo_ms * 0.82)

    async def test_mixed_menu_starts_long_blocks_before_batch_and_caps_server_slots(self) -> None:
        config = {
            "translation": {"provider": "local", "model": "hy-mt3"},
            "analysis": {"provider": "off", "model": ""},
            "display": "replace",
            "consent": False,
        }
        roles = Roles(config, "", "Italian", {})
        self.addAsyncCleanup(roles.close)
        with patch.object(LocalRuntime, "start"):
            await roles.start(PATHS)
        runtime = roles.runtimes["hy-mt3"]
        scene = Scene(roles, None, None)
        self.addAsyncCleanup(scene.close)

        short = [f"Label number {i:02d}" for i in range(20)]
        longs = [
            "First detailed paragraph about the old harbor district " + "word " * 12,
            "Second detailed paragraph about the dockworkers union " + "word " * 9,
            "Third detailed paragraph about the missing badge " + "word " * 8,
        ]
        # Place long blocks at the end (worst case for FIFO, typical for game tooltips/descriptions).
        inputs = [
            {"text": t.strip(), "box": [0.05, i / 30, 0.8, 0.025]}
            for i, t in enumerate([*short, *longs])
        ]
        expected_longs = [t.strip() for t in longs]

        active = 0
        peak = 0
        first_requests: list[str] = []

        async def fake_request(
            method: str, path: str, payload: bytes = b"", progress: Any = None
        ) -> bytes:
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            try:
                body = json.loads(payload)
                source = body["messages"][0]["content"].rpartition("\n\n")[2]
                first_requests.append(source)
                await asyncio.sleep(0.01)
                if "\n" in source and source.startswith("1. "):
                    out = "\n".join(
                        line.replace("Label", "Etichetta") for line in source.splitlines()
                    )
                else:
                    out = f"T:{source}"
                return json.dumps({"choices": [{"message": {"content": out}}]}).encode()
            finally:
                active -= 1

        with (
            patch("translate_game.runtime.HY_SLOTS", 4),
            patch.object(runtime, "_running", return_value=True),
            patch.object(runtime, "_request", side_effect=fake_request),
        ):
            scene.blocks._workers = 4
            scene.page(inputs, [0, 0, 1, 1], lambda: b"", snapshot=True)
            await scene.blocks.wait_for_labels()

        # Total server concurrency across long singles + page chunks NEVER exceeded HY_SLOTS.
        self.assertLessEqual(peak, 4)
        self.assertGreaterEqual(peak, 3)
        # The 3 long blocks were dispatched first in LPT order (longest first).
        self.assertEqual(first_requests[:3], expected_longs)
        # Every single block translated accurately in its exact screen position.
        rendered = [b["text"] for b in scene.info()["blocks"]]
        self.assertEqual(len(rendered), len(inputs))
        self.assertEqual(rendered[-3:], [f"T:{t}" for t in expected_longs])

    async def test_numeric_template_index_reuses_respects_rules_eviction_and_clear(self) -> None:
        calls: list[str] = []

        async def translate(text: str) -> str:
            calls.append(text)
            return f"[{text}]"

        blocks = live.Blocks(translate)
        self.addAsyncCleanup(blocks.close)

        # Seed a reusable numeric template, an ambiguous one, and check "1" exclusion.
        for text in ("Gold 25", "Kill 2 of 2", "Kill 5 of 9"):
            blocks.feed([{"text": text, "box": [0, 0, 0.5, 0.1]}], snapshot=True)
            await blocks.wait_for_labels()

        # O(1) template hits without invoking translate().
        before = len(calls)
        blocks.feed(
            [
                {"text": "Gold 99", "box": [0, 0, 0.5, 0.1]},
                {"text": "Kill 7 of 12", "box": [0, 0.2, 0.5, 0.1]},
            ],
            snapshot=True,
        )
        self.assertEqual(len(calls), before)
        self.assertEqual([b["text"] for b in blocks.items], ["[Gold 99]", "[Kill 7 of 12]"])

        # Singular "1" must still call translate().
        blocks.feed([{"text": "Gold 1", "box": [0, 0, 0.5, 0.1]}], snapshot=True)
        await blocks.wait_for_labels()
        self.assertEqual(calls[-1], "Gold 1")

        # Evicting "Gold 25" from LRU cache clears its numeric template cleanly.
        for i in range(live.MAX_BLOCKS * 4 + 5):
            blocks._remember(blocks._cache, f"Filler {i}", f"[Filler {i}]")
        self.assertNotIn("Gold 25", blocks._cache)
        blocks.feed([{"text": "Gold 42", "box": [0, 0, 0.5, 0.1]}], snapshot=True)
        await blocks.wait_for_labels()
        self.assertEqual(calls[-1], "Gold 42")

        blocks._remember(blocks._cache, "Gold 42", "Gold forty-two")
        self.assertEqual(blocks._lookup("Gold 12"), "")
        # clear_cache() clears both _cache and _numeric.
        blocks.clear_cache()
        self.assertEqual(blocks._numeric, {})

    async def test_feed_skips_disk_cache_read_when_nothing_is_missing(self) -> None:
        reads: list[set[str]] = []

        class FakeMemory:
            failed = False

            def read(self, sources: set[str]) -> dict[str, str]:
                reads.append(set(sources))
                return {s: f"[{s}]" for s in sources}

            def save(self, rows: dict[str, str]) -> None:
                pass

        async def translate(text: str) -> str:
            return f"[{text}]"

        blocks = live.Blocks(translate)
        self.addAsyncCleanup(blocks.close)
        blocks.memory = FakeMemory()  # type: ignore[assignment]
        page = [{"text": "Save", "box": [0, 0, 0.5, 0.1]}]
        blocks.feed(page, snapshot=True)
        self.assertEqual(len(reads), 1)
        # Repeating the same cached page must not issue an empty SQLite read.
        blocks.feed(page, snapshot=True)
        self.assertEqual(len(reads), 1)


class RuntimeFallbackAndLimitsTest(unittest.IsolatedAsyncioTestCase):
    async def test_malformed_large_chunk_splits_once_in_parallel_and_rescues_clean_half(
        self,
    ) -> None:
        runtime = LocalRuntime(Path("unused"), Path("unused"), "hy-mt3")
        sources = [f"Menu {i}" for i in range(12)]
        poison = "Menu 9"
        calls: list[list[str]] = []

        async def generate(instruction: str) -> str:
            lines = instruction.rpartition("\n\n")[2].splitlines()
            calls.append(lines)
            if any(poison in line for line in lines):
                return "1. Broken reply missing lines"
            return "\n".join(line.replace("Menu", "Voce") for line in lines)

        # Force 1 chunk of 12 items (Deck 1-slot mode) to exercise 12 -> 6 + 6 split cleanly.
        with (
            patch("translate_game.runtime.HY_SLOTS", 1),
            patch.object(runtime, "generate", side_effect=generate),
        ):
            result = await runtime.translate_page(sources, "Italian")

        # 1 failed 12-item batch + 2 half-batches (6 + 6): clean half rescued, no further split!
        self.assertEqual([len(c) for c in calls], [12, 6, 6])
        self.assertEqual(len(result), 6)
        self.assertNotIn(poison, result)
        for src, translated in result.items():
            self.assertEqual(translated, src.replace("Menu", "Voce"))

    async def test_transport_error_does_not_split_or_amplify_batch_requests(self) -> None:
        runtime = LocalRuntime(Path("unused"), Path("unused"), "hy-mt3")
        sources = [f"Menu {i}" for i in range(12)]
        with (
            patch("translate_game.runtime.HY_SLOTS", 1),
            patch.object(runtime, "generate", side_effect=RuntimeError("Model unreachable")) as gen,
        ):
            result = await runtime.translate_page(sources, "Italian")
        self.assertEqual(result, {})
        self.assertEqual(gen.await_count, 1)

    async def test_locked_numbers_fallback_deduplicates_and_runs_fragments_in_parallel(
        self,
    ) -> None:
        runtime = LocalRuntime(Path("unused"), Path("unused"), "hy-mt3")
        # "HP" repeats twice; 3 unique fragments ("Restore", "HP and", "HP over", "seconds") -> 4 unique!
        text = "Restore 10 HP and 20 HP over 5 seconds"
        seen: list[str] = []
        active = 0
        peak = 0
        all_in = asyncio.Event()

        async def fake_request(
            method: str, path: str, payload: bytes = b"", progress: Any = None
        ) -> bytes:
            nonlocal active, peak
            source = json.loads(payload)["messages"][0]["content"].rpartition("\n\n")[2]
            seen.append(source)
            if source == text:
                # Corrupt digits to trigger locked-numbers fallback.
                return json.dumps(
                    {"choices": [{"message": {"content": "Ripristina 99 HP"}}]}
                ).encode()
            active += 1
            peak = max(peak, active)
            if active >= 3:
                all_in.set()
            try:
                await asyncio.sleep(0.02)
                mapping = {
                    "Restore": "Ripristina",
                    "HP and": "HP e",
                    "HP over": "HP in",
                    "seconds": "secondi",
                }
                return json.dumps({"choices": [{"message": {"content": mapping[source]}}]}).encode()
            finally:
                active -= 1

        with (
            patch("translate_game.runtime.HY_SLOTS", 4),
            patch.object(runtime, "_running", return_value=True),
            patch.object(runtime, "_request", side_effect=fake_request),
        ):
            result = await runtime.translate(text, "Italian")

        self.assertEqual(result, "Ripristina 10 HP e 20 HP in 5 secondi")
        self.assertGreaterEqual(peak, 3)  # Fragments ran concurrently, not serially!
        self.assertLessEqual(peak, 4)

        # Duplicate fragments in the same line are translated only once.
        seen.clear()
        dup_text = "+10 HP, +20 HP, +30 HP"

        async def dup_request(
            method: str, path: str, payload: bytes = b"", progress: Any = None
        ) -> bytes:
            source = json.loads(payload)["messages"][0]["content"].rpartition("\n\n")[2]
            seen.append(source)
            if source == dup_text:
                reply = "corrupt"
            else:
                reply = "PV," if source.endswith(",") else "PV"
            return json.dumps({"choices": [{"message": {"content": reply}}]}).encode()

        with (
            patch("translate_game.runtime.HY_SLOTS", 4),
            patch.object(runtime, "_running", return_value=True),
            patch.object(runtime, "_request", side_effect=dup_request),
        ):
            repaired = await runtime.translate(dup_text, "Italian")
        self.assertEqual(repaired, "+10 PV, +20 PV, +30 PV")
        # 1 initial corrupt attempt + 1 single translation for "HP," + 1 for "HP" (never 3!).
        self.assertEqual(seen.count("HP,"), 1)
        self.assertEqual(seen.count("HP"), 1)

    async def test_slot_gate_caps_concurrency_and_recovers_cleanly_on_cancellation(self) -> None:
        runtime = LocalRuntime(Path("unused"), Path("unused"), "hy-mt3")
        active = 0
        peak = 0
        gate = asyncio.Event()
        two_started = asyncio.Event()

        async def fake_request(
            method: str, path: str, payload: bytes = b"", progress: Any = None
        ) -> bytes:
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            if active == 2:
                two_started.set()
            try:
                await gate.wait()
                return json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode()
            finally:
                active -= 1

        with (
            patch("translate_game.runtime.HY_SLOTS", 2),
            patch.object(runtime, "_running", return_value=True),
            patch.object(runtime, "_request", side_effect=fake_request),
        ):
            tasks = [asyncio.create_task(runtime.generate(f"Prompt\n\nItem {i}")) for i in range(6)]
            await asyncio.wait_for(two_started.wait(), 2)
            # Give queued tasks a tick to reach the semaphore.
            await asyncio.sleep(0)
            self.assertEqual(peak, 2)
            self.assertEqual(active, 2)

            # Cancel two queued waiters and one active task.
            tasks[0].cancel()
            tasks[3].cancel()
            tasks[4].cancel()
            await asyncio.gather(tasks[0], tasks[3], tasks[4], return_exceptions=True)

            # Release the rest: all remaining tasks must finish and slots must return to 0.
            gate.set()
            results = await asyncio.wait_for(
                asyncio.gather(tasks[1], tasks[2], tasks[5]), timeout=2
            )
            self.assertEqual(results, ["ok", "ok", "ok"])
            self.assertEqual(peak, 2)

            # Subsequent request works with no leaked slot or deadlock.
            self.assertEqual(await runtime.generate("Prompt\n\nAfter"), "ok")

    async def test_single_slot_limit_is_enforced_for_deck_and_non_hy_models(self) -> None:
        for model_id, hy_slots in (("hy-mt3", 1), ("qwen3", 4)):
            with self.subTest(model_id=model_id, hy_slots=hy_slots):
                runtime = LocalRuntime(Path("unused"), Path("unused"), model_id)
                active = 0
                peak = 0

                async def fake_request(
                    method: str, path: str, payload: bytes = b"", progress: Any = None
                ) -> bytes:
                    nonlocal active, peak
                    active += 1
                    peak = max(peak, active)
                    try:
                        await asyncio.sleep(0.01)
                        return json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode()
                    finally:
                        active -= 1

                with (
                    patch("translate_game.runtime.HY_SLOTS", hy_slots),
                    patch.object(runtime, "_running", return_value=True),
                    patch.object(runtime, "_request", side_effect=fake_request),
                ):
                    out = await asyncio.gather(
                        *(runtime.generate(f"Prompt\n\nLine {i}") for i in range(4))
                    )
                self.assertEqual(out, ["ok"] * 4)
                self.assertEqual(peak, 1)
