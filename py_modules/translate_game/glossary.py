"""User terms kept for one game and pair of languages, and their use in a translation."""

import json
import re
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple, NotRequired, TypedDict

from .catalog import SOURCES, TARGETS
from .session import valid_game
from .storage import save_private
from .writing import HAN, HANGUL

MAX_RULES = 100
MAX_LENGTH = 160
# Kana, Han and Hangul are left out: there a particle follows the term without a space.
WORD = r"[^\W\u3001-\u30ff\uff66-\uff9f\u3400-\u9fff\uac00-\ud7a3]"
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

    def read(self, app_id: int, target: str, source: str = "en") -> dict[str, str]:
        path = self._path(app_id, target, source)
        try:
            content = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}
        try:
            return _validated(json.loads(content))
        except RecursionError as exc:
            raise ValueError("Invalid glossary") from exc

    def profile(self, app_id: int, target: str, source: str = "en") -> Entries:
        rules = self.read(app_id, target, source)
        entries: Entries = {"rules": rules}
        try:
            path = self._path(app_id, target, source)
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
        self,
        app_id: int,
        target: str,
        rules: dict[str, str],
        automatic: list[str] | None = None,
        source: str = "en",
    ) -> None:
        """A user save may retain a proven origin, but can never confer one."""
        clean = _validated(rules)
        retained = _retained(automatic)
        path = self._path(app_id, target, source)
        try:
            previous = self.profile(app_id, target, source)
        except ValueError:
            # A deliberate replacement can repair an unreadable dictionary.
            previous = {"rules": {}}
        keep = {
            k: clean[k]
            for k in previous.get("automatic", [])
            if k in retained and clean.get(k) == previous["rules"][k]
        }
        self._write(path, previous, clean, keep)

    def learn(self, app_id: int, target: str, added: dict[str, str], source: str = "en") -> Entries:
        """Only additions accepted by the narrative engine enter here, never a user payload."""
        previous = self.profile(app_id, target, source)
        rules = previous["rules"]
        existing = {k.casefold() for k in rules}
        new = {k: v for k, v in _validated(added).items() if k.casefold() not in existing}
        new = dict(list(new.items())[: MAX_RULES - len(rules)])
        if not new:
            return previous
        known = {k: rules[k] for k in previous.get("automatic", [])}
        combined = _validated(rules | new)
        self._write(self._path(app_id, target, source), previous, combined, known | new)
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

    def _path(self, app_id: int, target: str, source: str) -> Path:
        if (
            not valid_game(app_id)
            or not isinstance(target, str)
            or not isinstance(source, str)
            or target not in TARGETS
            or source not in SOURCES
        ):
            raise ValueError("Invalid game or language")
        # The terms are written in the language of the game. English was the only one up to 0.8.0.
        languages = target if source == "en" else f"{source}-{target}"
        return self._root / f"{app_id}-{languages}.json"


def _pattern(phrase: str) -> str:
    # A phrase that begins or ends with a symbol needs no word boundary on that side.
    before = f"(?<!{WORD})" if re.match(WORD, phrase[0]) else ""
    after = f"(?!{WORD})" if re.match(WORD, phrase[-1]) else ""
    return before + r"\s+".join(map(re.escape, phrase.split())) + after


# More than the terms and the names of a session: with fewer, each search would compile them all.
@lru_cache(maxsize=1024)
def _compiled(phrase: str, flags: re.RegexFlag) -> re.Pattern[str]:
    # Reuse escaping and boundary construction as well as the compiled expression.
    return re.compile(_pattern(phrase), flags)


def _find(text: str, phrases: Iterable[str], flags: re.RegexFlag = re.NOFLAG) -> list[Span]:
    """Whole phrases in text order. Where two overlap, the longer one wins."""
    spans: list[Span] = []
    for phrase in sorted(phrases, key=len, reverse=True):
        for match in _compiled(phrase, flags).finditer(text):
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


def expected(text: str, rules: dict[str, str]) -> str:
    """The text with every term already replaced. A rule can add or remove a number."""
    result, start = "", 0
    for term in _find(text, rules, re.IGNORECASE):
        result += text[start : term.start] + rules[term.phrase]
        start = term.end
    return result + text[start:]


