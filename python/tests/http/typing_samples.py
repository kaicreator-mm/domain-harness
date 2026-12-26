"""Typed usage samples for B07 public surface (executed by ``test_typing.py``)."""
from collections.abc import Mapping
from typing import Literal, assert_type

from domain_harness.base import UNDEFINED, Undefined
from domain_harness.http import (
    HttpElement,
    HttpLimits,
    HttpRequest,
    HttpResponse,
    request_http,
)


def sample_limit_and_request_types() -> tuple[HttpLimits, HttpRequest, HttpResponse]:
    limits: HttpLimits = {
        "requestBytes": 64,
        "responseBytes": 128,
        "timeoutMs": 1000,
        "allowTrustedHttp": True,
    }
    minimal_limits: HttpLimits = {"requestBytes": 1, "responseBytes": 1, "timeoutMs": 1}
    req: HttpRequest = {"url": "http://127.0.0.1:0/", "method": "GET"}
    post_req: HttpRequest = {
        "url": "http://127.0.0.1:0/",
        "method": "POST",
        "headers": {"content-type": "text/plain"},
        "body": "hello",
    }
    assert_type(limits["requestBytes"], int)
    assert_type(limits["responseBytes"], int)
    assert_type(limits["timeoutMs"], int)
    assert_type(limits.get("allowTrustedHttp", False), bool)
    assert_type(minimal_limits["timeoutMs"], int)
    assert_type(req["url"], str)
    assert_type(req["method"], Literal["GET", "POST"])
    assert_type(post_req.get("body", ""), str)
    assert_type(post_req.get("headers", {}), Mapping[str, str])
    return limits, req, {"status": 200, "body": "ok"}


async def check_async_request_types(url: str) -> None:
    el = HttpElement({"requestBytes": 32, "responseBytes": 256, "timeoutMs": 2000, "allowTrustedHttp": True})
    resp: HttpResponse = await el.request({"url": url, "method": "GET"})
    assert_type(resp, HttpResponse)
    assert_type(resp["status"], int)
    assert_type(resp["body"], str)

    sig = UNDEFINED
    assert_type(sig, Undefined)
    resp2: HttpResponse = await el.request({"url": url, "method": "GET"}, UNDEFINED)
    assert_type(resp2, HttpResponse)

    limits: HttpLimits = {"requestBytes": 32, "responseBytes": 256, "timeoutMs": 2000, "allowTrustedHttp": True}
    raw_resp = await request_http(limits, {"url": url, "method": "POST", "body": "x"}, UNDEFINED, False)
    assert_type(raw_resp, HttpResponse)
