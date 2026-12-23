"""One llama-server process per instance, reachable only through a private Unix socket."""

import asyncio
import json
import os
import re
import secrets
import sys
from asyncio.subprocess import DEVNULL, Process
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from .catalog import VISION_MODEL
from .providers import _encoded

LOAD_TIMEOUT = 120
HEALTH_TIMEOUT = 2
HEALTH_INTERVAL = 0.1
REASONING_MODELS = {"qwen3", "qwen3-1.7b", "qwen3-4b", "gemma4-e2b", VISION_MODEL}
TEXT_CONTEXT = 2048
# Parallel decoding on Apple Silicon. Keep the CPU-only Deck server to one slot.
HY_SLOTS = 4 if sys.platform == "darwin" else 1
GROUP_LINES = 16
GROUP_BYTES = 640
VISION_CONTEXT = 8192  # An image and the list of all the lines on screen.
HTTP_OK = (b"HTTP/1.0 200", b"HTTP/1.1 200")
# The kernel kills the server if the plugin dies without closing it. Linux only.
DIE_WITH_PARENT = ["/usr/bin/setpriv", "--pdeathsig", "KILL"]


Progress = Callable[[str], None]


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

    async def translate(
        self,
        text: str,
        language: str,
        glossary: dict[str, str] | None = None,
        progress: Progress | None = None,
    ) -> str:
        # Hy-MT3 often invents words on all-caps English UI labels. Keep short
        # acronyms, mixed case, placeholders and glossary-controlled spelling intact.
        if (
            self._model_id == "hy-mt3"
            and not glossary
            and text.isupper()
            and text.isascii()
            and all(c.isalpha() or c in " /-" for c in text)
            and any(len(word) >= 4 for word in text.split())
        ):
            text = " ".join(word if len(word) <= 3 else word.lower() for word in text.split())
            text = text[:1].upper() + text[1:]
            return (await self.generate(prompt(text, language, glossary))).upper()
        return await self.generate(prompt(text, language, glossary), progress=progress)

    async def translate_page(self, sources: list[str], language: str) -> dict[str, str]:
        """Run bounded, independently validated batches through the same local server."""
        # Keep consecutive rows together. Balance the last group to avoid a long serial tail.
        groups = min(HY_SLOTS, max(1, len(sources) // 4))

        async def batch(rows: list[str]) -> dict[str, str]:
            # Bound the context in bytes even when the OCR result is not ASCII.
            if len(rows) > GROUP_LINES or sum(len(s.encode()) for s in rows) > GROUP_BYTES:
                mid = len(rows) // 2
                if not mid:
                    return {}
                return await batch(rows[:mid]) | await batch(rows[mid:])
            if len(rows) < 2:
                return {}
            numbered = "\n".join(
                f"{i}. {s.capitalize() if s.isupper() and len(s) > 3 else s}"
                for i, s in enumerate(rows, 1)
            )
            try:
                reply = await self.generate(prompt(numbered, language, None))
            except (RuntimeError, OSError):
                return {}
            lines = reply.splitlines()
            if len(lines) != len(rows):
                return {}
            result = {}
            for i, (source, line) in enumerate(zip(rows, lines, strict=True), 1):
                prefix = f"{i}. "
                if not line.startswith(prefix):
                    return {}
                text = line[len(prefix) :].strip()
                if not text or re.findall(r"\d+", source) != re.findall(r"\d+", text):
                    continue
                result[source] = text.upper() if source.isupper() else text
            return result

        count = len(sources)
        replies = await asyncio.gather(
            *(
                batch(sources[i * count // groups : (i + 1) * count // groups])
                for i in range(groups)
            )
        )
        return {key: value for reply in replies for key, value in reply.items()}

    async def generate(
        self, instruction: str, image: bytes | None = None, *, progress: Progress | None = None
    ) -> str:
        """Return the whole answer. Meanwhile, progress receives the text written so far."""
        if not self._running():
            raise RuntimeError("Model not started")
        if image is not None and self._projector is None:
            raise ValueError("The model does not accept images")
        message = {"role": "user", "content": _content(instruction, image)}
        request: dict[str, Any] = {"messages": [message]}
        if self._model_id == "hy-mt3":
            # Use greedy decoding for repeatable menu translations across sessions.
            request["temperature"] = 0
            request["max_tokens"] = 1024
        if progress:
            request["stream"] = True
        payload = json.dumps(request).encode()
        try:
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
