"""Text generation on a provider chosen by the user. Nothing here retries or falls back."""

import asyncio
import json
import re
import socket
import ssl
from base64 import b64encode
from collections.abc import Awaitable, Callable
from contextlib import suppress
from functools import partial
from http import HTTPStatus
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from ipaddress import IPv4Network, IPv6Network, ip_address, ip_network
from threading import Event
from typing import Any
from urllib.parse import quote, urlsplit


class TranslationError(RuntimeError):
    """A safe message for the UI. Do not retry a rejected batch as individual requests."""


ROOTS = {
    "google": "https://translation.googleapis.com/language/translate/v2",
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
    "claude": "https://api.anthropic.com/v1",
    "openai": "https://api.openai.com/v1",
}
COMPATIBLE = "compatible"
CLAUDE_VERSION = "2026-10-21"
# Required by Claude. It also covers the reasoning that precedes a short answer.
CLAUDE_MAX_TOKENS = 8192
# Both listings are paginated, with small default pages.
MODELS_QUERY = {"gemini": "?pageSize=1000", "claude": "?limit=1000"}
# Any other reason means a refused or truncated answer. Some compatible servers send none.
COMPLETE = (None, "STOP", "end_turn", "stop")

CONNECT_TIMEOUT = 10
REPLY_TIMEOUT = 60  # A server on the local network may have to load the model first.
MAX_TIMEOUT = 180
MAX_REPLY = 4 * 1024 * 1024
MAX_IMAGE = 4 * 1024 * 1024
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

VISIBLE_ASCII = re.compile(r"[!-~]+")
# Every segment starts with a letter, a digit or @, which rules out dot segments.
MODEL_NAME = re.compile(r"[A-Za-z0-9@][\w.:@+-]{0,199}", re.ASCII)
MODEL_PATH = re.compile(rf"{MODEL_NAME.pattern}(/{MODEL_NAME.pattern}){{0,4}}", re.ASCII)
BASE_PATH = re.compile(r"(/[A-Za-z0-9_-][\w.-]*)*/v1", re.ASCII)

Networks = tuple[IPv4Network | IPv6Network, ...]
PRIVATE: Networks = tuple(
    ip_network(block)
    for block in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "fc00::/7", "::1")
)
# Link-local addresses host cloud metadata. IPv4-mapped ones could disguise them.
FORBIDDEN: Networks = tuple(
    ip_network(block)
    for block in (
        "169.254.0.0/16",
        "fe80::/10",
        "::ffff:0:0/96",
        "::a9fe:0/112",
        "64:ff9b::a9fe:0/112",
        "fd00:ec2::254/128",
    )
)

Request = Callable[[str, dict[str, str], dict[str, Any] | None], Awaitable[dict[str, Any]]]


class _Exchange:
    """One blocking HTTP exchange that another thread can abort.

    http.client follows no redirects and ignores proxy settings.
    """

    def __init__(self, timeout: float) -> None:
        self._timeout = timeout
        self._aborted = Event()
        self._socket: socket.socket | None = None

    def abort(self) -> None:
        self._aborted.set()
        if self._socket is not None:
            # SSLSocket.shutdown would drop encryption before closing the channel, so a
            # concurrent write could leave in clear text. The base method does not.
            with suppress(OSError):
                socket.socket.shutdown(self._socket, socket.SHUT_RDWR)

    def send(self, url: str, headers: dict[str, str], payload: bytes | None) -> bytes:
        self._check()
        parts = urlsplit(url)
        host = parts.hostname or ""
        connection = (
            HTTPSConnection(
                host,
                parts.port or 443,
                timeout=CONNECT_TIMEOUT,
                context=ssl.create_default_context(),
            )
            if parts.scheme == "https"
            else HTTPConnection(host, parts.port or 80, timeout=CONNECT_TIMEOUT)
        )
        try:
            connection.connect()
            self._socket = connection.sock
            # An abort from here on finds the socket. An earlier one is caught by the check.
            self._check()
            # Check the connected address before sending even the HTTP headers.
            peer = connection.sock.getpeername()[0]
            if _inside(peer, FORBIDDEN) or (parts.scheme == "http" and not _inside(peer, PRIVATE)):
                raise ValueError("Provider address not allowed")
            connection.sock.settimeout(self._timeout)
            target = f"{parts.path}?{parts.query}" if parts.query else parts.path
            connection.request("GET" if payload is None else "POST", target, payload, headers)
            response = connection.getresponse()
            if response.status != HTTPStatus.OK:
                raise RuntimeError(f"The provider rejected the request (HTTP {response.status})")
            reply = response.read(MAX_REPLY + 1)
        finally:
            connection.close()
        if len(reply) > MAX_REPLY:
            raise RuntimeError("The provider response is too large")
        return reply

    def _check(self) -> None:
        if self._aborted.is_set():
            raise InterruptedError("Request canceled")


