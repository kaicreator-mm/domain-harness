"""Loopback model server double for the M01 ``model-run`` family (Python mirror of the
``startModelServer`` / ``respondModelRoute`` / ``redactAuth`` helpers in ``ts/scenarios.mjs``).

Implemented on asyncio streams (the stdlib ``http`` module is shadowed inside pytest by the
``tests.http`` package, the same reason B07's loopback avoids it). Binds 127.0.0.1 with an
OS-assigned port; the port itself never enters any projection (recorded details carry
method/path/selected headers/request body bytes only, and authorization / x-api-key values are
replaced by ``<redacted>``). Route specs are the same declarative shapes the TS side encodes in
``case.input``: ``{status?, headers?, body?, firstStatus?, firstBody?, destroy?, holdMs?}`` —
``first*`` applies to the first request only, ``destroy`` aborts the connection right after the
request lands, ``holdMs`` holds without responding then aborts.
"""
from __future__ import annotations

import asyncio
from typing import Any

_REDACTED = "<redacted>"


def redact_auth(value: str | None) -> str | None:
    if value is None:
        return None
    if value.startswith("Bearer "):
        return "Bearer <redacted>"
    return _REDACTED


def substitute_port(url: Any, port: int) -> Any:
    if not isinstance(url, str):
        return url
    return url.replace("127.0.0.1:0", f"127.0.0.1:{port}")


class ModelServerHarness:
    """One loopback server per case; ``close`` aborts every tracked connection."""

    def __init__(self, spec: dict[str, Any], state: dict[str, Any], fx: Any, request_seen: asyncio.Event) -> None:
        self._spec = spec
        self._state = state
        self._fx = fx
        self._request_seen = request_seen
        self._writers: set[Any] = set()
        self._server: asyncio.AbstractServer | None = None
        self.port = -1

    @classmethod
    async def create(cls, spec: dict[str, Any], state: dict[str, Any], fx: Any, request_seen: asyncio.Event) -> "ModelServerHarness":
        harness = cls(spec, state, fx, request_seen)
        harness._server = await asyncio.start_server(harness._on_request, "127.0.0.1", 0)
        harness.port = harness._server.sockets[0].getsockname()[1]
        return harness

    async def _on_request(self, reader: asyncio.StreamReader, writer: Any) -> None:
        self._writers.add(writer)
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=10.0)
        except Exception:
            await self._close_writer(writer)
            return
        lines = head.decode("latin1").split("\r\n")
        request_line = lines[0] if lines else ""
        parts = request_line.split(" ")
        method = parts[0] if parts else ""
        path = parts[1] if len(parts) > 1 else ""
        headers: dict[str, str] = {}
        for line in lines[1:]:
            if ":" in line:
                key, _, value = line.partition(":")
                headers[key.strip().lower()] = value.strip()
        length_header = headers.get("content-length")
        length = int(length_header) if length_header and length_header.isdigit() else 0
        body = (await asyncio.wait_for(reader.readexactly(length), timeout=10.0)).decode("utf-8") if length else ""
        state = self._state
        state["requests"] += 1
        self._fx("http-request")
        state["details"].append({
            "method": method,
            "path": path,
            "contentType": headers.get("content-type"),
            "authorization": redact_auth(headers.get("authorization")),
            "xApiKey": None if headers.get("x-api-key") is None else _REDACTED,
            "anthropicVersion": headers.get("anthropic-version"),
            "bodyBytes": len(body.encode("utf-8")),
            "body": body,
        })
        self._request_seen.set()
        await self._respond(writer)

    async def _respond(self, writer: Any) -> None:
        route = self._spec.get("route") or {}
        use = route
        if (route.get("firstStatus") is not None or route.get("firstBody") is not None) and len(self._state["details"]) == 1:
            use = {"body": route.get("firstBody") or ""}
            if route.get("firstStatus") is not None:
                use["status"] = route["firstStatus"]
            if route.get("headers") is not None:
                use["headers"] = route["headers"]
        try:
            if use.get("destroy"):
                await self._close_writer(writer, reset=True)
                return
            hold_ms = use.get("holdMs")
            if hold_ms is not None:
                await asyncio.sleep(float(hold_ms) / 1000.0)
                await self._close_writer(writer, reset=True)
                return
            status = int(use.get("status", 200))  # TV 线码把整数码还原为 float
            payload = (use.get("body") or "").encode("utf-8")
            head_lines = [f"HTTP/1.1 {status} OK"]
            headers = use.get("headers")
            if headers is not None:
                for key, value in headers.items():
                    head_lines.append(f"{key}: {value}")
            else:
                head_lines.append("content-type: application/json")
            head_lines.append(f"content-length: {len(payload)}")
            writer.write(("\r\n".join(head_lines) + "\r\n\r\n").encode("latin1"))
            if payload:
                writer.write(payload)
            await writer.drain()
            await self._close_writer(writer)
        except (ConnectionError, OSError):
            pass

    async def _close_writer(self, writer: Any, reset: bool = False) -> None:
        try:
            if reset:
                writer.transport.abort()
            else:
                writer.close()
                await writer.wait_closed()
        except (ConnectionError, OSError, AttributeError):
            pass
        finally:
            self._writers.discard(writer)

    async def close(self) -> None:
        for writer in list(self._writers):
            await self._close_writer(writer, reset=True)
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
