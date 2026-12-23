"""Persist functional choices only. Never copy a connection or a consent from disk."""

import json
from pathlib import Path
from typing import Any

from .providers import MODEL_PATH
from .storage import save_private
from .styles import FLAGS as VISUAL
from .styles import MODES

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
FUNCTIONS = ("translation", "analysis", "graphics")
PROVIDERS = (
    "local",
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


def _public(data: dict[str, Any]) -> dict[str, Any]:
    safe: dict[str, Any] = {}
    for key in FUNCTIONS:
        c = data.get(key, {})
        if not isinstance(c, dict) or c.get("provider") not in PROVIDERS:
            continue
        model, effort = c.get("model", ""), c.get("effort", "")
        if (
            isinstance(model, str)
            and (not model or MODEL_PATH.fullmatch(model))
            and effort in ("", "low", "medium", "high", "xhigh")
        ):
            safe[key] = {"provider": c["provider"], "model": model, "effort": effort}
    if data.get("linked") is True:
        safe["linked"] = True
    if "timing" in data:
        safe["timing"] = limits(data["timing"])
    if "story" in data:
        safe["story"] = flags(data["story"], STORY)
    if "visual" in data:
        safe["visual"] = flags(data["visual"], VISUAL)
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