def _in_capitals(text: str) -> bool:
    """Tell whether a text is written all in capitals, apart from its buttons and placeholders."""
    words = CONTROL.sub(" ", text)
    return words.isupper() and sum(map(str.isalpha, words)) > 1


def match_case(text: str, result: str, rules: dict[str, str], language: str = "") -> str:
    """Write a translation in capitals like its original, except for its buttons.

    A rule for a term in capitals already says how to write it.
    """
    if not _in_capitals(text):
        return result

    def upper(part: str) -> str:
        return (part.replace("i", "İ") if language == "Turkish" else part).upper()

    exact = {rules[s.phrase] for s in _find(text, rules, re.IGNORECASE) if s.phrase.isupper()}
    kept = _find(result, exact)
    kept += [
        s for s in control_spans(result) if all(s.end <= k.start or k.end <= s.start for k in kept)
    ]
    parts, start = [], 0
    for span in sorted(kept):
        parts += [upper(result[start : span.start]), result[span.start : span.end]]
        start = span.end
    return "".join([*parts, upper(result[start:])])


def fixed(text: str, rules: dict[str, str], language: str = "") -> str | None:
    """The translation of a text made only of glossary terms, which needs no model."""
    terms = _find(text, rules, re.IGNORECASE)
    result, start = "", 0
    for term in terms:
        result += text[start : term.start] + rules[term.phrase]
        start = term.end
    rest = text
    for term in reversed(terms):
        rest = rest[: term.start] + rest[term.end :]
    if not terms or _has_letters(rest):
        return None
    return match_case(text, result + text[start:], rules, language)


def hints(text: str, rules: dict[str, str]) -> dict[str, str]:
    """The rules that apply to a text."""
    return {term.phrase: rules[term.phrase] for term in _find(text, rules, re.IGNORECASE)}


def used(text: str, terms: dict[str, str]) -> dict[str, str]:
    """The names of a text among some terms. "Reality" is a name where "reality" is not."""
    return {
        span.phrase: terms[span.phrase]
        for span in _find(text, terms, re.IGNORECASE)
        if (written := text[span.start : span.end]) == span.phrase or written.isupper()
    }


def honored(text: str, result: str, rules: dict[str, str]) -> bool:
    """Tell whether a translation contains every fixed term as its rule says.

    In a text all in capitals the term can be in capitals too.
    """
    if _in_capitals(text):
        result = result.casefold()
        rules = {term: value.casefold() for term, value in rules.items()}
    required = Counter(rules[term.phrase] for term in _find(text, rules, re.IGNORECASE))
    return required <= Counter(span.phrase for span in _find(result, required))


