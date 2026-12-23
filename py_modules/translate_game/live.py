"""One session of stable source readings and at most one pending translation."""

import asyncio
import re
import sys
from asyncio.subprocess import DEVNULL, PIPE
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Literal, TypedDict

from .capture import child_env, terminate
from .cli import CliError
from .runtime import DIE_WITH_PARENT

MAX_UNSTABLE = 4  # About one second at the capture rate.
CACHE_SIZE = 64
MAX_LINE = 512
OCR_TIMEOUT = 4
TRANSLATE_TIMEOUT = 25


class ReadingTimeout(RuntimeError):
    """Retry a slow page without restarting capture."""


async def recognize(
    executable: Path,
    data: Path,
    frame: bytes,
    timeout: float | None = None,
    *,
    tsv: bool = False,
) -> str:
    """Return the text of the frame, or with tsv the position of every word as Tesseract TSV."""
    # Sparse text finds separate writings on a full screen. The variable replaces the
    # "tsv" config file, which is not installed.
    layout = ["11", "-c", "tessedit_create_tsv=1"] if tsv else ["6"]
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
            *layout,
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
            raise RuntimeError("OCR reading failed")
        return output.decode().strip()
    except TimeoutError:
        raise ReadingTimeout from None
    except (OSError, UnicodeError):
        raise RuntimeError("Local OCR unavailable") from None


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
            raise RuntimeError(f"Translation interrupted ({self._failed})")
        return self._text

    def feed(self, text: str) -> None:
        if self._closed or self._failed:
            return
        line = " ".join(text.split())
        if len(line) > MAX_LINE:
            self.reset()
            raise ValueError("Too much text in the selected area")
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


# Limit the number of zones sent for inference per observation, independently of resolution.
MAX_BLOCKS = 96
NUMBER = re.compile(r"(?<!\w)\d+(?:[.,]\d+)?(?!\w)")
Block = dict[str, Any]


def _numeric_key(text: str) -> tuple[str, ...]:
    return tuple(NUMBER.split(text))


class Reading(TypedDict):
    phase: Literal["empty", "filtered", "stabilizing", "translating", "ready", "retry", "failed"]
    raw: int
    kept: int
    shown: int


