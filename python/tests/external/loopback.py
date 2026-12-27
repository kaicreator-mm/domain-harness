"""In-process loopback harness for the N01 TS-reference replay (Python mirror of the
``startHarness`` inside ``python/tests/external/ts/scenarios.mjs``).

Binds only ``127.0.0.1`` with OS-assigned port 0, counts requests, records watched caller
headers plus exact body byte counts, and implements the route kinds used by the scenario
specs: ``workflow`` (parse the request, echo identity/correlation fields with ``$`` substitution,
stamp childRun/childScope/outcome), ``raw`` (fixed status/body, optional chunked fragments with
delays, ``neverRespond`` hold, over-long declared content-length), ``echo`` (verbatim body echo)
and ``destroy`` (reset the socket before reading). Ports never enter records.
"""
from __future__ import annotations

import asyncio
import json
from contextlib import suppress
import re
from typing import Any

from domain_harness.base import UNDEFINED
from domain_harness.base._numbers import js_number_to_string

_REQUEST_LINE_RE = re.compile(r"([A-Z]+) ([^ \t]+) HTTP/1\.[01]")
_DIGITS_RE = re.compile(r"[0-9]+")
_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")


def uid_form(value: Any) -> Any:
    """UUID v4 形式标记（与 TS ``uidForm`` 一致）：随机值不入记录。"""
    if isinstance(value, str) and _UUID_RE.fullmatch(value) is not None:
        return "<uuid4>"
    return value


def watched_keys(spec_headers: Any) -> list[str]:
    keys = {"content-type"}
    if isinstance(spec_headers, dict):
        keys.update(str(k).lower() for k in spec_headers.keys())
    return sorted(k for k in keys if k not in ("host", "connection", "content-length"))


def watched_header_object(headers_map: dict[str, str], keys: list[str]) -> dict[str, Any]:
    return {key: headers_map.get(key) for key in keys}


def norm_server_body(body: dict[str, Any]) -> dict[str, Any]:
    def field(name: str) -> Any:
        return body.get(name) if name in body else None

    return {
        "contract": field("contract"),
        "revision": field("revision"),
        "packagePin": field("packagePin"),
        "correlation": uid_form(field("correlation")),
        "parentRun": uid_form(field("parentRun")),
        "parentScope": uid_form(field("parentScope")),
        "input": field("input"),
    }


def sub_value(value: Any, q: dict[str, Any]) -> Any:
    """声明式 ``$`` 替换（TS ``subValue``）：``$correlation`` 等读请求字段，``$undefined`` 为
    undefined 哨兵，``$cycle`` 造自引用对象。"""
    if isinstance(value, str) and value.startswith("$"):
        key = value[1:]
        if key == "cycle":
            cyclic: dict[str, Any] = {}
            cyclic["self"] = cyclic
            return cyclic
        if key == "undefined":
            return UNDEFINED
        return q.get(key)
    if isinstance(value, list):
        return [sub_value(item, q) for item in value]
    if isinstance(value, dict):
        return {k: sub_value(v, q) for k, v in value.items()}
    return value


