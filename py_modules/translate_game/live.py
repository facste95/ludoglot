"""One session of stable source readings and at most one pending translation."""

import asyncio
import re
import sys
from asyncio.subprocess import DEVNULL, PIPE
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, TypedDict

from .capture import child_env, terminate
from .cli import CliError
from .ocr_image import prepare, restore
from .providers import ServicePaused, TranslationError
from .runtime import DIE_WITH_PARENT

if TYPE_CHECKING:
    from .translation_cache import TranslationCache

MAX_UNSTABLE = 4  # About one second at the capture rate.
CACHE_SIZE = 64
MAX_LINE = 512
OCR_TIMEOUT = 4
TRANSLATE_TIMEOUT = 25


# The time limit of the request being made, which a wait can suspend.
_limit: ContextVar[tuple[asyncio.Timeout, float] | None] = ContextVar("limit", default=None)


@asynccontextmanager
async def limited(seconds: float) -> AsyncIterator[None]:
    """A time limit that does not run during unhurried()."""
    async with asyncio.timeout(seconds) as limit:
        token = _limit.set((limit, seconds))
        try:
            yield
        finally:
            _limit.reset(token)


async def unhurried(waiting: Awaitable[Any]) -> None:
    """Wait for something else, then give the current request its whole time."""
    current = _limit.get()
    if current is None:
        await waiting
        return
    limit, seconds = current
    limit.reschedule(None)
    try:
        await waiting
    finally:
        limit.reschedule(asyncio.get_running_loop().time() + seconds)


class ReadingTimeout(RuntimeError):
    """Retry a slow page without restarting capture."""


async def recognize(
    executable: Path,
    data: Path,
    frame: bytes,
    timeout: float | None = None,
    *,
    tsv: bool = False,
    enhanced: bool = False,
) -> str:
    """Return the text of the frame, or with tsv the position of every word as Tesseract TSV."""
    # Sparse text finds separate writings on a full screen. The variable replaces the
    # "tsv" config file, which is not installed.
    # It breaks the Korean rows in pieces, which a block of text does not.
    sparse = tsv and data.stem != "kor"
    layout = ["11" if sparse else "6", *(["-c", "tessedit_create_tsv=1"] if tsv else [])]
    if tsv and enhanced:
        frame = await asyncio.to_thread(prepare, frame)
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
            data.stem,  # The language, as Tesseract names it.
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
        text = output.decode().strip()
        return restore(text) if tsv and enhanced else text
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
                async with limited(self._timeout or TRANSLATE_TIMEOUT):
                    result = await self._translate(line)
            except asyncio.CancelledError:
                # Only this request ends. A line confirmed since then still has to run.
                continue
            except Exception as error:  # noqa: BLE001 - prevent background task leaks
                # Do not let a background task print an exception containing game text.
                if self._task and self._task.cancelling():
                    continue
                if not self._closed:
                    self._failed = type(error).__name__
                return
            else:
                # A provider may finish normally while handling cancellation.
                if self._task and self._task.cancelling():
                    continue
            finally:
                self._requested = ""
                if self._task and self._task.cancelling():
                    self._task.uncancel()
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
PAGE_CHARS = 3200
PAGE_WAIT = (
    4  # Seconds. Then an automatic reading shows the lines it has, and the others join them.
)
NUMBER = re.compile(r"(?<!\w)\d+(?:[.,]\d+)?(?!\w)")
Block = dict[str, Any]


def _numeric_key(text: str) -> tuple[str, ...]:
    return tuple(NUMBER.split(text))


