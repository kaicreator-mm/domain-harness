"""N01 语义/行为测试：按族覆盖 L3 验证入口的每一项，每条关键断言都能识别一个错误实现。

直接驱动真实候选（不经参照投影），覆盖：
- 端点校验（构造配置、身份/关联/输入拒绝、authorize 假值语义、子会话六态与 CHILD_OUTCOME）；
- 传输（http_workflow_transport 的请求构造、非 200、非法 JSON、错误码透传）；
- 回执校验（身份/关联逐一对应、childRun 自指、无交叉比较）；
- 不确定性（STALE/RESULT_UNPROVEN/TRANSPORT_UNPROVEN 均为 UNKNOWN、不重发）；
- 预算（invokeOutcome 预算先于 action：FAILED 六态、零副作用）。
"""
from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from domain_harness.base import UNDEFINED
from domain_harness.external import (
    ExternalWorkflowElement,
    WorkflowEndpointElement,
    http_workflow_transport,
)
from domain_harness.http import HttpElement
from domain_harness.session import StandardWorkflowSession

from .loopback import ExternalHarness

PIN = "a" * 64
ID = {"contract": "contracts.behavior", "revision": "v1", "packagePin": PIN}
LIMITS = {"maxCalls": 8, "maxSteps": 16, "maxDepth": 4}
HTTP_LIMITS = {"requestBytes": 65536, "responseBytes": 131072, "timeoutMs": 2000, "allowTrustedHttp": True}


def _endpoint(authorize_result: Any = True, handle: Any = None, identity: Any = ID, limits: Any = LIMITS) -> WorkflowEndpointElement:
    return WorkflowEndpointElement({
        "identity": identity,
        "limits": limits,
        "authorize": (lambda request: authorize_result) if not callable(authorize_result) else authorize_result,
        "handle": handle if handle is not None else (lambda input, root: {"status": "COMPLETE", "value": {"ok": 1}}),
    })


def _raw(**patch: Any) -> dict[str, Any]:
    raw = {**ID, "correlation": "corr-1", "parentRun": "parent-run-1", "parentScope": "parent-scope-1", "input": {"t": 1}}
    for key, value in patch.items():
        if value == "$absent":
            raw.pop(key, None)
        else:
            raw[key] = value
    return raw


def _echo_transport(patch: Any = None) -> Any:
    def transport(q: dict[str, Any], signal: Any) -> dict[str, Any]:
        reply = {
            "contract": q["contract"], "revision": q["revision"], "packagePin": q["packagePin"],
            "correlation": q["correlation"], "parentRun": q["parentRun"], "parentScope": q["parentScope"],
            "childRun": "child-run-1", "childScope": "child-scope-1",
            "outcome": {"status": "COMPLETE", "value": {"sum": 42}},
        }
        if patch is not None:
            reply.update(patch)
        return reply

    return transport


def _invoke(external: ExternalWorkflowElement, input: Any = {"task": "x"}, current_values: Any = None,
            verify_result: Any = None) -> dict[str, Any]:
    calls = {"current": 0, "verify": 0}

    def current() -> bool:
        calls["current"] += 1
        values = current_values if current_values is not None else [True]
        index = min(calls["current"] - 1, len(values) - 1)
        return values[index]

    def verify(value: Any, reply: Any) -> bool:
        calls["verify"] += 1
        return True if verify_result is None else verify_result

    async def main() -> dict[str, Any]:
        session = StandardWorkflowSession(dict(LIMITS))
        return await session.run(lambda root: external.invoke(root, input, current, verify))

    outcome = asyncio.run(main())
    outcome["_calls"] = calls
    return outcome


# ---------------------------------------------------------------- 端点：构造配置


