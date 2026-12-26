"""Public HTTP boundary types (B07; TS ``standard-http.ts`` interfaces).

Field names keep the TS camelCase spelling (L2 §1). This module intentionally avoids postponed
annotations so ``TypedDict`` ``NotRequired`` markers and ``__required_keys__`` are evaluated at
runtime.
"""
from collections.abc import Mapping
from typing import Literal, NotRequired, TypedDict

__all__ = ["HttpLimits", "HttpRequest", "HttpResponse"]


class HttpLimits(TypedDict):
    """通用 HTTP 调用的有限字节、时间及可信端点策略。"""

    requestBytes: int
    responseBytes: int
    timeoutMs: int
    allowTrustedHttp: NotRequired[bool]


class HttpRequest(TypedDict):
    """由可信宿主指定的 HTTP 请求。"""

    url: str
    method: Literal["GET", "POST"]
    headers: NotRequired[Mapping[str, str]]
    body: NotRequired[str]


class HttpResponse(TypedDict):
    """实际 HTTP 状态与有界 UTF-8 响应；非成功状态不等于传输失败。"""

    status: int
    body: str
