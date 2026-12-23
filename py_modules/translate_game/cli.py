"""Text generation through an assistant CLI that the user installed and signed in to.

The assistant only answers: it gets no tools and starts in an empty folder.
"""

import asyncio
import getpass
import json
import os
import re
import signal
import sys
from asyncio.subprocess import PIPE, Process
from base64 import b64encode
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory

from .capture import finish_cleanup
from .providers import MAX_IMAGE, MAX_REPLY, MODEL_NAME, PNG_SIGNATURE
from .runtime import DIE_WITH_PARENT

PROGRAMS = {"codex": "codex", "claude-code": "claude"}
# Suggestions only. Any other valid name can be typed by hand.
MODELS = {
    "codex": ["gpt-6.3-astra", "gpt-6.2-sol"],
    "claude-code": ["haiku", "sonnet", "opus", "fable"],
}
EFFORTS = ("", "low", "medium", "high", "xhigh")
# Fixed, so that an inherited PATH cannot choose the program.
FOLDERS = (
    Path.home() / ".local/bin",
    Path("/opt/homebrew/bin"),
    Path("/usr/local/bin"),
    Path("/usr/bin"),
)

TIMEOUT = 180  # A high effort can reason for minutes before a short answer.
EXIT_TIMEOUT = 1.5
MAX_PROMPT = 256 * 1024
MAX_DIAGNOSTIC = 8 * 1024
READ_SIZE = 64 * 1024

CODEX_FLAGS = [
    *("--sandbox", "read-only", "--ephemeral", "--ignore-user-config", "--ignore-rules"),
    *("--no-subagents", "--skip-git-repo-check", "--color", "never"),
    # An unknown name here is an error: better no answer than an answer with a shell.
    *("--disable", "shell_tool", "--disable", "unified_exec"),
    *("-c", "features.hooks=false", "-c", "features.plugins=false", "-c", "features.apps=false"),
    *("-c", 'web_search="disabled"', "--disable", "view_image", "--disable", "image_generation"),
    *("-c", "project_doc_max_bytes=0"),
]
CLAUDE_FLAGS = [
    *("-p", "--restricted", "--safe-mode", "--tools", "", "--strict-mcp-config", "--no-chrome"),
    *("--disable-slash-commands", "--no-session-persistence"),
    # Stream input carries images. It requires stream output, which requires --verbose.
    *("--input-format", "stream-json", "--output-format", "stream-json", "--verbose"),
]


class CliError(RuntimeError):
    """Only locally defined messages are safe to show in the UI."""


def _failure(raw: bytes) -> CliError:
    lines = raw.strip().lower().split(b"\n")
    data = next((line for line in reversed(lines) if line.startswith(b"error:")), lines[-1])
    data = re.sub(rb"\b429\b", b"rate limit", data)
    data = re.sub(rb"\b401\b", b"unauthorized", data)
    for markers, message in (
        (
            (
                b"unknown configuration",
                b"unexpected argument",
                b"unknown option",
                b"unknown feature",
            ),
            "Unsupported CLI version. Update the program.",
        ),
        (
            (b"rate limit", b"usage limit", b"quota"),
            "Usage limit reached. Try again later.",
        ),
        (
            (b"login", b"log in", b"unauthorized", b"not authenticated"),
            "Sign in to the CLI from the terminal and try again.",
        ),
        (
            (
                b"model not found",
                b"unknown model",
                b"invalid model",
                b"model is not supported",
                b"model does not exist",
            ),
            "Check the model and your account permissions.",
        ),
    ):
        if any(marker in data for marker in markers):
            return CliError(message)
    return CliError("Request failed. Check your sign-in and connection.")


async def _diagnostic(stream: asyncio.StreamReader | None, tail: bytearray) -> None:
    # Drain continuously even for a verbose client. Never log the prompt or raw stderr.
    if stream is None:
        return
    while chunk := await stream.read(READ_SIZE):
        tail.extend(chunk)
        del tail[:-MAX_DIAGNOSTIC]


def _program(name: str) -> Path:
    for folder in FOLDERS:
        path = folder / name
        if path.is_file() and os.access(path, os.X_OK):
            return path
    raise CliError(f"Program {name} was not found. Install it and sign in")


def _env(folder: Path) -> dict[str, str]:
    """Nothing is inherited: no API keys, no loader libraries, no assistant options."""
    return {
        "PATH": os.pathsep.join([*map(str, FOLDERS), "/bin"]),
        # Both locate the existing sign-in, in the home folder or in the macOS keychain.
        "HOME": str(Path.home()),
        "USER": getpass.getuser(),
        "TMPDIR": str(folder),
        # Otherwise an @path inside the game text would attach that file to the request.
        "CLAUDE_CODE_DISABLE_ATTACHMENTS": "1",
    }


def _codex_command(model: str, effort: str, picture: Path | None) -> list[str]:
    command = ["exec", *CODEX_FLAGS]
    if effort:
        command += ["-c", f'model_reasoning_effort="{effort}"']
    if picture:
        # It accepts several files, so another option must follow it.
        command += ["-i", str(picture)]
    return [*command, "-m", model, "-"]


def _claude_command(model: str, effort: str) -> list[str]:
    command = [*CLAUDE_FLAGS, "--model", model]
    return [*command, "--effort", effort] if effort else command