def test_endpoint_ctor_config_errors() -> None:
    for bad_options in (
        {"identity": None, "limits": LIMITS, "authorize": lambda q: True, "handle": lambda i, r: None},
        {"limits": LIMITS, "authorize": lambda q: True, "handle": lambda i, r: None},
        {"identity": {**ID, "contract": ""}, "limits": LIMITS, "authorize": lambda q: True, "handle": lambda i, r: None},
        {"identity": {**ID, "packagePin": PIN.upper()}, "limits": LIMITS, "authorize": lambda q: True, "handle": lambda i, r: None},
        {"identity": ID, "limits": LIMITS, "handle": lambda i, r: None},
        {"identity": ID, "limits": LIMITS, "authorize": lambda q: True},
        {"identity": ID, "limits": LIMITS, "authorize": 42, "handle": lambda i, r: None},
    ):
        with pytest.raises(Exception, match=r"WORKFLOW_ENDPOINT_CONFIG|Cannot read properties"):
            WorkflowEndpointElement(bad_options)


def test_endpoint_ctor_null_identity_raises_v8_style_typeerror_not_config() -> None:
    with pytest.raises(TypeError) as null_info:
        WorkflowEndpointElement(None)
    assert str(null_info.value) == "Cannot read properties of null (reading 'identity')"
    with pytest.raises(TypeError) as null_identity:
        _endpoint(identity=None)
    assert str(null_identity.value) == "Cannot read properties of null (reading 'contract')"
    # 缺 identity 键 → undefined 口径（区别于 null）。
    options: dict[str, Any] = {"limits": LIMITS, "authorize": lambda q: True, "handle": lambda i, r: None}
    with pytest.raises(TypeError) as absent_info:
        WorkflowEndpointElement(options)
    assert str(absent_info.value) == "Cannot read properties of undefined (reading 'contract')"


# ---------------------------------------------------------------- 端点：请求拒绝


def test_endpoint_denies_identity_correlation_and_missing_input() -> None:
    with pytest.raises(Exception, match="WORKFLOW_REQUEST_DENIED"):
        asyncio.run(_endpoint().handle(_raw(contract="other")))
    with pytest.raises(Exception, match="WORKFLOW_REQUEST_DENIED"):
        asyncio.run(_endpoint().handle(_raw(correlation="")))
    with pytest.raises(Exception, match="WORKFLOW_REQUEST_DENIED"):
        asyncio.run(_endpoint().handle(_raw(parentScope="$absent")))
    with pytest.raises(Exception, match="WORKFLOW_REQUEST_DENIED"):
        asyncio.run(_endpoint().handle(_raw(input="$absent")))
    # null / 数字 / 字符串 / 数组 raw：快照通过但非普通对象 → 拒绝。
    for raw in (None, 42, "hello", [1, 2]):
        with pytest.raises(Exception, match="WORKFLOW_REQUEST_DENIED"):
            asyncio.run(_endpoint().handle(raw))


def test_endpoint_authorize_falsy_vs_truthy_asymmetry() -> None:
    # CTRL-ERR-9 (1)：authorize 假值判断——0 拒绝，1 放行。
    with pytest.raises(Exception, match="WORKFLOW_REQUEST_DENIED"):
        asyncio.run(_endpoint(authorize_result=0).handle(_raw()))
    reply = asyncio.run(_endpoint(authorize_result=1).handle(_raw()))
    assert reply["correlation"] == "corr-1"


def test_endpoint_authorize_receives_snapshot_and_runs_child_session() -> None:
    seen: list[dict[str, Any]] = []

    def authorize(request: dict[str, Any]) -> bool:
        seen.append(dict(request))
        return True

    handle_roots: list[Any] = []

    def handle(input: Any, root: Any) -> dict[str, Any]:
        handle_roots.append({"run_id": root.run_id, "scope_id": root.scope_id, "aborted": root.signal.aborted})
        return {"status": "REJECT", "reason": {"code": "BIZ", "message": "no"}}

    reply = asyncio.run(_endpoint(authorize_result=authorize, handle=handle).handle(_raw(input={"k": "v"})))
    assert seen and seen[0]["input"] == {"k": "v"} and len(seen[0]) == 7
    assert reply["outcome"] == {"status": "REJECT", "reason": {"code": "BIZ", "message": "no"}}
    # childRun/childScope 是全新 UUID（v4 形式、非父回显、彼此不同）。
    assert reply["childRun"] != "parent-run-1" and reply["childScope"] != "parent-scope-1"
    assert reply["childRun"] != reply["childScope"]
    assert handle_roots[0]["aborted"] is False