async def _request(
    url: str, headers: dict[str, str], body: dict[str, Any] | None, *, timeout: float
) -> Any:
    payload = None
    if body is not None:
        payload = json.dumps(body).encode()
        headers = {**headers, "Content-Type": "application/json"}
    exchange = _Exchange(timeout)
    try:
        # Socket timeouts restart at every read. This one bounds the whole exchange.
        async with asyncio.timeout(timeout):
            reply = await asyncio.to_thread(exchange.send, url, headers, payload)
    finally:
        exchange.abort()
    return json.loads(reply)


def _inside(host: str, networks: Networks) -> bool:
    try:
        address = ip_address(host)
    except ValueError:
        return False
    return any(address in network for network in networks)


def _compatible_root(base: str, token: str) -> str:
    if not VISIBLE_ASCII.fullmatch(base) or set("?#@\\%") & set(base):
        raise ValueError("Invalid provider address")
    try:
        parts = urlsplit(base)
        host = parts.hostname
        _ = parts.port  # Reading it validates the range.
    except ValueError:
        raise ValueError("Invalid provider address") from None
    if not host or not BASE_PATH.fullmatch(parts.path) or _inside(host, FORBIDDEN):
        raise ValueError("Invalid provider address")
    # Reject alternate numeric IP spellings that the OS could reinterpret.
    if re.fullmatch(r"(?:0x[0-9a-f]+|[0-9]+)(?:\.(?:0x[0-9a-f]+|[0-9]+))*\.?", host):
        ip_address(host)
    if parts.scheme == "https":
        return base
    if parts.scheme != "http" or not (host == "localhost" or _inside(host, PRIVATE)):
        raise ValueError("Use HTTPS outside the local network")
    if token:
        raise ValueError("The key requires HTTPS")
    return base


def _root(provider: str, token: str, base: str) -> str:
    if not all(isinstance(value, str) for value in (provider, token, base)):
        raise ValueError("Invalid provider configuration")
    if token and not VISIBLE_ASCII.fullmatch(token):
        raise ValueError("Invalid key")
    if provider == COMPATIBLE:
        return _compatible_root(base, token)
    if provider not in ROOTS:
        raise ValueError("Unknown provider")
    if base:
        raise ValueError("The address cannot be changed for this provider")
    if not token:
        raise ValueError("Missing key")
    return ROOTS[provider]


def _headers(provider: str, token: str) -> dict[str, str]:
    if provider in ("google", "gemini"):
        return {"x-goog-api-key": token}
    if provider == "claude":
        return {"x-api-key": token, "anthropic-version": CLAUDE_VERSION}
    return {"Authorization": f"Bearer {token}"} if token else {}


def _encoded(image: bytes) -> str:
    if not isinstance(image, bytes) or not image.startswith(PNG_SIGNATURE):
        raise ValueError("Invalid image")
    if len(image) > MAX_IMAGE:
        raise ValueError("The image is too large")
    return b64encode(image).decode()


def _answer(provider: str, reply: dict[str, Any]) -> tuple[Any, Any]:
    """Return the visible text and the reason why the generation ended."""
    if provider == "gemini":
        candidate = reply["candidates"][0]
        parts = [part for part in candidate["content"]["parts"] if not part.get("thought")]
        return "".join(part.get("text", "") for part in parts), candidate.get("finishReason")
    if provider == "claude":
        blocks = [block["text"] for block in reply["content"] if block["type"] == "text"]
        return "".join(blocks), reply.get("stop_reason")
    choice = reply["choices"][0]
    return choice["message"]["content"], choice.get("finish_reason")


