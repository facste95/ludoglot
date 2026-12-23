"""One llama-server process per instance, reachable only through a private Unix socket."""

import asyncio
import json
import math
import os
import re
import secrets
import sys
from asyncio.subprocess import DEVNULL, Process
from collections.abc import Callable
from contextlib import suppress
from contextvars import ContextVar
from functools import cached_property
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from .catalog import VISION_MODEL
from .glossary import NUMBER_TOKEN, _has_letters, _trim_fragment, has_numbers, numbers_preserved
from .providers import _encoded

LOAD_TIMEOUT = 120
HEALTH_TIMEOUT = 2
HEALTH_INTERVAL = 0.1
REASONING_MODELS = {"qwen3", "qwen3-1.7b", "qwen3-4b", "gemma4-e2b", VISION_MODEL}
TEXT_CONTEXT = 2048
# Parallel decoding on Apple Silicon. Keep the CPU-only Deck server to one slot.
HY_SLOTS = 4 if sys.platform == "darwin" else 1
HY_REPEAT_PENALTY = 1.05
HY_RETRY_PENALTY = 1.15
GROUP_LINES = 16
GROUP_BYTES = 640
GROUP_TARGET = 140
GROUP_SPLIT_MIN = 6
VISION_CONTEXT = 8192  # An image and the list of all the lines on screen.
HTTP_OK = (b"HTTP/1.0 200", b"HTTP/1.1 200")
# The kernel kills the server if the plugin dies without closing it. Linux only.
DIE_WITH_PARENT = ["/usr/bin/setpriv", "--pdeathsig", "KILL"]

# Common game and hardware acronyms that should stay uppercase when normalizing all-caps menus.
# fmt: off
_ACRONYMS = frozenset({
    "AI", "AOE", "API", "AR", "ATK", "BGM", "CD", "CHA", "COOP", "CPU", "CRT", "DEF", "DEX",
    "DLC", "DLSS", "DOT", "DPI", "DPS", "DX", "EULA", "EXP", "FAQ", "FOV", "FPS", "FSR", "FXAA",
    "GB", "GG", "GHZ", "GP", "GPU", "GSYNC", "HBAO", "HDR", "HOT", "HP", "HUD", "HZ", "ID", "INT",
    "IP", "KB", "KHZ", "LAN", "LCD", "LED", "LUK", "LVL", "MAG", "MB", "MMO", "MOBA", "MP", "MS",
    "MSAA", "NAT", "NG", "NPC", "OK", "OLED", "OS", "PC", "PPI", "PVE", "PVP", "PX", "QTE", "RAM",
    "RES", "RGB", "RNG", "RPG", "RTS", "RTX", "SDK", "SDR", "SFX", "SMAA", "SP", "SPD", "SSAO",
    "SSD", "STR", "TAA", "TB", "TOS", "TPS", "TV", "UI", "URL", "USB", "UX", "VIT", "VO", "VPN",
    "VR", "VRAM", "VSYNC", "WAN", "WIS", "XESS", "XP",
})
# fmt: on
_ROMAN = frozenset({"II", "III", "IV", "VI", "VII", "VIII", "IX", "XI", "XII"})
_CAPS_WORD = re.compile(r"(?<![A-Z0-9])[A-Z]+(?:'[A-Z]+)?(?![A-Z0-9])")
_REPEAT_PENALTY: ContextVar[float] = ContextVar("hy_repeat_penalty", default=HY_REPEAT_PENALTY)
_THINK_TAG = re.compile(r"<think>.*?</think>\s*", re.DOTALL)
_REPLY_PREFIX = re.compile(
    r"^(?:translation|translated(?:\s+text|\s+result)?|result|traduzione)\s*[:：]\s*",
    re.IGNORECASE,
)
_NOTE_LINE = re.compile(r"^\(?note|^\(?nota|^\(?explanation|^\(?translator'?s note", re.IGNORECASE)
_PROMPT_ECHO = (
    "translate the following text into",
    "note that you should only output",
    "reference the following translations:",
)
_REPEAT_CHAR = re.compile(r"(.)\1{9,}")
_REPEAT_WORD = re.compile(r"\b(\w{2,})(?:\s+\1){3,}\b", re.IGNORECASE)
_REPEAT_PHRASE = re.compile(r"(\b\w+(?:\s+\w+){1,5}\b)(?:[\s,;]+\1){2,}", re.IGNORECASE)
_QUOTE_PAIRS = (('"', '"'), ("“", "”"), ("«", "»"))


