"""User terms kept for one game and target language, and their use in a translation."""

import json
import re
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable
from pathlib import Path
from typing import NamedTuple, NotRequired, TypedDict

from .catalog import TARGETS
from .session import valid_game
from .storage import save_private

MAX_RULES = 100
MAX_LENGTH = 160
# Hiragana, Han and Hangul are left out: there a particle follows the term without a space.
WORD = r"[^\W\u3001-\u309f\u3400-\u9fff\uac00-\ud7a3]"
FREE_PART = re.compile(r"(\W*)(.*?)(\W*)", re.DOTALL)

Translate = Callable[[str, dict[str, str]], Awaitable[str]]


class Span(NamedTuple):
    start: int
    end: int
    phrase: str


def _phrase(value: object) -> str:
    phrase = " ".join(value.split()) if isinstance(value, str) else ""
    if not 0 < len(phrase) <= MAX_LENGTH:
        raise ValueError("Glossary entry is invalid, empty or too long")
    return phrase


def _validated(rules: object) -> dict[str, str]:
    if not isinstance(rules, dict) or len(rules) > MAX_RULES:
        raise ValueError("Invalid glossary")
    clean = {_phrase(term): _phrase(value) for term, value in rules.items()}
    if len({term.casefold() for term in clean}) != len(rules):
        raise ValueError("Duplicate glossary entry")
    return clean


class Entries(TypedDict):
    rules: dict[str, str]
    automatic: NotRequired[list[str]]


def _retained(automatic: list[str] | None) -> set[str]:
    if automatic is None:
        return set()
    if (
        not isinstance(automatic, list)
        or len(automatic) > MAX_RULES
        or not all(isinstance(k, str) and 0 < len(k) <= MAX_LENGTH for k in automatic)
    ):
        raise ValueError("Invalid glossary origin")
    return set(automatic)


def _origins(path: Path) -> Path:
    return path.parent / "origins" / path.name


class Glossary:
    def __init__(self, root: Path) -> None:
        self._root = root

    def read(self, app_id: int, target: str) -> dict[str, str]:
        path = self._path(app_id, target)
        try:
            content = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}
        try:
            return _validated(json.loads(content))
        except RecursionError as exc:
            raise ValueError("Invalid glossary") from exc

    def profile(self, app_id: int, target: str) -> Entries:
        rules = self.read(app_id, target)
        entries: Entries = {"rules": rules}
        try:
            path = self._path(app_id, target)
            raw = json.loads(_origins(path).read_text(encoding="utf-8"))
            _validated(raw)  # Match exact pairs below, without normalizing the evidence.
        except (OSError, ValueError, RecursionError):
            # Legacy, inaccessible or damaged origins never weaken a user rule.
            return entries
        automatic = [k for k, v in rules.items() if raw.get(k) == v]
        if automatic:
            entries["automatic"] = automatic
        return entries

    def replace(
        self, app_id: int, target: str, rules: dict[str, str], automatic: list[str] | None = None
    ) -> None:
        """A user save may retain a proven origin, but can never confer one."""
        clean = _validated(rules)
        retained = _retained(automatic)
        path = self._path(app_id, target)
        try:
            previous = self.profile(app_id, target)
        except ValueError:
            # A deliberate replacement can repair an unreadable dictionary.
            previous = {"rules": {}}
        keep = {
            k: clean[k]
            for k in previous.get("automatic", [])
            if k in retained and clean.get(k) == previous["rules"][k]
        }
        self._write(path, previous, clean, keep)

    def learn(self, app_id: int, target: str, added: dict[str, str]) -> Entries:
        """Only additions accepted by the narrative engine enter here, never a user payload."""
        previous = self.profile(app_id, target)
        rules = previous["rules"]
        existing = {k.casefold() for k in rules}
        new = {k: v for k, v in _validated(added).items() if k.casefold() not in existing}
        if not new:
            return previous
        known = {k: rules[k] for k in previous.get("automatic", [])}
        combined = _validated(rules | new)
        self._write(self._path(app_id, target), previous, combined, known | new)
        return {"rules": combined, "automatic": [*known, *new]}

    def _write(
        self, path: Path, previous: Entries, rules: dict[str, str], automatic: dict[str, str]
    ) -> None:
        self._root.mkdir(mode=0o700, parents=True, exist_ok=True)
        origin = _origins(path)
        # Revoke old origins first. After an interruption only matching pairs count.
        if automatic or origin.exists():
            origin.parent.mkdir(mode=0o700, exist_ok=True)
            save_private(origin, json.dumps(automatic))
        try:
            save_private(path, json.dumps(rules))
        except OSError:
            if origin.exists():
                old = {k: previous["rules"][k] for k in previous.get("automatic", [])}
                save_private(origin, json.dumps(old))
            raise

    def _path(self, app_id: int, target: str) -> Path:
        if not valid_game(app_id) or not isinstance(target, str) or target not in TARGETS:
            raise ValueError("Invalid game or language")
        return self._root / f"{app_id}-{target}.json"


