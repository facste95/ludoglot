"""Games in a language other than English: reading, blocks, requests, numbers and rules."""

import tempfile
import unittest
from pathlib import Path
from typing import Any

from translate_game.glossary import Glossary, clean_ocr, hints, numbers_preserved
from translate_game.grouping import paragraphs
from translate_game.preferences import recall, remember
from translate_game.region import lines
from translate_game.runtime import _normalize_caps, is_degenerate, prompt
from translate_game.scene import _misread
from translate_game.translation_cache import TranslationCache, configure
from translate_game.writing import count_words, is_caseless, together, weight

Word = tuple[str, int, int, int, int]  # Text, left side, width, height, confidence.


def read(source: str, *words: Word) -> list[str]:
    rows = (
        f"5\t1\t1\t1\t1\t{i}\t{left}\t{100 - high}\t{wide}\t{high}\t{sure}\t{text}"
        for i, (text, left, wide, high, sure) in enumerate(words)
    )
    found = lines("\n".join(rows), 1280, 800, enhanced=True, source=source)
    return [line["text"] for line in found]


def rows(source: str, *texts: str, letter: float = 0.006, step: float = 0.026) -> list[str]:
    boxes: list[dict[str, Any]] = [
        {"text": text, "box": [0.1, 0.1 + i * step, len(text) * letter, 0.02]}
        for i, text in enumerate(texts)
    ]
    return [unit.get("lead", "") + unit["text"] for unit in paragraphs(boxes, source)]


class WritingTest(unittest.TestCase):
    def test_words_are_joined_as_their_writing_does(self) -> None:
        for parts, expected in (
            (("ゲーム", "を", "始める"), "ゲームを始める"),
            (("开始", "游戏", "。"), "开始游戏。"),
            (("HP", "が", "20", "減った"), "HPが20減った"),
            (("게임", "시작"), "게임 시작"),
            (("Новая", "игра"), "Новая игра"),
            (("New", "game"), "New game"),
        ):
            with self.subTest(parts=parts):
                self.assertEqual(together(parts), expected)

    def test_a_character_says_more_than_a_letter(self) -> None:
        self.assertEqual((weight("開始"), weight("open")), (4, 4))
        self.assertEqual((count_words("剣を持っている"), count_words("hold the sword")), (3, 3))
        self.assertTrue(is_caseless("「開始」"))
        self.assertTrue(is_caseless("시작"))
        self.assertFalse(is_caseless("Игра"))
        self.assertFalse(is_caseless("123"))


class ReadTest(unittest.TestCase):
    def test_short_words_of_each_language_are_text(self) -> None:
        self.assertEqual(read("de", ("ja", 10, 20, 16, 95)), ["ja"])
        self.assertEqual(read("ja", ("剣", 10, 20, 20, 95)), ["剣"])
        self.assertEqual(read("ru", ("Да", 10, 20, 16, 95)), ["Да"])
        # What English does not have stays an icon read as letters.
        self.assertEqual(read("en", ("ja", 10, 20, 16, 95)), [])

    def test_the_syllables_of_a_korean_word_are_one_word(self) -> None:
        row = [("당", 114, 17), ("신은", 134, 34), ("누", 177, 14), ("구", 194, 15), (".", 211, 4)]
        found = read("ko", *((text, left, wide, 20, 95) for text, left, wide in row))
        self.assertEqual(found, ["당신은 누구."])

    def test_japanese_words_have_no_spaces(self) -> None:
        found = read(
            "ja", ("ゲーム", 10, 60, 20, 95), ("を", 74, 20, 20, 95), ("始める", 98, 60, 20, 95)
        )
        self.assertEqual(found, ["ゲームを始める"])


class BlocksTest(unittest.TestCase):
    def test_a_sentence_goes_on_in_the_next_row(self) -> None:
        for source, letter, first, second in (
            ("ja", 0.02, "昨日の夜、この村の近くの森で大きな竜を", "見たという人がいる。"),
            (
                "ru",
                0.01,
                "Вчера ночью в лесу недалеко от деревни",
                "кто-то видел огромного дракона.",
            ),
            (
                "pl",
                0.01,
                "Wczoraj w nocy w lesie niedaleko wioski",
                "ktoś widział ogromnego smoka.",
            ),
        ):
            with self.subTest(source=source):
                self.assertEqual(
                    rows(source, first, second, letter=letter), [together((first, second))]
                )

    def test_a_german_noun_does_not_open_a_new_label(self) -> None:
        first = "Gestern Nacht hat jemand im Wald den alten"
        self.assertEqual(rows("de", first, "Drachen gesehen."), [f"{first} Drachen gesehen."])

    def test_the_words_of_a_language_do_not_join_an_english_menu(self) -> None:
        for entries in (
            ("Wolf Den", "Bear Cave"),
            ("Find my son", "Return home"),
            ("Par", "Score"),
        ):
            with self.subTest(entries=entries):
                self.assertEqual(rows("en", *entries), list(entries))
        self.assertEqual(rows("de", "Sprich mit dem", "Wächter"), ["Sprich mit dem Wächter"])

    def test_a_character_more_is_another_text(self) -> None:
        for old, new in (
            (
                "完成任务后你可以进入城堡并领取全部奖励。",
                "完成任务后你不可以进入城堡并领取全部奖励。",
            ),
            ("동쪽 문으로 들어가서 왕을 만나야 한다.", "동쪽 문으로 안 들어가서 왕을 만나야 한다."),
            ("Bu kapıdan şatoya girebilirsin dostum.", "Bu kapıdan şatoya giremezsin dostum."),
        ):
            with self.subTest(new=new):
                self.assertFalse(_misread(old, new))
                self.assertFalse(_misread(new, old))
        self.assertTrue(_misread("The old gate of the harbour", "The olb gate of the harbour"))

    def test_the_entries_of_a_menu_stay_apart(self) -> None:
        for source, entries in (
            ("ja", ("ニューゲーム", "ロード", "設定", "終了")),
            ("ko", ("새 게임", "불러오기", "설정", "종료")),
            ("de", ("Neues Spiel", "Spiel laden", "Einstellungen", "Beenden")),
            ("ru", ("Новая игра", "Загрузить", "Настройки", "Выход")),
        ):
            with self.subTest(source=source):
                self.assertEqual(rows(source, *entries, step=0.05), list(entries))


