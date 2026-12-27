"""Minimal stdlib-only async HTTP/1.1 client and B07 ``HttpElement`` / ``request_http``.

Implements ``packages/domain-harness/src/standard-http.ts`` with ``asyncio.open_connection`` and
``ssl.create_default_context()`` (no third-party runtime dependency). Every request uses its own
connection and closes it on completion, error, timeout or cancellation (mirroring ``reader.cancel``
in ``finally``); redirects are never followed; non-2xx statuses are normal responses.
"""
import asyncio
import codecs
from collections.abc import AsyncIterator, Mapping
import inspect
import math
import re
import ssl
import sys
from contextlib import suppress
from types import MappingProxyType
from typing import Any

from domain_harness.base import UNDEFINED, Undefined, to_well_formed
from domain_harness.base._numbers import js_number_to_string
from domain_harness.base._sentinel import is_undefined

from ._errors import _HttpError
from ._types import HttpLimits, HttpRequest, HttpResponse
from ._url import _Endpoint, parse_endpoint

__all__ = ["HttpElement", "request_http"]

_MAX_SAFE_INT = 9007199254740991
_UINT64_MAX = 18446744073709551615
_MAX_TIMEOUT_MS = 2147483647
_MAX_HEADER_BYTES = 16384
_MAX_STATUS_LINE = 8192
_MAX_CHUNK_LINE = 1024
_MAX_TRAILER_BYTES = 16384
_MAX_INTERIM_RESPONSES = 16
_READ_CHUNK_BYTES = 65536

_HTTP_CODE_RE = re.compile(r"HTTP_[A-Z_]+")
_ASCII_DIGITS_RE = re.compile(r"[0-9]+")
_TOKEN_RE = re.compile(r"[!#$%&'*+\-.^_`|~0-9A-Za-z]+")
_STATUS_LINE_RE = re.compile(r"HTTP/1\.[01] ([0-9]{3})(?: (.*))?")
_CL_SYNTAX_RE = re.compile(r" *([0-9]+) *")
_HEX_RE = re.compile(r"[0-9A-Fa-f]+")


class _ProtocolFailure(Exception):
    """Internal HTTP/1.1 framing or header validation failure (static message, no URLs)."""

    def __init__(self) -> None:
        super().__init__("http protocol failure")


class _BodyStreamFailure(Exception):
    """Internal body-stream failure with static message (mapped to HTTP_TRANSPORT_FAILED by public wrapper)."""

    def __init__(self) -> None:
        super().__init__("http body stream failure")


class _SignalInterrupt(Exception):
    """Internal marker: signal-driven I/O interruption."""

    def __init__(self) -> None:
        super().__init__("signal interrupt")


def _is_undefined(value: Any) -> bool:
    if isinstance(value, Undefined):
        return True
    # ``dh_oracle.decode`` restores TV ``undef`` to the oracle singleton; recognize it by identity
    # when the oracle module is loaded, without importing test-only code into the runtime package.
    oracle_tagged = sys.modules.get("dh_oracle.tagged")
    return oracle_tagged is not None and value is getattr(oracle_tagged, "UNDEFINED", None)


