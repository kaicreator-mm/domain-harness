"""In-process loopback HTTP harness and B07 TS-reference driver for Python tests.

All servers bind only ``127.0.0.1`` with OS-assigned port 0, close every socket on teardown, and
await all connection-handler tasks. Only caller-supplied header keys are recorded from requests so
transport-added headers never create cross-runtime noise. Mirrors ``ts/scenarios.mjs`` harness spec.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import re
from typing import Any

from dh_oracle import decode, diff_observation, load_records, records
from dh_oracle.doubles import Context
from dh_oracle.observe import aobserve, observe

from domain_harness.base import to_well_formed
from domain_harness.http import HttpElement, request_http

from .helpers import HTTP_DOUBLES_PATH, HTTP_REFERENCE_A

_REQUEST_LINE_RE = re.compile(r"([A-Z]+) ([^ \t]+) HTTP/1\.[01]")
_DIGITS_RE = re.compile(r"[0-9]+")


class FakeAbortSignal:
    """Duck-typed abort signal with ``aborted`` property and event-driven ``wait_aborted``."""

    def __init__(self) -> None:
        self._aborted = False
        self._event: asyncio.Event | None = None

    @property
    def aborted(self) -> bool:
        return self._aborted

    def abort(self) -> None:
        self._aborted = True
        if self._event is not None:
            self._event.set()

    async def wait_aborted(self) -> None:
        if self._aborted:
            return
        if self._event is None:
            self._event = asyncio.Event()
        if self._aborted:
            return
        await self._event.wait()


class FakeAbortController:
    def __init__(self) -> None:
        self.signal = FakeAbortSignal()

    def abort(self) -> None:
        self.signal.abort()


class FakeTimeoutSignal:
    """Signal that becomes aborted after ``ms`` milliseconds (analogue of ``AbortSignal.timeout``)."""

    def __init__(self, ms: float) -> None:
        self._loop = asyncio.get_running_loop()
        self._deadline = self._loop.time() + ms / 1000.0

    @property
    def aborted(self) -> bool:
        return self._loop.time() >= self._deadline

    async def wait_aborted(self) -> None:
        while not self.aborted:
            await asyncio.sleep(max(0.0, self._deadline - self._loop.time()))


def _watched_header_object(headers_map: dict[str, str], watched_keys: list[str]) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for key in watched_keys:
        v = headers_map.get(key)
        out[key] = v
    return out


def _parse_raw_request_head(buf: bytes, watched_keys: list[str]) -> dict[str, Any] | None:
    head_end = buf.find(b"\r\n\r\n")
    if head_end == -1:
        return None
    head_text = buf[:head_end].decode("latin-1")
    lines = head_text.split("\r\n")
    first = lines[0] if lines else ""
    m = _REQUEST_LINE_RE.fullmatch(first)
    headers_map: dict[str, str] = {}
    cl = 0
    for line in lines[1:]:
        idx = line.find(":")
        if idx <= 0:
            continue
        k = line[:idx].lower()
        v = line[idx + 1:].strip(" \t")
        headers_map[k] = f"{headers_map[k]}, {v}" if k in headers_map else v
        if k == "content-length" and _DIGITS_RE.fullmatch(v):
            cl = int(v)
    received_body = len(buf) - (head_end + 4)
    body_bytes = max(0, min(cl, received_body))
    return {
        "ok": m is not None,
        "method": m.group(1) if m else "",
        "path": m.group(2) if m else "",
        "pathname": m.group(2).split("?")[0] if m else "",
        "cl": cl,
        "bodyBytes": body_bytes,
        "headers": _watched_header_object(headers_map, watched_keys),
    }


def _substitute_port(url: Any, port: int) -> Any:
    if not isinstance(url, str):
        return url
    return url.replace("127.0.0.1:0", f"127.0.0.1:{port}")


class LoopbackHarness:
    def __init__(self, server_spec: dict[str, Any], request_spec: dict[str, Any]) -> None:
        self.spec = server_spec
        self.kind = server_spec.get("kind", "http")
        self.routes = server_spec.get("routes") or {
            "/echo": {"echo": True},
            "/status": {"status": 200, "body": "ok"},
        }
        headers_in = request_spec.get("headers") if isinstance(request_spec, dict) else None
        keys = headers_in.keys() if isinstance(headers_in, dict) else []
        self.watched_keys = sorted(
            k.lower() for k in keys
            if k.lower() not in ("host", "connection", "content-length")
        )
        self.state: dict[str, Any] = {"requests": 0, "targetHits": 0, "details": []}
        self.request_seen = asyncio.Event()
        self.active = asyncio.Event()
        self.closed = asyncio.Event()
        self.port = 0
        self._server: asyncio.AbstractServer | None = None
        self._tasks: set[asyncio.Task] = set()
        self._writers: set[asyncio.StreamWriter] = set()

    async def start(self) -> "LoopbackHarness":
        self._server = await asyncio.start_server(self._on_client, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    def _on_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._writers.add(writer)
        task = asyncio.create_task(self._handle_client(reader, writer))
        self._tasks.add(task)
        task.add_done_callback(self._discard_task)

    def _discard_task(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            if self.kind == "raw":
                await self._handle_raw(reader, writer)
            else:
                await self._handle_http(reader, writer)
        except Exception:
            return
        finally:
            self._writers.discard(writer)
            with suppress(Exception):
                writer.close()

    async def _wait_client_close_or_shutdown(self, reader: asyncio.StreamReader) -> None:
        eof_task = asyncio.create_task(reader.read(1))
        shut_task = asyncio.create_task(self.closed.wait())
        try:
            await asyncio.wait({eof_task, shut_task}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for t in (eof_task, shut_task):
                if not t.done():
                    t.cancel()
            await asyncio.gather(eof_task, shut_task, return_exceptions=True)

    def _abort_transport(self, writer: asyncio.StreamWriter) -> None:
        with suppress(Exception):
            writer.transport.abort()

    async def _handle_raw(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        segments = [bytes(s) for s in (self.spec.get("rawSegments") or [])]
        raw_close = self.spec.get("rawClose", "end")
        respond_on = self.spec.get("rawRespondOn", "head")
        seg_delay = self.spec.get("segmentDelayMs", 0)
        buf = b""

        while True:
            chunk = await reader.read(65536)
            if not chunk:
                return
            buf += chunk
            parsed = _parse_raw_request_head(buf, self.watched_keys)
            if respond_on == "data":
                if parsed is not None and parsed["ok"]:
                    self.state["requests"] += 1
                    if parsed["pathname"] == "/target":
                        self.state["targetHits"] += 1
                    self.state["details"].append({
                        "method": parsed["method"],
                        "path": parsed["path"],
                        "bodyBytes": parsed["bodyBytes"],
                        "headers": parsed["headers"],
                    })
                self.request_seen.set()
                break
            if parsed is not None:
                if not parsed["ok"] and len(buf) < 65536:
                    continue
                if parsed["ok"]:
                    self.state["requests"] += 1
                    if parsed["pathname"] == "/target":
                        self.state["targetHits"] += 1
                    self.state["details"].append({
                        "method": parsed["method"],
                        "path": parsed["path"],
                        "bodyBytes": parsed["bodyBytes"],
                        "headers": parsed["headers"],
                    })
                self.request_seen.set()
                head_end = buf.find(b"\r\n\r\n") + 4
                if len(buf) - head_end < parsed["cl"]:
                    continue
                break

        for i, seg in enumerate(segments):
            if writer.is_closing():
                break
            writer.write(seg)
            await writer.drain()
            if i == 0:
                self.active.set()
            if seg_delay > 0 and i + 1 < len(segments):
                await asyncio.sleep(seg_delay / 1000.0)
        self.active.set()

        if raw_close == "destroy":
            delay = self.spec.get("closeDelayMs", 0)
            if delay > 0:
                await asyncio.sleep(delay / 1000.0)
            self._abort_transport(writer)
            return
        if raw_close == "none":
            await self._wait_client_close_or_shutdown(reader)
            self._abort_transport(writer)
            return
        writer.close()

    async def _handle_http(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            raw_head = await reader.readuntil(b"\r\n\r\n")
        except Exception:
            return
        head_text = raw_head[:-4].decode("latin-1")
        lines = head_text.split("\r\n")
        m = _REQUEST_LINE_RE.fullmatch(lines[0] if lines else "")
        if m is None:
            return
        method = m.group(1)
        raw_path = m.group(2)
        headers_map: dict[str, str] = {}
        for line in lines[1:]:
            idx = line.find(":")
            if idx <= 0:
                continue
            headers_map[line[:idx].lower()] = line[idx + 1:].strip(" \t")

        path_only = raw_path.split("?")[0]
        route = self.routes[path_only] if path_only in self.routes else {"status": 200, "body": ""}
        self.state["requests"] += 1
        if path_only == "/target":
            self.state["targetHits"] += 1
        hdr_obj = _watched_header_object(headers_map, self.watched_keys)
        is_echo = bool(route.get("echo"))
        entry: dict[str, Any]
        if is_echo:
            entry = {"method": method, "path": raw_path, "bodyBytes": 0, "headers": hdr_obj}
        else:
            entry = {"method": method, "path": raw_path, "headers": hdr_obj}
        self.state["details"].append(entry)
        self.request_seen.set()

        cl_header = headers_map.get("content-length", "0")
        req_len = int(cl_header) if _DIGITS_RE.fullmatch(cl_header) else 0

        if route.get("neverRespond"):
            await self._wait_client_close_or_shutdown(reader)
            return

        status = int(route["status"] if route.get("status") is not None else 200)
        hdrs_spec = route.get("headers") or {}

        if is_echo:
            body_in = await reader.readexactly(req_len) if req_len > 0 else b""
            entry["bodyBytes"] = len(body_in)
            resp_hdrs = {str(k).lower(): str(v) for k, v in hdrs_spec.items()}
            if "content-length" not in resp_hdrs and status not in (204, 205, 304):
                resp_hdrs["content-length"] = str(len(body_in))
            head_bytes = self._format_head(status, resp_hdrs)
            writer.write(head_bytes + (b"" if status in (204, 205, 304) else body_in))
            await writer.drain()
            self.active.set()
            return

        segs: list[bytes] = []
        if isinstance(route.get("rawChunks"), list):
            for c in route["rawChunks"]:
                segs.append(bytes(c))
        elif isinstance(route.get("chunks"), list):
            for c in route["chunks"]:
                segs.append(to_well_formed(str(c)).encode("utf-8"))
        elif "body" in route and route["body"] is not None:
            segs.append(to_well_formed(str(route["body"])).encode("utf-8"))
        total = sum(len(s) for s in segs)
        omit_cl = bool(route.get("omitContentLength"))
        resp_hdrs = {str(k).lower(): str(v) for k, v in hdrs_spec.items()}
        if route.get("contentLength") is not None:
            resp_hdrs["content-length"] = str(route["contentLength"])
        elif omit_cl:
            resp_hdrs.pop("content-length", None)
        else:
            resp_hdrs["content-length"] = str(total)

        chunked = omit_cl and route.get("contentLength") is None
        if chunked:
            resp_hdrs["transfer-encoding"] = "chunked"
        writer.write(self._format_head(status, resp_hdrs))
        await writer.drain()

        delay = route.get("chunkDelayMs", 0) or 0
        delays = route.get("segmentDelaysMs") if isinstance(route.get("segmentDelaysMs"), list) else []
        for i, seg in enumerate(segs):
            if len(seg) > 0 or not omit_cl:
                if chunked:
                    writer.write(f"{len(seg):x}\r\n".encode("ascii") + seg + b"\r\n")
                else:
                    writer.write(seg)
                await writer.drain()
            if i == 0:
                self.active.set()
            after_ms = delays[i] if i < len(delays) and delays[i] is not None else delay
            if after_ms > 0 and i + 1 < len(segs):
                await asyncio.sleep(after_ms / 1000.0)
        self.active.set()

        if route.get("holdOpen"):
            await self._wait_client_close_or_shutdown(reader)
            return
        if chunked:
            writer.write(b"0\r\n\r\n")
            await writer.drain()

    @staticmethod
    def _format_head(status: int, headers: dict[str, str]) -> bytes:
        out = bytearray(f"HTTP/1.1 {status} Response\r\n".encode("latin-1"))
        for k, v in headers.items():
            out += f"{k}: {v}\r\n".encode("latin-1")
        out += b"\r\n"
        return bytes(out)

    async def close(self) -> None:
        self.closed.set()
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        for w in list(self._writers):
            with suppress(Exception):
                w.close()
        for t in list(self._tasks):
            if not t.done():
                t.cancel()
        if self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)


async def _await_or_timeout(coro: Any, seconds: float) -> None:
    task = asyncio.ensure_future(coro)
    timer = asyncio.create_task(asyncio.sleep(seconds))
    try:
        await asyncio.wait({task, timer}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for t in (task, timer):
            if not t.done():
                t.cancel()
        await asyncio.gather(task, timer, return_exceptions=True)


async def run_http_case(limits: Any, request_spec: Any, options_spec: Any, ctx: Context) -> Any:
    """Python mirror of ``runHttpCase`` in ``ts/scenarios.mjs`` (generic path ``model=False``)."""
    options = options_spec if isinstance(options_spec, dict) else {}
    sig_spec = options.get("signal")

    def log_server(harness: LoopbackHarness | None) -> None:
        if harness is not None:
            snap = {
                "requests": harness.state["requests"],
                "targetHits": harness.state["targetHits"],
                "details": harness.state["details"],
            }
        else:
            snap = {"requests": 0, "targetHits": 0, "details": []}
        ctx.doubles["log"].log("server", snap)

    harness: LoopbackHarness | None = None
    try:
        if options.get("server"):
            harness = await LoopbackHarness(
                options["server"], request_spec if isinstance(request_spec, dict) else {}
            ).start()

        if isinstance(request_spec, dict):
            req = dict(request_spec)
            req["url"] = _substitute_port(request_spec.get("url"), harness.port if harness else 0)
        else:
            req = request_spec

        outcome: Any = None
        failed = False
        try:
            if options.get("mode") == "raw":
                sig: Any
                if sig_spec and sig_spec.get("preAbort"):
                    c = FakeAbortController()
                    c.abort()
                    sig = c.signal
                elif sig_spec and isinstance(sig_spec.get("timeoutMs"), (int, float)) and not isinstance(sig_spec.get("timeoutMs"), bool):
                    sig = FakeTimeoutSignal(sig_spec["timeoutMs"])
                else:
                    sig = FakeAbortController().signal
                res = await request_http(limits, req, sig)
                outcome = {"status": res["status"], "body": res["body"]}
            else:
                el = HttpElement(limits)
                controller = FakeAbortController()
                if sig_spec and sig_spec.get("preAbort"):
                    controller.abort()
                pass_signal = (
                    sig_spec is not None
                    or options.get("signalArg") == "explicit"
                    or isinstance((sig_spec or {}).get("abortOn"), str)
                )

                def invoke() -> Any:
                    if pass_signal:
                        return el.request(req, controller.signal)
                    return el.request(req)

                abort_on = (sig_spec or {}).get("abortOn")
                if isinstance(abort_on, str):
                    pending_task = asyncio.create_task(invoke())
                    if harness is not None:
                        barrier = harness.request_seen.wait() if abort_on == "request-seen" else harness.active.wait()
                    else:
                        barrier = asyncio.sleep(2.0)
                    try:
                        await _await_or_timeout(barrier, 2.0)
                        controller.abort()
                        res = await pending_task
                    finally:
                        if not pending_task.done():
                            pending_task.cancel()
                            await asyncio.gather(pending_task, return_exceptions=True)
                    outcome = {"status": res["status"], "body": res["body"]}
                else:
                    res = await invoke()
                    outcome = {"status": res["status"], "body": res["body"]}
        except Exception as error:
            failed = True
            outcome = error

        if harness is not None and harness.state["requests"] == 0:
            await asyncio.sleep(0.025)
        log_server(harness)
        if harness is not None:
            with suppress(Exception):
                await harness.close()
            harness = None
        if failed:
            raise outcome
        return outcome
    finally:
        if harness is not None:
            with suppress(Exception):
                await harness.close()


async def observe_http_record(record: Any) -> Any:
    """Decode inputs, build whitelisted ``Context`` and run the async candidate observation."""
    args = [decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    ctx = Context(record.doubles)

    async def run(run_ctx: Context) -> Any:
        return await run_http_case(args[0], args[1], args[2], run_ctx)

    return await aobserve(run, ctx)


def observe_non_server_sync(record: Any, run: Any) -> Any:
    """Four-step synchronous driver: decode -> Context -> observe -> diff_observation."""
    args = [decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    ctx = Context(record.doubles)
    observation = observe(lambda run_ctx: run(run_ctx, args), ctx)
    diffs = diff_observation(record.expected, observation, "/actual")
    assert diffs == [], f"{record.case}: {diffs!r}"
    return observation


def load_http_reference_records() -> list[Any]:
    whitelist = records.load_doubles_whitelist(HTTP_DOUBLES_PATH)
    return load_records(HTTP_REFERENCE_A, whitelist=whitelist)


__all__ = [
    "HTTP_DOUBLES_PATH",
    "HTTP_REFERENCE_A",
    "LoopbackHarness",
    "FakeAbortController",
    "FakeAbortSignal",
    "FakeTimeoutSignal",
    "diff_observation",
    "load_http_reference_records",
    "observe_http_record",
    "observe_non_server_sync",
    "run_http_case",
]
