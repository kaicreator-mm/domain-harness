"""http_workflow_transport（移植 standard-workflow-http.ts:8-14）。

返回 async 传输函数 ``(request, signal) => ...``：``http.request({url, method: "POST",
headers: {...headers, "content-type": "application/json"}, body: JSON.stringify(request)}, signal)``；
``status != 200`` → ``Error('WORKFLOW_HTTP_UNPROVEN')``；否则 ``parse_json(body, 65536)``。
凭据由可信宿主通过 ``headers`` 提供，不属于 Workflow 证据。
"""
import inspect
from typing import Any

from domain_harness.base import UNDEFINED
from domain_harness.base._json import parse_json
from domain_harness.base._sentinel import is_undefined
from domain_harness.http import HttpElement

from ._endpoint import SNAPSHOT_MAX
from ._errors import _error
from ._stringify import json_stringify

CONTENT_TYPE = "application/json"


def http_workflow_transport(http: HttpElement, url: str, headers: Any = UNDEFINED) -> Any:
    """TS ``httpWorkflowTransport``（:8-14）；``headers`` 缺省用 ``base.UNDEFINED`` 哨兵。"""

    async def transport(request: Any, signal: Any) -> Any:
        merged = _spread_headers(headers)
        merged["content-type"] = CONTENT_TYPE
        request_obj = {
            "url": url,
            "method": "POST",
            "headers": merged,
            "body": json_stringify(request),
        }
        pending = http.request(request_obj, signal)
        if inspect.isawaitable(pending):
            pending = await pending
        if pending["status"] != 200:
            # :11 非 200（含 3xx——B07 不跟随重定向）一律视为未证实。
            raise _error("WORKFLOW_HTTP_UNPROVEN") from None
        return parse_json(pending["body"], SNAPSHOT_MAX)

    return transport


def _spread_headers(headers: Any) -> dict:
    """TS ``{...headers}``：null/undefined/非对象展开为 {}。"""
    if is_undefined(headers) or headers is None or not isinstance(headers, dict):
        return {}
    return dict(headers)