Progress = Callable[[str], None]


def _normalize_caps(text: str) -> tuple[str, bool]:
    """Turn all-caps English UI labels into sentence case while keeping acronyms intact."""
    if not text.isupper() or not text.isascii():
        return text, False
    changed = False

    def convert(match: re.Match[str]) -> str:
        nonlocal changed
        word = match.group()
        if word == "I":
            return word
        if word.startswith("I'"):
            changed = True
            return "I" + word[1:].lower()
        if word in _ACRONYMS or (word in _ROMAN and match.start() > 0):
            return word
        if 2 <= len(word) <= 4 and word.isalpha() and not any(c in "AEIOUY" for c in word):
            return word
        changed = True
        return word.lower()

    lowered = _CAPS_WORD.sub(convert, text)
    if not changed:
        return text, False
    # Restore sentence-initial capitalization and capitalize after sentence terminators.
    result = re.sub(
        r"(^|[.!?]\s+)([a-z])",
        lambda m: m.group(1) + m.group(2).upper(),
        lowered,
    )
    return result, True


def _clean_reply(source: str, reply: str) -> str:
    """Strip common small-model wrappers without altering genuine translated content."""
    text = _THINK_TAG.sub("", reply).strip()
    if "\n" not in source and "\n" in text:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if len(lines) >= 2 and _NOTE_LINE.match(lines[1]):
            text = lines[0]
    match = _REPLY_PREFIX.match(text)
    if match and not source.lower().startswith(match.group(0).strip().lower()):
        stripped = text[match.end() :].strip()
        if stripped:
            text = stripped
    for left, right in _QUOTE_PAIRS:
        if (
            len(text) >= 2
            and text.startswith(left)
            and text.endswith(right)
            and left not in source
            and right not in source
            and left not in text[1:-1]
            and right not in text[1:-1]
        ):
            unwrapped = text[1:-1].strip()
            if unwrapped:
                text = unwrapped
                break
    return text


def is_degenerate(source: str, reply: str) -> bool:
    """Detect prompt leakage, repetition loops or runaway hallucinated explanations."""
    if not reply or not reply.strip():
        return True
    lowered = reply.lower()
    if any(marker in lowered for marker in _PROMPT_ECHO):
        return True
    if len(reply) > max(140, len(source) * 5):
        return True
    if _REPEAT_CHAR.search(reply) and not _REPEAT_CHAR.search(source):
        return True
    if _REPEAT_WORD.search(reply) and not _REPEAT_WORD.search(source):
        return True
    return bool(_REPEAT_PHRASE.search(reply) and not _REPEAT_PHRASE.search(source))


def prompt(text: str, language: str, glossary: dict[str, str] | None) -> str:
    hints = ""
    if glossary:
        terms = "".join(f"{term} translates to {value}\n" for term, value in glossary.items())
        hints = f"Reference the following translations:\n{terms}\n"
    return (
        f"{hints}Translate the following text into {language}. Note that you should only output "
        f"the translated result without any additional explanation:\n\n{text}"
    )


def _content(instruction: str, image: bytes | None) -> str | list[dict[str, Any]]:
    if image is None:
        return instruction
    url = f"data:image/png;base64,{_encoded(image)}"
    return [
        {"type": "image_url", "image_url": {"url": url}},
        {"type": "text", "text": instruction},
    ]


