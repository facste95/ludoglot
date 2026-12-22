"""One session of stable source readings and at most one pending translation."""

import asyncio
import sys
from asyncio.subprocess import DEVNULL, PIPE
from collections.abc import Awaitable, Callable
from pathlib import Path

from .capture import child_env, terminate
from .runtime import DIE_WITH_PARENT

CACHE_SIZE = 64
MAX_LINE = 512
OCR_TIMEOUT = 4
TRANSLATE_TIMEOUT = 25


async def recognize(executable: Path, data: Path, frame: bytes) -> str:
    prefix = DIE_WITH_PARENT if sys.platform == "linux" else []
    try:
        process = await asyncio.create_subprocess_exec(
            *prefix,
            str(executable),
            "stdin",
            "stdout",
            "--tessdata-dir",
            str(data.parent),
            "-l",
            "eng",
            "--psm",
            "6",
            stdin=PIPE,
            stdout=PIPE,
            stderr=DEVNULL,
            env={**child_env(), "OMP_THREAD_LIMIT": "1"},
        )
        try:
            async with asyncio.timeout(OCR_TIMEOUT):
                output, _ = await process.communicate(frame)
        finally:
            await terminate(process)
        if process.returncode:
            raise RuntimeError("Lettura OCR non riuscita")
        return output.decode().strip()
    except (OSError, UnicodeError):
        raise RuntimeError("OCR locale non disponibile") from None


class Live:
    def __init__(self, translate: Callable[[str], Awaitable[str]]) -> None:
        self._translate = translate
        self._cache: dict[str, str] = {}
        self._task: asyncio.Task[None] | None = None
        self._closed = False
        self._failed = False
        self.reset()

    def reset(self) -> None:
        self._candidate: str | None = None
        self._confirmed: str | None = None
        self._text = ""
        self._pending = ""

    @property
    def text(self) -> str:
        if self._failed:
            raise RuntimeError("Traduzione interrotta. Riavvia il modello.")
        return self._text

    def feed(self, text: str) -> None:
        if self._closed or self._failed:
            return
        line = " ".join(text.split())
        if line != self._candidate:
            # One reading invalidates a future reply. Keep the last visible line
            # until a second reading confirms that the image actually changed.
            self._candidate = line
            self._confirmed = None
            self._pending = ""
            return
        if line == self._confirmed:
            return
        if len(line) > MAX_LINE:
            raise ValueError("Troppo testo nella fascia selezionata")
        self._confirmed = line
        self._text = self._cache.get(line, "")
        if line and not self._text:
            self._pending = line
            if self._task is None or self._task.done():
                self._task = asyncio.create_task(self._run())

    async def _run(self) -> None:
        while self._pending:
            line, self._pending = self._pending, ""
            try:
                async with asyncio.timeout(TRANSLATE_TIMEOUT):
                    result = await self._translate(line)
            except Exception:  # noqa: BLE001 - prevent background task leaks
                # Do not let a background task print an exception containing game text.
                self._failed = True
                return
            if len(self._cache) >= CACHE_SIZE:
                del self._cache[next(iter(self._cache))]
            self._cache[line] = result
            if line == self._confirmed:
                self._text = result
                self._pending = ""

    async def close(self) -> None:
        self._closed = True
        self.reset()
        if self._task and not self._task.done():
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
        self._cache.clear()