def _is_limit_number(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return 1 <= value <= _MAX_SAFE_INT
    if isinstance(value, float):
        return math.isfinite(value) and value.is_integer() and 1 <= value <= _MAX_SAFE_INT
    return False


def _close_writer_box(writer_box: list[Any]) -> None:
    if writer_box and writer_box[0] is not None:
        writer = writer_box[0]
        writer_box[0] = None
        with suppress(Exception):
            writer.close()


def _dispose_late_result(io_task: asyncio.Task) -> None:
    if not io_task.done() or io_task.cancelled():
        return
    if io_task.exception() is not None:
        return
    value = io_task.result()
    if isinstance(value, tuple) and len(value) == 2 and hasattr(value[1], "close"):
        with suppress(Exception):
            value[1].close()


async def _race_io(awaitable: Any, abort_event: asyncio.Event, writer_box: list[Any]) -> Any:
    """Await ``awaitable`` interruptibly; on signal abort close socket and raise ``_SignalInterrupt``.

    Never cancels the caller's own task. Cleans up both helper tasks on every exit path.
    """
    io_task = asyncio.ensure_future(awaitable)
    abort_task = asyncio.create_task(abort_event.wait())
    returned = False
    try:
        done, _pending = await asyncio.wait({io_task, abort_task}, return_when=asyncio.FIRST_COMPLETED)
        if io_task in done:
            result = io_task.result()
            returned = True
            return result
        _close_writer_box(writer_box)
        raise _SignalInterrupt()
    finally:
        if not io_task.done():
            io_task.cancel()
        if not abort_task.done():
            abort_task.cancel()
        await asyncio.gather(io_task, abort_task, return_exceptions=True)
        if not returned:
            _dispose_late_result(io_task)


def _sig_aborted(sig: Any) -> bool:
    if sig is None or _is_undefined(sig):
        return False
    if isinstance(sig, asyncio.Event):
        return sig.is_set()
    return bool(getattr(sig, "aborted", False))


class _TimerSignal:
    """Mirror of ``AbortSignal.timeout(ms)``: monotonic deadline, latched once elapsed."""

    def __init__(self, delay_ms: int) -> None:
        self._loop = asyncio.get_running_loop()
        self._deadline = self._loop.time() + delay_ms / 1000.0

    @property
    def aborted(self) -> bool:
        return self._loop.time() >= self._deadline

    async def wait_aborted(self) -> None:
        while not self.aborted:
            await asyncio.sleep(max(0.0, self._deadline - self._loop.time()))


async def _wait_signal(sig: Any) -> None:
    """Resolve once ``sig`` is aborted (event/coroutine-driven when available, else bounded poll)."""
    while not _sig_aborted(sig):
        if isinstance(sig, asyncio.Event):
            await sig.wait()
            return
        waiter = getattr(sig, "wait_aborted", None)
        if callable(waiter):
            result = waiter()
            if inspect.isawaitable(result):
                await result
            continue
        await asyncio.sleep(0.005)


class _AnySignal:
    """Mirror of ``AbortSignal.any([external, timer])``."""

    def __init__(self, signals: list[Any]) -> None:
        self._signals = list(signals)

    @property
    def aborted(self) -> bool:
        return any(_sig_aborted(s) for s in self._signals)

    async def wait_aborted(self) -> None:
        tasks = [asyncio.create_task(_wait_signal(s)) for s in self._signals]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


async def _signal_to_event(signal: Any, abort_event: asyncio.Event) -> None:
    await _wait_signal(signal)
    abort_event.set()


class _Utf8StreamDecoder:
    """WHATWG ``new TextDecoder('utf-8', { fatal: true })`` streaming decode (ignoreBOM=false)."""

    def __init__(self) -> None:
        self._decoder = codecs.getincrementaldecoder("utf-8")(errors="strict")
        self._at_start = True

    def _strip_initial_bom(self, text: str) -> str:
        if self._at_start and text:
            self._at_start = False
            if text.startswith("\ufeff"):
                return text[1:]
        return text

    def decode(self, data: bytes) -> str:
        return self._strip_initial_bom(self._decoder.decode(data, final=False))

    def flush_final(self) -> str:
        return self._strip_initial_bom(self._decoder.decode(b"", final=True))


def _header_get(headers: list[tuple[str, str]], name: str) -> str | None:
    """Mirror ``Headers.get``: case-insensitive, leading OWS spaces stripped, values joined with ', '."""
    values = [raw.lstrip(" ") for key, raw in headers if key == name]
    if not values:
        return None
    return ", ".join(values)


async def _read_crlf_line(
    reader: asyncio.StreamReader, max_line_bytes: int, abort_event: asyncio.Event, writer_box: list[Any]
) -> bytes:
    raw = await _race_io(reader.readuntil(b"\r\n"), abort_event, writer_box)
    if len(raw) > max_line_bytes + 2:
        raise _ProtocolFailure()
    content = raw[:-2]
    if b"\r" in content or b"\n" in content:
        raise _ProtocolFailure()
    return content


async def _read_exact_n(
    reader: asyncio.StreamReader, count: int, abort_event: asyncio.Event, writer_box: list[Any]
) -> bytes:
    if count == 0:
        return b""
    data = await _race_io(reader.readexactly(count), abort_event, writer_box)
    if len(data) != count:
        raise _ProtocolFailure()
    return data


def _validate_headers_block_line(line: bytes, max_total: list[int]) -> tuple[str, str]:
    max_total[0] += len(line) + 2
    if max_total[0] > _MAX_HEADER_BYTES:
        raise _ProtocolFailure()
    if line.startswith(b" ") or line.startswith(b"\t"):
        raise _ProtocolFailure()
    idx = line.find(b":")
    if idx <= 0:
        raise _ProtocolFailure()
    name_bytes = line[:idx]
    name = name_bytes.decode("latin-1")
    if not _TOKEN_RE.fullmatch(name):
        raise _ProtocolFailure()
    raw_value = line[idx + 1:].decode("latin-1")
    for ch in raw_value:
        code = ord(ch)
        if (code < 32 and ch != "\t") or code == 127:
            raise _ProtocolFailure()
    return name.lower(), raw_value


async def _read_header_lines(
    reader: asyncio.StreamReader, abort_event: asyncio.Event, writer_box: list[Any], max_total: list[int]
) -> list[tuple[str, str]]:
    headers: list[tuple[str, str]] = []
    while True:
        line = await _read_crlf_line(reader, _MAX_HEADER_BYTES, abort_event, writer_box)
        if line == b"":
            max_total[0] += 2
            if max_total[0] > _MAX_HEADER_BYTES:
                raise _ProtocolFailure()
            return headers
        headers.append(_validate_headers_block_line(line, max_total))


class _ResponseHead:
    def __init__(self, status: int, headers: list[tuple[str, str]], cl_exposed: str | None,
                 body_is_none: bool, framing: tuple[str, int | None]) -> None:
        self.status = status
        self.headers = headers
        self.cl_exposed = cl_exposed
        self.body_is_none = body_is_none
        self.framing = framing


async def _read_response_head(
    reader: asyncio.StreamReader, abort_event: asyncio.Event, writer_box: list[Any]
) -> _ResponseHead:
    status = 0
    headers: list[tuple[str, str]] = []
    interims = 0
    while True:
        line = await _read_crlf_line(reader, _MAX_STATUS_LINE, abort_event, writer_box)
        status_text = line.decode("latin-1")
        m = _STATUS_LINE_RE.fullmatch(status_text)
        if m is None:
            raise _ProtocolFailure()
        reason = m.group(2) or ""
        for ch in reason:
            if (ord(ch) < 32 and ch != "\t") or ord(ch) == 127:
                raise _ProtocolFailure()
        status = int(m.group(1))
        if not (100 <= status <= 999):
            raise _ProtocolFailure()
        total = [len(line) + 2]
        headers = await _read_header_lines(reader, abort_event, writer_box, total)
        if 100 <= status < 200:
            # undici skips informational 103 etc., but rejects unexpected 100/101 without upgrade.
            if status in (100, 101):
                raise _ProtocolFailure()
            interims += 1
            if interims > _MAX_INTERIM_RESPONSES:
                raise _ProtocolFailure()
            continue
        break

    cl_entries = [raw for key, raw in headers if key == "content-length"]
    te_entries = [raw.strip(" \t") for key, raw in headers if key == "transfer-encoding"]
    if te_entries and cl_entries:
        raise _ProtocolFailure()
    if len(cl_entries) > 1:
        raise _ProtocolFailure()

    cl_num: int | None = None
    if cl_entries:
        m_cl = _CL_SYNTAX_RE.fullmatch(cl_entries[0])
        if m_cl is None:
            raise _ProtocolFailure()
        cl_num = int(m_cl.group(1))
        if cl_num > _UINT64_MAX:
            raise _ProtocolFailure()

    cl_exposed = _header_get(headers, "content-length")
    body_is_none = status in (204, 205, 304)
    if te_entries:
        te_joined = ", ".join(te_entries).lower()
        codings = [c.strip(" \t") for c in te_joined.split(",")]
        if codings and codings[-1] == "chunked":
            if codings.count("chunked") != 1:
                raise _ProtocolFailure()
            framing: tuple[str, int | None] = ("chunked", None)
        else:
            framing = ("close", None)
    elif cl_num is not None:
        framing = ("length", cl_num)
    else:
        framing = ("close", None)
    return _ResponseHead(status, headers, cl_exposed, body_is_none, framing)


def _js_tostring(value: Any) -> str:
    """ECMAScript ``ToString`` 在 JSON 值域上的等价（HYG2-A4，fetch record/sequence 初始化）：
    ``null``→``"null"``、布尔→``"true"/"false"``、数值→ ``Number::toString(10)``（``1e21``→
    ``"1e+21"``、NaN→``"NaN"``、Infinity→``"Infinity"``）、数组→元素 ToString 后 ``,`` 连接
    （null/undefined 元素为空串，``[null,"x"]``→``",x"``）、普通对象→``"[object Object]"``。
    ``undefined`` 哨兵（HYG2-A4 追加，undici 实测 record/sequence 值 undefined 均以字符串
    ``"undefined"`` 发出）→ ``"undefined"``。其余 Python 对象不对应任何 JS 头部初始化形态，
    交由调用方按失败处理。"""
    if is_undefined(value):
        return "undefined"
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float)):
        return js_number_to_string(value)
    if isinstance(value, list):
        return ",".join("" if item is None or is_undefined(item) else _js_tostring(item) for item in value)
    if isinstance(value, dict):
        return "[object Object]"
    raise _ProtocolFailure()