class Blocks:
    """One bounded queue shared by all currently visible OCR labels."""

    def __init__(
        self,
        translate: Callable[[str], Awaitable[str]],
        *,
        timeout: float = TRANSLATE_TIMEOUT,
        interval: float = 0,
        allow_numbers: bool = True,
    ) -> None:
        self._translate = translate
        self._interval = interval
        self._timeout = timeout
        self._numbers = allow_numbers
        self._retry: dict[str, float] = {}
        self._next = 0.0
        self._previous: set[str] = set()
        self._visible: list[Block] = []
        self._cache: dict[str, str] = {}
        self._shown: dict[str, str] = {}
        # Only one-shot readings need an explicit second attempt. Automatic mode
        # gets a fresh observation after the retry delay.
        self._pending: dict[str, bool] = {}
        self._task: asyncio.Task[None] | None = None
        self._failed = ""
        self._closed = False

    def _lookup(self, text: str) -> str:
        if text in self._shown:
            return self._shown[text]
        if text in self._cache:
            return self._cache[text]
        if self._numbers and NUMBER.search(text):
            key = _numeric_key(text)
            for original, result in reversed(self._cache.items()):
                if key != _numeric_key(original):
                    continue
                # Do not guess if the model reordered, localized or spelled out the digits.
                digits = NUMBER.findall(original)
                changed = NUMBER.findall(text)
                if (
                    len(set(digits)) == len(digits)
                    and "1" not in digits + changed
                    and NUMBER.findall(result) == digits
                ):
                    values = iter(changed)
                    return NUMBER.sub(lambda _: next(values), result)  # noqa: B023 - synchronous
        return ""

    def feed(self, reading: list[Block], *, snapshot: bool = False) -> None:
        if self._closed or self._failed:
            return
        current = {row["text"] for row in reading}
        confirmed = current if snapshot else current & self._previous
        self._previous = current
        self._visible = [row for row in reading if row["text"] in confirmed]
        self._shown = {text: value for text in confirmed if (value := self._lookup(text))}
        # Preserve order for stable neighbours even as a changing HUD adds new work.
        remaining = confirmed - self._shown.keys()
        now = asyncio.get_running_loop().time()
        self._retry = {
            s: until for s, until in self._retry.items() if s in remaining and until > now
        }
        remaining = remaining - self._retry.keys()
        self._pending = {s: retry for s, retry in self._pending.items() if s in remaining}
        for row in self._visible:
            if row["text"] in remaining:
                self._pending.setdefault(row["text"], snapshot)
        if self._pending and (self._task is None or self._task.done()):
            self._task = asyncio.create_task(self._run())

    def outcome(self, raw: int, kept: int) -> Reading:
        """Count ready labels even between polls, without raising a pending provider error."""
        result = Reading(phase="empty", raw=raw, kept=kept, shown=0)
        if self._failed:
            result["phase"] = "failed"
        elif self._shown:
            result["phase"] = "ready"
            result["shown"] = sum(row["text"] in self._shown for row in self._visible)
        elif self._visible:
            waiting = all(row["text"] in self._retry for row in self._visible)
            result["phase"] = "retry" if waiting else "translating"
        elif kept:
            result["phase"] = "stabilizing"
        elif raw:
            result["phase"] = "filtered"
        return result

    @property
    def partial(self) -> bool:
        return bool(self._retry)

    @property
    def items(self) -> list[Block]:
        if self._failed:
            raise CliError(self._failed)
        return [
            {**row, "text": value}
            for row in self._visible
            if (value := self._shown.get(row["text"]))
        ]

    async def _run(self) -> None:
        loop = asyncio.get_running_loop()
        while self._pending:
            if self._next > loop.time():
                await asyncio.sleep(self._next - loop.time())
                continue
            text = next(iter(self._pending))
            retry = self._pending.pop(text)
            cached = self._lookup(text)
            if cached:
                self._shown[text] = cached
                continue
            cache = self._cache
            self._next = loop.time() + self._interval
            try:
                async with asyncio.timeout(self._timeout):
                    result = await self._translate(text)
            except asyncio.CancelledError:
                if self._task:
                    self._task.uncancel()
                continue
            except Exception as error:  # noqa: BLE001 - prevent private text leaking from tasks
                if (
                    retry
                    and not isinstance(error, CliError)
                    and any(row["text"] == text for row in self._visible)
                ):
                    self._pending[text] = False
                    continue
                # A malformed answer on one label must not discard the rest of the menu.
                if (
                    not isinstance(error, CliError)
                    and (self._pending or self._shown)
                    and len(self._retry) < 2
                ):
                    self._pending.pop(text, None)
                    self._retry[text] = loop.time() + 15
                    continue
                self._failed = (
                    str(error)
                    if isinstance(error, CliError)
                    else (
                        "Request timed out (TimeoutError)."
                        if isinstance(error, TimeoutError)
                        else "Translation interrupted. Check the model and connection."
                    )
                )
                return
            if len(cache) >= MAX_BLOCKS * 2:
                del cache[next(iter(cache))]
            cache[text] = result
            self._pending.pop(text, None)
            if any(row["text"] == text for row in self._visible):
                self._shown[text] = result

    async def wait_for_labels(self) -> None:
        # Cancelling the optional picture must not cancel any pending translations.
        if self._task and not self._task.done() and not self._task.cancelling():
            await asyncio.shield(self._task)

    def clear_cache(self) -> None:
        self._cache = {}

    def pause(self) -> None:
        self._previous.clear()
        self._retry.clear()
        self._visible.clear()
        self._shown.clear()
        self._pending.clear()
        if self._task and not self._task.done():
            self._task.cancel()

    async def close(self) -> None:
        self._closed = True
        self.pause()
        if self._task:
            await asyncio.gather(self._task, return_exceptions=True)
        self.clear_cache()
