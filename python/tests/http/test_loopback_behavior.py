"""B07 loopback behavioral tests with hand-derived expectations (no TS recorder needed to run)."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
import socket
import time
import traceback
from types import SimpleNamespace
from typing import Any, AsyncIterator, Callable

import pytest

from domain_harness.http import HttpElement, request_http

from .loopback import LoopbackHarness, FakeAbortController


@asynccontextmanager
async def custom_server(handler: Callable[[asyncio.StreamReader, asyncio.StreamWriter], Any]) -> AsyncIterator[int]:
    tasks: set[asyncio.Task] = set()
    writers: set[asyncio.StreamWriter] = set()

    async def _guarded(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        try:
            await handler(r, w)
        except Exception:
            return
        finally:
            writers.discard(w)
            with suppress(Exception):
                w.close()

    def on_client(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        writers.add(w)
        t = asyncio.create_task(_guarded(r, w))
        tasks.add(t)
        t.add_done_callback(tasks.discard)

    server = await asyncio.start_server(on_client, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        yield port
    finally:
        server.close()
        await server.wait_closed()
        for w in list(writers):
            with suppress(Exception):
                w.close()
        for t in list(tasks):
            if not t.done():
                t.cancel()
        if tasks:
            await asyncio.gather(*list(tasks), return_exceptions=True)


def http_response(status: int, body: bytes, extra_headers: str = "") -> bytes:
    cl = f"Content-Length: {len(body)}\r\n"
    return f"HTTP/1.1 {status} Reason\r\n{cl}{extra_headers}Connection: close\r\n\r\n".encode("latin-1") + body


async def expect_error(coro: Any, code: str) -> BaseException:
    try:
        await coro
    except Exception as exc:
        assert str(exc) == code, f"expected {code}, got {str(exc)!r} ({type(exc).__name__})"
        return exc
    raise AssertionError(f"expected {code}, but request returned successfully")


def test_sequential_non2xx_statuses_and_request_counts(recwarn) -> None:
    async def main() -> None:
        plan = [
            (200, "ok-200"),
            (201, "created"),
            (301, "moved"),
            (404, "missing-中"),
            (409, "conflict"),
            (422, "unprocessable"),
            (500, "boom"),
            (503, "down"),
        ]
        hits: list[str] = []

        async def handler(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
            head = await r.readuntil(b"\r\n\r\n")
            path = head.split(b" ")[1].decode("ascii")
            hits.append(path)
            idx = len(hits) - 1
            status, text = plan[idx]
            w.write(http_response(status, text.encode("utf-8")))
            await w.drain()

        async with custom_server(handler) as port:
            el = HttpElement({"requestBytes": 64, "responseBytes": 1024, "timeoutMs": 2000, "allowTrustedHttp": True})
            for status, text in plan:
                out = await el.request({"url": f"http://127.0.0.1:{port}/p/{status}", "method": "GET"})
                assert out == {"status": status, "body": text}
            assert len(hits) == len(plan)
            assert hits == [f"/p/{s}" for s, _ in plan]

    asyncio.run(main())
    assert len(recwarn) == 0


def test_stream_and_content_length_boundaries_and_precheck_speed() -> None:
    async def main() -> None:
        body_1024 = b"a" * 1024
        state = {"requests": 0}

        async def handler(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
            head = await r.readuntil(b"\r\n\r\n")
            path = head.split(b" ")[1].decode("ascii")
            state["requests"] += 1
            if path == "/cl-exact":
                w.write(http_response(200, body_1024))
            elif path == "/cl-big-hang":
                w.write(b"HTTP/1.1 200 OK\r\nContent-Length: 5000\r\nConnection: close\r\n\r\n")
                await w.drain()
                await asyncio.sleep(3.0)
                return
            elif path == "/chunk-exact":
                w.write(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n")
                for _ in range(32):
                    w.write(b"20\r\n" + b"a" * 32 + b"\r\n")
                w.write(b"0\r\n\r\n")
            elif path == "/chunk-over":
                w.write(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n")
                for _ in range(33):
                    w.write(b"20\r\n" + b"a" * 32 + b"\r\n")
                w.write(b"0\r\n\r\n")
            elif path == "/chunk-bad-size":
                w.write(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\nZZZ\r\nnot hex\r\n0\r\n\r\n")
            elif path == "/chunk-truncated":
                w.write(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n5\r\nhello\r\n")
            await w.drain()

        async with custom_server(handler) as port:
            el = HttpElement({"requestBytes": 64, "responseBytes": 1024, "timeoutMs": 2000, "allowTrustedHttp": True})
            url = f"http://127.0.0.1:{port}"
            assert await el.request({"url": url + "/cl-exact", "method": "GET"}) == {"status": 200, "body": "a" * 1024}
            assert await el.request({"url": url + "/chunk-exact", "method": "GET"}) == {"status": 200, "body": "a" * 1024}
            await expect_error(el.request({"url": url + "/chunk-over", "method": "GET"}), "HTTP_BYTE_LIMIT")
            await expect_error(el.request({"url": url + "/chunk-bad-size", "method": "GET"}), "HTTP_TRANSPORT_FAILED")
            await expect_error(el.request({"url": url + "/chunk-truncated", "method": "GET"}), "HTTP_TRANSPORT_FAILED")

            t0 = time.monotonic()
            await expect_error(el.request({"url": url + "/cl-big-hang", "method": "GET"}), "HTTP_BYTE_LIMIT")
            assert time.monotonic() - t0 < 1.0, "content-length precheck must reject before reading body"
            assert state["requests"] == 6

    asyncio.run(main())


def test_response_header_casing_and_content_length_format_edges() -> None:
    async def main() -> None:
        async def handler(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
            head = await r.readuntil(b"\r\n\r\n")
            path = head.split(b" ")[1].decode("ascii")
            if path == "/mixed-cl":
                w.write(b"HTTP/1.1 200 OK\r\ncOnTeNt-LeNgTh: 4\r\nConnection: close\r\n\r\ntest")
            elif path == "/zeros-cl":
                w.write(b"HTTP/1.1 200 OK\r\nContent-Length: 0000\r\nConnection: close\r\n\r\n")
            elif path == "/mixed-te":
                w.write(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: ChUnKeD\r\nConnection: close\r\n\r\n3\r\nabc\r\n3\r\ndef\r\n0\r\n\r\n")
            elif path == "/tab-cl":
                w.write(b"HTTP/1.1 200 OK\r\nContent-Length:\t4\t\r\nConnection: close\r\n\r\ntest")
            await w.drain()

        async with custom_server(handler) as port:
            el = HttpElement({"requestBytes": 64, "responseBytes": 64, "timeoutMs": 2000, "allowTrustedHttp": True})
            base = f"http://127.0.0.1:{port}"
            assert await el.request({"url": base + "/mixed-cl", "method": "GET"}) == {"status": 200, "body": "test"}
            assert await el.request({"url": base + "/zeros-cl", "method": "GET"}) == {"status": 200, "body": ""}
            assert await el.request({"url": base + "/mixed-te", "method": "GET"}) == {"status": 200, "body": "abcdef"}
            await expect_error(el.request({"url": base + "/tab-cl", "method": "GET"}), "HTTP_TRANSPORT_FAILED")

    asyncio.run(main())


def test_concurrent_requests_on_one_element_are_isolated() -> None:
    async def main() -> None:
        harness = await LoopbackHarness({"kind": "http", "routes": {"/echo": {"echo": True}}}, {}).start()
        try:
            el = HttpElement({"requestBytes": 256, "responseBytes": 1024, "timeoutMs": 3000, "allowTrustedHttp": True})
            url = f"http://127.0.0.1:{harness.port}/echo"
            bodies = [f"payload-{i}-中文-🚀" for i in range(12)]
            results = await asyncio.gather(*[
                el.request({"url": url, "method": "POST", "body": b}) for b in bodies
            ])
            assert results == [{"status": 200, "body": b} for b in bodies]
            assert harness.state["requests"] == 12
        finally:
            await harness.close()

    asyncio.run(main())


def test_limits_snapshot_frozen_and_caller_dict_unmodified() -> None:
    async def main() -> None:
        caller_limits: dict[str, Any] = {
            "requestBytes": 64.0, "responseBytes": 256, "timeoutMs": 2000, "allowTrustedHttp": True
        }
        snapshot_before = dict(caller_limits)
        el = HttpElement(caller_limits)
        assert caller_limits == snapshot_before, "constructor must not mutate caller limits dict"

        caller_limits["responseBytes"] = 1
        caller_limits["requestBytes"] = 0
        caller_limits["timeoutMs"] = 1
        caller_limits["allowTrustedHttp"] = False

        harness = await LoopbackHarness({}, {}).start()
        try:
            out = await el.request({"url": f"http://127.0.0.1:{harness.port}/status", "method": "GET"})
            assert out == {"status": 200, "body": "ok"}
        finally:
            await harness.close()

    asyncio.run(main())


async def _abortable_body_server(ready_event: asyncio.Event, closed_event: asyncio.Event):
    async def handler(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        await r.readuntil(b"\r\n\r\n")
        w.write(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n1\r\nx\r\n")
        await w.drain()
        ready_event.set()
        closed_cleanly = False
        with suppress(Exception):
            data = await asyncio.wait_for(_server_eof_read(r), timeout=3.0)
            closed_cleanly = data == b""
        if closed_cleanly:
            closed_event.set()

    cm = custom_server(handler)
    port = await cm.__aenter__()
    return cm, port


async def _server_eof_read(r: asyncio.StreamReader) -> bytes:
    try:
        return await r.read(64)
    except ConnectionResetError:
        return b""


def test_signal_abort_closes_tcp_connection_and_duck_typed_signal_works() -> None:
    async def main() -> None:
        # 1. Controller-like signal with event-driven wait_aborted.
        ready1, closed1 = asyncio.Event(), asyncio.Event()
        cm1, port1 = await _abortable_body_server(ready1, closed1)
        try:
            controller = FakeAbortController()
            el = HttpElement({"requestBytes": 64, "responseBytes": 1024, "timeoutMs": 5000, "allowTrustedHttp": True})
            task = asyncio.create_task(el.request({"url": f"http://127.0.0.1:{port1}/a", "method": "GET"}, controller.signal))
            await asyncio.wait_for(ready1.wait(), timeout=2.0)
            controller.abort()
            await expect_error(task, "HTTP_CANCELLED")
            await asyncio.wait_for(closed1.wait(), timeout=2.0)
        finally:
            await cm1.__aexit__(None, None, None)

        # 2. Plain object with only `.aborted` attribute -> polling fallback and immediate close.
        ready2, closed2 = asyncio.Event(), asyncio.Event()
        cm2, port2 = await _abortable_body_server(ready2, closed2)
        try:
            plain_sig = SimpleNamespace(aborted=False)
            el = HttpElement({"requestBytes": 64, "responseBytes": 1024, "timeoutMs": 5000, "allowTrustedHttp": True})
            task2 = asyncio.create_task(el.request({"url": f"http://127.0.0.1:{port2}/b", "method": "GET"}, plain_sig))
            await asyncio.wait_for(ready2.wait(), timeout=2.0)
            plain_sig.aborted = True
            await expect_error(task2, "HTTP_CANCELLED")
            await asyncio.wait_for(closed2.wait(), timeout=2.0)
        finally:
            await cm2.__aexit__(None, None, None)

    asyncio.run(main())


def test_timeout_closes_tcp_connection() -> None:
    async def main() -> None:
        ready, closed = asyncio.Event(), asyncio.Event()
        cm, port = await _abortable_body_server(ready, closed)
        try:
            el = HttpElement({"requestBytes": 64, "responseBytes": 1024, "timeoutMs": 100, "allowTrustedHttp": True})
            t0 = time.monotonic()
            await expect_error(el.request({"url": f"http://127.0.0.1:{port}/slow", "method": "GET"}), "HTTP_TIMEOUT")
            elapsed = time.monotonic() - t0
            assert 0.08 <= elapsed < 2.0
            await asyncio.wait_for(closed.wait(), timeout=2.0)
        finally:
            await cm.__aexit__(None, None, None)

    asyncio.run(main())


def test_external_asyncio_task_cancellation_propagates_and_closes_connection() -> None:
    async def main() -> None:
        ready, closed = asyncio.Event(), asyncio.Event()
        cm, port = await _abortable_body_server(ready, closed)
        try:
            el = HttpElement({"requestBytes": 64, "responseBytes": 1024, "timeoutMs": 5000, "allowTrustedHttp": True})
            base_task_count = len(asyncio.all_tasks())
            task = asyncio.create_task(el.request({"url": f"http://127.0.0.1:{port}/c", "method": "GET"}))
            await asyncio.wait_for(ready.wait(), timeout=2.0)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert task.cancelled()
            await asyncio.wait_for(closed.wait(), timeout=2.0)
            await asyncio.sleep(0.05)
            assert len(asyncio.all_tasks()) <= base_task_count
        finally:
            await cm.__aexit__(None, None, None)

    asyncio.run(main())


def test_repeated_cancel_and_timeout_leave_no_leaked_tasks_or_warnings(recwarn) -> None:
    async def main() -> None:
        harness = await LoopbackHarness({
            "kind": "http",
            "routes": {
                "/slow": {"omitContentLength": True, "rawChunks": [b"x"], "holdOpen": True, "holdMs": 3000},
                "/echo": {"echo": True},
            },
        }, {}).start()
        base_tasks = len(asyncio.all_tasks())
        try:
            url = f"http://127.0.0.1:{harness.port}/slow"
            echo_url = f"http://127.0.0.1:{harness.port}/echo"
            el = HttpElement({"requestBytes": 64, "responseBytes": 1024, "timeoutMs": 40, "allowTrustedHttp": True})
            pre_aborted = FakeAbortController()
            pre_aborted.abort()
            for i in range(12):
                if i % 3 == 0:
                    await expect_error(el.request({"url": url, "method": "GET"}), "HTTP_TIMEOUT")
                elif i % 3 == 1:
                    await expect_error(el.request({"url": echo_url, "method": "GET"}, pre_aborted.signal), "HTTP_CANCELLED")
                else:
                    el_ok = HttpElement({"requestBytes": 64, "responseBytes": 1024, "timeoutMs": 500, "allowTrustedHttp": True})
                    out = await el_ok.request({"url": echo_url, "method": "GET"})
                    assert out == {"status": 200, "body": ""}
            await asyncio.sleep(0.05)
            assert len(asyncio.all_tasks()) == base_tasks, f"leaked tasks: {asyncio.all_tasks()}"
        finally:
            await harness.close()

    asyncio.run(main())
    assert len(recwarn) == 0


def test_placeholder_credentials_never_leak_in_errors_fields_or_tracebacks() -> None:
    token = "test-token"
    auth_value = "Bearer " + token

    async def main() -> None:
        async def handler(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
            head = await r.readuntil(b"\r\n\r\n")
            path = head.split(b" ")[1].decode("latin-1").split("?")[0]
            if path == "/reset":
                w.transport.abort()
                return
            if path == "/badutf8":
                w.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\n\xff\xfe")
            elif path == "/bigcl":
                w.write(b"HTTP/1.1 200 OK\r\nContent-Length: 500\r\nConnection: close\r\n\r\n")
            elif path == "/slow":
                w.write(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n1\r\nx\r\n")
                await asyncio.sleep(2.0)
            await w.drain()

        async with custom_server(handler) as port:
            headers = {"authorization": auth_value, "x-api-key": token}
            cases = [
                ({"url": f"http://127.0.0.1:{port}/reset?token={token}", "method": "POST", "headers": headers, "body": token},
                 {"timeoutMs": 1000}, "HTTP_TRANSPORT_FAILED"),
                ({"url": f"http://127.0.0.1:{port}/badutf8", "method": "GET", "headers": headers},
                 {"timeoutMs": 1000}, "HTTP_INVALID_RESPONSE"),
                ({"url": f"http://127.0.0.1:{port}/bigcl", "method": "GET", "headers": headers},
                 {"timeoutMs": 1000}, "HTTP_BYTE_LIMIT"),
                ({"url": f"http://127.0.0.1:{port}/slow", "method": "GET", "headers": headers},
                 {"timeoutMs": 80}, "HTTP_TIMEOUT"),
            ]
            for req, limit_patch, expected_code in cases:
                limits = {"requestBytes": 1024, "responseBytes": 64, **limit_patch, "allowTrustedHttp": True}
                el = HttpElement(limits)
                exc = await expect_error(el.request(req), expected_code)
                assert vars(exc) == {}
                assert getattr(exc, "name", None) == "Error"
                tb_text = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
                for forbidden_text in (token, "Bearer", "127.0.0.1", str(port)):
                    assert forbidden_text not in str(exc), (expected_code, forbidden_text, str(exc))
                    assert forbidden_text not in repr(exc), (expected_code, forbidden_text)
                    assert forbidden_text not in tb_text, (expected_code, forbidden_text, tb_text)
                assert exc.__cause__ is None

    asyncio.run(main())


def test_request_http_module_seam_generic_path_and_errors() -> None:
    async def main() -> None:
        harness = await LoopbackHarness({
            "kind": "http",
            "routes": {
                "/status": {"status": 422, "body": "no"},
                "/hang": {"neverRespond": True, "holdMs": 3000},
            },
        }, {}).start()
        port = harness.port
        limits = {"requestBytes": 8, "responseBytes": 64, "timeoutMs": 2000, "allowTrustedHttp": True}
        try:
            url = f"http://127.0.0.1:{port}/status"
            out = await request_http(limits, {"url": url, "method": "GET"}, FakeAbortController().signal)
            assert out == {"status": 422, "body": "no"}

            pre = FakeAbortController()
            pre.abort()
            await expect_error(request_http(limits, {"url": url, "method": "GET"}, pre.signal), "HTTP_CANCELLED")

            before = harness.state["requests"]
            await expect_error(
                request_http(limits, {"url": url, "method": "POST", "body": "123456789"}, FakeAbortController().signal),
                "HTTP_BYTE_LIMIT",
            )
            await asyncio.sleep(0.03)
            assert harness.state["requests"] == before

            # Mid-body signal abort through module-level request_http -> HTTP_CANCELLED.
            ctrl = FakeAbortController()
            slow_url = f"http://127.0.0.1:{port}/hang"
            task = asyncio.create_task(request_http(limits, {"url": slow_url, "method": "GET"}, ctrl.signal))
            await asyncio.sleep(0.05)
            ctrl.abort()
            await expect_error(task, "HTTP_CANCELLED")
        finally:
            await harness.close()

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        closed_port = sock.getsockname()[1]
        sock.close()
        el = HttpElement({"requestBytes": 8, "responseBytes": 64, "timeoutMs": 5000, "allowTrustedHttp": True})
        t0 = time.monotonic()
        exc = await expect_error(
            el.request({"url": f"http://127.0.0.1:{closed_port}/", "method": "GET"}), "HTTP_TRANSPORT_FAILED"
        )
        assert time.monotonic() - t0 < 4.5, "connection refusal must surface as transport failure, not timeout"
        assert str(closed_port) not in str(exc)
        assert exc.__cause__ is None

    asyncio.run(main())