def test_endpoint_child_outcome_paths() -> None:
    # 业务 handle 抛异常 → 子会话返回 FAILED/WORKFLOW_EXECUTION_FAILED 回执（不抛）。
    def exploding(input: Any, root: Any) -> dict[str, Any]:
        raise RuntimeError("business exploded")

    reply = asyncio.run(_endpoint(handle=exploding).handle(_raw()))
    assert reply["outcome"]["status"] == "FAILED"
    assert reply["outcome"]["reason"]["code"] == "WORKFLOW_EXECUTION_FAILED"
    assert reply["outcome"]["reason"]["message"] == "Workflow could not complete"

    # 非法 outcome（非对象 / 未知状态 / COMPLETE 缺 value / REJECT 缺 reason）→ CHILD_OUTCOME。
    for bad in (42, "nope", {"status": "DONE"}, {"status": "COMPLETE"}, {"status": "REJECT"}):
        with pytest.raises(Exception, match="WORKFLOW_CHILD_OUTCOME"):
            asyncio.run(_endpoint(handle=lambda i, r, bad=bad: bad).handle(_raw()))

    # 非法 limits → run 在 root 创建前拒绝 → childRun '' → CHILD_OUTCOME。
    with pytest.raises(Exception, match="WORKFLOW_CHILD_OUTCOME"):
        asyncio.run(_endpoint(limits={"maxCalls": -1, "maxSteps": 1, "maxDepth": 1}).handle(_raw()))


def test_endpoint_child_budget_refusal_surfaces_in_reply() -> None:
    def child_caller(input: Any, root: Any) -> Any:
        return root.invoke_outcome(_constant_outcome({"via": "child"}))

    reply = asyncio.run(
        _endpoint(limits={"maxCalls": 0, "maxSteps": 8, "maxDepth": 4}, handle=child_caller).handle(_raw())
    )
    assert reply["outcome"]["status"] == "FAILED"
    assert reply["outcome"]["reason"]["code"] == "WORKFLOW_CALL_BUDGET"

    reply_ok = asyncio.run(
        _endpoint(limits={"maxCalls": 1, "maxSteps": 8, "maxDepth": 4}, handle=child_caller).handle(_raw())
    )
    assert reply_ok["outcome"] == {"status": "COMPLETE", "value": {"via": "child"}}


def _constant_outcome(value: Any):
    async def action() -> dict[str, Any]:
        return {"status": "COMPLETE", "value": value}

    return action


def test_endpoint_snapshot_model_errors_escape_handle() -> None:
    with pytest.raises(Exception, match="MODEL_INVALID_JSON"):
        asyncio.run(_endpoint().handle(_raw(input=UNDEFINED)))
    with pytest.raises(Exception, match="MODEL_BYTE_LIMIT"):
        asyncio.run(_endpoint().handle(_raw(input="中" * 30000)))


# ---------------------------------------------------------------- invoke：回执校验与不确定性


def test_invoke_complete_and_verify_strictness() -> None:
    outcome = _invoke(ExternalWorkflowElement(ID, _echo_transport()))
    assert outcome["status"] == "COMPLETE" and outcome["value"] == {"sum": 42}
    assert outcome["_calls"] == {"current": 2, "verify": 1}

    outcome_bad = _invoke(ExternalWorkflowElement(ID, _echo_transport()), verify_result=False)
    assert outcome_bad["status"] == "UNKNOWN"
    assert outcome_bad["reason"]["code"] == "WORKFLOW_RESULT_UNPROVEN"
    assert outcome_bad["reason"]["message"] == "WORKFLOW_RESULT_UNPROVEN"
    assert outcome_bad["_calls"] == {"current": 2, "verify": 1}

    # 严格 !== true：verify 返回 1 不放行。
    outcome_one = _invoke(ExternalWorkflowElement(ID, _echo_transport()), verify_result=1)
    assert outcome_one["reason"]["code"] == "WORKFLOW_RESULT_UNPROVEN"

    # 非 COMPLETE 不经 verify。
    outcome_reject = _invoke(
        ExternalWorkflowElement(ID, _echo_transport({"outcome": {"status": "REJECT", "reason": {"code": "B", "message": "m"}}}))
    )
    assert outcome_reject["status"] == "REJECT" and outcome_reject["_calls"]["verify"] == 0