def build_workflow_reply(route: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    """TS ``buildWorkflowReply``：身份/关联字段缺省回显请求值，覆盖值经 ``$`` 替换。"""

    def pick_field(name: str) -> Any:
        if name in route:
            return sub_value(route[name], body)
        return body.get(name)

    return {
        "contract": pick_field("contract"),
        "revision": pick_field("revision"),
        "packagePin": pick_field("packagePin"),
        "correlation": pick_field("correlation"),
        "parentRun": pick_field("parentRun"),
        "parentScope": pick_field("parentScope"),
        "childRun": sub_value(route["childRun"], body),
        "childScope": sub_value(route["childScope"], body),
        "outcome": sub_value(route["outcome"], body),
    }


class ExternalHarness:
    """TS 场景 harness 的 Python 等价物；一个用例一个路由。"""

    def __init__(self, route: dict[str, Any], spec_headers: Any) -> None:
        self.route = route if isinstance(route, dict) else {}
        self.kind = self.route.get("kind", "raw")
        self.keys = watched_keys(spec_headers)
        self.state: dict[str, Any] = {"requests": 0, "details": []}
        self.request_seen = asyncio.Event()
        self.closed = asyncio.Event()
        self.port = 0
        self._server: asyncio.AbstractServer | None = None
        self._tasks: set[asyncio.Task] = set()
        self._writers: set[asyncio.StreamWriter] = set()

    async def start(self) -> "ExternalHarness":
        self._server = await asyncio.start_server(self._on_client, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    def _on_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._writers.add(writer)
        if self.kind == "destroy":
            # destroy 路由：连接即复位，不读取请求（服务端请求数保持 0）。
            with suppress(Exception):
                writer.transport.abort()
            return
        task = asyncio.create_task(self._handle_client(reader, writer))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            await self._handle_request(reader, writer)
        except Exception:
            return
        finally:
            self._writers.discard(writer)
            with suppress(Exception):
                writer.close()

    async def _read_request(self, reader: asyncio.StreamReader) -> tuple[str, str, dict[str, str], bytes] | None:
        try:
            raw_head = await reader.readuntil(b"\r\n\r\n")
        except Exception:
            return None
        head_text = raw_head[:-4].decode("latin-1")
        lines = head_text.split("\r\n")
        headers_map: dict[str, str] = {}
        for hline in lines[1:]:
            idx = hline.find(":")
            if idx <= 0:
                continue
            headers_map[hline[:idx].lower()] = hline[idx + 1:].strip(" \t")
        cl_header = headers_map.get("content-length", "0")
        length = int(cl_header) if _DIGITS_RE.fullmatch(cl_header) else 0
        body = await reader.readexactly(length) if length > 0 else b""
        m = _REQUEST_LINE_RE.fullmatch(lines[0] if lines else "")
        if m is None:
            return None
        return m.group(1), m.group(2), headers_map, body

    async def _handle_request(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        read = await self._read_request(reader)
        if read is None:
            return
        method, raw_path, headers_map, body = read
        route = self.route
        parsed_body: dict[str, Any] | None = None
        if route.get("kind") in ("workflow", "echo"):
            try:
                candidate = json.loads(body.decode("utf-8"))
                parsed_body = candidate if isinstance(candidate, dict) else None
            except Exception:
                parsed_body = None
        self.state["requests"] += 1
        entry: dict[str, Any] = {"method": method, "path": raw_path, "bodyBytes": len(body)}
        if parsed_body is not None:
            entry["bodyJson"] = norm_server_body(parsed_body)
        entry["headers"] = watched_header_object(headers_map, self.keys)
        self.state["details"].append(entry)
        self.request_seen.set()

        if route.get("neverRespond"):
            await self._wait_client_close_or_hold(reader, route.get("holdMs", 5000))
            return

        if route.get("kind") == "echo":
            payload = body
            head = _format_head(200, {"content-length": str(len(payload))})
            writer.write(head + payload)
            await writer.drain()
            return

        if route.get("kind") == "workflow":
            payload = json.dumps(build_workflow_reply(route, parsed_body or {}), separators=(",", ":")).encode("utf-8")
            head = _format_head(200, {"content-length": str(len(payload))})
            writer.write(head + payload)
            await writer.drain()
            return

        # raw 路由：固定状态与响应体（可分片、可声明超长 content-length）。
        status = int(route["status"]) if route.get("status") is not None else 200
        segs: list[bytes] = []
        if isinstance(route.get("chunks"), list):
            for chunk in route["chunks"]:
                if isinstance(chunk, dict) and "hex" in chunk:
                    segs.append(bytes.fromhex(chunk["hex"]))
                else:
                    segs.append(str(chunk).encode("utf-8"))
        elif route.get("body") is not None:
            segs.append(str(route["body"]).encode("utf-8"))
        total = sum(len(seg) for seg in segs)
        resp_headers: dict[str, str] = {str(k).lower(): str(v) for k, v in (route.get("headers") or {}).items()}
        if route.get("declaredContentLength") is not None:
            # TS ``String(n)``：JSON 数值解码为 float，用 js_number_to_string 保持整数口径。
            declared = route["declaredContentLength"]
            resp_headers["content-length"] = js_number_to_string(declared) if isinstance(declared, float) else str(declared)
        elif status in (204, 205, 304):
            resp_headers.pop("content-length", None)
        else:
            resp_headers.setdefault("content-length", str(total))
        writer.write(_format_head(status, resp_headers))
        await writer.drain()
        delay = route.get("chunkDelayMs", 0) or 0
        for i, seg in enumerate(segs):
            writer.write(seg)
            await writer.drain()
            if delay > 0 and i + 1 < len(segs):
                await asyncio.sleep(delay / 1000.0)

    async def _wait_client_close_or_hold(self, reader: asyncio.StreamReader, hold_ms: float) -> None:
        eof_task = asyncio.create_task(reader.read(1))
        hold_task = asyncio.create_task(asyncio.sleep(hold_ms / 1000.0))
        try:
            await asyncio.wait({eof_task, hold_task}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for t in (eof_task, hold_task):
                if not t.done():
                    t.cancel()
            await asyncio.gather(eof_task, hold_task, return_exceptions=True)

    async def close(self) -> None:
        self.closed.set()
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        for writer in list(self._writers):
            with suppress(Exception):
                writer.close()
        for task in list(self._tasks):
            if not task.done():
                task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)


def _format_head(status: int, headers: dict[str, str]) -> bytes:
    out = bytearray(f"HTTP/1.1 {status} Response\r\n".encode("latin-1"))
    for k, v in headers.items():
        out += f"{k}: {v}\r\n".encode("latin-1")
    out += b"\r\n"
    return bytes(out)