class RequestTest(unittest.TestCase):
    def test_the_language_is_named_when_it_is_not_english(self) -> None:
        self.assertIn("the following text into Italian", prompt("Start", "Italian", None))
        self.assertIn("the following German text into", prompt("Gift", "Italian", None, "German"))
        echo = "Translate the following Simplified Chinese text into Italian"
        self.assertTrue(is_degenerate("开始", echo))

    def test_capitals_become_a_sentence_in_every_alphabet(self) -> None:
        for source, text, expected in (
            ("German", "SPIEL LADEN", "Spiel laden"),
            ("Russian", "НОВАЯ ИГРА", "Новая игра"),
            ("Turkish", "ÇIKIŞ", "Çıkış"),
            ("Turkish", "İPTAL", "İptal"),
            ("French", "QUITTER L’ÉCRAN. RÉESSAYER", "Quitter l’écran. Réessayer"),
            ("Polish", "NOWA GRA", "Nowa gra"),
        ):
            with self.subTest(text=text):
                self.assertEqual(_normalize_caps(text, source), (expected, True))
        self.assertEqual(_normalize_caps("Spiel laden", "German"), ("Spiel laden", False))
        self.assertEqual(_normalize_caps("設定", "Japanese"), ("設定", False))

    def test_numbers_are_checked_beside_characters_too(self) -> None:
        self.assertTrue(numbers_preserved("ダメージを２０与える", "Infligge 20 danni"))
        self.assertTrue(numbers_preserved("需要3把钥匙", "Servono 3 chiavi"))
        self.assertFalse(numbers_preserved("需要3把钥匙", "Servono 8 chiavi"))

    def test_the_english_pronoun_is_not_put_in_other_languages(self) -> None:
        self.assertEqual(clean_ocr("| will go"), "I will go")
        self.assertNotIn("I", clean_ocr("| gatti", None, "it"))


class RulesTest(unittest.TestCase):
    def test_each_language_of_the_game_has_its_rules_and_translations(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            glossary = Glossary(Path(folder))
            glossary.replace(480, "it", {"Gift": "Dono"})
            glossary.replace(480, "it", {"Gift": "Veleno"}, None, "de")
            self.assertEqual(glossary.read(480, "it"), {"Gift": "Dono"})
            self.assertEqual(glossary.read(480, "it", "de"), {"Gift": "Veleno"})
            self.assertEqual(glossary.read(480, "it", "fr"), {})
            # The rules saved by the earlier versions are the English ones.
            self.assertTrue((Path(folder) / "480-it.json").is_file())

            with self.assertRaises(ValueError):
                glossary.read(480, "it", "../x")

    def test_a_term_is_found_inside_a_row_without_spaces(self) -> None:
        row = together(["クラウド", "ストライフを探す"])
        self.assertEqual(hints(row, {"クラウド": "Cloud"}), {"クラウド": "Cloud"})

    def test_the_saved_translations_of_english_games_stay(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            configure(folder, 500)
            english = TranslationCache(folder, "it", {}, {})
            # As the versions with only English wrote it.
            self.assertEqual(english.scope, [7, "it", None, None, [None] * 4, [None] * 4])
            english.save({"Gift": "Dono"})
            self.assertFalse(TranslationCache(folder, "it", {}, {}, "de").read({"Gift"}))

    def test_the_mac_remembers_both_languages(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "options.json"
            for saved, kept in (
                ({"source": "ja", "target": "fr"}, {"source": "ja", "target": "fr"}),
                ({"target": "fr"}, {"source": "en", "target": "fr"}),
                ({"source": "fr", "target": "fr"}, {}),
                ({"source": ["ja"], "target": "xx"}, {}),
            ):
                with self.subTest(saved=saved):
                    remember(path, {"reading": saved})
                    self.assertEqual(recall(path).get("reading", {}), kept)


if __name__ == "__main__":
    unittest.main()
