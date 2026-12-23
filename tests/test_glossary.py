import tempfile
import unittest
from pathlib import Path

from translate_game.glossary import Glossary, fixed, honored, match_case, render, used

RULES = {"Guild": "Guild", "Guild Master": "Capogilda"}


class GlossaryTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.glossary = Glossary(self.root)

    def test_create_edit_delete_persist_and_isolate_profiles(self) -> None:
        self.glossary.replace(12, "it", RULES)
        self.glossary.replace(13, "it", {"Guild": "Gilda"})
        self.glossary.replace(12, "es", {"Guild": "Gremio"})
        saved = Glossary(self.root)
        self.assertEqual(saved.read(12, "it"), RULES)
        saved.replace(12, "it", {"Guild Master": "Maestro"})
        self.assertEqual(self.glossary.read(12, "it"), {"Guild Master": "Maestro"})
        saved.replace(12, "it", {})
        self.assertEqual(self.glossary.read(12, "it"), {})
        self.assertEqual(self.glossary.read(13, "it"), {"Guild": "Gilda"})
        self.assertEqual(self.glossary.read(12, "es"), {"Guild": "Gremio"})

    def test_invalid_update_preserves_previous_rules(self) -> None:
        self.glossary.replace(12, "it", RULES)
        for rules in [
            {"Guild": "Guild", " guild  ": "Gilda"},
            {"": "Nome"},
            {"Name": " "},
            {"A": "A" * 161},
        ]:
            with self.subTest(rules=rules), self.assertRaises(ValueError):
                self.glossary.replace(12, "it", rules)
        self.assertEqual(self.glossary.read(12, "it"), RULES)
        for app, target in [(0, "it"), (12, "../it")]:
            with self.assertRaises(ValueError):
                self.glossary.replace(app, target, RULES)


class RenderTest(unittest.IsolatedAsyncioTestCase):
    async def test_fixed_phrase_skips_model(self) -> None:
        async def unexpected(text: str, hints: dict[str, str]) -> str:
            self.fail("A fixed phrase must bypass inference")

        self.assertEqual(await render("GUILD  master", RULES, unexpected), "Capogilda")

    async def test_longest_whole_word_only_and_no_unnecessary_fallback(self) -> None:
        async def translate(text: str, hints: dict[str, str]) -> str:
            self.assertEqual(hints, {"Guild Master": "Capogilda"})
            return "Il Capogilda visita la sede."

        result = await render("The Guild Master visits the Guildhall.", RULES, translate)
        self.assertEqual(result, "Il Capogilda visita la sede.")

    async def test_repair_omitted_terms_and_preserve_original(self) -> None:
        async def translate(text: str, hints: dict[str, str]) -> str:
            if hints:
                return "Parla al Capogilda della Gilda."
            return {"Tell": "Di' al", "about": "della"}.get(text.strip(), text)

        result = await render("Tell Guild Master about Guild.", RULES, translate)
        self.assertEqual(result, "Di' al Capogilda della Guild.")

    async def test_a_single_request_never_shows_a_list_of_terms(self) -> None:
        async def translate(text: str, hints: dict[str, str]) -> str:
            return "Gli attrezzi dipendono dal contesto: equipaggiali."

        rules = {"tools": "attrezzo", "equip": "equipaggiare"}
        result = await render("Your tools need context. Equip them.", rules, translate, single=True)
        self.assertEqual(result, "Gli attrezzi dipendono dal contesto: equipaggiali.")


class CapitalsTest(unittest.TestCase):
    def test_a_text_in_capitals_keeps_them_apart_from_buttons(self) -> None:
        for text, result, expected in (
            ("TOOLS", "strumenti", "STRUMENTI"),
            ("Tools", "strumenti", "strumenti"),
            ("HOLD [Esc] TO SKIP {name}", "Tieni [Esc] per saltare {name}", None),
            ("X", "x", "x"),
        ):
            with self.subTest(text):
                expected = expected or "TIENI [Esc] PER SALTARE {name}"
                self.assertEqual(match_case(text, result, {}), expected)
        self.assertEqual(match_case("ACTIVITY", "etkinlik", {}, "Turkish"), "ETKİNLİK")
        # A rule for a term in capitals says exactly how to write it.
        self.assertEqual(match_case("MAX HP", "Max Pv", {"HP": "Pv"}), "MAX Pv")

    def test_a_term_is_accepted_and_written_in_capitals(self) -> None:
        rules = {"Tools": "Attrezzi"}
        self.assertTrue(honored("EQUIP TOOLS", "EQUIPAGGIA ATTREZZI", rules))
        self.assertFalse(honored("Equip Tools", "Equipaggia attrezzi", rules))
        self.assertEqual(fixed("TOOLS", rules), "ATTREZZI")

    def test_a_name_is_not_the_same_word_without_a_capital(self) -> None:
        terms = {"Reality": "Realtà"}
        self.assertEqual(used("Load Reality now", terms), terms)
        self.assertEqual(used("LOAD REALITY", terms), terms)
        self.assertEqual(used("In reality it is late", terms), {})
