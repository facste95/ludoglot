"""One private llama-server process per instance, reachable only on loopback."""

import asyncio
import json
import os
import secrets
import socket
from asyncio.subprocess import DEVNULL, Process
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory

HOST = "127.0.0.1"
LOAD_TIMEOUT = 120
HEALTH_TIMEOUT = 2
HEALTH_INTERVAL = 0.1
REASONING_MODELS = {"qwen3", "gemma4-e2b"}
HTTP_OK = (b"HTTP/1.0 200", b"HTTP/1.1 200")


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        port: int = probe.getsockname()[1]
        return port


def _prompt(text: str, language: str, glossary: dict[str, str] | None) -> str:
    hints = ""
    if glossary:
        terms = "".join(f"{term} translates to {value}\n" for term, value in glossary.items())
        hints = f"Reference the following translations:\n{terms}"
    return (
        f"{hints}Translate the following text into {language}. Note that you should only output "
        f"the translated result without any additional explanation:\n\n{text}"
    )


def _answer(body: bytes) -> str:
    try:
        content = json.loads(body)["choices"][0]["message"]["content"]
    except (ValueError, LookupError, TypeError):
        # The decoding error carries the reply, which is private game text.
        raise RuntimeError("Risposta del modello illeggibile") from None
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("Risposta del modello vuota")
    return content.strip()


class LocalRuntime:
    """Closing is final: use a new instance to load a model again."""

    def __init__(self, server: Path, model: Path, model_id: str) -> None:
        self._server = server.absolute()
        self._model = model.absolute()
        self._model_id = model_id
        self._key = secrets.token_urlsafe(32)
        self._port = 0
        self._process: Process | None = None
        self._closed = False
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        async with self._lock:
            if self._closed:
                raise RuntimeError("Modello già chiuso")
            if self._running():
                return
            try:
                async with asyncio.timeout(LOAD_TIMEOUT):
                    await self._load()
            except (OSError, TimeoutError) as exc:
                raise RuntimeError("Avvio del modello non riuscito") from exc

    async def translate(
        self, text: str, language: str, glossary: dict[str, str] | None = None
    ) -> str:
        # Never send text to a port that another program may have taken over.
        if not self._running():
            raise RuntimeError("Modello non avviato")
        message = {"role": "user", "content": _prompt(text, language, glossary)}
        payload = json.dumps({"messages": [message]}).encode()
        try:
            body = await self._request("POST", "/v1/chat/completions", payload)
        except OSError as exc:
            raise RuntimeError("Modello non raggiungibile") from exc
        return _answer(body)

    async def close(self) -> None:
        self._closed = True
        await self._stop()  # Interrupts a load that still holds the lock.
        async with self._lock:
            await self._stop()

    def _running(self) -> bool:
        return self._process is not None and self._process.returncode is None

    async def _load(self) -> None:
        self._port = _free_port()
        with TemporaryDirectory() as private:
            key_file = Path(private, "key")
            key_file.touch(mode=0o600)
            key_file.write_text(self._key)
            try:
                self._process = await asyncio.create_subprocess_exec(
                    *self._command(key_file),
                    # No inherited loader libraries or LLAMA_ARG_* options, and an empty
                    # config folder: the user's llama config could enable remote access.
                    env={"PATH": os.defpath, "XDG_CONFIG_HOME": private},
                    stdin=DEVNULL,
                    stdout=DEVNULL,
                    stderr=DEVNULL,
                )
                await self._wait_healthy()
            except BaseException:
                await self._stop()
                raise

    def _command(self, key_file: Path) -> list[str]:
        command = [str(self._server), "-m", str(self._model)]
        command += ["--host", HOST, "--port", str(self._port), "--api-key-file", str(key_file)]
        command += ["--offline", "--no-ui", "--no-slots", "--log-disable"]
        command += ["-c", "2048", "-np", "1", "-t", "3", "--cache-ram", "0"]
        if self._model_id in REASONING_MODELS:
            command += ["--reasoning", "off"]
        return command

    async def _wait_healthy(self) -> None:
        while not self._closed and self._running():
            # Refused connections and 503 replies are normal while the model loads.
            with suppress(OSError, RuntimeError):
                async with asyncio.timeout(HEALTH_TIMEOUT):
                    await self._request("GET", "/health")
                if self._running():
                    return
            await asyncio.sleep(HEALTH_INTERVAL)
        raise RuntimeError("Caricamento del modello interrotto")

    async def _request(self, method: str, path: str, payload: bytes = b"") -> bytes:
        # HTTP/1.0 rules out chunked replies and ends each one by closing the connection.
        # A plain socket also ignores proxies and lets cancellation stop the generation.
        head = (
            f"{method} {path} HTTP/1.0\r\nHost: {HOST}:{self._port}\r\n"
            f"Authorization: Bearer {self._key}\r\nContent-Type: application/json\r\n"
            f"Content-Length: {len(payload)}\r\n\r\n"
        )
        reader, writer = await asyncio.open_connection(HOST, self._port)
        try:
            writer.write(head.encode() + payload)
            await writer.drain()
            reply = await reader.read()
        finally:
            writer.close()
        headers, _, body = reply.partition(b"\r\n\r\n")
        if not headers.startswith(HTTP_OK):
            raise RuntimeError("Richiesta rifiutata dal modello")
        return body

    async def _stop(self) -> None:
        if self._process is None:
            return
        # The server keeps nothing on disk, so it needs no time to shut down cleanly.
        with suppress(ProcessLookupError):
            self._process.kill()
        await self._process.wait()