def _numeric_template(text: str, result: str) -> tuple[str, ...] | None:
    """Return the template key when digits are unique, non-singular and preserved in order."""
    if not NUMBER.search(text):
        return None
    digits = NUMBER.findall(text)
    if len(set(digits)) == len(digits) and "1" not in digits and NUMBER.findall(result) == digits:
        return _numeric_key(text)
    return None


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
        together: bool = False,
        translate_page: Callable[[list[str]], Awaitable[dict[str, str] | None]] | None = None,
        workers: int = 1,
        page_from: int | None = None,
        page_text: int | None = None,
        page_chars: int = PAGE_CHARS,
    ) -> None:
        """Run up to workers requests at once, starting them at least interval seconds apart.

        With together, nothing is shown until the whole page is ready. A page request takes at
        least page_from texts, by default 4, none of them longer than page_text characters, and
        about page_chars in all.
        """
        self._translate = translate
        self._interval = interval
        self._timeout = timeout
        self._numbers = allow_numbers
        self._together = together
        self._translate_page = translate_page
        self._workers = workers
        self._page_from = page_from
        self._page_text = page_text or page_chars
        self._page_chars = page_chars
        self._batch_limit = MAX_BLOCKS
        self._singles: set[str] = set()
        self.memory: TranslationCache | None = None
        self._touched: dict[str, str] = {}
        self._retry: dict[str, float] = {}
        self._next = 0.0
        self._previous: set[str] = set()
        self._earlier: set[str] = set()  # The reading before, to tell what has left the screen.
        self._visible: list[Block] = []
        self._cache: dict[str, str] = {}
        self._numeric: dict[tuple[str, ...], str] = {}
        self._shown: dict[str, str] = {}
        # Only one-shot readings need an explicit second attempt. Automatic mode
        # gets a fresh observation after the retry delay.
        self._pending: dict[str, bool] = {}
        self._snapshot = False
        self._jobs: dict[asyncio.Task[None], list[str]] = {}
        self._ending: set[asyncio.Task[None]] = set()
        self._timer: asyncio.TimerHandle | None = None
        self._failed = ""
        self._closed = False
        self._page_texts: set[str] = set()  # What the page had when it opened.
        self._opened = 0.0  # When it did, in the time of the event loop.
        self.settled = False  # The last two readings found the same texts.
        self.fresh = False  # The last one found mostly texts that were not there before.
        self.news = False  # The last one found a text that is not confirmed yet.
        self._before: set[str] = set()  # The reading before the previous one.
        self.problem = ""  # Why a one-shot reading is incomplete. The session goes on.
        # Tells the texts whose translation depends on the scene, so another day it can be wrong.
        self.passing: Callable[[str], bool] = lambda _: False
        # Tells whether a page with all its translations must still wait for their corrections.
        self.held: Callable[[], bool] = lambda: False

    def _lookup(self, text: str) -> str:
        if text in self._shown:
            return self._shown[text]
        if text in self._cache:
            value = self._cache.pop(text)
            self._cache[text] = value
            if self._numbers and (key := _numeric_template(text, value)) is not None:
                self._numeric[key] = text
            return value
        if self._numbers and NUMBER.search(text):
            changed = NUMBER.findall(text)
            # Do not guess if the number could change grammatical agreement ("1")
            # or if the template's digits were reordered, localized or spelled out.
            if "1" not in changed:
                key = _numeric_key(text)
                original = self._numeric.get(key)
                if original is not None:
                    result = self._cache.get(original)
                    if result is not None:
                        values = iter(changed)
                        return NUMBER.sub(lambda _: next(values), result)
                    self._numeric.pop(key, None)
        return ""

    def feed(self, reading: list[Block], *, snapshot: bool = False) -> None:
        if self._closed or self._failed:
            return
        if snapshot:
            # A new command is an explicit retry, even during automatic back-off.
            self.problem = ""
            self._retry.clear()
        current = {row["text"] for row in reading}
        self.settled = snapshot or current == self._previous
        # Two readings confirm a text, also when the one between them missed it.
        confirmed = current if snapshot else current & (self._previous | self._before)
        self.fresh = 2 * len(confirmed) < len(current)
        self.news = confirmed != current
        self._before, self._previous = self._previous, current
        self._snapshot = snapshot
        self._visible = [row for row in reading if row["text"] in confirmed]
        # Screen-specific labels belong only to these rows. Never put them into
        # the model cache or reuse them on the next page (even for identical text).
        confirmed = {row["text"] for row in self._visible if "preset" not in row}
        if self.memory:
            new = confirmed - self._shown.keys()
            missing = new - self._cache.keys() - self._pending.keys()
            missing = {text for text in missing if not self.passing(text)}
            if missing:
                hits = self.memory.read(missing)
                for key, translation in hits.items():
                    self._remember(self._cache, key, translation)
            self._touched.update(
                {
                    key: self._cache[key]
                    for key in new
                    if key in self._cache and self._lasting(key, self._cache[key])
                }
            )
            # A slow uncached label can keep the queue busy across many cached pages.
            if len(self._touched) >= MAX_BLOCKS:
                self._flush()
        self._shown = {text: value for text in confirmed if (value := self._lookup(text))}
        # Preserve order for stable neighbours even as a changing HUD adds new work.
        if snapshot or 2 * len(confirmed & self._page_texts) < len(confirmed):
            self._page_texts = confirmed
            self._opened = asyncio.get_running_loop().time()
        remaining = confirmed - self._shown.keys()
        now = asyncio.get_running_loop().time()
        self._retry = {
            s: until for s, until in self._retry.items() if s in remaining and until > now
        }
        remaining = remaining - self._retry.keys()
        self._singles.intersection_update(remaining)
        self._pending = {s: retry for s, retry in self._pending.items() if s in remaining}
        for row in self._visible:
            if row["text"] in remaining:
                self._pending.setdefault(row["text"], snapshot)
        # Nobody will read these answers, and the new page needs their place in the queue. An
        # automatic reading can miss a line once, so there it must be gone from two of them.
        wanted = remaining if snapshot else remaining | current | self._earlier
        for task, job in list(self._jobs.items()):
            if wanted.isdisjoint(job):
                self._drop(task)
        self._earlier = current
        self._pump()

    def _drop(self, task: asyncio.Task[None]) -> None:
        self._jobs.pop(task, None)
        self._ending.add(task)
        task.add_done_callback(self._ending.discard)
        task.cancel()

    def _flush(self) -> None:
        if self.memory and self._touched:
            self.memory.save(self._touched)
            self._touched.clear()

    def _waiting_for_page(self) -> bool:
        if not self._together:
            return False
        # Only confirmed labels participate. A changing counter must not block a stable page.
        texts = [row["text"] for row in self._visible if "preset" not in row]
        # A line that comes later joins the page as soon as it is ready, without hiding the rest.
        missing = any(
            text not in self._shown and text not in self._retry and text in self._page_texts
            for text in texts
        )
        ready = self._shown or any("preset" in row for row in self._visible)
        if missing and ready and not self._snapshot:
            missing = asyncio.get_running_loop().time() - self._opened < PAGE_WAIT
        return missing or self.held()

    @property
    def waiting(self) -> bool:
        """Tell whether part of the page is ready, but the user does not see it yet."""
        return not self._failed and self._waiting_for_page()

    def outcome(self, raw: int, kept: int) -> Reading:
        """Count ready labels even between polls, without raising a pending provider error."""
        result = Reading(phase="empty", raw=raw, kept=kept, shown=0)
        if self._failed:
            result["phase"] = "failed"
        elif (
            self._shown or any("preset" in row for row in self._visible)
        ) and not self._waiting_for_page():
            result["phase"] = "ready"
            result["shown"] = sum(
                "preset" in row or row["text"] in self._shown for row in self._visible
            )
        elif self._visible:
            waiting = all(row["text"] in self._retry for row in self._visible)
            result["phase"] = "translating"
            if waiting:
                # Only automatic mode tries again without a new command.
                result["phase"] = "failed" if self._snapshot else "retry"
        elif kept:
            result["phase"] = "stabilizing"
        elif raw:
            result["phase"] = "filtered"
        return result

    @property
    def confirmed(self) -> list[str]:
        """The texts of the page that are no longer changing, in screen order."""
        return [row["text"] for row in self._visible]

    def known(self, text: str) -> str:
        """The translation already made in this session, if any."""
        return self._lookup(text)

    @property
    def partial(self) -> bool:
        return bool(self._retry)

    @property
    def items(self) -> list[Block]:
        if self._failed:
            raise CliError(self._failed)
        if self._waiting_for_page():
            return []
        return [
            {**row, "text": value}
            for row in self._visible
            if (value := row.get("preset") or self._shown.get(row["text"]))
        ]

    def revise(self, results: dict[str, str]) -> None:
        """Take the corrected version of translations already made in this session."""
        for text, result in results.items():
            if text in self._cache:
                self._publish(self._cache, text, result)
        self._flush()

    def _remember(self, cache: dict[str, str], text: str, result: str) -> None:
        # Drop a stale template on replacement as well as on eviction. A new
        # translation of the same source may no longer preserve its digits.
        remove = (
            text if text in cache else next(iter(cache)) if len(cache) >= MAX_BLOCKS * 4 else None
        )
        if remove is not None:
            cache.pop(remove)
            if cache is self._cache and self._numbers and NUMBER.search(remove):
                old_key = _numeric_key(remove)
                if self._numeric.get(old_key) == remove:
                    self._numeric.pop(old_key)
        cache[text] = result
        if (
            cache is self._cache
            and self._numbers
            and (key := _numeric_template(text, result)) is not None
        ):
            self._numeric[key] = text

    def _lasting(self, text: str, result: str) -> bool:
        """Tell whether a translation can stay on the disk, which never keeps the game's words."""
        return result != text and not self.passing(text)

    def _publish(self, cache: dict[str, str], text: str, result: str) -> None:
        self._remember(cache, text, result)
        if self.memory and cache is self._cache and self._lasting(text, result):
            self._touched[text] = result
            if len(self._touched) >= MAX_BLOCKS:
                self._flush()
        self._pending.pop(text, None)
        if any(row["text"] == text for row in self._visible):
            self._shown[text] = result

    def _pump(self) -> None:
        """Start as many requests as allowed. Every finished request calls it again."""
        if self._closed or self._failed:
            return
        loop = asyncio.get_running_loop()
        while self._pending and len(self._jobs) < self._workers:
            # Someone is waiting for a one-shot reading, and it cannot repeat by itself.
            delay = 0 if self._snapshot else self._next - loop.time()
            if delay > 0:
                if self._timer is None:
                    self._timer = loop.call_later(delay, self._resume)
                return
            job, together = self._job()
            if not job:
                break
            self._next = loop.time() + self._interval
            task = asyncio.create_task(self._page(job) if together else self._single(job[0]))
            self._jobs[task] = job
            task.add_done_callback(self._done)
        if not self._pending:
            self._flush()

    def _resume(self) -> None:
        self._timer = None
        self._pump()

    def _done(self, task: asyncio.Task[None]) -> None:
        if self._jobs.pop(task, None):
            self._pump()

    def _job(self) -> tuple[list[str], bool]:
        """Choose the next texts to send, and whether they travel in one page request."""
        busy = {text for job in self._jobs.values() for text in job}
        waiting = []
        for text in list(self._pending):
            if text in busy:
                continue
            if cached := self._lookup(text):
                self._pending.pop(text)
                self._shown[text] = cached
            else:
                waiting.append(text)
        if not waiting:
            return [], False
        # Even a couple of new lines on a cached page can otherwise cost two CLI launches.
        minimum = self._page_from or (2 if self._shown and len(self._visible) >= 4 else 4)
        page: list[str] = []
        if self._translate_page:
            # Bound both the output size and the time before the first labels appear.
            length = 0
            for text in waiting:
                if text in self._singles or len(text) > self._page_text:
                    continue
                length += len(text)
                if len(page) == self._batch_limit or (page and length > self._page_chars):
                    break
                page.append(text)
        has_page = len(page) >= minimum
        if self._workers > 1 and self._page_text < self._page_chars:
            # Start long unbatchable blocks before a page batch so they overlap with
            # short batches instead of forming a serial tail at the end.
            if has_page:
                long_waiting = [text for text in waiting if len(text) > self._page_text]
                if long_waiting and len(self._jobs) + 1 < self._workers:
                    return [max(long_waiting, key=len)], False
            if has_page:
                return page, True
            # Schedule longest pending single first (LPT) to minimize multi-slot makespan.
            return [max(waiting, key=len)], False
        if has_page:
            return page, True
        return waiting[:1], False

    async def _page(self, page: list[str]) -> None:
        cache = self._cache
        try:
            async with limited(self._timeout):
                results = await self._translate_page(page) if self._translate_page else None
        except (CliError, TranslationError) as error:
            if asyncio.current_task() in self._jobs:
                self._refused(error, page)
            return
        except Exception:  # noqa: BLE001 - never log a provider exception or retry the same batch
            if asyncio.current_task() in self._jobs:
                self._singles.update(page)
            return
        if asyncio.current_task() not in self._jobs:
            return  # The page was hidden while the answer arrived.
        if results == {} and len(page) > 24:
            # A large incomplete answer can be retried in smaller groups.
            self._batch_limit = 24
            return
        # Only retry this page’s missing labels, never discard valid groups.
        self._singles.update(set(page).difference(results or {}))
        for source, value in (results or {}).items():
            self._publish(cache, source, value)

    async def _single(self, text: str) -> None:
        cache = self._cache
        task = asyncio.current_task()
        try:
            async with limited(self._timeout):
                result = await self._translate(text)
        except (CliError, TranslationError) as error:
            if task in self._jobs:
                self._refused(error, [text])
        except Exception as error:  # noqa: BLE001 - prevent private text leaking from tasks
            if task not in self._jobs:
                return
            retry = self._pending.pop(text, False)
            if not self._on_screen([text]):
                return  # It left the screen. If it comes back, it is asked for again.
            if retry:
                self._pending[text] = False
                return
            reason = (
                "Request timed out (TimeoutError)."
                if isinstance(error, TimeoutError)
                else "Translation interrupted. Check the model and connection."
            )
            # A malformed answer on one label must not discard the rest of the menu.
            if self._snapshot or ((self._pending or self._shown) and len(self._retry) < 2):
                self._retry[text] = asyncio.get_running_loop().time() + 15
                if self._snapshot:
                    self.problem = reason
                return
            self._failed = reason
        else:
            if task in self._jobs:
                self._publish(cache, text, result)

    def _on_screen(self, texts: list[str]) -> bool:
        return any(row["text"] in texts for row in self._visible)

    def _refused(self, error: Exception, job: list[str]) -> None:
        """The assistant cannot work now, so the other requests would fail too."""
        if not self._on_screen(job):
            # Nobody waits for this answer. A lasting problem returns with the next request.
            for text in job:
                self._pending.pop(text, None)
            return
        if not self._snapshot and not isinstance(error, ServicePaused):
            self._failed = str(error)
            return
        # A pause has a message of its own, which counts the minutes.
        self.problem = "" if isinstance(error, ServicePaused) else str(error)
        until = asyncio.get_running_loop().time() + 15
        self._retry.update(dict.fromkeys(self._pending, until))
        self._pending.clear()

    def clear_cache(self) -> None:
        self._flush()
        self._cache = {}
        self._numeric = {}

    def pause(self) -> None:
        self._flush()
        self._previous.clear()
        self._before.clear()
        self._earlier.clear()
        self._singles.clear()
        self._page_texts = set()
        self._batch_limit = MAX_BLOCKS
        self._retry.clear()
        self._visible.clear()
        self._shown.clear()
        self._pending.clear()
        self.problem = ""
        if self._timer:
            self._timer.cancel()
            self._timer = None
        for task in list(self._jobs):
            self._drop(task)

    async def close(self) -> None:
        self._closed = True
        self.pause()
        await asyncio.gather(*self._ending, return_exceptions=True)
        self.clear_cache()
