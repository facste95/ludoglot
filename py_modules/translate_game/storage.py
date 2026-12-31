"""Replace a private UTF-8 file without leaving a partial write on failure."""

import sys
import time
from pathlib import Path

BUSY_WAITS = (0.05, 0.1, 0.2, 0.4, 0.8)  # Seconds.


def put(partial: Path, path: Path) -> None:
    """Move a finished file to its place.

    On Windows an antivirus can hold a new file for a moment, and a model would be downloaded again.
    """
    for wait in BUSY_WAITS if sys.platform == "win32" else ():
        try:
            partial.replace(path)
            return
        except PermissionError:
            time.sleep(wait)
    partial.replace(path)


def save_private(path: Path, content: str) -> None:
    partial = path.with_suffix(".part")
    partial.unlink(missing_ok=True)  # Left by an interrupted save.
    try:
        partial.touch(mode=0o600, exist_ok=False)
        partial.write_text(content, encoding="utf-8")
        put(partial, path)
    finally:
        partial.unlink(missing_ok=True)
