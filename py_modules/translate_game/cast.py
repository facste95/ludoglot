"""Names of characters and places that a small model would otherwise translate literally.

Everything here is a guess drawn from the screen, so it is kept only in memory, for one session,
and any rule of the user wins over it.
"""

import re
from collections.abc import Iterable, Mapping

from .glossary import Span, _find
from .grouping import NUMBERED, SENTENCE_END

MAX_NAMES = 64
MIN_NAME = 3  # Letters.
# A few distinct sentences tell a speaker from a heading such as "AUDIO - ".
SENTENCES = 2
QUOTES = "\"'“”„«»‘’"
WORDS = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
# fmt: off
DETERMINERS = frozenset({
    "a", "an", "the", "this", "that", "these", "those", "my", "your", "his", "her", "its", "our",
    "their", "some", "any", "no", "every", "each", "another", "which", "what",
})
# Who a person is, rather than what they are called. Each language has its own word for these.
ROLES = frozenset({
    "adult", "agent", "aunt", "baby", "bandit", "baron", "barman", "bartender", "boss", "boy",
    "brother", "captain", "chief", "child", "clerk", "colonel", "commander", "computer",
    "corporal", "count", "countess", "customer", "dad", "daddy", "daughter", "detective",
    "doctor", "dr", "driver", "duke", "elder", "emperor", "enemy", "father", "friend", "general",
    "girl", "god", "goddess", "grandfather", "grandma", "grandmother", "grandpa", "guard",
    "hunter", "inspector", "king", "knight", "lady", "leader", "lieutenant", "lord", "madam",
    "major", "man", "manager", "master", "mayor", "merchant", "miss", "mister", "mom", "mother",
    "mr", "mrs", "ms", "mum", "mummy", "narrator", "nurse", "officer", "operator", "player",
    "policeman", "president", "priest", "prince", "princess", "prisoner", "professor", "queen",
    "radio", "sergeant", "shopkeeper", "sir", "sister", "soldier", "son", "stranger", "teacher",
    "uncle", "vendor", "villager", "voice", "witch", "wizard", "woman", "worker",
})
# Headings and words that can open a line like a speaker does.
HEADINGS = frozenset({
    "and", "are", "audio", "but", "caution", "chapter", "controls", "error", "everyone", "for",
    "graphics", "her", "hint", "him", "language", "level", "me", "mission", "new", "not", "note",
    "objective", "off", "options", "quest", "she", "someone", "status", "system", "them", "they",
    "tip", "tutorial", "video", "warning", "who", "you",
})
# "Mother-in-Law", "Commander-in-Chief" and "Plug-in-Manager" have a translation.
COMPOUND_START = frozenset({
    "add", "all", "built", "check", "drop", "fill", "hands", "head", "live", "log", "opt", "plug",
    "sign", "stand", "stay", "trade", "walk",
})
COMPOUND_END = frozenset({
    "arms", "box", "chief", "command", "law", "middle", "residence", "training", "waiting",
})
# fmt: on
# Lowercase particles between capitals mark a proper name, such as "Stoke-on-Trent". Compounds
# with "of" or "by" are left out, because "Point-of-Interest" is not one.
COMPOUND = re.compile(
    r"(?<![\w'’-])[^\W\d_a-z][^\W\d_]+"
    r"(?:-(?:in|on|at|upon|under|sur|sous|en|de|du|la|le|les|del|di|am)(?:-the)?)+"
    r"(?:-[^\W\d_a-z][^\W\d_]+)+(?![\w-])"
)


def _capital(word: str) -> bool:
    return word[:1].isupper()


def _is_prose(text: str, *names: Span) -> bool:
    """Tell a sentence from a title, where a capital letter says nothing."""
    for name in reversed(names):
        text = text[: name.start] + text[name.end :]
    words = WORDS.findall(text)
    lower = sum(word[0].islower() for word in words)
    return lower > 0 and lower * 2 >= len(words) - 1


def speaker(lead: str) -> str:
    """The name in what grouping keeps apart from a text, unless it is the number of a choice."""
    return "" if NUMBERED.match(lead) else lead.rstrip(" –—-")


def _personal(label: str) -> list[str]:
    """The forms by which a text can call a speaker, or none when it is not surely a name."""
    # "RUBY, INSTIGATOR" and "LILIENNE THE NET PICKER" are a name and what it does.
    words = re.split(r",|\s+THE\s", label, maxsplit=1)[0].split()
    while words and words[0].rstrip(".").casefold() in ROLES:
        words = words[1:]
    keys = [word.casefold() for word in words]
    if not 0 < len(words) <= 3 or not all(
        WORDS.fullmatch(word) and len(word) >= MIN_NAME for word in words
    ):
        return []
    if any(key in ROLES or key in HEADINGS or key in DETERMINERS for key in keys):
        return []
    return list(dict.fromkeys([" ".join(words), words[0], words[-1]]))


