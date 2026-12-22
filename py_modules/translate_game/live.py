"""One session of stable source readings and at most one pending translation."""

import asyncio
import sys
from asyncio.subprocess import DEVNULL, PIPE
from collections.abc import Awaitable, Callable
from pathlib import Path

from .capture import child_env, terminate
from .runtime import DIE_WITH_PARENT

MAX_UNSTABLE = 4  # About one second at the capture rate.
CACHE_SIZE = 64
MAX_LINE = 512
OCR_TIMEOUT = 4
TRANSLATE_TIMEOUT = 25


async def recognize(
    executable: Path, data: Path, frame: bytes, timeout: float | None = None
) -> str:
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
            async with asyncio.timeout(timeout or OCR_TIMEOUT):
                output, _ = await process.communicate(frame)
        finally:
            await terminate(process)
        if process.returncode:
            raise RuntimeError("Lettura OCR non riuscita")
        return output.decode().strip()
    except (OSError, UnicodeError):
        raise RuntimeError("OCR locale non disponibile") from None


class Live:
    def __init__(
        self,
        translate: Callable[[str], Awaitable[str]],
        *,
        timeout: float | None = None,
        interval: float = 0.0,
        supersede: bool = False,
    ) -> None:
        """Start translations at least interval seconds apart.

        With supersede, a newly confirmed line cancels the request for an older one.
        """
        self._timeout = timeout
        self._interval = interval
        self._supersede = supersede
        self._next_start = 0.0  # Event loop time. It outlives resets and pauses.
        self._requested = ""  # The line being translated now, if any.
        self._translate = translate
        self._cache: dict[str, str] = {}
        self._task: asyncio.Task[None] | None = None
        self._closed = False
        self._failed = ""
        self.reset()

    def reset(self) -> None:
        self._unstable = 0
        self._candidate: str | None = None
        self._confirmed: str | None = None
        self._text = ""
        self._pending = ""

    def pause(self) -> None:
        """Cancel immediately, without discarding completed translations."""
        self.reset()
        # A task that is only waiting for the interval finds nothing pending and ends.
        if self._requested:
            self._cancel()

    def clear_cache(self) -> None:
        """Translate lines again when they return, without touching the visible text."""
        # A running request keeps the old dictionary, so its answer is not reused.
        self._cache = {}

    def _cancel(self) -> None:
        if self._task and not self._task.cancelling():
            self._task.cancel()

    @property
    def text(self) -> str:
        if self._failed:
            raise RuntimeError(f"Traduzione interrotta ({self._failed})")
        return self._text

    def feed(self, text: str) -> None:
        if self._closed or self._failed:
            return
        line = " ".join(text.split())
        if len(line) > MAX_LINE:
            self.reset()
            raise ValueError("Troppo testo nella fascia selezionata")
        if line != self._candidate:
            # One reading invalidates a future reply. Keep the last visible line
            # until a second reading confirms that the image actually changed.
            self._unstable += 1
            if self._unstable >= MAX_UNSTABLE:
                self._text = ""
            self._candidate = line
            self._confirmed = None
            self._pending = ""
            return
        if line == self._confirmed:
            return
        self._unstable = 0
        self._confirmed = line
        if self._supersede and self._requested and self._requested != line:
            self._cancel()
        self._text = self._cache.get(line, "")
        if line and not self._text:
            self._pending = line
            if self._task is None or self._task.done():
                self._task = asyncio.create_task(self._run())

    async def _run(self) -> None:
        loop = asyncio.get_running_loop()
        while self._pending:
            delay = self._next_start - loop.time()
            if delay > 0:
                await asyncio.sleep(delay)
                continue  # The pending line may have changed or gone in the meantime.
            line, self._pending = self._pending, ""
            self._requested = line
            self._next_start = loop.time() + self._interval
            cache = self._cache
            try:
                async with asyncio.timeout(self._timeout or TRANSLATE_TIMEOUT):
                    result = await self._translate(line)
            except asyncio.CancelledError:
                # Only this request ends. A line confirmed since then still has to run.
                if self._task:
                    self._task.uncancel()
                continue
            except Exception as error:  # noqa: BLE001 - prevent background task leaks
                # Do not let a background task print an exception containing game text.
                if not self._closed:
                    self._failed = type(error).__name__
                return
            finally:
                self._requested = ""
            if len(cache) >= CACHE_SIZE:
                del cache[next(iter(cache))]
            cache[line] = result
            if line == self._confirmed:
                self._text = result
                self._pending = ""

    async def close(self) -> None:
        self._closed = True
        self.pause()
        self._cancel()  # Also ends a wait for the interval.
        if self._task:
            await asyncio.gather(self._task, return_exceptions=True)
        self._cache.clear()