def _serialize_caller_headers(headers_in: Any) -> tuple[list[bytes], set[str]]:
    # TS `...(input.headers === undefined ? {} : { headers: input.headers })`（standard-http.ts:48）：
    # 只有缺失豁免；显式 null 传给 undici 后 fetch 抛错（HeadersInit 不接受 null）→
    # HTTP_TRANSPORT_FAILED（Node v22.23.3 回环实测 H1/H7）。
    # HYG2-A4：HeadersInit 的两种合法形态都对齐 undici——record（Mapping）与
    # sequence<sequence<ByteString>>（list/tuple，内项长度恰为 2，否则 fetch 抛错 →
    # TRANSPORT_FAILED，Node 实测 H17-H19）；键与值经 ``_js_tostring`` 转换（record 数值值
    # `"1"`、null→`"null"`、对象→`"[object Object]"`、数组→逗号连接，Node H2-H8/H14-H16），
    # 非法名/非法值（非 latin-1、控制字符）仍按 TS 失败形态收敛为 HTTP_TRANSPORT_FAILED。
    if _is_undefined(headers_in):
        return [], set()
    if isinstance(headers_in, Mapping):
        entries: list[tuple[Any, Any]] = list(headers_in.items())
    elif isinstance(headers_in, (list, tuple)):
        entries = []
        for pair in headers_in:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                raise _ProtocolFailure()
            entries.append((pair[0], pair[1]))
    else:
        raise _ProtocolFailure()
    out: list[bytes] = []
    names: set[str] = set()
    for key, value in entries:
        lower_name = _js_tostring(key).lower()
        if not _TOKEN_RE.fullmatch(lower_name):
            raise _ProtocolFailure()
        raw_value = _js_tostring(value)
        for ch in raw_value:
            if ord(ch) > 255:
                raise _ProtocolFailure()
        trimmed = raw_value.strip(" \t")
        for ch in trimmed:
            code = ord(ch)
            if (code < 32 and ch != "\t") or code == 127:
                raise _ProtocolFailure()
        line = lower_name.encode("ascii") + b": " + trimmed.encode("latin-1") + b"\r\n"
        out.append(line)
        names.add(lower_name)
    return out, names


