"""Persist functional choices only. Never copy a connection or a consent from disk."""

import json
from pathlib import Path
from typing import Any

from .colors import is_color
from .providers import MODEL_PATH
from .storage import save_private

FONTS = ("sans", "serif", "mono")
MIN_SIZE, MAX_SIZE = 8, 80  # Pixels on a screen 800 pixels high.
MODES = ("classic", "adaptive", "replace")
SHORTCUTS = ("r", "g", "y")
STORY = {
    "characters",
    "setting",
    "context",
    "glossary",
    "suggest",
    "autoAdd",
    "consistency",
    "tone",
    "review",
}
FUNCTIONS = ("translation", "analysis", "layout")
PROVIDERS = (
    "local",
    "google",
    "gemini",
    "claude",
    "openai",
    "compatible",
    "codex",
    "claude-code",
    "off",
    "joint",
)


def flags(value: Any, allowed: set[str]) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(k, str) and k in allowed for k in value):
        raise ValueError("Invalid option")
    return list(dict.fromkeys(value))


def limits(value: Any) -> dict[str, list[int]]:
    if not isinstance(value, dict):
        raise ValueError("Invalid timing")  # noqa: TRY004
    # Versions up to 0.2.0 also saved the times of the graphics analysis.
    value = {key: pair for key, pair in value.items() if key != "graphics"}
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
    return result


def _public(data: dict[str, Any]) -> dict[str, Any]:
    safe: dict[str, Any] = {}
    if "layout" not in data and "graphics" in data:
        # Up to 0.2.0 this model looked at the graphics. The same connection can read layouts.
        data = {**data, "layout": data["graphics"]}
    for key in FUNCTIONS:
        c = data.get(key, {})
        if not isinstance(c, dict) or c.get("provider") not in PROVIDERS:
            continue
        if c["provider"] == "google" and key != "translation":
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
    for key in ("linked", "deep"):
        if data.get(key) is True:
            safe[key] = True
    if data.get("screens") is False:
        safe["screens"] = False
    if choices := reading(data.get("reading")):
        safe["reading"] = choices
    if "timing" in data:
        safe["timing"] = limits(data["timing"])
    if "story" in data:
        safe["story"] = flags(data["story"], STORY)
    if data.get("display") in MODES:
        safe["display"] = data["display"]
    return safe


def recall(path: Path | None) -> dict[str, Any]:
    if not path:
        return {}
    try:
        data = json.loads(path.read_text())
        return _public(data) if isinstance(data, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


def remember(path: Path | None, data: dict[str, Any]) -> None:
    if path:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        save_private(path, json.dumps(_public(data)))