# Keep controller hints, key bindings and format placeholders intact across translators.
_KEY_TOKEN = (
    r"L[123]|R[123]|LB|RB|LT|RT|LS|RS|ZL|ZR|LMB|RMB|MMB|WASD|D-?Pad|"
    r"Esc(?:ape)?|Enter|Return|Space(?:bar)?|Tab|Shift|Ctrl|Control|Alt|"
    r"Del(?:ete)?|Backspace|Back|Start|Select|Menu|View|Options|Share|"
    r"Home|End|PgUp|PgDn|Up|Down|Left|Right|F(?:1[0-2]|[1-9])"
)
CONTROL = re.compile(
    rf"\[(?:[A-Z0-9]|(?i:{_KEY_TOKEN})(?:\s*[+/]\s*(?:[A-Za-z0-9]|(?i:{_KEY_TOKEN})))*)\]"
    r"|\b(?:L[123]|R[123]|LT|RT|ZL|ZR|LMB|RMB|MMB|RB|(?<!\d )LB)\b"
    r"|\{[a-zA-Z0-9_.:+-]+\}"
    r"|(?<!\d)%(?:\d+\$)?[0+-]?\d*(?:\.\d+)?[dsifuxX]"
)
QUOTED_CONTROL = re.compile(
    r"\b(?i:PRESS|TAP|HOLD|HIT|USE|PUSH)\s+(['‘’\"“][A-Z0-9]['’\"”])(?=\s|$|[.,!?:;])"
)
# A quantity can follow its sign, as in "x15" and "×3".
NUMBER_TOKEN = re.compile(
    r"(?:(?<![0-9])(\+)|(?<!\w)([−-]))?((?:(?<!\w)|(?<=\b[xX]))\d+(?:[.,]\d+)*)(?:\s*(%))?"
)
_LIGATURES = str.maketrans(
    {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"}
)
_INVISIBLE = re.compile(r"[\u200b\u200c\u200d\ufeff\u00ad]")
_OCR_PRONOUN_I = re.compile(
    r"(?:^|(?<=\s))\|(?=\s+(?:am|was|have|had|will|would|can|could|should|must|do|did|"
    r"don't|didn't|think|know|see|need|want|feel|hear|found|got|made|went|came|took|"
    r"gave|lost|killed|cannot|can't|won't)\b)"
)
_TERMINAL_PUNCT = frozenset(".!?。！？…:;")


def control_spans(text: str) -> list[Span]:
    """Return non-overlapping spans for button prompts, key bindings and placeholders."""
    spans: list[Span] = [Span(m.start(), m.end(), m.group()) for m in CONTROL.finditer(text)]
    for match in QUOTED_CONTROL.finditer(text):
        start, end = match.span(1)
        if all(end <= s.start or start >= s.end for s in spans):
            spans.append(Span(start, end, match.group(1)))
    return sorted(spans)


def has_controls(text: str) -> bool:
    return bool(CONTROL.search(text) or QUOTED_CONTROL.search(text))


def controls_preserved(source: str, result: str) -> bool:
    """Tell whether every control token and quoted key binding survived translation."""
    required = Counter(match.group() for match in CONTROL.finditer(source))
    if required:
        found = Counter(match.group() for match in CONTROL.finditer(result))
        if not (required <= found):
            return False
    for match in QUOTED_CONTROL.finditer(source):
        key = match.group(1)[1:-1]
        if not re.search(rf"(?<![A-Za-z0-9]){re.escape(key)}(?![A-Za-z0-9])", result):
            return False
    return True


def _canonical_number(raw: str) -> str:
    if "," in raw and "." in raw:
        last = max(raw.rfind(","), raw.rfind("."))
        whole = raw[:last].replace(",", "").replace(".", "")
        return f"{whole}.{raw[last + 1 :]}"
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", raw) or re.fullmatch(r"\d{1,3}(?:\.\d{3})+", raw):
        return raw.replace(",", "").replace(".", "")
    if raw.count(",") == 1 and "." not in raw:
        return raw.replace(",", ".")
    return raw


# Full-width digits and signs, as the Japanese and the Chinese games write them.
_NARROW = {0xFF10 + i: str(i) for i in range(10)} | str.maketrans("％＋－．，", "%+-.,")
# "第3章" and "レベル5" have a number as much as "Chapter 3".
_BESIDE = re.compile(f"(?<=[{HAN}{HANGUL}])(?=[+-]?[0-9])|(?<=[0-9])(?=[{HAN}{HANGUL}])")


def _numbers(text: str) -> list[tuple[str, str, str]]:
    stripped = _BESIDE.sub(" ", CONTROL.sub(" ", text).translate(_NARROW))
    out: list[tuple[str, str, str]] = []
    for match in NUMBER_TOKEN.finditer(stripped):
        plus, minus, digits, percent = match.groups()
        sign = "+" if plus else ("-" if minus else "")
        out.append((sign, _canonical_number(digits), percent or ""))
    return out


def has_numbers(text: str) -> bool:
    return bool(_numbers(text))


def numbers_preserved(source: str, result: str) -> bool:
    """Check that numeric values, signs and percentages match in order."""
    return _numbers(source) == _numbers(result)


_LIGATURE_WORD = re.compile(r"\w*[ﬁﬂﬀﬃﬄﬅﬆ]\w*")


def _expand_ligatures(segment: str, blocked: set[str]) -> str:
    if not blocked:
        return segment.translate(_LIGATURES)

    def replace(match: re.Match[str]) -> str:
        word = match.group()
        return word if word.casefold() in blocked else word.translate(_LIGATURES)

    return _LIGATURE_WORD.sub(replace, segment)


def _clean_ocr_segment(segment: str, blocked: set[str], english: bool) -> str:
    text = _expand_ligatures(_INVISIBLE.sub("", segment), blocked)
    text = re.sub(r"(?<=[a-z])0+(?=[a-z])", lambda m: "o" * len(m.group()), text)
    text = re.sub(
        r"(?<=[A-Z]{2})0+(?=[A-Z])|(?<=[A-Z])0+(?=[A-Z]{2})",
        lambda m: "O" * len(m.group()),
        text,
    )
    text = re.sub(r"(?<=[a-z])1+(?=[a-z])", lambda m: "l" * len(m.group()), text)
    text = re.sub(r"(?<=[a-z])\|(?=[a-z])", "l", text)
    text = re.sub(r"(?<=[A-Z])\|(?=[A-Z])", "I", text)
    if not english:
        return text  # A lone stroke is the pronoun "I" only there.
    text = re.sub(r"(?:^|(?<=\s))\|(?=[a-z]+'[a-z]+\b|[a-z]{2,}\b|'[a-z]+\b)", "I", text)
    return _OCR_PRONOUN_I.sub("I", text)


def clean_ocr(text: str, rules: dict[str, str] | None = None, source: str = "en") -> str:
    """Repair common OCR confusions outside protected controls and glossary terms."""
    blocked = {k.casefold() for k in rules} if rules else set()
    english = source == "en"
    protected = control_spans(text)
    if rules:
        for term in _find(text, rules, re.IGNORECASE):
            if all(term.end <= s.start or term.start >= s.end for s in protected):
                protected.append(term)
        protected.sort()
    if not protected:
        return _clean_ocr_segment(text, blocked, english)
    parts: list[str] = []
    start = 0
    for span in protected:
        parts.append(_clean_ocr_segment(text[start : span.start], blocked, english))
        parts.append(text[span.start : span.end])
        start = span.end
    parts.append(_clean_ocr_segment(text[start:], blocked, english))
    return "".join(parts)


def _trim_fragment(source: str, translated: str) -> str:
    """Drop an unsolicited trailing period added by small models to an incomplete fragment."""
    if (
        source
        and source[-1] not in _TERMINAL_PUNCT
        and translated.endswith((".", "。"))
        and not translated.endswith("...")
    ):
        trimmed = translated[:-1].rstrip()
        if trimmed:
            return trimmed
    return translated


async def render_batch(
    texts: list[str], rules: dict[str, str], translate: Callable[[list[str]], Awaitable[list[str]]]
) -> dict[str, str]:
    """Lock glossary terms locally and translate each remaining phrase only once."""
    pending: dict[str, int] = {}
    rows: dict[str, tuple[bool, list[str | tuple[int, str]]]] = {}
    for text in dict.fromkeys(texts):
        parts: list[str | tuple[int, str]] = []
        start = 0
        terms = _find(text, rules, re.IGNORECASE)
        for span in control_spans(text):
            if not any(t.start < span.end and t.end > span.start for t in terms):
                terms.append(span)
        split = bool(terms)
        for term in [*sorted(terms), Span(len(text), len(text), "")]:
            free = text[start : term.start]
            if _has_letters(free):
                words = free.strip()
                parts.extend(
                    [
                        free[: len(free) - len(free.lstrip())],
                        (pending.setdefault(words, len(pending)), words),
                        free[len(free.rstrip()) :],
                    ]
                )
            else:
                parts.append(free)
            parts.append(rules.get(term.phrase, term.phrase))
            start = term.end
        rows[text] = (split, parts)
    values = await translate(list(pending)) if pending else []
    return {
        text: "".join(
            (_trim_fragment(p[1], values[p[0]]) if split else values[p[0]])
            if isinstance(p, tuple)
            else p
            for p in parts
        )
        for text, (split, parts) in rows.items()
    }


async def render(
    text: str, rules: dict[str, str], translate: Translate, *, single: bool = False
) -> str:
    """Translate text with every matched term rendered exactly as its rule says.

    With single there is one request only, and a whole sentence wins over a term that the model
    had to inflect.
    """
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
            # Correct only the case and an obvious name.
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
            return result
    # The model is not needed, or it changed a term: join the fixed terms and the free parts.
    parts = [await _translate_free(free[0], translate)]
    for term, following in zip(terms, free[1:], strict=True):
        parts += [rules[term.phrase], await _translate_free(following, translate)]
    return "".join(parts)