async def _open_and_send(
    ep: _Endpoint, method: str, body_bytes: bytes, caller_header_lines: list[bytes],
    caller_names: set[str], abort_event: asyncio.Event, writer_box: list[Any],
) -> asyncio.StreamReader:
    ssl_ctx = ssl.create_default_context() if ep.is_https else None
    reader, writer = await _race_io(
        asyncio.open_connection(
            ep.connect_host,
            ep.port,
            ssl=ssl_ctx,
            server_hostname=ep.connect_host if ep.is_https else None,
        ),
        abort_event,
        writer_box,
    )
    writer_box[0] = writer
    req_head = bytearray()
    req_head += method.encode("ascii") + b" " + ep.target.encode("ascii") + b" HTTP/1.1\r\n"
    for line in caller_header_lines:
        req_head += line
    if "host" not in caller_names:
        req_head += b"host: " + ep.host_header.encode("ascii") + b"\r\n"
    if method == "POST" and "content-length" not in caller_names:
        req_head += b"content-length: " + str(len(body_bytes)).encode("ascii") + b"\r\n"
    if "connection" not in caller_names:
        req_head += b"connection: close\r\n"
    req_head += b"\r\n"
    writer.write(bytes(req_head) + body_bytes)
    await _race_io(writer.drain(), abort_event, writer_box)
    return reader


