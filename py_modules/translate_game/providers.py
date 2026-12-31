"""Text generation on a provider chosen by the user. Nothing here retries or falls back."""

import asyncio
import json
import math
import re
import socket
import time
from collections.abc import Awaitable, Callable, Iterator
from contextlib import suppress
from email.message import Message
from functools import partial
from http import HTTPStatus
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from ipaddress import IPv4Network, IPv6Network, ip_address, ip_network
from threading import Event
from typing import Any, cast
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit

from .tls import context
from .writing import count_words


class TranslationError(RuntimeError):
    """A safe message for the UI. Do not retry a rejected batch as individual requests."""


class UnreadableAnswer(ValueError):
    """The service answered, but not in JSON."""


class ServicePaused(TranslationError):
    """The service refuses requests for now. The session goes on without them."""


GOOGLE_FREE = "google-free"
GOOGLE_CODES = {"zh-Hans": "zh-CN", "zh-Hant": "zh-TW"}
GOOGLE = ("google", GOOGLE_FREE)
ROOTS = {
    "google": "https://translation.googleapis.com/language/translate/v2",
    # The address of the Google Translate page, without a key. Google does not document it.
    GOOGLE_FREE: "https://translate.googleapis.com/translate_a/t",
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

VISIBLE_ASCII = re.compile(r"[!-~]+")
# Every segment starts with a letter, a digit or @, which rules out dot segments.
MODEL_NAME = re.compile(r"[A-Za-z0-9@][\w.:@+-]{0,199}", re.ASCII)
MODEL_PATH = re.compile(rf"{MODEL_NAME.pattern}(/{MODEL_NAME.pattern}){{0,4}}", re.ASCII)
BASE_PATH = re.compile(r"(/[A-Za-z0-9_-][\w.-]*)*/v1", re.ASCII)

# The free service takes the texts of a page together, up to these limits.
FREE_CHARACTERS = 4000
FREE_TEXTS = 100
FREE_RETRY = 1.0  # Seconds before the only second try after an odd answer.
FREE_REFUSED = (HTTPStatus.FORBIDDEN, HTTPStatus.TOO_MANY_REQUESTS)
FREE_PAUSE = 60  # Minutes between two attempts at most. The first pause is one minute.
FORM = "application/x-www-form-urlencoded"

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

Body = dict[str, Any] | bytes | None
# The body is one of Body, whatever a service needs.
Request = Callable[[str, dict[str, str], Any], Awaitable[Any]]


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
                context=context(),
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
                raise HTTPError(url, response.status, "", Message(), None)
            reply = response.read(MAX_REPLY + 1)
        finally:
            connection.close()
        if len(reply) > MAX_REPLY:
            raise RuntimeError("The provider response is too large")
        return reply

    def _check(self) -> None:
        if self._aborted.is_set():
            raise InterruptedError("Request canceled")


async def _request(url: str, headers: dict[str, str], body: Body, *, timeout: float) -> Any:
    payload = body if isinstance(body, bytes) else None
    if isinstance(body, dict):
        payload = json.dumps(body).encode()
        headers = {**headers, "Content-Type": "application/json"}
    exchange = _Exchange(timeout)
    try:
        # Socket timeouts restart at every read. This one bounds the whole exchange.
        async with asyncio.timeout(timeout):
            reply = await asyncio.to_thread(exchange.send, url, headers, payload)
    finally:
        exchange.abort()
    try:
        return json.loads(reply)
    except (ValueError, RecursionError):  # Bad text, endless nesting or a number too long.
        raise UnreadableAnswer("The service gave an unreadable answer") from None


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
    if provider == GOOGLE_FREE:
        if token:
            raise ValueError("This provider has no key")
        return ROOTS[provider]
    if not token:
        raise ValueError("Missing key")
    return ROOTS[provider]


def _headers(provider: str, token: str) -> dict[str, str]:
    if provider == GOOGLE_FREE:
        return {"Content-Type": FORM}
    if provider in ("google", "gemini"):
        return {"x-goog-api-key": token}
    if provider == "claude":
        return {"x-api-key": token, "anthropic-version": CLAUDE_VERSION}
    return {"Authorization": f"Bearer {token}"} if token else {}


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


def _is_text(value: object) -> bool:
    """JSON can also carry half of a character, which no file and no screen accepts."""
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        value.encode()
    except UnicodeEncodeError:
        return False
    return True


def _free_batches(texts: list[str]) -> Iterator[list[str]]:
    """Group the texts in order. One that is longer than the limit travels alone."""
    batch: list[str] = []
    length = 0
    for text in texts:
        if batch and (len(batch) == FREE_TEXTS or length + len(text) > FREE_CHARACTERS):
            yield batch
            batch, length = [], 0
        batch.append(text)
        length += len(text)
    if batch:
        yield batch


class Remote:
    """Errors never carry the key, the prompt or the provider's own message."""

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
        self._turn = asyncio.Lock()  # The free service gets one request at a time.
        self._pause = 0  # Minutes, after the last refusal of the free service.
        self._paused_until = 0.0
        self._effort = effort
        self._root = _root(provider, token, base)
        self._provider = provider
        self._headers = _headers(provider, token)
        self._request = request or partial(_request, timeout=timeout)

    @property
    def metered(self) -> bool:
        """Tell whether every character sent has a price."""
        return self._provider == "google"

    async def models(self) -> list[str]:
        if self._provider in GOOGLE:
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

    async def generate(self, model: str, prompt: str) -> str:
        if self._provider in GOOGLE:
            raise ValueError("Google Translate only accepts plain text")
        if not self.accepts(model):
            raise ValueError("Invalid model")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Missing text")
        reply = await self._send(*self._generation(model, prompt))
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
        if self._provider in GOOGLE:
            return model == "nmt"
        pattern = MODEL_PATH if self._provider == COMPATIBLE else MODEL_NAME
        return isinstance(model, str) and pattern.fullmatch(model) is not None

    async def translate_texts(self, texts: list[str], target: str, source: str = "en") -> list[str]:
        """Return one plain-text result per input, in order."""
        if self._provider == GOOGLE_FREE:
            return await self._translate_free(texts, target, source)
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
            body = {
                "q": batch,
                "source": GOOGLE_CODES.get(source, source),
                "target": GOOGLE_CODES.get(target, target),
                "format": "text",
                "model": "nmt",
            }
            try:
                reply = await self._send("", body)
                items = reply["data"]["translations"]
                if not isinstance(items, list) or len(items) != len(batch):
                    raise ValueError
                for item in items:
                    value = item["translatedText"]
                    if not _is_text(value):
                        raise ValueError
                    translated.append(value.strip())
            except (RuntimeError, LookupError, TypeError, ValueError):
                raise TranslationError(
                    "Google Translate failed. Check the Cloud Translation API, key, quota and connection."
                ) from None
        return translated

    async def _translate_free(self, texts: list[str], target: str, source: str) -> list[str]:
        languages = {
            "sl": GOOGLE_CODES.get(source, source),
            "tl": GOOGLE_CODES.get(target, target),
        }
        query = urlencode({"client": "gtx", **languages, "format": "text"})
        translated: list[str] = []
        for batch in _free_batches(texts):
            async with self._turn:
                reply = await self._ask_free(query, batch)
                # One odd answer among many good ones must not end a session.
                if reply is None or any(
                    not _is_text(value) and count_words(text) > 1
                    for value, text in zip(reply, batch, strict=True)
                ):
                    await asyncio.sleep(FREE_RETRY)
                    second = await self._ask_free(query, batch) or reply
                    # The other answer can miss a text that this one has.
                    reply = second and [
                        new if _is_text(new) else old
                        for old, new in zip(reply or second, second, strict=True)
                    ]
                if reply is None:
                    raise TranslationError(
                        "Google Translate (free) gave an unexpected answer. It may have changed."
                    )
                self._pause = 0
                # What it has no words for, such as a misread icon, stays as the game wrote it.
                translated += [
                    value.strip() if _is_text(value) else text
                    for value, text in zip(reply, batch, strict=True)
                ]
        return translated

    async def _ask_free(self, query: str, batch: list[str]) -> list[str] | None:
        """One request. Nothing if the answer does not have one text for each text."""
        self._check_pause()
        body = urlencode([("q", text) for text in batch]).encode()
        try:
            reply = await self._request(f"{self._root}?{query}", self._headers, body)
        except HTTPError as error:
            if error.code not in FREE_REFUSED:
                raise TranslationError(
                    f"Google Translate (free) failed (HTTP {error.code})."
                ) from None
            self._pause = min(FREE_PAUSE, self._pause * 2 or 1)
            self._paused_until = time.monotonic() + self._pause * 60
            raise ServicePaused(self.refusal) from None
        except (UnreadableAnswer, RuntimeError):  # Not JSON or too large.
            return None
        except (OSError, HTTPException, ValueError):
            raise TranslationError(
                "Google Translate (free) did not answer. Check the connection."
            ) from None
        if (
            not isinstance(reply, list)
            or len(reply) != len(batch)
            or not all(isinstance(value, str) for value in reply)
        ):
            return None
        return cast(list[str], reply)

    @property
    def refusal(self) -> str:
        """Why the service gets no requests now, and for how long."""
        if (left := self._paused_until - time.monotonic()) <= 0:
            return ""
        # Exactly 32 minutes can be a little more, in a sum of large decimal numbers.
        minutes = math.ceil(max(1, round(left, 3)) / 60)
        return f"Google is refusing requests for now. Trying again in {minutes} min."

    def _check_pause(self) -> None:
        if refusal := self.refusal:
            raise ServicePaused(refusal)

    def _generation(self, model: str, prompt: str) -> tuple[str, dict[str, Any]]:
        if self._provider == "gemini":
            contents = [{"role": "user", "parts": [{"text": prompt}]}]
            return f"/models/{quote(model, safe='')}:generateContent", {"contents": contents}
        body: dict[str, Any] = {"model": model, "messages": [{"role": "user", "content": prompt}]}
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

    async def _send(self, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            return cast(dict[str, Any], await self._request(self._root + path, self._headers, body))
        except HTTPError as error:
            raise RuntimeError(f"The provider rejected the request (HTTP {error.code})") from None
        except (OSError, HTTPException, ValueError):
            # The original error can quote the address or the reply.
            raise RuntimeError("Provider unreachable or unreadable response") from None