class Cast:
    def __init__(self) -> None:
        self._people: dict[str, None] = {}  # Forms without case, in order of appearance.
        self._places: dict[str, None] = {}
        self._common: set[str] = set()  # Speakers that turned out to be a skill or a role.
        self._heard: dict[str, set[str]] = {}

    def meet(self, lines: Iterable[tuple[str, str]]) -> None:
        """Learn from the lines on screen, each with what stands before it."""
        for lead, text in lines:
            if not text:
                continue
            name = speaker(lead)
            if name:
                self._listen(name, text)
            for span in self._compounds(text):
                self._places[span.phrase.casefold()] = None
            folded = text.casefold()
            for form in list(self._people):
                if form.split()[0] in folded and any(
                    self._has_article(text, span) for span in _find(text, [form], re.IGNORECASE)
                ):
                    self._forget([form])
        for names in (self._people, self._places):
            while len(names) > MAX_NAMES:
                del names[next(iter(names))]

    def _listen(self, name: str, text: str) -> None:
        if name[-1] in "])":
            # "LOGIC [Easy: Success]" is a check on a skill.
            self._forget(_personal(re.split(r"\s*[\[(]", name, maxsplit=1)[0]))
            return
        forms = _personal(name)
        if not forms:
            return
        if text[0] not in QUOTES:
            if not SENTENCE_END.search(text) or not _is_prose(text):
                return
            if name not in self._heard and len(self._heard) >= MAX_NAMES:
                self._heard.clear()
            heard = self._heard.setdefault(name, set())
            if len(heard) < SENTENCES:
                heard.add(text)
            if len(heard) < SENTENCES:
                return
        for form in map(str.casefold, forms):
            if form not in self._common:
                self._people.pop(form, None)
                self._people[form] = None

    def _forget(self, forms: Iterable[str]) -> None:
        for form in map(str.casefold, forms):
            self._people.pop(form, None)
            if len(self._common) < MAX_NAMES * 4:
                self._common.add(form)

    @staticmethod
    def _has_article(text: str, span: Span) -> bool:
        """Tell whether a text says "the Smoker", which describes a person."""
        before = text[: span.start].split()
        following = WORDS.match(text[span.end :].lstrip(" "))
        return bool(
            _capital(text[span.start :])
            and before
            and before[-1].casefold() in DETERMINERS
            and not (following and _capital(following[0]))
        )

    @staticmethod
    def _compounds(text: str) -> list[Span]:
        spans = []
        for match in COMPOUND.finditer(text):
            parts = match[0].casefold().split("-")
            if (
                parts[0] == parts[-1]
                or parts[0] in COMPOUND_START
                or parts[-1] in COMPOUND_END
                or match[0].isupper()
            ):
                continue
            spans.append(Span(match.start(), match.end(), match[0]))
        return spans if spans and _is_prose(text, *spans) else []

    @staticmethod
    def _calls(text: str, span: Span) -> bool:
        """Tell whether these words are a name here, and not the start of a sentence or a title."""
        words = text[span.start : span.end].split()
        if not all(map(_capital, words)):
            return False
        before, after = text[: span.start], text[span.end :]
        if before[-1:] in ("-", "'", "’") or re.match(r"-\w", after):
            return False
        following = WORDS.match(after[1:]) if after.startswith(" ") else None
        if following and _capital(following[0]) and following[0].split("'")[0] != "I":
            return False
        previous = before.rstrip().rstrip("*_")
        if not previous or previous[-1] in ".!?…:–—-([" + QUOTES:
            # Any word has a capital letter here, unless somebody is being called.
            return len(words) > 1 or after.startswith(",")
        word = previous.split()[-1].strip(QUOTES + "*_([")
        if word.casefold() in DETERMINERS:
            return False
        if not _capital(word) or word[-1:] in ",;" or word == "I":
            return True
        opening = previous[: previous.rindex(word)].rstrip(" *_")
        return word.rstrip(".").casefold() in ROLES or not opening or opening[-1] in ".!?…" + QUOTES

    def names(self, text: str, rules: Mapping[str, str]) -> dict[str, str]:
        """The names to keep in the translation of a text, as terms that translate to themselves."""
        if text.casefold() in self._places and not _find(text, rules, re.IGNORECASE):
            return {text: text}
        if text.isupper():
            return {}
        spans = self._compounds(text)
        people = [s for s in _find(text, self._people, re.IGNORECASE) if self._calls(text, s)]
        if people and _is_prose(text, *people):
            spans += people
        if not spans:
            return {}
        taken = _find(text, rules, re.IGNORECASE)
        kept = [s for s in spans if all(s.end <= t.start or t.end <= s.start for t in taken)]
        return {name: name for s in kept if (name := " ".join(text[s.start : s.end].split()))}


def kept(names: Iterable[str], result: str) -> bool:
    return all(_find(result, [name]) for name in names)
