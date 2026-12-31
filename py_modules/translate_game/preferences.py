"""Persist functional choices only. Never copy a connection or a consent from disk."""

import json
from pathlib import Path
from typing import Any

from .catalog import SOURCES, TARGETS
from .colors import is_color
from .providers import GOOGLE, MODEL_PATH
from .storage import save_private

FONTS = ("sans", "serif", "mono", "legible")
MIN_SIZE, MAX_SIZE = 8, 80  # Pixels on a screen 800 pixels high.
MODES = ("classic", "adaptive", "replace")
SHORTCUTS = ("r", "g", "y")
STORY = ("context", "suggest", "autoAdd")
# Up to 0.7.0 these were separate options, most of them without any effect of their own.
OLD_STORY = {"characters": "context", "setting": "context"}
OLD_STORY |= dict.fromkeys(("glossary", "consistency", "tone", "review"), "")
FUNCTIONS = ("translation", "analysis")
PROVIDERS = (
    "local",
    *GOOGLE,
    "gemini",
    "claude",
    "openai",
    "compatible",
    "codex",
    "claude-code",
    "off",
    "joint",
)


def story(value: Any) -> list[str]:
    """The options of the context, also from the settings of an older version."""
    if not isinstance(value, list) or not all(
        isinstance(k, str) and (k in STORY or k in OLD_STORY) for k in value
    ):
        raise ValueError("Invalid option")
    chosen = {OLD_STORY.get(k, k) for k in value}
    return [k for k in STORY if k in chosen]


def limits(value: Any) -> dict[str, list[int]]:
    if not isinstance(value, dict):
        raise ValueError("Invalid timing")  # noqa: TRY004
    # Older versions also saved the times of the analyses that looked at the screen.
    value = {key: pair for key, pair in value.items() if key not in ("graphics", "layout")}
    for key, pair in value.items():
        if (
            key not in (*FUNCTIONS, "ocr")
            or not isinstance(pair, list)
            or len(pair) != 2
            or not all(type(n) is int for n in pair)
            or not 0 <= pair[0] <= 300000
            or not 1 <= pair[1] <= 180
        ):
            raise ValueError("Invalid timing")
    return {k: [v[0], v[1]] for k, v in value.items()}


def base_style(value: object) -> dict[str, Any]:
    """Only explicit overrides survive. Missing values keep automatic contrast and sampling."""
    result: dict[str, Any] = {}
    if isinstance(value, dict):
        for key in ("background", "color"):
            color = value.get(key)
            if isinstance(color, str) and is_color(color.lower()):
                result[key] = color.lower()
        if value.get("font") in FONTS:
            result["font"] = value["font"]
        size = value.get("size")
        if (
            not isinstance(size, bool)
            and isinstance(size, int | float)
            and MIN_SIZE <= size <= MAX_SIZE
        ):
            result["size"] = size
        scale = value.get("scale")
        if "size" not in result and type(scale) is int and 100 < scale <= 200:
            result["scale"] = scale
        opacity = value.get("opacity")
        if type(opacity) is int and 0 <= opacity < 100:
            result["opacity"] = opacity
    return result


def reading(value: object) -> dict[str, Any]:
    """How the Mac app reads this game. The Deck keeps the same choices in its settings."""
    result: dict[str, Any] = {}
    if isinstance(value, dict):
        for key in ("manual", "accurate", "input"):
            if type(value.get(key)) is bool:
                result[key] = value[key]
        if value.get("key") in SHORTCUTS:
            result["key"] = value["key"]
        area = value.get("area")
        if (
            isinstance(area, list)
            and len(area) == 4
            and all(type(n) in (int, float) and 0 <= n <= 1 for n in area)
            and area[2] > 0
            and area[3] > 0
            and area[0] + area[2] <= 1
            and area[1] + area[3] <= 1
        ):
            result["area"] = area
        # Up to 0.8.0 there was neither, and the game was in English.
        source, target = value.get("source", "en"), value.get("target")
        if source != target and source in list(SOURCES) and target in list(TARGETS):
            result.update(source=source, target=target)
    return result


def _public(data: dict[str, Any]) -> dict[str, Any]:
    safe: dict[str, Any] = {}
    for key in FUNCTIONS:
        c = data.get(key, {})
        if not isinstance(c, dict) or c.get("provider") not in PROVIDERS:
            continue
        if c["provider"] in GOOGLE and key != "translation":
            continue
        model, effort = c.get("model", ""), c.get("effort", "")
        if (
            isinstance(model, str)
            and (not model or MODEL_PATH.fullmatch(model))
            and effort in ("", "none", "low", "medium", "high", "xhigh", "max")
        ):
            safe[key] = {"provider": c["provider"], "model": model, "effort": effort}
    limit = data.get("googleLimit")
    if type(limit) is int and limit in (0, 1000, 10000, 50000, 100000):
        safe["googleLimit"] = limit
    if style := base_style(data.get("baseStyle")):
        safe["baseStyle"] = style
    if data.get("linked") is True:
        safe["linked"] = True
    if choices := reading(data.get("reading")):
        safe["reading"] = choices
    if "timing" in data:
        safe["timing"] = limits(data["timing"])
    if "story" in data:
        safe["story"] = story(data["story"])
    if data.get("display") in MODES:
        safe["display"] = data["display"]
    return safe


def recall(path: Path | None) -> dict[str, Any]:
    if not path:
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return _public(data) if isinstance(data, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


def remember(path: Path | None, data: dict[str, Any]) -> None:
    if path:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        save_private(path, json.dumps(_public(data)))
