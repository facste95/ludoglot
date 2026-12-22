"""Replace a private UTF-8 file without leaving a partial write on failure."""

from pathlib import Path


def save_private(path: Path, content: str) -> None:
    partial = path.with_suffix(".part")
    partial.unlink(missing_ok=True)  # Left by an interrupted save.
    try:
        partial.touch(mode=0o600, exist_ok=False)
        partial.write_text(content, encoding="utf-8")
        partial.replace(path)
    finally:
        partial.unlink(missing_ok=True)
