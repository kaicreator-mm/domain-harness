"""Typing sample execution and negative-shape checks for B07 types and limits."""
from __future__ import annotations

import ast
import asyncio
from pathlib import Path
import typing

import pytest

from domain_harness.base import UNDEFINED
from domain_harness.http import HttpElement, HttpLimits, HttpRequest, HttpResponse

from . import typing_samples
from .loopback import LoopbackHarness

SAMPLE_PATH = Path(typing_samples.__file__).resolve()


def test_typing_samples_use_assert_type_and_run_against_loopback() -> None:
    limits, req, resp = typing_samples.sample_limit_and_request_types()
    assert limits["allowTrustedHttp"] is True
    assert req["method"] == "GET"
    assert resp == {"status": 200, "body": "ok"}

    source = SAMPLE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(SAMPLE_PATH))
    calls = [
        n for n in ast.walk(tree)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "assert_type"
    ]
    assert len(calls) >= 15

    async def run_samples() -> None:
        harness = await LoopbackHarness({}, {}).start()
        try:
            url = f"http://127.0.0.1:{harness.port}/echo"
            await typing_samples.check_async_request_types(url)
        finally:
            await harness.close()

    asyncio.run(run_samples())


def test_typed_dict_optional_and_literal_modifiers_survive_runtime() -> None:
    hints_extra = typing.get_type_hints(HttpLimits, include_extras=True)
    assert typing.get_origin(hints_extra["allowTrustedHttp"]) is typing.NotRequired
    hints_req = typing.get_type_hints(HttpRequest, include_extras=True)
    assert typing.get_origin(hints_req["headers"]) is typing.NotRequired
    assert typing.get_origin(hints_req["body"]) is typing.NotRequired
    method_extra = typing.get_type_hints(HttpRequest, include_extras=True)["method"]
    assert typing.get_origin(method_extra) is typing.Literal
    assert set(typing.get_args(method_extra)) == {"GET", "POST"}
    assert HttpResponse.__required_keys__ == frozenset({"status", "body"})
    # Keyword construction returns plain dicts with exact TS field names.
    td = HttpLimits(requestBytes=5, responseBytes=6, timeoutMs=7)
    assert isinstance(td, dict) and set(td) == {"requestBytes", "responseBytes", "timeoutMs"}
    assert UNDEFINED is not None


def test_limits_negative_shapes_rejected_with_http_invalid_limit() -> None:
    base = {"requestBytes": 10, "responseBytes": 10, "timeoutMs": 10}
    bad_limits = [
        {},
        {"responseBytes": 10, "timeoutMs": 10},
        {"requestBytes": 10, "timeoutMs": 10},
        {**base, "requestBytes": None},
        {**base, "responseBytes": "64"},
        {**base, "timeoutMs": 2**31},
        {**base, "allowTrustedHttp": 0},
        {**base, "allowTrustedHttp": None},
        {**base, "requestBytes": float("inf")},
        {**base, "requestBytes": float("nan")},
        {**base, "requestBytes": 2**53},
        {**base, "allowTrustedHttp": "false"},
        None,
    ]
    for bad in bad_limits:
        with pytest.raises(Exception) as exc_info:
            HttpElement(bad)
        assert str(exc_info.value) == "HTTP_INVALID_LIMIT"
        assert exc_info.value.__cause__ is None


def test_request_and_body_negative_shapes_rejected_at_runtime() -> None:
    el = HttpElement({"requestBytes": 10, "responseBytes": 64, "timeoutMs": 200, "allowTrustedHttp": True})

    async def run_bad():
        cases = [
            {"url": "not a url", "method": "GET"},
            {"url": "ftp://127.0.0.1/x", "method": "GET"},
            {"url": "http://127.0.0.1:1/", "method": "GET"},
            {"url": "http://127.0.0.1:1/", "method": "PUT"},
            {"url": "http://127.0.0.1:1/", "method": "POST", "body": 123},
        ]
        denied_el = HttpElement({"requestBytes": 10, "responseBytes": 64, "timeoutMs": 200})
        for req in cases:
            with pytest.raises(Exception) as exc_info:
                await denied_el.request(req)
            assert str(exc_info.value) == "HTTP_INVALID_REQUEST"
        with pytest.raises(Exception) as exc_info:
            await denied_el.request({"url": "https://127.0.0.1:1/", "method": "GET", "body": b"bytes"})
        assert str(exc_info.value) == "HTTP_INVALID_REQUEST"
        with pytest.raises(Exception) as exc_info:
            await el.request(None)
        assert str(exc_info.value) == "HTTP_TRANSPORT_FAILED"

    asyncio.run(run_bad())