def _answer(body: bytes) -> str:
    try:
        choice = json.loads(body)["choices"][0]
        content = choice["message"]["content"]
        if choice.get("finish_reason") not in (None, "stop"):
            raise RuntimeError("Incomplete model response")
    except (ValueError, LookupError, TypeError):
        # The decoding error carries the reply, which is private game text.
        raise RuntimeError("Unreadable model response") from None
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("Empty model response")
    return content.strip()


def _delta(line: bytes) -> tuple[str, str | None]:
    """Text and end reason of one streamed event."""
    try:
        choices = json.loads(line)["choices"]
        if not choices:
            return "", None
        text = choices[0].get("delta", {}).get("content")
        return text if isinstance(text, str) else "", choices[0].get("finish_reason")
    except (ValueError, LookupError, TypeError, AttributeError):
        raise RuntimeError("Unreadable model response") from None


def _plan_chunks(sources: list[str], slots: int, busy: int = 0) -> list[list[str]]:
    """Pack short lines into byte-balanced, slot-aligned chunks while keeping per-chunk order."""
    unique = list(dict.fromkeys(sources))
    eligible = [
        (idx, text, len(text.encode()))
        for idx, text in enumerate(unique)
        if len(text.encode()) <= GROUP_BYTES
    ]
    n = len(eligible)
    if n < 2:
        return []
    total_bytes = sum(size for _, _, size in eligible)
    min_chunks = max(math.ceil(n / GROUP_LINES), math.ceil(total_bytes / GROUP_BYTES))
    if slots <= 1:
        k = min(n // 2, min_chunks)
    else:
        active = min(max(0, busy), max(0, slots - 1))
        waves = max(1, math.ceil((active + min_chunks) / slots))
        free = waves * slots - active
        if active > 0 and free > 0 and total_bytes / free > GROUP_TARGET:
            waves += 1
        k = min(n // 2, max(min_chunks, waves * slots - active))
    bins: list[list[tuple[int, str, int]]] = [[] for _ in range(k)]
    loads = [0] * k
    # Longest-first packing minimizes max chunk byte size across parallel slots.
    for item in sorted(eligible, key=lambda entry: entry[2], reverse=True):
        size = item[2]
        candidates = [
            i
            for i in range(len(bins))
            if len(bins[i]) < GROUP_LINES and loads[i] + size <= GROUP_BYTES
        ]
        if candidates:
            target = min(candidates, key=lambda i: (loads[i], len(bins[i])))
            bins[target].append(item)
            loads[target] += size
        else:
            bins.append([item])
            loads.append(size)
    # Ensure every chunk has at least 2 rows; borrow from a larger chunk if possible.
    for bucket in bins:
        if len(bucket) != 1:
            continue
        bucket_bytes = bucket[0][2]
        for donor in sorted(bins, key=len, reverse=True):
            if len(donor) < 3:
                break
            candidate = min(donor, key=lambda entry: entry[2])
            if bucket_bytes + candidate[2] <= GROUP_BYTES:
                donor.remove(candidate)
                bucket.append(candidate)
                break
    chunks = [
        [text for _, text, _ in sorted(bucket, key=lambda entry: entry[0])]
        for bucket in bins
        if len(bucket) >= 2
    ]
    # Dispatch heaviest chunks first so no long chunk creates a serial tail.
    chunks.sort(key=lambda rows: sum(len(s.encode()) for s in rows), reverse=True)
    return chunks


class LocalRuntime:
    """Closing is final: use a new instance to load a model again."""

    def __init__(
        self, server: Path, model: Path, model_id: str, projector: Path | None = None
    ) -> None:
        self._server = server.absolute()
        self._model = model.absolute()
        self._model_id = model_id
        self._projector = projector.absolute() if projector else None
        self._key = secrets.token_urlsafe(32)
        self._process: Process | None = None
        self._private: TemporaryDirectory[str] | None = None
        self._socket = Path()
        self._closed = False
        self._lock = asyncio.Lock()
        self._inflight = 0

    async def start(self) -> None:
        async with self._lock:
            if self._closed:
                raise RuntimeError("The model is already closed")
            if self._running():
                return
            try:
                async with asyncio.timeout(LOAD_TIMEOUT):
                    await self._load()
            except (OSError, TimeoutError) as exc:
                raise RuntimeError("Could not start the model") from exc

    @cached_property
    def _slots(self) -> asyncio.Semaphore:
        # Page chunks, individual translations and retries share one llama-server.
        return asyncio.Semaphore(HY_SLOTS if self._model_id == "hy-mt3" else 1)

    async def _translate_locked_numbers(self, text: str, language: str, *, uppercase: bool) -> str:
        """Fallback when Hy-MT3 corrupts digits or signs: lock numeric tokens locally."""
        raw_parts: list[tuple[bool, str]] = []
        start = 0
        for match in NUMBER_TOKEN.finditer(text):
            raw_parts.append((False, text[start : match.start()]))
            raw_parts.append((True, match.group()))
            start = match.end()
        raw_parts.append((False, text[start:]))

        unique: dict[str, tuple[str, str]] = {}
        for is_num, chunk in raw_parts:
            if not is_num and _has_letters(chunk):
                stripped = chunk.strip()
                if stripped not in unique:
                    prepared, _ = _normalize_caps(stripped)
                    unique[stripped] = (prepared, prompt(prepared, language, None))

        async def translate_fragment(
            stripped: str, prepared: str, instruction: str
        ) -> tuple[str, str]:
            raw = await self.generate(instruction)
            cleaned = _trim_fragment(prepared, _clean_reply(prepared, raw))
            if is_degenerate(prepared, cleaned):
                raise RuntimeError("Unreliable model response")
            return stripped, (cleaned.upper() if uppercase else cleaned)

        tasks = [
            asyncio.create_task(translate_fragment(stripped, prepared, instruction))
            for stripped, (prepared, instruction) in unique.items()
        ]
        try:
            translated = dict(await asyncio.gather(*tasks))
        except BaseException:
            # gather propagates the first failure while siblings still occupy model slots.
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            raise

        parts: list[str] = []
        for is_num, chunk in raw_parts:
            if is_num or not _has_letters(chunk):
                parts.append(chunk)
            else:
                lead = chunk[: len(chunk) - len(chunk.lstrip())]
                tail = chunk[len(chunk.rstrip()) :]
                parts.append(lead + translated[chunk.strip()] + tail)
        return "".join(parts)

    async def translate(
        self,
        text: str,
        language: str,
        glossary: dict[str, str] | None = None,
        progress: Progress | None = None,
        before: list[tuple[str, str]] | None = None,
    ) -> str:
        """With before, Hy-MT3 continues a dialogue: the last lines and their translations."""
        turns = [(prompt(line, language, None), value) for line, value in before or []]
        self._inflight += 1
        try:
            if self._model_id != "hy-mt3":
                raw = await self.generate(prompt(text, language, glossary), progress=progress)
                return _clean_reply(text, raw)
            # Hy-MT3 often invents words on all-caps English UI labels. Keep acronyms,
            # mixed case and glossary-controlled spelling intact.
            prepared, was_caps = _normalize_caps(text) if not glossary else (text, False)
            # Do not stream early when casing will change or numbers may require repair.
            stream = progress if not was_caps and not has_numbers(prepared) else None
            raw = await self.generate(
                prompt(prepared, language, glossary), progress=stream, turns=turns
            )
            reply = _clean_reply(prepared, raw)
            if was_caps:
                reply = reply.upper()
            if is_degenerate(text, reply):
                token = _REPEAT_PENALTY.set(HY_RETRY_PENALTY)
                try:
                    raw = await self.generate(prompt(prepared, language, glossary))
                finally:
                    _REPEAT_PENALTY.reset(token)
                reply = _clean_reply(prepared, raw)
                if was_caps:
                    reply = reply.upper()
                if is_degenerate(text, reply):
                    raise RuntimeError("Unreliable model response")
            if not glossary and has_numbers(text) and not numbers_preserved(text, reply):
                repaired = await self._translate_locked_numbers(text, language, uppercase=was_caps)
                if not numbers_preserved(text, repaired):
                    raise RuntimeError("Translation changed a numeric value")
                return repaired
            return reply
        finally:
            self._inflight -= 1

    async def translate_page(self, sources: list[str], language: str) -> dict[str, str]:
        """Run bounded, independently validated batches through the same local server."""
        slots = max(1, HY_SLOTS)
        chunks = _plan_chunks(sources, slots, busy=self._inflight)
        if not chunks:
            return {}

        async def batch(rows: list[str], *, allow_split: bool = True) -> dict[str, str]:
            if len(rows) < 2:
                return {}
            prepared = [_normalize_caps(" ".join(s.split())) for s in rows]
            numbered = "\n".join(f"{i}. {text}" for i, (text, _) in enumerate(prepared, 1))
            try:
                reply = await self.generate(prompt(numbered, language, None))
            except (RuntimeError, OSError):
                return {}
            lines = [line.strip() for line in reply.splitlines() if line.strip()]
            if len(lines) != len(rows):
                if allow_split and len(rows) >= GROUP_SPLIT_MIN:
                    mid = len(rows) // 2
                    left, right = await asyncio.gather(
                        batch(rows[:mid], allow_split=False),
                        batch(rows[mid:], allow_split=False),
                    )
                    return left | right
                return {}
            result = {}
            for i, (source, (norm, was_caps), line) in enumerate(
                zip(rows, prepared, lines, strict=True), 1
            ):
                match = re.match(rf"^{i}[.．、)]\s*(.+)$", line)
                if match is None:
                    if allow_split and len(rows) >= GROUP_SPLIT_MIN:
                        mid = len(rows) // 2
                        left, right = await asyncio.gather(
                            batch(rows[:mid], allow_split=False),
                            batch(rows[mid:], allow_split=False),
                        )
                        return left | right
                    return {}
                text = _clean_reply(norm, match.group(1).strip())
                if not text or not numbers_preserved(source, text) or is_degenerate(source, text):
                    continue
                result[source] = text.upper() if was_caps else text
            return result

        replies = await asyncio.gather(*(batch(chunk) for chunk in chunks))
        return {key: value for reply in replies for key, value in reply.items()}

    async def generate(
        self,
        instruction: str,
        image: bytes | None = None,
        *,
        progress: Progress | None = None,
        turns: list[tuple[str, str]] | None = None,
    ) -> str:
        """Return the whole answer. Meanwhile, progress receives the text written so far.

        Turns are earlier requests of the same conversation, each with its answer.
        """
        if not self._running():
            raise RuntimeError("Model not started")
        if image is not None and self._projector is None:
            raise ValueError("The model does not accept images")
        messages: list[dict[str, Any]] = []
        for asked, answered in turns or []:
            messages.append({"role": "user", "content": asked})
            messages.append({"role": "assistant", "content": answered})
        messages.append({"role": "user", "content": _content(instruction, image)})
        request: dict[str, Any] = {"messages": messages}
        if self._model_id == "hy-mt3":
            # Use greedy decoding with Tencent's recommended repetition penalty for repeatable menus.
            source_len = len(instruction.rpartition("\n\n")[2])
            request["temperature"] = 0
            request["repeat_penalty"] = _REPEAT_PENALTY.get()
            request["max_tokens"] = min(1024, max(64, source_len * 3 + 48))
        if progress:
            request["stream"] = True
        payload = json.dumps(request).encode()
        try:
            async with self._slots:
                body = await self._request("POST", "/v1/chat/completions", payload, progress)
        except OSError as exc:
            raise RuntimeError("Model unreachable") from exc
        return _answer(body)

    async def close(self) -> None:
        self._closed = True
        await self._stop()  # Interrupts a load that still holds the lock.
        async with self._lock:
            await self._stop()

    def _running(self) -> bool:
        return self._process is not None and self._process.returncode is None

    async def _load(self) -> None:
        await self._stop()  # A crashed server leaves its folder behind.
        # Only this user can enter the folder, so no other account can reach the socket.
        self._private = TemporaryDirectory()
        folder = Path(self._private.name)
        self._socket = folder / "llama.sock"
        key_file = folder / "key"
        try:
            key_file.touch(mode=0o600)
            key_file.write_text(self._key)
            self._process = await asyncio.create_subprocess_exec(
                *self._command(key_file),
                # No inherited loader libraries or LLAMA_ARG_* options, and an empty
                # config folder: the user's llama config could enable remote access.
                env={"PATH": os.defpath, "XDG_CONFIG_HOME": str(folder)},
                stdin=DEVNULL,
                stdout=DEVNULL,
                stderr=DEVNULL,
            )
            await self._wait_healthy()
            key_file.unlink()  # The server reads it only once, at startup.
        except BaseException:
            await self._stop()
            raise

    def _command(self, key_file: Path) -> list[str]:
        command = DIE_WITH_PARENT.copy() if sys.platform == "linux" else []
        command += [str(self._server), "-m", str(self._model)]
        command += ["--host", str(self._socket), "--api-key-file", str(key_file)]
        command += ["--offline", "--no-ui", "--no-slots", "--log-disable"]
        context = VISION_CONTEXT if self._projector else TEXT_CONTEXT
        slots = HY_SLOTS if self._model_id == "hy-mt3" else 1
        command += ["-c", str(context * slots), "-np", str(slots), "-t", "3", "--cache-ram", "0"]
        if self._projector:
            command += ["--mmproj", str(self._projector)]
        if self._model_id in REASONING_MODELS:
            command += ["--reasoning", "off"]
        return command

    async def _wait_healthy(self) -> None:
        while not self._closed and self._running():
            # A missing socket and 503 replies are normal while the model loads.
            with suppress(OSError, RuntimeError):
                async with asyncio.timeout(HEALTH_TIMEOUT):
                    await self._request("GET", "/health")
                if self._running():
                    return
            await asyncio.sleep(HEALTH_INTERVAL)
        raise RuntimeError("Model loading interrupted")

    async def _request(
        self, method: str, path: str, payload: bytes = b"", progress: Progress | None = None
    ) -> bytes:
        # HTTP/1.0 rules out chunked replies and ends each one by closing the connection.
        # A plain socket also ignores proxies and lets cancellation stop the generation.
        head = (
            f"{method} {path} HTTP/1.0\r\nHost: localhost\r\n"
            f"Authorization: Bearer {self._key}\r\nContent-Type: application/json\r\n"
            f"Content-Length: {len(payload)}\r\n\r\n"
        )
        reader, writer = await asyncio.open_unix_connection(self._socket)
        try:
            writer.write(head.encode() + payload)
            await writer.drain()
            reply = await (self._streamed(reader, progress) if progress else reader.read())
        finally:
            writer.close()
        headers, _, body = reply.partition(b"\r\n\r\n")
        if not headers.startswith(HTTP_OK):
            raise RuntimeError("The model rejected the request")
        return body

    @staticmethod
    async def _streamed(reader: asyncio.StreamReader, progress: Progress) -> bytes:
        """Report the growing text, then return the same kind of reply as a plain request."""
        reply = bytearray()
        text = ""
        reason = None
        async for line in reader:
            if not line.startswith(b"data: "):
                if not text:
                    reply += line  # Headers, or a server that does not stream.
                continue
            if line.strip() == b"data: [DONE]":
                break
            written, ended = _delta(line[6:])
            reason = ended or reason
            if written:
                text += written
                progress(text.strip())
        if not text:
            return bytes(reply)
        choice = {"message": {"content": text}, "finish_reason": reason or "interrupted"}
        return b"HTTP/1.1 200\r\n\r\n" + json.dumps({"choices": [choice]}).encode()

    async def _stop(self) -> None:
        if self._process is not None:
            # The server keeps no state on disk, so it needs no time to shut down cleanly.
            with suppress(ProcessLookupError):
                self._process.kill()
            await self._process.wait()
        if self._private is not None:
            self._private.cleanup()