async def _iter_exact_body(
    reader: asyncio.StreamReader, count: int, abort_event: asyncio.Event, writer_box: list[Any]
) -> AsyncIterator[bytes]:
    remaining = count
    while remaining > 0:
        chunk = await _race_io(reader.read(min(remaining, _READ_CHUNK_BYTES)), abort_event, writer_box)
        if not chunk:
            raise _ProtocolFailure()
        remaining -= len(chunk)
        yield chunk


async def _iter_close_body(
    reader: asyncio.StreamReader, abort_event: asyncio.Event, writer_box: list[Any]
) -> AsyncIterator[bytes]:
    while True:
        chunk = await _race_io(reader.read(_READ_CHUNK_BYTES), abort_event, writer_box)
        if not chunk:
            return
        yield chunk


async def _iter_chunked_body(
    reader: asyncio.StreamReader, abort_event: asyncio.Event, writer_box: list[Any]
) -> AsyncIterator[bytes]:
    while True:
        line = await _read_crlf_line(reader, _MAX_CHUNK_LINE, abort_event, writer_box)
        semi = line.find(b";")
        size_part = line if semi == -1 else line[:semi]
        size_text = size_part.decode("latin-1")
        if not _HEX_RE.fullmatch(size_text):
            raise _ProtocolFailure()
        size = int(size_text, 16)
        if size > _UINT64_MAX:
            raise _ProtocolFailure()
        if size == 0:
            trailer_total = 0
            while True:
                tline = await _read_crlf_line(reader, _MAX_TRAILER_BYTES, abort_event, writer_box)
                trailer_total += len(tline) + 2
                if trailer_total > _MAX_TRAILER_BYTES:
                    raise _ProtocolFailure()
                if tline == b"":
                    return
        async for piece in _iter_exact_body(reader, size, abort_event, writer_box):
            yield piece
        crlf = await _read_exact_n(reader, 2, abort_event, writer_box)
        if crlf != b"\r\n":
            raise _ProtocolFailure()