def _pattern(phrase: str) -> str:
    # A phrase that begins or ends with a symbol needs no word boundary on that side.
    before = f"(?<!{WORD})" if re.match(WORD, phrase[0]) else ""
    after = f"(?!{WORD})" if re.match(WORD, phrase[-1]) else ""
    return before + r"\s+".join(map(re.escape, phrase.split())) + after


def _find(text: str, phrases: Iterable[str], flags: re.RegexFlag = re.NOFLAG) -> list[Span]:
    """Whole phrases in text order. Where two overlap, the longer one wins."""
    spans: list[Span] = []
    for phrase in sorted(phrases, key=len, reverse=True):
        for match in re.finditer(_pattern(phrase), text, flags):
            start, end = match.span()
            if all(end <= span.start or start >= span.end for span in spans):
                spans.append(Span(start, end, phrase))
    return sorted(spans)


def _has_letters(text: str) -> bool:
    return any(character.isalpha() for character in text)


async def _translate_free(text: str, translate: Translate) -> str:
    match = FREE_PART.fullmatch(text)
    if match is None or not _has_letters(text):
        return text
    before, words, after = match.groups()
    return before + await translate(words, {}) + after


def fixed(text: str, rules: dict[str, str]) -> str | None:
    """The translation of a text made only of glossary terms, which needs no model."""
    terms = _find(text, rules, re.IGNORECASE)
    result, start = "", 0
    for term in terms:
        result += text[start : term.start] + rules[term.phrase]
        start = term.end
    rest = text
    for term in reversed(terms):
        rest = rest[: term.start] + rest[term.end :]
    return result + text[start:] if terms and not _has_letters(rest) else None


def hints(text: str, rules: dict[str, str]) -> dict[str, str]:
    """The rules that apply to a text."""
    return {term.phrase: rules[term.phrase] for term in _find(text, rules, re.IGNORECASE)}


def honored(text: str, result: str, rules: dict[str, str]) -> bool:
    """Tell whether a translation contains every fixed term as its rule says."""
    required = Counter(rules[term.phrase] for term in _find(text, rules, re.IGNORECASE))
    return required <= Counter(span.phrase for span in _find(result, required))


async def render(
    text: str, rules: dict[str, str], translate: Translate, *, single: bool = False
) -> str:
    """Translate text with every matched term rendered exactly as its rule says."""
    terms = _find(text, rules, re.IGNORECASE)
    starts = [0, *(term.end for term in terms)]
    ends = [*(term.start for term in terms), len(text)]
    free = [text[start:end] for start, end in zip(starts, ends, strict=True)]
    hints = {term.phrase: rules[term.phrase] for term in terms}

    if not terms or any(map(_has_letters, free)):
        result = await translate(text, hints)
        required = Counter(rules[term.phrase] for term in terms)
        if required <= Counter(span.phrase for span in _find(result, required)):
            return result

        if single:
            # Joint mode cannot issue a repair request. Correct casing and obvious
            # name substitutions. For ambiguous alignment, show only the locked terms.
            for word in required:
                result = re.sub(
                    _pattern(word), word.replace("\\", "\\\\"), result, flags=re.IGNORECASE
                )
            missing = required - Counter(span.phrase for span in _find(result, required))
            if not missing:
                return result
            names = list(re.finditer(r"(?<!^)(?<!\w)[A-ZÀ-Þ]\w*", result))
            if len(names) == 1 and sum(missing.values()) == 1 and len(terms) == 1:
                name = names[0]
                return result[: name.start()] + next(iter(missing)) + result[name.end() :]
            return " · ".join(rules[t.phrase] for t in terms)
    # The model is not needed, or it changed a term: join the fixed terms and the free parts.
    parts = [await _translate_free(free[0], translate)]
    for term, following in zip(terms, free[1:], strict=True):
        parts += [rules[term.phrase], await _translate_free(following, translate)]
    return "".join(parts)