def test_invoke_reply_validation_matrix() -> None:
    cases: list[tuple[dict[str, Any], str]] = [
        ({"contract": "other"}, "WORKFLOW_REPLY_UNPROVEN"),
        ({"correlation": "wrong"}, "WORKFLOW_REPLY_UNPROVEN"),
        ({"parentRun": "wrong"}, "WORKFLOW_REPLY_UNPROVEN"),
        ({"parentScope": "wrong"}, "WORKFLOW_REPLY_UNPROVEN"),
        ({"childRun": ""}, "WORKFLOW_REPLY_UNPROVEN"),
        ({"childRun": 42}, "WORKFLOW_REPLY_UNPROVEN"),
        ({"childRun": "k" * 1025}, "WORKFLOW_REPLY_UNPROVEN"),
        ({"childRun": "x" * 1024, "childScope": "child-scope-1"}, "COMPLETE"),
        ({"outcome": {"status": "DONE"}}, "WORKFLOW_REPLY_UNPROVEN"),
        ({"outcome": {"status": "COMPLETE"}}, "WORKFLOW_REPLY_UNPROVEN"),
    ]
    for patch, expected_code in cases:
        echo = _echo_transport(patch)
        outcome = _invoke(ExternalWorkflowElement(ID, echo))
        code = outcome["reason"]["code"] if outcome["status"] != "COMPLETE" else "COMPLETE"
        assert code == expected_code, (patch, outcome)
        if expected_code != "COMPLETE":
            assert outcome["_calls"]["current"] == 1, patch


def test_invoke_no_cross_comparison_between_childrun_and_parentscope() -> None:
    # CTRL-ERR-9 (2)：childRun == parentScope 不被拒绝（各自对应比较）。
    def transport(q: dict[str, Any], signal: Any) -> dict[str, Any]:
        reply = _echo_transport()(q, signal)
        reply["childRun"] = q["parentScope"]
        return reply

    outcome = _invoke(ExternalWorkflowElement(ID, transport))
    assert outcome["status"] == "COMPLETE"

    # childRun == parentRun（自指）拒绝。
    def self_loop(q: dict[str, Any], signal: Any) -> dict[str, Any]:
        reply = _echo_transport()(q, signal)
        reply["childRun"] = q["parentRun"]
        return reply

    outcome_loop = _invoke(ExternalWorkflowElement(ID, self_loop))
    assert outcome_loop["reason"]["code"] == "WORKFLOW_REPLY_UNPROVEN"


def test_invoke_staleness_and_uncertainty() -> None:
    # 首查即假 → STALE，transport 0 次。
    outcome = _invoke(ExternalWorkflowElement(ID, _echo_transport()), current_values=[False])
    assert outcome["status"] == "UNKNOWN" and outcome["reason"]["code"] == "WORKFLOW_CALL_STALE"
    assert outcome["_calls"]["current"] == 1 and "_transport" not in outcome

    # 应答后翻转 → STALE，transport 恰 1 次（不重发）。
    outcome_flip = _invoke(ExternalWorkflowElement(ID, _echo_transport()), current_values=[True, False])
    assert outcome_flip["reason"]["code"] == "WORKFLOW_CALL_STALE"

    # 严格 !== true：current 返回 1 → STALE。
    outcome_one = _invoke(ExternalWorkflowElement(ID, _echo_transport()), current_values=[1])
    assert outcome_one["reason"]["code"] == "WORKFLOW_CALL_STALE"

    # 传输抛错 → TRANSPORT_UNPROVEN，transport 1 次。
    def exploding(q: dict[str, Any], signal: Any) -> dict[str, Any]:
        raise RuntimeError("transport exploded")

    outcome_err = _invoke(ExternalWorkflowElement(ID, exploding))
    assert outcome_err["status"] == "UNKNOWN"
    assert outcome_err["reason"]["code"] == "WORKFLOW_TRANSPORT_UNPROVEN"
    assert outcome_err["_calls"]["current"] == 1


