"""What changes from one writing to another. Kana and Chinese characters have no spaces between
the words, no capital letters, and each of them says as much as two or three letters."""

import re
from collections.abc import Iterable

HAN = "\u3005-\u3007\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\uff66-\uff9f"
SIGNS = "\u3000-\u3004\u3008-\u303f\uff00-\uff65"  # 。、「」！？ and full-width letters.
HANGUL = "\uac00-\ud7a3"
_DENSE = re.compile(f"[{HAN}]")
_BLOCK = re.compile(f"[{HAN}{HANGUL}]")  # Characters as tall as they are wide.
# Between two of these, or beside a letter or a digit, a space is only the work of the OCR.
_INNER = re.compile(
    f"(?<=[{HAN}{SIGNS}]) (?=[{HAN}{SIGNS}])|(?<=[{HAN}]) (?=[^\\W_])|(?<=[^\\W_]) (?=[{HAN}])"
)


def is_dense(text: str) -> bool:
    """Tell whether a text has characters of a writing without spaces."""
    return _DENSE.search(text) is not None


def is_block(text: str) -> bool:
    return _BLOCK.search(text) is not None


def is_caseless(text: str) -> bool:
    """Tell whether the first letter of a text belongs to a writing without capital letters."""
    first = next(filter(str.isalpha, text), "")
    return bool(first) and first.lower() == first.upper()


def together(parts: Iterable[str]) -> str:
    """Join words or rows as their writing does."""
    return _INNER.sub("", " ".join(parts))


def weight(text: str) -> int:
    """How much a text says, in letters of an alphabet."""
    return len(text) + len(_BLOCK.findall(text))


def count_words(text: str) -> int:
    """How many words a text has. Without spaces, about one every two characters."""
    dense = len(_DENSE.findall(text))
    return max(len(text.split()), dense // 2)