def _claude_input(prompt: str, image: bytes | None) -> bytes:
    content: list[dict[str, object]] = [{"type": "text", "text": prompt}]
    if image is not None:
        data = b64encode(image).decode()
        source = {"type": "base64", "media_type": "image/png", "data": data}
        content.insert(0, {"type": "image", "source": source})
    message = {"type": "user", "message": {"role": "user", "content": content}}
    return json.dumps(message).encode() + b"\n"


def _claude_answer(reply: bytes) -> str:
    try:
        events = [json.loads(line) for line in reply.splitlines() if line.strip()]
        result = next(event for event in reversed(events) if event["type"] == "result")
        text, failed = result["result"], result["is_error"]
    except (ValueError, LookupError, TypeError, StopIteration):
        # The decoding error carries the reply, which is private game text.
        raise CliError("Unreadable assistant response") from None
    if failed and isinstance(text, str):
        raise _failure(text.encode())
    if failed or not isinstance(text, str):
        raise CliError("The assistant rejected the request")
    return text


def _signal_group(process: Process, number: signal.Signals) -> None:
    # macOS answers with a permission error when only zombies are left.
    with suppress(ProcessLookupError, PermissionError):
        os.killpg(process.pid, number)


async def _stop(process: Process) -> None:
    """End the whole group, because children can outlive the assistant."""
    _signal_group(process, signal.SIGTERM)
    try:
        # The assistant may be saving a renewed sign-in.
        with suppress(TimeoutError):
            await asyncio.wait_for(process.wait(), EXIT_TIMEOUT)
    finally:
        _signal_group(process, signal.SIGKILL)
    # Unread output can delay the exit notice, so discard it while waiting.
    with suppress(TimeoutError):
        await asyncio.wait_for(process.communicate(), EXIT_TIMEOUT)


async def _exchange(process: Process, payload: bytes) -> bytes:
    if process.stdin is None or process.stdout is None:
        raise CliError("No communication with the assistant")
    # The transport sends the bounded payload in the background, then closes the pipe.
    process.stdin.write(payload)
    process.stdin.close()
    reply = bytearray()
    while chunk := await process.stdout.read(READ_SIZE):
        reply += chunk
        if len(reply) > MAX_REPLY:
            raise CliError("The assistant response is too large")
    # wait() also waits for inherited pipe descriptors in helper processes.
    while process.returncode is None:
        await asyncio.sleep(0.02)
    return bytes(reply)


async def _run(command: list[str], payload: bytes, folder: Path) -> bytes:
    work = folder / "work"
    work.mkdir()
    async with asyncio.timeout(TIMEOUT):
        process = await asyncio.create_subprocess_exec(
            *(DIE_WITH_PARENT if sys.platform == "linux" else ()),
            *command,
            cwd=work,
            env=_env(folder),
            stdin=PIPE,
            stdout=PIPE,
            stderr=PIPE,
            start_new_session=True,
        )
        tail = bytearray()
        diagnostic = asyncio.create_task(_diagnostic(process.stderr, tail))

        async def cleanup() -> None:
            diagnostic.cancel()
            await asyncio.gather(diagnostic, return_exceptions=True)
            await _stop(process)

        try:
            reply = await _exchange(process, payload)
            if process.returncode:
                await asyncio.wait({diagnostic}, timeout=0.15)
                if Path(command[0]).name == "claude" and b'"is_error"' in reply:
                    _claude_answer(reply)
                raise _failure(bytes(tail))
            return reply
        finally:
            await finish_cleanup(cleanup())


class Cli:
    """Errors never carry the prompt or the assistant's own message."""

    def __init__(self, provider: str, effort: str = "") -> None:
        if provider not in PROGRAMS:
            raise ValueError("Unknown assistant")
        if effort not in EFFORTS:
            raise ValueError("Invalid reasoning level")
        self._provider = provider
        self._effort = effort

    def check_installed(self) -> None:
        _program(PROGRAMS[self._provider])

    async def models(self) -> list[str]:
        return MODELS[self._provider].copy()

    def accepts(self, model: object) -> bool:
        return isinstance(model, str) and MODEL_NAME.fullmatch(model) is not None

    async def generate(self, model: str, prompt: str, image: bytes | None = None) -> str:
        if not self.accepts(model):
            raise ValueError("Invalid model")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Missing text")
        if len(prompt) > MAX_PROMPT:
            raise ValueError("The text is too long")
        if image is not None and (
            not isinstance(image, bytes)
            or not image.startswith(PNG_SIGNATURE)
            or len(image) > MAX_IMAGE
        ):
            raise ValueError("Invalid image")
        try:
            # Only this user can enter the folder. A leftover file must not hide the answer.
            with TemporaryDirectory(ignore_cleanup_errors=True) as name:
                text = await self._ask(model, prompt, image, Path(name))
        except TimeoutError:
            raise CliError("Request timed out. Increase the timeout.") from None
        except OSError:
            # The original error can quote local paths.
            raise CliError("The assistant did not start or respond") from None
        if not text.strip():
            raise CliError("Empty assistant response")
        return text.strip()

    async def _ask(self, model: str, prompt: str, image: bytes | None, folder: Path) -> str:
        program = str(_program(PROGRAMS[self._provider]))
        if self._provider == "claude-code":
            command = [program, *_claude_command(model, self._effort)]
            return _claude_answer(await _run(command, _claude_input(prompt, image), folder))
        picture = None
        if image is not None:
            picture = folder / "screen.png"
            picture.write_bytes(image)
        command = [program, *_codex_command(model, self._effort, picture)]
        reply = await _run(command, prompt.encode(errors="replace"), folder)
        return reply.decode(errors="replace")