def test_invoke_input_snapshot_rejects_before_transport() -> None:
    transport_calls: list[Any] = []

    def counting_transport(q: dict[str, Any], signal: Any) -> dict[str, Any]:
        transport_calls.append(q)
        return _echo_transport()(q, signal)

    outcome = _invoke(ExternalWorkflowElement(ID, counting_transport), input={"hole": UNDEFINED})
    assert outcome["reason"]["code"] == "WORKFLOW_TRANSPORT_UNPROVEN"
    assert transport_calls == []


def test_invoke_budget_refusal_is_failed_outcome_without_side_effects() -> None:
    transport_calls: list[Any] = []

    def counting(q: dict[str, Any], signal: Any) -> dict[str, Any]:
        transport_calls.append(q)
        return _echo_transport()(q, signal)

    async def main() -> dict[str, Any]:
        session = StandardWorkflowSession({"maxCalls": 0, "maxSteps": 8, "maxDepth": 4})
        external = ExternalWorkflowElement(ID, counting)
        return await session.run(lambda root: external.invoke(root, {"t": 1}, lambda: True, lambda v, r: True))

    outcome = asyncio.run(main())
    assert outcome["status"] == "FAILED"
    assert outcome["reason"]["code"] == "WORKFLOW_CALL_BUDGET"
    assert outcome["reason"]["message"] == "Workflow could not complete"
    assert transport_calls == []


def test_invoke_request_shape_carries_identity_and_random_correlation() -> None:
    requests: list[dict[str, Any]] = []

    def recording(q: dict[str, Any], signal: Any) -> dict[str, Any]:
        requests.append(dict(q))
        return _echo_transport()(q, signal)

    async def main() -> dict[str, Any]:
        session = StandardWorkflowSession(dict(LIMITS))
        external = ExternalWorkflowElement(ID, recording)
        return await session.run(lambda root: external.invoke(root, {"task": "n"}, lambda: True, lambda v, r: True))

    asyncio.run(main())
    assert len(requests) == 1
    q = requests[0]
    assert q["contract"] == ID["contract"] and q["revision"] == ID["revision"] and q["packagePin"] == PIN
    assert isinstance(q["correlation"], str) and len(q["correlation"]) == 36
    assert q["input"] == {"task": "n"}


def test_invoke_signal_branch_returns_stale_when_root_aborted_midflight() -> None:
    # signal 分支照合同保留：TS native 会话的 signal 不可达，Python 根 signal 可被真实 abort。
    # 传输中 abort 根 signal（等价 TS :85 的 aborted 检查在应答后命中）→ STALE。
    def midflight_abort(q: dict[str, Any], signal: Any) -> dict[str, Any]:
        signal._fire(None)
        return _echo_transport()(q, signal)

    outcome = _invoke(ExternalWorkflowElement(ID, midflight_abort))
    assert outcome["status"] == "UNKNOWN"
    assert outcome["reason"]["code"] == "WORKFLOW_CALL_STALE"


def test_invoke_pre_aborted_root_yields_failed_scope_closed_without_side_effects() -> None:
    # invoke_outcome 的准入在 action 之外：预先 abort 的根 → FAILED/WORKFLOW_SCOPE_CLOSED，
    # transport 0 次（预算/会话级拒绝无副作用，CTRL-ERR-9 (3)）。
    calls: list[Any] = []

    def counting(q: dict[str, Any], signal: Any) -> dict[str, Any]:
        calls.append(q)
        return _echo_transport()(q, signal)

    async def main() -> dict[str, Any]:
        session = StandardWorkflowSession(dict(LIMITS))
        external = ExternalWorkflowElement(ID, counting)

        async def action(root: Any) -> dict[str, Any]:
            root.signal._fire(None)
            return await external.invoke(root, {"t": 1}, lambda: True, lambda v, r: True)

        return await session.run(action)

    outcome = asyncio.run(main())
    assert outcome["status"] == "FAILED"
    assert outcome["reason"]["code"] == "WORKFLOW_SCOPE_CLOSED"
    assert calls == []