def _body_iterator(
    reader: asyncio.StreamReader, framing: tuple[str, int | None], abort_event: asyncio.Event,
    writer_box: list[Any],
) -> AsyncIterator[bytes]:
    kind, size = framing
    if kind == "chunked":
        return _iter_chunked_body(reader, abort_event, writer_box)
    if kind == "length" and size is not None:
        return _iter_exact_body(reader, size, abort_event, writer_box)
    return _iter_close_body(reader, abort_event, writer_box)


async def request_http(
    limits: HttpLimits,
    input: HttpRequest,
    signal: Any,
    model: bool = False,
) -> HttpResponse:
    """Execute one bounded HTTP request (TS ``requestHttp``, ``standard-http.ts:40-77``).

    ``model`` defaults to ``False`` (generic path verified by B07 reference and loopback tests).
    The ``model=True`` branch follows source lines 51-61 and 60, and its acceptance belongs to M01.
    ``limits.timeoutMs`` is not consumed here (same as TS): total timeout is applied by ``HttpElement``
    via its timer signal; ``signal`` supplies cancellation and drives I/O interruption.
    """
    # Line 41: pre-aborted signal first.
    if _sig_aborted(signal):
        raise _HttpError("HTTP_CANCELLED") from None

    # Lines 42-45: request validation happens before the fetch try/catch (same as TS).
    if not isinstance(limits, Mapping) or not isinstance(input, Mapping):
        raise TypeError("limits and input must be mappings")
    allow_http = limits.get("allowTrustedHttp", UNDEFINED) is True
    ep = parse_endpoint(input.get("url", UNDEFINED), allow_http)

    method = input.get("method", UNDEFINED)
    body = input.get("body", UNDEFINED)
    body_present = not _is_undefined(body)
    if not isinstance(method, str) or method not in ("GET", "POST"):
        raise _HttpError("HTTP_INVALID_REQUEST") from None
    if method == "GET" and body_present:
        raise _HttpError("HTTP_INVALID_REQUEST") from None
    if body_present and not isinstance(body, str):
        raise _HttpError("HTTP_INVALID_REQUEST") from None

    body_bytes = to_well_formed(body).encode("utf-8") if body_present else b""
    if body_present and len(body_bytes) > limits["requestBytes"]:
        raise _HttpError("HTTP_BYTE_LIMIT") from None

    abort_event = asyncio.Event()
    watcher = asyncio.create_task(_signal_to_event(signal, abort_event))
    writer_box: list[Any] = [None]
    try:
        # Lines 47-50: fetch phase (connect + write request + parse response head) maps errors here.
        try:
            caller_lines, caller_names = _serialize_caller_headers(input.get("headers", UNDEFINED))
            reader = await _open_and_send(
                ep, method, body_bytes, caller_lines, caller_names, abort_event, writer_box
            )
            head = await _read_response_head(reader, abort_event, writer_box)
        except Exception:
            _close_writer_box(writer_box)
            if _sig_aborted(signal):
                raise _HttpError("HTTP_CANCELLED") from None
            raise _HttpError("HTTP_TRANSPORT_FAILED") from None

        # Lines 51-54: model non-ok early return without reading body.
        if model and not (200 <= head.status < 300):
            _close_writer_box(writer_box)
            return {"status": head.status, "body": ""}

        # Lines 55-58: content-length precheck BEFORE the no-body branch.
        length = head.cl_exposed
        if length is not None and (
            not _ASCII_DIGITS_RE.fullmatch(length) or int(length) > limits["responseBytes"]
        ):
            _close_writer_box(writer_box)
            raise _HttpError("HTTP_BYTE_LIMIT") from None

        # Lines 59-62: no response body stream (204/205/304).
        if head.body_is_none:
            if model:
                raise _HttpError("MODEL_INVALID_RESPONSE") from None
            return {"status": head.status, "body": ""}

        # Lines 63-76: bounded streaming strict UTF-8 decode, post-read cancellation check,
        # and guaranteed connection close in finally.
        try:
            decoder = _Utf8StreamDecoder()
            parts: list[str] = []
            byte_count = 0
            async for chunk in _body_iterator(reader, head.framing, abort_event, writer_box):
                byte_count += len(chunk)
                if byte_count > limits["responseBytes"]:
                    raise _HttpError("HTTP_BYTE_LIMIT")
                try:
                    piece = decoder.decode(chunk)
                except UnicodeDecodeError:
                    raise _HttpError("HTTP_INVALID_RESPONSE") from None
                parts.append(piece)
            try:
                tail = decoder.flush_final()
            except UnicodeDecodeError:
                raise _HttpError("HTTP_INVALID_RESPONSE") from None
            parts.append(tail)
            if _sig_aborted(signal):
                raise _HttpError("HTTP_CANCELLED") from None
            return {"status": head.status, "body": "".join(parts)}
        except _HttpError:
            raise
        except Exception:
            if _sig_aborted(signal):
                raise _HttpError("HTTP_CANCELLED") from None
            raise _BodyStreamFailure() from None
    finally:
        _close_writer_box(writer_box)
        if not watcher.done():
            watcher.cancel()
        await asyncio.gather(watcher, return_exceptions=True)