class Remote:
    """Errors never carry the key, the prompt, the image or the provider's own message."""

    def __init__(
        self,
        provider: str,
        token: str,
        base: str = "",
        *,
        effort: str = "",
        request: Request | None = None,
        timeout: float = REPLY_TIMEOUT,
    ) -> None:
        if type(timeout) not in (int, float) or not 0 < timeout <= MAX_TIMEOUT:
            raise ValueError("Invalid timeout")
        if effort not in ("", "none", "low", "medium", "high", "xhigh", "max") or (
            effort and provider not in ("openai", "claude")
        ):
            raise ValueError("Invalid effort")
        # Session-local upper bound. Count attempted characters, including failed sends.
        self.character_limit = 0
        self.characters = 0
        self.limit_hit = False
        self._effort = effort
        self._root = _root(provider, token, base)
        self._provider = provider
        self._headers = _headers(provider, token)
        self._request = request or partial(_request, timeout=timeout)

    async def models(self) -> list[str]:
        if self._provider == "google":
            return ["nmt"]
        reply = await self._send("/models" + MODELS_QUERY.get(self._provider, ""))
        try:
            if self._provider == "gemini":
                names = [
                    item["name"].removeprefix("models/")
                    for item in reply["models"]
                    if "generateContent" in item.get("supportedGenerationMethods", ())
                ]
            else:
                # Ollama sends null when no model is installed.
                names = [item["id"] for item in reply["data"] or ()]
        except (LookupError, TypeError, AttributeError):
            raise RuntimeError("Unreadable model list") from None
        return [name for name in names if self.accepts(name)]

    async def generate(self, model: str, prompt: str, image: bytes | None = None) -> str:
        if self._provider == "google":
            raise ValueError("Google Translate only accepts plain text")
        if not self.accepts(model):
            raise ValueError("Invalid model")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Missing text")
        encoded = None if image is None else _encoded(image)
        reply = await self._send(*self._generation(model, prompt, encoded))
        try:
            text, reason = _answer(self._provider, reply)
        except (LookupError, TypeError, AttributeError):
            raise RuntimeError("Unreadable provider response") from None
        if reason not in COMPLETE:
            raise RuntimeError("Incomplete provider response")
        if not isinstance(text, str) or not text.strip():
            raise RuntimeError("Empty provider response")
        return text.strip()

    def accepts(self, model: object) -> bool:
        if self._provider == "google":
            return model == "nmt"
        pattern = MODEL_PATH if self._provider == COMPATIBLE else MODEL_NAME
        return isinstance(model, str) and pattern.fullmatch(model) is not None

    async def translate_texts(self, texts: list[str], target: str) -> list[str]:
        """Cloud Translation Basic returns one plain-text result per input, in order."""
        if self._provider != "google":
            raise ValueError("Not a translation service")
        # Test the whole page before any await. Reserve a batch before yielding to a
        # concurrent translation. Never send a partial page because of the ceiling.
        total = sum(map(len, texts))
        if self.character_limit and self.characters + total > self.character_limit:
            self.limit_hit = True
            raise TranslationError("Google session limit reached. Stop to change the limit.")
        self.characters += total
        translated: list[str] = []
        for start in range(0, len(texts), 128):
            batch = texts[start : start + 128]
            body = {"q": batch, "source": "en", "target": target, "format": "text", "model": "nmt"}
            try:
                reply = await self._send("", body)
                items = reply["data"]["translations"]
                if not isinstance(items, list) or len(items) != len(batch):
                    raise ValueError
                for item in items:
                    value = item["translatedText"]
                    if not isinstance(value, str) or not value.strip():
                        raise ValueError
                    translated.append(value.strip())
            except (RuntimeError, LookupError, TypeError, ValueError):
                raise TranslationError(
                    "Google Translate failed. Check the Cloud Translation API, key, quota and connection."
                ) from None
        return translated

    def _generation(self, model: str, prompt: str, image: str | None) -> tuple[str, dict[str, Any]]:
        if self._provider == "gemini":
            parts: list[dict[str, Any]] = [{"text": prompt}]
            if image is not None:
                parts.insert(0, {"inlineData": {"mimeType": "image/png", "data": image}})
            contents = [{"role": "user", "parts": parts}]
            return f"/models/{quote(model, safe='')}:generateContent", {"contents": contents}
        content = prompt if image is None else self._content(prompt, image)
        body: dict[str, Any] = {"model": model, "messages": [{"role": "user", "content": content}]}
        if self._effort:
            if self._effort in ("none", "max") and (self._provider, model) not in {
                ("openai", "gpt-6-luna"),
                ("claude", "claude-haiku-5-5"),
            }:
                raise ValueError("Unsupported model effort")
            if self._provider == "claude":
                if self._effort == "none":
                    body["thinking"] = {"type": "disabled"}
                    body["output_config"] = {"effort": "low"}
                else:
                    body["output_config"] = {"effort": self._effort}
            else:
                body["reasoning_effort"] = self._effort
        if self._provider == "claude":
            return "/messages", {**body, "max_tokens": CLAUDE_MAX_TOKENS}
        return "/chat/completions", body

    def _content(self, prompt: str, image: str) -> list[dict[str, Any]]:
        block: dict[str, Any]
        if self._provider == "claude":
            source = {"type": "base64", "media_type": "image/png", "data": image}
            block = {"type": "image", "source": source}
        else:
            block = {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image}"}}
        return [block, {"type": "text", "text": prompt}]

    async def _send(self, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            return await self._request(self._root + path, self._headers, body)
        except (OSError, HTTPException, ValueError):
            # The original error can quote the address or the reply.
            raise RuntimeError("Provider unreachable or unreadable response") from None
