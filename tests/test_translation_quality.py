"""Targeted tests for Hy-MT3 menu/dialogue accuracy, OCR cleanup, controls, numbers and quality."""

import asyncio
import json
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from translate_game.assets import Paths
from translate_game.glossary import (
    CONTROL,
    clean_ocr,
    controls_preserved,
    has_controls,
    numbers_preserved,
    render_batch,
)
from translate_game.narrative import Narrative, decode_json_object, is_name
from translate_game.roles import Roles
from translate_game.runtime import (
    HY_REPEAT_PENALTY,
    HY_RETRY_PENALTY,
    LocalRuntime,
    _clean_reply,
    _normalize_caps,
    is_degenerate,
)

PATHS = Paths(Path("/llama-server"), Path("/model.gguf"), Path("/tesseract"), Path("/eng"))


class OcrCleanupTest(unittest.TestCase):
    def test_repairs_common_ocr_confusions_without_harming_valid_tokens(self) -> None:
        cases = {
            "The harb0ur d00r is cl0sed.": "The harbour door is closed.",
            "W0RLD MAP - OPT|ONS": "WORLD MAP - OPTIONS",
            "|'m in the vi1lage, |t's he|lo!": "I'm in the village, It's hello!",
            "| don't have the key.": "I don't have the key.",
            "inven\u00adtory\u200b and ﬂame": "inventory and flame",
            "HP 50 | MP 20": "HP 50 | MP 20",
            "Audio | Video": "Audio | Video",
            "Version 0.4.5 on DX12 RX700": "Version 0.4.5 on DX12 RX700",
            "Press [L1] for {item_0a} (%02d)": "Press [L1] for {item_0a} (%02d)",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(clean_ocr(raw), expected)

    def test_clean_ocr_respects_glossary_terms(self) -> None:
        self.assertEqual(clean_ocr("Open X0X d00r", {"X0X": "X0X"}), "Open X0X door")
        self.assertEqual(clean_ocr("Go to ﬁre.", {"Fire": "Fuoco"}), "Go to ﬁre.")


class ControlsAndNumbersTest(unittest.TestCase):
    def test_control_detection_covers_buttons_combos_and_placeholders_safely(self) -> None:
        for text, expected in [
            ("Press [A] to jump", ["[A]"]),
            ("Press [E] or [Shift+Tab]", ["[E]", "[Shift+Tab]"]),
            ("Hold [ESC] to skip", ["[ESC]"]),
            ("Press LB to block and R2 to sprint", ["LB", "R2"]),
            ("Deal %.1f damage (%1$s, {count:d})", ["%.1f", "%1$s", "{count:d}"]),
            ("Weighs 5 LB or 5 lb", []),
            ("Deal 50% damage and 100%s", []),
            ("Auction < 5", []),
        ]:
            with self.subTest(text=text):
                self.assertEqual(CONTROL.findall(text), expected)

    def test_quoted_action_keys_are_detected_and_validated(self) -> None:
        self.assertTrue(has_controls('PRESS "K" TO OPEN INVENTORY'))
        self.assertTrue(has_controls("Tap 'E' to talk"))
        self.assertFalse(has_controls("Use 'a' tool"))
        self.assertTrue(
            controls_preserved('PRESS "K" TO OPEN INVENTORY', "PREMI «K» PER APRIRE INVENTARIO")
        )
        self.assertFalse(
            controls_preserved('PRESS "K" TO OPEN INVENTORY', "PREMI PER APRIRE INVENTARIO")
        )
        self.assertFalse(controls_preserved("Press [Space] to jump", "Premi [Spazio] per saltare"))

    def test_numbers_preserved_handles_locale_formats_and_catches_mutations(self) -> None:
        for source, target in [
            ("Pay 1.5 gold", "Paga 1,5 oro"),
            ("Score: 1,000", "Punteggio: 1.000"),
            ("Score: 1,000", "Punteggio: 1000"),
            ("Cost: 1,250.50", "Costo: 1.250,50"),
            ("Volume 50%", "Volume 50 %"),
            ("Players 1-3", "Giocatori 1 - 3"),
            ("Deal +15% damage", "Infliggi +15% danni"),
            ("Armor −5", "Armatura -5"),
            ("Press [A] for {0}", "Premi [A] per {0}"),
        ]:
            with self.subTest(source=source, target=target):
                self.assertTrue(numbers_preserved(source, target))

        for source, target in [
            ("Level 7", "Livello 8"),
            ("Pay 1.5 gold", "Paga 15 oro"),
            ("Deal +15% damage", "Infliggi -15% danni"),
            ("Deal +15% damage", "Infliggi 15% danni"),
            ("Volume 50%", "Volume 50"),
            ("10 / 20 HP", "20 / 10 HP"),
        ]:
            with self.subTest(source=source, target=target):
                self.assertFalse(numbers_preserved(source, target))


class RuntimeQualityTest(unittest.IsolatedAsyncioTestCase):
    def test_all_caps_normalization_preserves_acronyms_and_punctuation(self) -> None:
        cases = {
            "NEW GAME": ("New game", True),
            "SAVE & EXIT": ("Save & exit", True),
            "DON'T QUIT!": ("Don't quit!", True),
            "MAX HP: 100": ("Max HP: 100", True),
            "ENABLE HDR": ("Enable HDR", True),
            "CHAPTER II: THE GATE": ("Chapter II: the gate", True),
            "RX700 MODE": ("RX700 mode", True),
            "3D AUDIO": ("3D audio", True),
            "I'M READY. OPEN NOW!": ("I'm ready. Open now!", True),
            "HDR": ("HDR", False),
            "HP/MP": ("HP/MP", False),
            "Mixed Case": ("Mixed Case", False),
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(_normalize_caps(source), expected)

    def test_reply_cleanup_and_degeneracy_checks(self) -> None:
        self.assertEqual(_clean_reply("Save", "Translation: Salva"), "Salva")
        self.assertEqual(_clean_reply("Save", '"Salva"'), "Salva")
        self.assertEqual(_clean_reply("Save", "<think>ok</think>Salva"), "Salva")
        self.assertEqual(_clean_reply("Save", "Salva\nNote: imperative form"), "Salva")
        self.assertEqual(_clean_reply('"Hello"', '"Ciao"'), '"Ciao"')
        self.assertEqual(_clean_reply("Result: 5", "Result: 5"), "Result: 5")

        self.assertTrue(is_degenerate("Save", "Salva Salva Salva Salva"))
        self.assertTrue(
            is_degenerate("Open the door", "Apri la porta, apri la porta, apri la porta")
        )
        self.assertTrue(is_degenerate("Save", "Translate the following text into Italian: Save"))
        self.assertTrue(is_degenerate("Save", "x" * 150))
        self.assertFalse(is_degenerate("No, no, no!", "No, no, no!"))
        self.assertFalse(is_degenerate("Save", "Salva la partita"))

    async def test_hy_mt3_generation_payload_uses_repeat_penalty_and_bounded_tokens(self) -> None:
        runtime = LocalRuntime(Path("unused"), Path("unused"), "hy-mt3")
        sent: list[dict[str, Any]] = []

        async def request(
            method: str, path: str, payload: bytes = b"", progress: Any = None
        ) -> bytes:
            sent.append(json.loads(payload))
            return json.dumps({"choices": [{"message": {"content": "Salva"}}]}).encode()

        with (
            patch.object(runtime, "_running", return_value=True),
            patch.object(runtime, "_request", side_effect=request),
        ):
            self.assertEqual(await runtime.translate("SAVE", "Italian"), "SALVA")
        self.assertEqual(sent[0]["temperature"], 0)
        self.assertEqual(sent[0]["repeat_penalty"], HY_REPEAT_PENALTY)
        self.assertLessEqual(sent[0]["max_tokens"], 100)

    async def test_hy_mt3_retries_degenerate_reply_with_higher_penalty(self) -> None:
        runtime = LocalRuntime(Path("unused"), Path("unused"), "hy-mt3")
        penalties: list[float] = []
        replies = ["Salva Salva Salva Salva", "Salva"]

        async def request(
            method: str, path: str, payload: bytes = b"", progress: Any = None
        ) -> bytes:
            penalties.append(json.loads(payload)["repeat_penalty"])
            return json.dumps({"choices": [{"message": {"content": replies.pop(0)}}]}).encode()

        with (
            patch.object(runtime, "_running", return_value=True),
            patch.object(runtime, "_request", side_effect=request),
        ):
            self.assertEqual(await runtime.translate("Save", "Italian"), "Salva")
        self.assertEqual(penalties, [HY_REPEAT_PENALTY, HY_RETRY_PENALTY])

    async def test_hy_mt3_locks_numbers_when_single_translation_corrupts_them(self) -> None:
        runtime = LocalRuntime(Path("unused"), Path("unused"), "hy-mt3")
        replies = ["-15% Danni", "Danni."]
        with patch.object(runtime, "generate", side_effect=replies) as gen:
            self.assertEqual(await runtime.translate("+15% Damage", "Italian"), "+15% Danni")
        self.assertEqual(gen.await_count, 2)

    async def test_failed_numeric_repair_releases_other_fragments(self) -> None:
        runtime = LocalRuntime(Path("server"), Path("model"), "hy-mt3")
        waiting = asyncio.Event()
        stopped = asyncio.Event()

        async def generate(prompt: str, **kwargs: object) -> str:
            if prompt.endswith("Gold 12 Coins"):
                return "Oro"
            if prompt.endswith("Gold"):
                await waiting.wait()
                raise RuntimeError("failed")
            waiting.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()
            raise AssertionError

        with patch.object(runtime, "generate", side_effect=generate):
            with self.assertRaises(RuntimeError):
                await asyncio.wait_for(runtime.translate("Gold 12 Coins", "Italian"), 5)
            self.assertTrue(stopped.is_set())

    async def test_never_returns_a_second_corrupt_number(self) -> None:
        runtime = LocalRuntime(Path("unused"), Path("unused"), "hy-mt3")
        with (
            patch.object(runtime, "generate", side_effect=["-15% Danni", "12 Danni"]),
            self.assertRaisesRegex(RuntimeError, "numeric value"),
        ):
            await runtime.translate("+15% Damage", "Italian")

    async def test_hy_mt3_batch_handles_blank_lines_punctuation_and_rejects_bad_rows(self) -> None:
        runtime = LocalRuntime(Path("unused"), Path("unused"), "hy-mt3")
        reply = "\n1. Abilita HDR\n\n2) Salva Salva Salva Salva\n3．Livello 7\n"
        with patch.object(runtime, "generate", return_value=reply) as gen:
            result = await runtime.translate_page(["ENABLE HDR", "Save", "Level 7"], "Italian")
        self.assertEqual(result, {"ENABLE HDR": "ABILITA HDR", "Level 7": "Livello 7"})
        self.assertIn("Enable HDR", gen.await_args_list[0].args[0])


class RolesAndNarrativeQualityTest(unittest.IsolatedAsyncioTestCase):
    async def test_render_batch_trims_spurious_fragment_periods(self) -> None:
        async def translate(parts: list[str]) -> list[str]:
            return [{"Press": "Premi.", "to open": "per aprire."}[p] for p in parts]

        result = await render_batch(["Press [A] to open {door}."], {}, translate)
        self.assertEqual(result["Press [A] to open {door}."], "Premi [A] per aprire {door}.")

    async def test_roles_cleans_ocr_preserves_quoted_keys_and_skips_numeric_only_lines(
        self,
    ) -> None:
        roles = Roles(None, "hy-mt3", "Italian", {})
        self.addAsyncCleanup(roles.close)
        with patch.object(LocalRuntime, "start"):
            await roles.start(PATHS)
        seen: list[str] = []

        async def fake_translate(text: str, *_: object, **__: object) -> str:
            seen.append(text)
            return {
                "The harbour is open": "Il porto è aperto",
                "PRESS": "PREMI",
                "TO OPEN INVENTORY": "PER APRIRE L'INVENTARIO",
            }[text]

        with patch.object(roles.runtimes["hy-mt3"], "translate", side_effect=fake_translate):
            self.assertEqual(await roles.translate("50 / 100"), "50 / 100")
            self.assertEqual(await roles.translate("The harb0ur is open"), "Il porto è aperto")
            self.assertEqual(
                await roles.translate('PRESS "K" TO OPEN INVENTORY'),
                'PREMI "K" PER APRIRE L\'INVENTARIO',
            )
        self.assertEqual(seen, ["The harbour is open", "PRESS", "TO OPEN INVENTORY"])

    async def test_remote_batch_rejects_corrupted_numbers_and_controls_and_repairs_single(
        self,
    ) -> None:
        config = {
            "translation": {"provider": "claude", "model": "sample", "token": "fake"},
            "analysis": {"provider": "off", "model": ""},
            "consent": True,
            "display": "replace",
        }
        roles = Roles(config, "", "Italian", {})
        self.addAsyncCleanup(roles.close)
        await roles.start(PATHS)
        batch_reply = "For {door}: " + json.dumps(
            {
                "translations": {
                    "0": "Il porto è aperto",
                    "1": "Paga 16 monete",
                    "2": "Premi [Spazio] per saltare",
                }
            }
        )
        with patch("translate_game.providers.Remote.generate", return_value=batch_reply):
            page = await roles.translate_page(
                [
                    "100%",
                    "The harb0ur is open",
                    "Pay 15 coins",
                    "Press [Space] to jump",
                ]
            )
        self.assertEqual(
            page,
            {
                "100%": "100%",
                "The harb0ur is open": "Il porto è aperto",
            },
        )
        # Single-line fallback repairs dropped control tokens automatically.
        with patch(
            "translate_game.providers.Remote.generate",
            side_effect=["Premi [Spazio] per saltare", "Premi.", "per saltare."],
        ):
            repaired = await roles.translate("Press [Space] to jump")
        self.assertEqual(repaired, "Premi [Space] per saltare")

    def test_narrative_json_decoding_and_suggestion_filtering(self) -> None:
        self.assertEqual(
            decode_json_object('Note about {door}: {"translation": "Apri {door}."}'),
            {"translation": "Apri {door}."},
        )
        story = Narrative(["suggest", "autoAdd"], "Italian", {})
        instruction = story.instruction("Press [A] for +15% HP.", {})
        self.assertIn("button prompts", instruction)
        self.assertIn("placeholders", instruction)
        reply = json.dumps(
            {
                "translation": "Premi [A] per +15% HP.",
                "suggestions": {
                    "[A]": "[A]",
                    "{door}": "{porta}",
                    "100%": "100%",
                    "about": "circa",
                    "This is a full sentence here": "Questa è una frase intera",
                    "Citadel.": "Cittadella.",
                    "Ironkeep": "Roccaforte",
                },
            }
        )
        self.assertEqual(
            story.apply(reply, "Press [A] to enter Ironkeep about 100%.", joint=True),
            "Premi [A] per +15% HP.",
        )
        self.assertEqual((story.rules, story.terms), ({}, {"Ironkeep": "Roccaforte"}))
        self.assertEqual(story.suggestions, {"Ironkeep": "Roccaforte"})

    def test_only_a_name_written_as_one_in_a_sentence_is_a_term(self) -> None:
        for term, text, expected in (
            ("Klaasje", "Ask Klaasje about the balcony.", True),
            ("Thought Cabinet", "Open the Thought Cabinet to forget it.", True),
            ("Whirling-in-Rags", "Meet me at the Whirling-in-Rags.", True),
            ("Tools", "Tools depend on the context, so equip them.", False),
            ("tools", "Your tools depend on the context.", False),
            ("Equip Tools", "Equip Tools", False),
            ("TOOLS", "TOOLS ARE CONTEXT SENSITIVE", False),
            ("Reality", "Load Reality", False),
            ("The", "Ask The Smoker about it.", False),
        ):
            with self.subTest(term, text=text):
                self.assertEqual(is_name(term, text), expected)