class HttpElement:
    """通用有界 HTTP Element；由宿主选择可信端点，不重试、不跟随重定向。"""

    def __init__(self, limits: HttpLimits) -> None:
        if not isinstance(limits, Mapping):
            raise _HttpError("HTTP_INVALID_LIMIT") from None
        request_bytes = limits.get("requestBytes", UNDEFINED)
        response_bytes = limits.get("responseBytes", UNDEFINED)
        timeout_ms = limits.get("timeoutMs", UNDEFINED)
        allow_trusted_http = limits.get("allowTrustedHttp", UNDEFINED)
        if (
            not _is_limit_number(request_bytes)
            or not _is_limit_number(response_bytes)
            or not _is_limit_number(timeout_ms)
            or timeout_ms > _MAX_TIMEOUT_MS
        ):
            raise _HttpError("HTTP_INVALID_LIMIT") from None
        if not _is_undefined(allow_trusted_http) and not isinstance(allow_trusted_http, bool):
            raise _HttpError("HTTP_INVALID_LIMIT") from None
        snapshot = dict(limits)
        snapshot["requestBytes"] = int(request_bytes)
        snapshot["responseBytes"] = int(response_bytes)
        snapshot["timeoutMs"] = int(timeout_ms)
        self.__limits: Mapping[str, Any] = MappingProxyType(snapshot)

    async def request(self, input: HttpRequest, signal: Any = UNDEFINED) -> HttpResponse:
        """Send a bounded HTTP request (TS ``HttpElement.request``, ``standard-http.ts:96-104``)."""
        external = None if (signal is None or _is_undefined(signal)) else signal
        if external is not None and bool(getattr(external, "aborted", False)):
            raise _HttpError("HTTP_CANCELLED") from None
        timer = _TimerSignal(self.__limits["timeoutMs"])
        abort_signal = _AnySignal([external, timer]) if external is not None else timer
        try:
            return await request_http(self.__limits, input, abort_signal)
        except asyncio.CancelledError:
            if external is not None and getattr(external, "aborted", None) is True:
                raise _HttpError("HTTP_CANCELLED") from None
            if timer.aborted:
                raise _HttpError("HTTP_TIMEOUT") from None
            raise
        except Exception as error:
            cancelled = external is not None and getattr(external, "aborted", None) is True
            timed_out = timer.aborted
            if cancelled:
                raise _HttpError("HTTP_CANCELLED") from None
            if timed_out:
                raise _HttpError("HTTP_TIMEOUT") from None
            message = (
                error.args[0]
                if len(error.args) == 1 and isinstance(error.args[0], str)
                else None
            )
            if message is not None and _HTTP_CODE_RE.fullmatch(message):
                raise _HttpError(message) from None
            raise _HttpError("HTTP_TRANSPORT_FAILED") from None