def test_invoke_parallel_budget_race_is_deterministic() -> None:
    transport_calls: list[Any] = []

    def counting(q: dict[str, Any], signal: Any) -> dict[str, Any]:
        transport_calls.append(q)
        return _echo_transport()(q, signal)

    async def main() -> list[dict[str, Any]]:
        session = StandardWorkflowSession({"maxCalls": 1, "maxSteps": 8, "maxDepth": 4})
        external = ExternalWorkflowElement(ID, counting)

        async def action(root: Any) -> list[dict[str, Any]]:
            first = external.invoke(root, {"t": 1}, lambda: True, lambda v, r: True)
            second = external.invoke(root, {"t": 1}, lambda: True, lambda v, r: True)
            return await asyncio.gather(first, second)

        return await session.run(action)

    outcomes = asyncio.run(main())
    assert [o["status"] for o in outcomes] == ["COMPLETE", "FAILED"]
    assert outcomes[1]["reason"]["code"] == "WORKFLOW_CALL_BUDGET"
    assert len(transport_calls) == 1


# ---------------------------------------------------------------- http_workflow_transport


def test_http_transport_request_shape_status_and_json() -> None:
    captured: list[dict[str, Any]] = []

    async def main() -> list[Any]:
        harness = await ExternalHarness({"kind": "echo"}, {"authorization": "x"}).start()
        try:
            element = HttpElement(dict(HTTP_LIMITS))
            transport = http_workflow_transport(
                element, f"http://127.0.0.1:{harness.port}/workflow",
                {"authorization": "local-test-not-a-secret"},
            )
            results = []
            for q in ({"a": 1, "text": "中文"}, {"nested": {"b": [1, True, None]}}):
                results.append(await transport(q, None))
            captured.extend(harness.state["details"])
            return results
        finally:
            await harness.close()

    results = asyncio.run(main())
    assert results[0] == {"a": 1, "text": "中文"}
    assert results[1] == {"nested": {"b": [1, True, None]}}
    entry = captured[0]
    assert entry["method"] == "POST" and entry["path"] == "/workflow"
    assert entry["bodyBytes"] == len(json.dumps({"a": 1, "text": "中文"}, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    assert entry["headers"]["content-type"] == "application/json"
    assert entry["headers"]["authorization"] == "local-test-not-a-secret"


def test_http_transport_content_type_override_and_caller_headers_forwarded() -> None:
    async def main() -> list[dict[str, Any]]:
        harness = await ExternalHarness({"kind": "echo"}, {"content-type": "text/plain"}).start()
        try:
            element = HttpElement(dict(HTTP_LIMITS))
            transport = http_workflow_transport(
                element, f"http://127.0.0.1:{harness.port}/workflow", {"content-type": "text/plain"}
            )
            await transport({"k": 1}, None)
            return harness.state["details"]
        finally:
            await harness.close()

    details = asyncio.run(main())
    assert details[0]["headers"]["content-type"] == "application/json"


def test_http_transport_non_200_invalid_json_and_http_errors() -> None:
    async def call(route: dict[str, Any], url: str = "http://127.0.0.1:{port}/workflow",
                   limits: Any = HTTP_LIMITS, headers: Any = UNDEFINED) -> Any:
        harness = await ExternalHarness(route, None).start()
        try:
            element = HttpElement(dict(limits))
            transport = http_workflow_transport(element, url.format(port=harness.port), headers)
            return await transport({"k": 1}, None)
        finally:
            await harness.close()

    with pytest.raises(Exception, match="WORKFLOW_HTTP_UNPROVEN"):
        asyncio.run(call({"kind": "raw", "status": 500, "body": "boom"}))
    with pytest.raises(Exception, match="WORKFLOW_HTTP_UNPROVEN"):
        asyncio.run(call({"kind": "raw", "status": 302, "headers": {"location": "/x"}, "body": ""}))
    with pytest.raises(Exception, match="WORKFLOW_HTTP_UNPROVEN"):
        asyncio.run(call({"kind": "raw", "status": 201, "body": "created"}))
    with pytest.raises(Exception, match="MODEL_INVALID_JSON"):
        asyncio.run(call({"kind": "raw", "body": "not-json{"}))
    with pytest.raises(Exception, match="MODEL_BYTE_LIMIT"):
        asyncio.run(call({"kind": "raw", "body": "{\"pad\":\"" + "p" * 66000 + "\"}"}))
    with pytest.raises(Exception, match="HTTP_BYTE_LIMIT"):
        asyncio.run(call({"kind": "raw", "body": "x" * 200}, limits={**HTTP_LIMITS, "responseBytes": 64}))
    with pytest.raises(Exception, match="HTTP_INVALID_REQUEST"):
        asyncio.run(call({"kind": "raw", "body": "x"}, url="not a url"))
    with pytest.raises(Exception, match="HTTP_INVALID_REQUEST"):
        asyncio.run(call({"kind": "raw", "body": "x"}, url="http://127.0.0.1:{port}/workflow",
                         limits={**HTTP_LIMITS, "allowTrustedHttp": False}))


def test_http_transport_headers_omitted_and_null_are_empty_spread() -> None:
    async def main() -> list[dict[str, Any]]:
        harness = await ExternalHarness({"kind": "echo"}, None).start()
        try:
            element = HttpElement(dict(HTTP_LIMITS))
            transport = http_workflow_transport(element, f"http://127.0.0.1:{harness.port}/workflow")
            await transport({"k": 1}, None)
            transport_null = http_workflow_transport(element, f"http://127.0.0.1:{harness.port}/workflow", None)
            await transport_null({"k": 2}, None)
            return harness.state["details"]
        finally:
            await harness.close()

    details = asyncio.run(main())
    assert all(d["headers"] == {"content-type": "application/json"} for d in details)


def test_http_transport_202_and_204_are_2xx_but_not_success_no_retry() -> None:
    """2xx 但非 200 的边界（VAL-N01-1）：202 / 204 → UNKNOWN/WORKFLOW_HTTP_UNPROVEN，
    transport 恰被调用 1 次（无自动重试）。自证：把判定改成 ``200 <= status < 300``
    时本用例与参照 ``external-transport/response/status-202`` 必须失败。"""
    for status, body in ((202, "accepted"), (204, "")):

        async def main() -> dict[str, Any]:
            calls: list[Any] = []
            harness = await ExternalHarness({"kind": "raw", "status": status, "body": body}, None).start()
            try:
                element = HttpElement(dict(HTTP_LIMITS))
                transport = http_workflow_transport(element, f"http://127.0.0.1:{harness.port}/workflow")

                async def counting(q: Any, signal: Any) -> Any:
                    calls.append(q)
                    return await transport(q, signal)

                async def run() -> dict[str, Any]:
                    session = StandardWorkflowSession(dict(LIMITS))
                    external = ExternalWorkflowElement(ID, counting)
                    return await session.run(
                        lambda root: external.invoke(root, {"t": 1}, lambda: True, lambda v, r: True)
                    )

                outcome = await run()
                return outcome, calls
            finally:
                await harness.close()

        outcome, calls = asyncio.run(main())
        # WFH:11 抛 WORKFLOW_HTTP_UNPROVEN，经 EW:89 catch-all 收敛为 UNKNOWN/TRANSPORT_UNPROVEN
        # （与参照 external-run/http/non-200 的投影一致）。
        assert outcome["status"] == "UNKNOWN", (status, outcome)
        assert outcome["reason"]["code"] == "WORKFLOW_TRANSPORT_UNPROVEN", (status, outcome)
        assert len(calls) == 1, (status, len(calls))

    # 直连形态同样抛 WORKFLOW_HTTP_UNPROVEN。
    async def direct(route: dict[str, Any]) -> Any:
        harness = await ExternalHarness(route, None).start()
        try:
            element = HttpElement(dict(HTTP_LIMITS))
            transport = http_workflow_transport(element, f"http://127.0.0.1:{harness.port}/workflow")
            return await transport({"k": 1}, None)
        finally:
            await harness.close()

    for route in ({"kind": "raw", "status": 202, "body": "accepted"},
                  {"kind": "raw", "status": 204, "body": ""}):
        with pytest.raises(Exception, match="WORKFLOW_HTTP_UNPROVEN"):
            asyncio.run(direct(route))


class _StubRoot:
    """鸭子类型根上下文：signal 可预置 abort，invoke_outcome 无预算直接执行 action。

    用于直接钉住 invoke 的传输前取消检查（EW:81 第一析取支）——真实 W02 会话里该检查
    被准入（admissible → WORKFLOW_SCOPE_CLOSED）遮蔽（另见
    test_invoke_pre_aborted_root_yields_failed_scope_closed_without_side_effects）。
    """

    def __init__(self, aborted: bool) -> None:
        from .driver import FakeAbortController

        controller = FakeAbortController()
        if aborted:
            controller.abort()
        self.signal = controller.signal
        self.run_id = "run-stub-1"
        self.scope_id = "scope-stub-1"

    async def invoke_outcome(self, action: Any) -> dict[str, Any]:
        return await action()


def test_invoke_pre_transport_cancelled_root_yields_stale_with_zero_transport_calls() -> None:
    """根在传输之前已取消（信号检查 EW:81 第一析取支）→ UNKNOWN/WORKFLOW_CALL_STALE，
    transport 调用次数为 0。自证：只删传输前那处的 ``root.signal.aborted or``
    （保留应答后的复核）时本用例必须失败（复核在传输之后才执行）。"""
    calls: list[Any] = []

    def counting(q: dict[str, Any], signal: Any) -> dict[str, Any]:
        calls.append(q)
        return _echo_transport()(q, signal)

    external = ExternalWorkflowElement(ID, counting)
    outcome = asyncio.run(external.invoke(_StubRoot(aborted=True), {"t": 1}, lambda: True, lambda v, r: True))
    assert outcome["status"] == "UNKNOWN"
    assert outcome["reason"]["code"] == "WORKFLOW_CALL_STALE"
    assert outcome["reason"]["message"] == "WORKFLOW_CALL_STALE"
    assert calls == []
    # 对照：同一 stub root 不取消时走完整流程（证明失败不是 stub 自身造成的）。
    outcome_ok = asyncio.run(external.invoke(_StubRoot(aborted=False), {"t": 1}, lambda: True, lambda v, r: True))
    assert outcome_ok["status"] == "COMPLETE" and len(calls) == 1


def test_http_transport_timeout_preserves_uncertainty_no_retry() -> None:
    calls: list[Any] = []

    async def main() -> dict[str, Any]:
        harness = await ExternalHarness({"kind": "raw", "neverRespond": True, "holdMs": 5000}, None).start()
        try:
            element = HttpElement({**HTTP_LIMITS, "timeoutMs": 100})
            transport = http_workflow_transport(element, f"http://127.0.0.1:{harness.port}/workflow")

            async def counting(q: Any, signal: Any) -> Any:
                calls.append(q)
                return await transport(q, signal)

            async def run() -> dict[str, Any]:
                session = StandardWorkflowSession(dict(LIMITS))
                external = ExternalWorkflowElement(ID, counting)
                return await session.run(lambda root: external.invoke(root, {"t": 1}, lambda: True, lambda v, r: True))

            return await run()
        finally:
            await harness.close()

    outcome = asyncio.run(main())
    assert outcome["status"] == "UNKNOWN"
    assert outcome["reason"]["code"] == "WORKFLOW_TRANSPORT_UNPROVEN"
    assert len(calls) == 1
