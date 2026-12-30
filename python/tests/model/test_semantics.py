"""M01 semantic/behavior tests grouped by family.

Every key assertion is aimed at a specific wrong implementation; the mutation proofs cited in the
module report map onto these tests one-to-one. Networked behavior (the ``model-run`` family) uses
the same loopback double harness as the reference replay, bound to 127.0.0.1 only; credentials are
the obvious ``test-credential`` marker and must never leak into events or error text.
"""
from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from domain_harness import model
from domain_harness.base import ModelJsonError
from domain_harness.session import StandardWorkflowSession
from domain_harness.session._resource import SessionAbortController

from ._driver import SESSION_LIMITS, build_request
from ._harness import ModelServerHarness, substitute_port

OPENAI_PROFILE: dict[str, Any] = {
    "id": "openai-chat", "protocol": "openai-chat", "endpoint": "http://127.0.0.1:9/v1/chat/completions",
    "model": "fixture-model", "credential": lambda: "test-credential",
    "features": {"tools": True, "jsonSchema": True, "toolsWithJsonSchema": True},
    "limits": {"requestBytes": 4096, "responseBytes": 4096, "maxOutputTokens": 32, "timeoutMs": 1000},
    "tokenField": "max_completion_tokens",
}
ANTHROPIC_PROFILE: dict[str, Any] = {
    "id": "anthropic-messages", "protocol": "anthropic-messages", "endpoint": "http://127.0.0.1:9/v1/messages",
    "model": "fixture-model", "credential": lambda: "test-credential",
    "features": {"tools": True, "jsonSchema": True, "toolsWithJsonSchema": True},
    "limits": {"requestBytes": 4096, "responseBytes": 4096, "maxOutputTokens": 32, "timeoutMs": 1000},
    "anthropicVersion": "2023-06-01",
}
TOOL_SPEC = {
    "name": "quote", "description": "actual current quote",
    "inputSchema": {"type": "object", "properties": {"offer": {"type": "string"}}, "required": ["offer"], "additionalProperties": False},
}
STRICT_SCHEMA = {"type": "object", "properties": {"lead": {"type": "integer"}}, "required": ["lead"], "additionalProperties": False}
BASE_REQUEST = {
    "system": "Use current authority", "input": [{"role": "user", "text": "Compare offers"}], "tools": [],
    "output": {"kind": "text"}, "maxOutputTokens": 32, "requestKey": "first", "action": "initial", "reason": "actual domain request",
}

# 逐字节基线（TS JSON.stringify 口径；model-wire.ts:61-123）。
OPENAI_BASELINE_BODY = (
    '{"model":"fixture-model","messages":[{"role":"system","content":"Use current authority"},'
    '{"role":"user","content":"Compare offers"}],"max_completion_tokens":32}'
)
ANTHROPIC_BASELINE_BODY = (
    '{"model":"fixture-model","messages":[{"role":"user","content":"Compare offers"}],'
    '"max_tokens":32,"system":"Use current authority"}'
)
OPENAI_BASELINE_PREFIX = (
    '{"system":"Use current authority","messages":[{"role":"system","content":"Use current authority"},'
    '{"role":"user","content":"Compare offers"}]}'
)


def _code(error: BaseException) -> str:
    return error.code if isinstance(error, ModelJsonError) else ""


def test_capture_profile_normalizes_endpoint_like_whatwg() -> None:
    captured = model.capture_profile(dict(OPENAI_PROFILE))
    assert captured["endpoint"] == "http://127.0.0.1:9/v1/chat/completions"
    assert model.capture_profile({**OPENAI_PROFILE, "endpoint": "https://Example.com:443/v1/chat/completions"})["endpoint"] == "https://example.com/v1/chat/completions"
    assert model.capture_profile({**OPENAI_PROFILE, "endpoint": "https://example.com/v1/../v1/chat/completions"})["endpoint"] == "https://example.com/v1/chat/completions"
    assert model.capture_profile({**OPENAI_PROFILE, "endpoint": "HTTP://LOCALHOST:80/v1/chat/completions"})["endpoint"] == "http://localhost/v1/chat/completions"
    assert model.capture_profile({**OPENAI_PROFILE, "endpoint": "http://[::1]:9/v1/chat/completions"})["endpoint"] == "http://[::1]:9/v1/chat/completions"
    # 空路径补 / 后仍必须以后缀结尾：example.com 根路径因此拒绝（端点合法、profile 非法）。
    with pytest.raises(ModelJsonError) as err:
        model.capture_profile({**OPENAI_PROFILE, "endpoint": "https://example.com", "tokenField": "max_tokens"})
    assert _code(err.value) == "MODEL_INVALID_PROFILE"


def test_capture_profile_rejects_each_invalid_branch() -> None:
    def attempt(patch: Any) -> str:
        spec = dict(OPENAI_PROFILE)
        spec.update(patch)
        try:
            model.capture_profile(spec)
        except ModelJsonError as error:
            return error.code
        return "<accepted>"

    assert attempt({"credential": "test-credential"}) == "MODEL_INVALID_PROFILE"
    assert attempt({"credential": None}) == "MODEL_INVALID_PROFILE"
    assert attempt({"boundInputTokens": 5}) == "MODEL_INVALID_PROFILE"
    assert attempt({"id": " "}) == "MODEL_INVALID_REQUEST"
    assert attempt({"id": "a" * 129}) == "MODEL_INVALID_JSON"
    assert attempt({"model": ""}) == "MODEL_INVALID_REQUEST"
    assert attempt({"thinking": "enabled", "tokenField": "max_tokens"}) == "MODEL_INVALID_PROFILE"
    assert attempt({"endpoint": "https://example.com/v1/messages"}) == "MODEL_INVALID_PROFILE"
    assert attempt({"endpoint": "https://example.com/v1/chat/completions?v=1"}) == "MODEL_INVALID_ENDPOINT"
    assert attempt({"endpoint": "https://example.com/v1/chat/completions#frag"}) == "MODEL_INVALID_ENDPOINT"
    assert attempt({"endpoint": "https://user@example.com/v1/chat/completions"}) == "MODEL_INVALID_ENDPOINT"
    assert attempt({"endpoint": "not a url"}) == "MODEL_INVALID_ENDPOINT"
    assert attempt({"endpoint": "http://example.com/v1/chat/completions"}) == "MODEL_INVALID_ENDPOINT"
    assert attempt({"endpoint": "https://127.0.0.1:99999/v1/chat/completions"}) == "MODEL_INVALID_ENDPOINT"
    assert attempt({"tokenField": "max_output_tokens"}) == "MODEL_INVALID_PROFILE"
    assert attempt({"anthropicVersion": "2023-06-01"}) == "MODEL_INVALID_PROFILE"
    assert attempt({"features": {"tools": False, "jsonSchema": True, "toolsWithJsonSchema": True}}) == "MODEL_INVALID_PROFILE"
    assert attempt({"features": {"tools": 1, "jsonSchema": True, "toolsWithJsonSchema": True}}) == "MODEL_INVALID_PROFILE"
    assert attempt({"limits": {**OPENAI_PROFILE["limits"], "requestBytes": 1048577}}) == "MODEL_INVALID_LIMIT"
    assert attempt({"limits": {**OPENAI_PROFILE["limits"], "requestBytes": 0}}) == "MODEL_INVALID_LIMIT"
    assert attempt({"limits": {**OPENAI_PROFILE["limits"], "maxOutputTokens": 2147483648}}) == "MODEL_INVALID_LIMIT"
    assert attempt({"limits": {**OPENAI_PROFILE["limits"], "timeoutMs": 0}}) == "MODEL_INVALID_LIMIT"
    assert attempt({"protocol": "responses"}) == "MODEL_INVALID_PROFILE"


def test_capture_profile_freezes_the_copy() -> None:
    import types

    captured = model.capture_profile(dict(OPENAI_PROFILE))
    assert isinstance(captured, types.MappingProxyType)
    assert isinstance(captured["features"], types.MappingProxyType)
    assert isinstance(captured["limits"], types.MappingProxyType)
    assert captured["credential"] is OPENAI_PROFILE["credential"]


def test_prepare_baseline_bytes_exact() -> None:
    prepared = model.prepare(model.capture_profile(dict(OPENAI_PROFILE)), dict(BASE_REQUEST), "run-1", "scope-1", "stamp-1")
    assert prepared["body"] == OPENAI_BASELINE_BODY
    assert prepared["prefix"] == OPENAI_BASELINE_PREFIX
    assert prepared["outputLimit"] == 32
    assert prepared["usedIds"] == set()
    assert prepared["output"] == {"kind": "text"}

    anthropic = model.prepare(model.capture_profile(dict(ANTHROPIC_PROFILE)), dict(BASE_REQUEST), "run-1", "scope-1", "stamp-1")
    assert anthropic["body"] == ANTHROPIC_BASELINE_BODY
    assert anthropic["prefix"] == '{"system":"Use current authority","messages":[{"role":"user","content":"Compare offers"}]}'


def test_prepare_key_order_and_thinking_and_formats() -> None:
    thinking = model.prepare(
        model.capture_profile({**OPENAI_PROFILE, "thinking": "disabled"}),
        {**BASE_REQUEST, "tools": [TOOL_SPEC]},
        "run-1", "scope-1", "stamp-1",
    )
    assert '"thinking":{"type":"disabled"}' in thinking["body"]
    assert thinking["body"].index('"tools":[') < thinking["body"].index('"thinking"') < thinking["body"].index('"max_completion_tokens"')
    assert list(thinking["tools"].keys()) == ["quote"]

    nonstrict = model.prepare(
        model.capture_profile(dict(OPENAI_PROFILE)),
        {**BASE_REQUEST, "output": {"kind": "json", "strict": False}},
        "run-1", "scope-1", "stamp-1",
    )
    assert nonstrict["body"].endswith(',"response_format":{"type":"json_object"}}')

    strict = model.prepare(
        model.capture_profile(dict(OPENAI_PROFILE)),
        {**BASE_REQUEST, "output": {"kind": "json", "strict": True, "schema": STRICT_SCHEMA}},
        "run-1", "scope-1", "stamp-1",
    )
    assert '"response_format":{"type":"json_schema","json_schema":{"name":"result","strict":true,"schema":' in strict["body"]
    assert callable(strict["check"])

    anthropic_nonstrict = model.prepare(
        model.capture_profile(dict(ANTHROPIC_PROFILE)),
        {**BASE_REQUEST, "output": {"kind": "json", "strict": False}},
        "run-1", "scope-1", "stamp-1",
    )
    assert "output_config" not in anthropic_nonstrict["body"]  # 非 strict 的格式是 openai 专有

    anthropic_strict = model.prepare(
        model.capture_profile(dict(ANTHROPIC_PROFILE)),
        {**BASE_REQUEST, "output": {"kind": "json", "strict": True, "schema": STRICT_SCHEMA}},
        "run-1", "scope-1", "stamp-1",
    )
    assert '"output_config":{"format":{"type":"json_schema","schema":' in anthropic_strict["body"]


def test_prepare_rejects_structural_and_correlation_violations() -> None:
    profile = model.capture_profile(dict(OPENAI_PROFILE))

    def attempt(request: Any) -> str:
        try:
            model.prepare(profile, request, "run-1", "scope-1", "stamp-1")
        except ModelJsonError as error:
            return error.code
        return "<accepted>"

    assert attempt({**BASE_REQUEST, "action": "continue"}) == "MODEL_TOOL_CORRELATION"
    assert attempt({**BASE_REQUEST, "input": []}) == "MODEL_TOOL_CORRELATION"
    assert attempt({**BASE_REQUEST, "input": [{"role": "system", "text": "nope"}]}) == "MODEL_INVALID_REQUEST"
    assert attempt({**BASE_REQUEST, "output": {}}) == "MODEL_INVALID_REQUEST"
    assert attempt({**BASE_REQUEST, "output": {"kind": "json"}}) == "MODEL_INVALID_REQUEST"
    assert attempt({**BASE_REQUEST, "input": [{"role": "user", "text": 5}]}) == "MODEL_INVALID_JSON"
    assert attempt({**BASE_REQUEST, "tools": [{**TOOL_SPEC, "name": "quote$"}]}) == "MODEL_INVALID_TOOL"
    assert attempt({**BASE_REQUEST, "tools": [TOOL_SPEC, {**TOOL_SPEC, "description": "second"}]}) == "MODEL_INVALID_TOOL"
    assert attempt({**BASE_REQUEST, "tools": [{**TOOL_SPEC, "name": " "}]}) == "MODEL_INVALID_REQUEST"
    assert attempt({**BASE_REQUEST, "maxOutputTokens": 0}) == "MODEL_OUTPUT_LIMIT"
    assert attempt({**BASE_REQUEST, "maxOutputTokens": 33}) == "MODEL_OUTPUT_LIMIT"
    assert attempt({**BASE_REQUEST, "maxOutputTokens": 1.5}) == "MODEL_INVALID_LIMIT"
    assert attempt({**BASE_REQUEST, "tools": [{**TOOL_SPEC, "name": f"t{i}", "inputSchema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False}} for i in range(257)]}) == "MODEL_STRUCTURE_LIMIT"
    assert attempt({**BASE_REQUEST, "output": {"kind": "json", "strict": True, "schema": {"type": "integer"}}}) == "MODEL_SCHEMA_UNSUPPORTED"


def test_prepare_unsupported_feature_rejected_before_any_wire() -> None:
    # capture_profile 放行（toolsWithJsonSchema=False 不触发 :53 的组合检查），
    # 但 prepare 对声明了工具而 features.tools=False 的请求在编码线协议前拒绝。
    profile = {
        **OPENAI_PROFILE,
        "features": {"tools": False, "jsonSchema": True, "toolsWithJsonSchema": False},
    }
    with pytest.raises(ModelJsonError) as err:
        model.prepare(profile, {**BASE_REQUEST, "tools": [TOOL_SPEC]}, "run-1", "scope-1", "stamp-1")
    assert err.value.code == "MODEL_UNSUPPORTED_FEATURE"

    with pytest.raises(ModelJsonError) as err:
        model.prepare(
            {**OPENAI_PROFILE, "features": {"tools": True, "jsonSchema": False, "toolsWithJsonSchema": False}},
            {**BASE_REQUEST, "output": {"kind": "json", "strict": True, "schema": STRICT_SCHEMA}},
            "run-1", "scope-1", "stamp-1",
        )
    assert err.value.code == "MODEL_UNSUPPORTED_FEATURE"


def _register_accepted(turn: Any, wire: Any, profile: Any, prefix: str, stamp: str = "stamp-1") -> None:
    model.turns.set(turn, {
        "profile": profile, "runId": "run-1", "scopeId": "scope-1",
        "wire": wire, "turn": turn, "stamp": stamp, "prefix": prefix,
    })


def test_prepare_continuation_replay_and_foreign_turn_rejections() -> None:
    profile = model.capture_profile(dict(OPENAI_PROFILE))
    turn = {"requestId": "req-1", "attempt": 1, "text": "partial", "calls": [], "usage": {"input": 1, "output": 1, "total": 2, "kind": "observed"}}
    wire = {"role": "assistant", "content": "partial"}
    base = {"system": "Use current authority", "tools": [], "output": {"kind": "text"}, "maxOutputTokens": 32, "requestKey": "next", "action": "continue"}
    checkpoint_prefix = '{"system":"Use current authority","messages":[{"role":"system","content":"Use current authority"},{"role":"user","content":"Compare offers"}]}'

    _register_accepted(turn, wire, profile, checkpoint_prefix)
    request = {**base, "input": [{"role": "user", "text": "Compare offers"}, {"role": "assistant", "turn": turn}]}
    from domain_harness.session._composition import _frame_stamp
    frame = {"epoch": 1, "context": {"scope": "scope-1", "revisions": {"item": "v1"}}}
    stamp = _frame_stamp([frame])
    assert json.loads(stamp) == [[1, "scope-1", [["item", "v1"]]]]
    _register_accepted(turn, wire, profile, checkpoint_prefix, stamp)
    model.prepare(profile, request, "run-1", "scope-1", stamp)
    frame["context"]["revisions"]["item"] = "v2"
    with pytest.raises(ModelJsonError) as stale:
        model.prepare(profile, request, "run-1", "scope-1", _frame_stamp([frame]))
    assert stale.value.code == "MODEL_FOREIGN_TURN"
    _register_accepted(turn, wire, profile, checkpoint_prefix)

    prepared = model.prepare(profile, request, "run-1", "scope-1", "stamp-1")
    assert '"content":"partial"' in prepared["body"]

    for patch in ({"stamp": "other-stamp"}, {"prefix": "{}"}, {"runId": "run-other"}):
        saved = model.turns.get(turn)
        assert saved is not None
        restored = dict(saved)
        if "stamp" in patch:
            saved["stamp"] = patch["stamp"]
        if "prefix" in patch:
            saved["prefix"] = patch["prefix"]
        if "runId" in patch:
            saved["runId"] = patch["runId"]
        with pytest.raises(ModelJsonError) as err:
            model.prepare(profile, request, "run-1", "scope-1", "stamp-1")
        assert err.value.code == "MODEL_FOREIGN_TURN"
        saved.update(restored)

    # 未登记的外来轮次
    forged = {"requestId": "x", "attempt": 1, "text": "fake", "calls": [], "usage": {"input": None, "output": None, "total": None, "kind": "unavailable"}}
    with pytest.raises(ModelJsonError) as err:
        model.prepare(profile, {**base, "input": [{"role": "assistant", "turn": forged}]}, "run-1", "scope-1", "stamp-1")
    assert err.value.code == "MODEL_FOREIGN_TURN"

    # 同一 profile 的身份校验是引用相等：另一份等值 profile 对象同样是外来轮次
    twin = model.capture_profile(dict(OPENAI_PROFILE))
    _register_accepted(turn, wire, twin, checkpoint_prefix)
    with pytest.raises(ModelJsonError) as err:
        model.prepare(profile, request, "run-1", "scope-1", "stamp-1")
    assert err.value.code == "MODEL_FOREIGN_TURN"


def _tool_results_request(profile: Any, result: Any) -> Any:
    """构造能到达 tool-results 分支的 continue 请求：登记带 pending 调用的已接纳轮次。"""
    initial = model.prepare(
        profile,
        {**BASE_REQUEST, "tools": [TOOL_SPEC]},
        "run-1", "scope-1", "stamp-1",
    )
    turn = {
        "requestId": "req-1", "attempt": 1, "text": "",
        "calls": [{"id": "call-A", "name": "quote", "input": {"offer": "A"}}],
        "usage": {"input": None, "output": None, "total": None, "kind": "unavailable"},
    }
    model.turns.set(turn, {
        "profile": profile, "runId": "run-1", "scopeId": "scope-1",
        "wire": {"role": "assistant", "content": None, "tool_calls": [
            {"id": "call-A", "type": "function", "function": {"name": "quote", "arguments": '{"offer":"A"}'}}
        ]},
        "turn": turn, "stamp": "stamp-1", "prefix": initial["prefix"],
    })
    return {
        "system": "Use current authority", "tools": [TOOL_SPEC], "output": {"kind": "text"},
        "maxOutputTokens": 32, "requestKey": "next", "action": "continue",
        "input": [
            {"role": "user", "text": "Compare offers"},
            {"role": "assistant", "turn": turn},
            {"role": "tool-results", "results": [result]},
        ],
    }


@pytest.mark.parametrize("protocol", ["openai-chat", "anthropic-messages"])
def test_prepare_tool_results_missing_value_key_is_invalid_json_not_null(protocol: str) -> None:
    """RV-M01-9（CTRL-OBS-10）：tool-results 条目缺 ``value`` 键是 ``undefined``，不是 ``null``。

    TS ``model-wire.ts:107`` ``snapshotJson(result.value, left)`` 对缺键读出 undefined 并立即
    抛 ``MODEL_INVALID_JSON``；显式 ``value: null`` 是已提供的合法 JSON 值，两端一致接受并
    产出 ``"value":null``（openai）/ ``"null"``（anthropic content）。旧 Python 实现用
    ``result.get("value")`` 把缺键混同 None，错误地产出与 TS 不同的线协议。
    """
    profile_dict = OPENAI_PROFILE if protocol == "openai-chat" else ANTHROPIC_PROFILE
    profile = model.capture_profile(dict(profile_dict))

    # 缺 value 键 → MODEL_INVALID_JSON（undefined ≠ null；两协议同码，先于协议分支）
    with pytest.raises(ModelJsonError) as err:
        model.prepare(profile, _tool_results_request(profile, {"callId": "call-A", "error": False}), "run-1", "scope-1", "stamp-1")
    assert err.value.code == "MODEL_INVALID_JSON"

    # 对照组：显式 null 与 0 / "" / false 与 TS 一致被接受（openai 的 content 是内嵌 JSON 串，
    # 引号在线协议里是 \" 转义；anthropic 的 content 是 json_stringify(value) 本身）
    for marker, value in (
        ('\\"value\\":null' if protocol == "openai-chat" else '"content":"null"', None),
        ('\\"value\\":0' if protocol == "openai-chat" else '"content":"0"', 0),
        ('\\"value\\":\\"\\"' if protocol == "openai-chat" else '"content":"\\"\\""', ""),
        ('\\"value\\":false' if protocol == "openai-chat" else '"content":"false"', False),
    ):
        prepared = model.prepare(
            profile,
            _tool_results_request(profile, {"callId": "call-A", "error": False, "value": value}),
            "run-1", "scope-1", "stamp-1",
        )
        assert marker in prepared["body"], (protocol, value, prepared["body"])


def test_decode_openai_text_and_tool_calls_wire_shape() -> None:
    profile = model.capture_profile(dict(OPENAI_PROFILE))
    prepared = model.prepare(profile, dict(BASE_REQUEST), "run-1", "scope-1", "stamp-1")
    observed = {"input": 10, "output": 2, "total": 12, "kind": "observed"}
    decoded = model.decode(
        profile,
        {"choices": [{"message": {"role": "assistant", "content": "hello"}, "finish_reason": "stop"}]},
        prepared, "req-fixed-1", 1, observed,
    )
    turn = decoded["turn"]
    assert (turn.requestId, turn.attempt, turn.text, turn.json) == ("req-fixed-1", 1, "hello", None)
    assert turn.usage == observed
    assert decoded["wire"] == {"role": "assistant", "content": "hello"}

    tool_prepared = model.prepare(profile, {**BASE_REQUEST, "tools": [TOOL_SPEC]}, "run-1", "scope-1", "stamp-1")
    decoded = model.decode(
        profile,
        {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [
            {"id": "call-A", "type": "function", "function": {"name": "quote", "arguments": '{"offer":"A"}'}}
        ]}, "finish_reason": "tool_calls"}]},
        tool_prepared, "req-fixed-1", 1, {"input": None, "output": None, "total": None, "kind": "unavailable"},
    )
    assert decoded["turn"].calls == ({"id": "call-A", "name": "quote", "input": {"offer": "A"}},)
    assert decoded["wire"] == {"role": "assistant", "content": None, "tool_calls": [
        {"id": "call-A", "type": "function", "function": {"name": "quote", "arguments": '{"offer":"A"}'}}
    ]}


def test_decode_openai_rejection_codes() -> None:
    profile = model.capture_profile(dict(OPENAI_PROFILE))
    prepared = model.prepare(profile, dict(BASE_REQUEST), "run-1", "scope-1", "stamp-1")

    def attempt(data: Any) -> str:
        try:
            model.decode(profile, data, prepared, "req-fixed-1", 1, {"input": None, "output": None, "total": None, "kind": "unavailable"})
        except ModelJsonError as error:
            return error.code
        return "<accepted>"

    assert attempt({"choices": []}) == "MODEL_INVALID_RESPONSE"
    assert attempt({"choices": [{}, {"message": {"role": "assistant", "content": "a"}, "finish_reason": "stop"}]}) == "MODEL_INVALID_RESPONSE"
    assert attempt({"choices": [{"message": {"role": "assistant", "content": None}, "finish_reason": "stop"}]}) == "MODEL_CONTENT_MISSING"
    assert attempt({"choices": [{"message": {"role": "assistant"}, "finish_reason": "stop"}]}) == "MODEL_CONTENT_MISSING"
    assert attempt({"choices": [{"message": {"role": "assistant", "content": "partial"}, "finish_reason": "length"}]}) == "MODEL_FINISH_REJECTED"
    assert attempt({"choices": [{"message": {"role": "assistant", "content": None, "refusal": "no"}, "finish_reason": "stop"}]}) == "MODEL_REFUSED"
    assert attempt({"choices": [{"message": {"role": "user", "content": "hello"}, "finish_reason": "stop"}]}) == "MODEL_INVALID_RESPONSE"
    assert attempt({"choices": [{"message": {"role": "assistant", "content": "hello", "temperature": 1}, "finish_reason": "stop"}]}) == "MODEL_UNSUPPORTED_BLOCK"
    assert attempt({"choices": [{"message": {"role": "assistant", "content": "hello", "reasoning_content": "thought"}, "finish_reason": "stop"}]}) == "MODEL_UNSUPPORTED_BLOCK"
    tool_prepared = model.prepare(profile, {**BASE_REQUEST, "tools": [TOOL_SPEC]}, "run-1", "scope-1", "stamp-1")
    with pytest.raises(ModelJsonError) as err:
        model.decode(profile, {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [
            {"id": "call-A", "type": "function", "function": {"name": "quote", "arguments": '{"offer":5}'}}
        ]}, "finish_reason": "tool_calls"}]}, tool_prepared, "req-fixed-1", 1, {"input": None, "output": None, "total": None, "kind": "unavailable"})
    assert err.value.code == "MODEL_TOOL_CORRELATION"


def test_decode_anthropic_blocks_and_finish_reasons() -> None:
    profile = model.capture_profile(dict(ANTHROPIC_PROFILE))
    prepared = model.prepare(profile, dict(BASE_REQUEST), "run-1", "scope-1", "stamp-1")

    def attempt(data: Any) -> str:
        try:
            model.decode(profile, data, prepared, "req-fixed-1", 1, {"input": None, "output": None, "total": None, "kind": "unavailable"})
        except ModelJsonError as error:
            return error.code
        return "<accepted>"

    assert attempt({"content": [{"type": "text", "text": "hello", "meta": "x"}], "stop_reason": "end_turn"}) == "MODEL_UNSUPPORTED_BLOCK"
    assert attempt({"content": [{"type": "thinking", "text": "hmm"}], "stop_reason": "end_turn"}) == "MODEL_UNSUPPORTED_BLOCK"
    assert attempt({"content": [], "stop_reason": "end_turn"}) == "MODEL_CONTENT_MISSING"
    assert attempt({"stop_reason": "end_turn"}) == "MODEL_INVALID_JSON"
    assert attempt({"content": [{"type": "text", "text": "hi"}], "stop_reason": "tool_use"}) == "MODEL_FINISH_REJECTED"

    decoded = model.decode(
        profile,
        {"content": [{"type": "text", "text": '{"lead":2}'}], "stop_reason": "end_turn"},
        prepared, "req-fixed-1", 1, {"input": 95, "output": 4, "total": 99, "kind": "observed"},
    )
    assert decoded["turn"].text == '{"lead":2}'
    assert decoded["wire"] == {"role": "assistant", "content": [{"type": "text", "text": '{"lead":2}'}]}

    strict_prepared = model.prepare(
        profile, {**BASE_REQUEST, "output": {"kind": "json", "strict": True, "schema": STRICT_SCHEMA}}, "run-1", "scope-1", "stamp-1"
    )
    with pytest.raises(ModelJsonError) as err:
        model.decode(profile, {"content": [{"type": "text", "text": '{"lead":"bad"}'}], "stop_reason": "end_turn"}, strict_prepared, "req-fixed-1", 1, {"input": None, "output": None, "total": None, "kind": "unavailable"})
    assert err.value.code == "MODEL_SCHEMA_MISMATCH"
    ok = model.decode(profile, {"content": [{"type": "text", "text": '{"lead":2}'}], "stop_reason": "end_turn"}, strict_prepared, "req-fixed-1", 1, {"input": None, "output": None, "total": None, "kind": "unavailable"})
    assert ok["turn"].json == {"lead": 2}


def test_usage_settlement_openai_and_anthropic() -> None:
    openai = {"protocol": "openai-chat"}
    anthropic = {"protocol": "anthropic-messages"}
    assert model.usage(openai, {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12}) == {"input": 10, "output": 2, "total": 12, "kind": "observed"}
    assert model.usage(openai, {}) == model.unavailable
    assert model.usage(openai, None) == model.unavailable
    assert model.usage(openai, {"prompt_tokens": 7}) == {"input": 7, "output": None, "total": None, "kind": "observed"}
    assert model.usage(openai, {"total_tokens": 12}) == {"input": None, "output": None, "total": 12, "kind": "observed"}
    assert model.usage(openai, {"prompt_tokens": 10, "completion_tokens": 2}) == {"input": 10, "output": 2, "total": 12, "kind": "observed"}
    with pytest.raises(ModelJsonError) as err:
        model.usage(openai, {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 11})
    assert err.value.code == "MODEL_USAGE_INVALID"
    with pytest.raises(ModelJsonError) as err:
        model.usage(openai, {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 5})
    assert err.value.code == "MODEL_USAGE_INVALID"

    assert model.usage(anthropic, {"input_tokens": 80, "output_tokens": 12, "cache_creation_input_tokens": 10, "cache_read_input_tokens": 5}) == {"input": 95, "output": 12, "total": 107, "kind": "observed"}
    # 三个 cache 相关字段缺一即不作完整输入报告
    assert model.usage(anthropic, {"input_tokens": 80, "output_tokens": 12, "cache_creation_input_tokens": 10}) == {"input": None, "output": 12, "total": None, "kind": "observed"}
    assert model.usage(anthropic, {"input_tokens": 80, "output_tokens": 12}) == {"input": None, "output": 12, "total": None, "kind": "observed"}
    assert model.usage(anthropic, {"input_tokens": 80, "output_tokens": 12, "total_tokens": 1, "cache_creation_input_tokens": 10, "cache_read_input_tokens": 5}) == {"input": 95, "output": 12, "total": 107, "kind": "observed"}
    with pytest.raises(ModelJsonError) as err:
        model.usage(openai, {"prompt_tokens": 1.5})
    assert err.value.code == "MODEL_INVALID_LIMIT"


def test_plan_lease_and_proposal_identity_semantics() -> None:
    root_a: dict[str, Any] = {}
    root_b: dict[str, Any] = {}
    plan = model.begin_model_plan(root_a)
    assert model.model_plan(root_a) is plan
    with pytest.raises(ModelJsonError) as err:
        model.begin_model_plan(root_a)
    assert err.value.code == "MODEL_PLAN_REENTRY"
    other = model.begin_model_plan(root_b)
    assert other is not plan
    model.end_model_plan(root_a, {})
    assert model.model_plan(root_a) is plan  # 错误的 plan 对象不清除租约
    model.end_model_plan(root_a, plan)
    assert model.model_plan(root_a) is None

    turn = {"requestId": "req-1", "attempt": 2, "text": "t", "calls": [], "usage": {"input": None, "output": None, "total": None, "kind": "unavailable"}, "json": {"lead": 2}}
    model.register_model_json(turn, "run-1", "scope-1", plan)
    assert model.is_model_json(turn["json"]) is True
    equal_copy = {"lead": 2}
    assert model.is_model_json(equal_copy) is False  # 相等的另一个对象不是已登记提案
    assert model.is_model_json(5) is False
    assert model.consumed_model_origin(turn["json"]) is None
    assert model.consume_model_json(turn["json"], "other-run", "scope-1", plan) is False
    assert model.consume_model_json(turn["json"], "run-1", "other-scope", plan) is False
    assert model.consume_model_json(turn["json"], "run-1", "scope-1", {}) is False
    assert model.consume_model_json(turn["json"], "run-1", "scope-1", plan) is True
    assert model.consume_model_json(turn["json"], "run-1", "scope-1", plan) is False
    assert model.consumed_model_origin(turn["json"]) == {"requestId": "req-1", "attempt": 2}

    primitive = {"requestId": "req-2", "attempt": 1, "text": "t", "calls": [], "usage": {"input": None, "output": None, "total": None, "kind": "unavailable"}, "json": 5}
    model.register_model_json(primitive, "run-1", "scope-1", plan)
    assert model.is_model_json(5) is False


def _collect_unraisables() -> tuple[list, Any]:
    """换装 ``sys.unraisablehook`` 收集被忽略的异常（weakref.finalize 回调错误走这里）。"""
    import sys

    captured: list[Any] = []

    def _hook(unraisable: Any) -> None:
        captured.append((type(unraisable.exc_value).__name__, str(unraisable.exc_value)))

    old = sys.unraisablehook
    sys.unraisablehook = _hook
    return captured, old


def test_plan_lease_release_after_end_emits_no_unraisable() -> None:
    """HYG3b H（CTRL-OBS-16，W03 Builder 上报）：``end_model_plan`` 弹出条目后释放 root，
    ``weakref.finalize`` 的清理回调不得再对已不存在的键抛 ``KeyError``（旧实现经
    ``sys.unraisablehook`` 以「Exception ignored in: <weakref.finalize …>」泄漏到 stderr）。
    """
    import gc
    import weakref

    import sys

    class _Root:
        """可弱引用宿主的最小形态（``object()`` 实例不可弱引用；dict 形态走不可弱引用分支）。"""

    captured, old_hook = _collect_unraisables()
    try:
        root = _Root()
        plan = model.begin_model_plan(root)
        model.end_model_plan(root, plan)
        ref = weakref.ref(root)
        del root
        gc.collect()
        assert ref() is None
        assert captured == [], f"unraisable exceptions leaked: {captured}"
    finally:
        sys.unraisablehook = old_hook
        gc.collect()


def test_turn_registry_and_proposal_finalize_tolerate_absent_entries() -> None:
    """同型修复：``_TurnRegistry.set`` / ``register_model_json`` 的清理回调对同一键的
    二次登记（两次 set → 两个 finalize）也不产生被忽略异常。"""
    import gc
    import sys
    import weakref

    class _Turn:
        pass

    captured, old_hook = _collect_unraisables()
    try:
        profile = model.capture_profile(dict(OPENAI_PROFILE))
        turn = _Turn()
        model.turns.set(turn, {"profile": profile, "runId": "run-1", "scopeId": "scope-1",
                               "wire": {"role": "assistant", "content": "x"}, "turn": turn,
                               "stamp": "stamp-1", "prefix": "{}"})
        model.turns.set(turn, {"profile": profile, "runId": "run-1", "scopeId": "scope-1",
                               "wire": {"role": "assistant", "content": "y"}, "turn": turn,
                               "stamp": "stamp-1", "prefix": "{}"})
        turn_ref = weakref.ref(turn)
        del turn
        gc.collect()
        assert turn_ref() is None
        assert captured == [], f"unraisable exceptions leaked from _TurnRegistry: {captured}"

        carrier = _Turn()
        json_value = {"lead": 1}
        model.register_model_json(carrier, "run-1", "scope-1", object())
        model.register_model_json(carrier, "run-1", "scope-1", object())
        carrier_ref = weakref.ref(carrier)
        del carrier
        gc.collect()
        assert carrier_ref() is None
        assert captured == [], f"unraisable exceptions leaked from _proposals: {captured}"
    finally:
        sys.unraisablehook = old_hook
        gc.collect()



# ---------------------------------------------------------------- 元素级行为（经 W02 会话与回环替身）

async def _generate_case(
    profile_spec: dict[str, Any],
    route: dict[str, Any],
    request: Any = None,
    credential_override: Any = None,
    limits_patch: Any = None,
    validate: Any = None,
) -> tuple[Any, list[Any], dict[str, Any], list[str]]:
    """一次 generate 的完整运行：回环替身 + 受控会话；返回六态、观察、服务端捕获与副作用。"""
    fx_calls: list[str] = []

    def fx(name: str) -> None:
        fx_calls.append(name)

    controller = SessionAbortController()
    state: dict[str, Any] = {"requests": 0, "details": []}
    request_seen = asyncio.Event()
    harness = await ModelServerHarness.create({"route": route}, state, fx, request_seen)
    try:
        profile = dict(profile_spec)
        # 线族常量用固定回环端口 9 占位；统一归一为 OS 分配端口的 :0 占位再替换。
        profile["endpoint"] = profile["endpoint"].replace("127.0.0.1:9", "127.0.0.1:0")
        base_credential = profile["credential"]

        def counted_credential(*_args: Any) -> Any:
            fx("credential")
            return base_credential()

        if credential_override is not None:
            def override_credential(*_args: Any) -> Any:
                fx("credential")
                return credential_override()

            profile["credential"] = override_credential
        else:
            profile["credential"] = counted_credential
        if limits_patch:
            profile["limits"] = {**profile["limits"], **limits_patch}
        profile["endpoint"] = substitute_port(profile["endpoint"], harness.port)
        events: list[Any] = []

        def observe(record: Any) -> None:
            projected = json.loads(json.dumps(record))
            outcome_record = projected.get("outcome")
            if isinstance(outcome_record, dict) and outcome_record.get("status") == "COMPLETE" and outcome_record.get("value") is None:
                projected["outcome"].pop("value", None)
            events.append(projected)

        control: dict[str, Any] = {
            "current": lambda: True,
            "knowledge": {
                "current": lambda: {"epoch": 1, "context": {"scope": "root", "revisions": {}}},
                "equal": lambda key, left, right: left is right,
                "maxItems": 0,
            },
            "limits": {
                "maxWork": 2000000, "maxEvents": 200, "maxActiveScopes": 8, "maxActiveMs": 10000,
                "maxSettlementMs": 1000, "maxNoProgress": 5,
                "model": {"maxCalls": 6, "maxRetries": 1, "maxOutputTokens": 32},
            },
            "signal": controller.signal,
            "observe": observe,
        }
        session = StandardWorkflowSession(SESSION_LIMITS, control)
        element = model.ModelElement(profile)
        collected: dict[str, Any] = {}

        async def root_action(root: Any) -> dict[str, Any]:
            # 只把 JSON 可投影的值交还给会话（ModelTurn 由本测试直接持有并断言）。
            collected["outcome"] = await element.generate(root, build_request(request or {}))
            return {"status": "COMPLETE", "value": None}

        session_outcome = await session.run(root_action, {
            "goal": "actual validated result", "requiredKnowledge": [], "terminalReads": 0,
            "validate": validate or (lambda value, view: {"status": "COMPLETE", "value": None}),
        })
        return collected["outcome"], events, state, fx_calls, session_outcome
    finally:
        await harness.close()


def _result_event(events: list[Any]) -> Any:
    matches = [e for e in events if e.get("kind") == "model" and e.get("action") == "result"]
    assert matches, "model result observation must be delivered"
    return matches[0]


def test_element_generate_text_ok_and_log_has_no_credential() -> None:
    route = {"body": json.dumps({"choices": [{"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12}})}
    outcome, events, state, fx_calls, _session_outcome = asyncio.run(_generate_case(OPENAI_PROFILE, route))
    assert outcome["status"] == "COMPLETE"
    turn = outcome["value"]
    assert turn.text == "ok"
    assert turn.usage == {"input": 10, "output": 2, "total": 12, "kind": "observed"}
    assert state["requests"] == 1
    detail = state["details"][0]
    assert detail["body"] == OPENAI_BASELINE_BODY
    assert detail["authorization"] == "Bearer <redacted>"
    assert detail["xApiKey"] is None
    assert detail["anthropicVersion"] is None
    # 凭据标记不出现在任何事件/错误文本（日志无密钥）。
    assert "test-credential" not in json.dumps(events)
    # 工具建议只是数据：除一次凭据与一次 HTTP 外没有别的副作用。
    assert fx_calls.count("credential") == 1
    assert fx_calls.count("http-request") == 1
    assert _result_event(events)["detail"]["code"] == "MODEL_COMPLETE"


def test_element_generate_anthropic_headers_and_usage() -> None:
    route = {"body": json.dumps({"content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn", "usage": {"output_tokens": 2}})}
    outcome, events, state, fx_calls, _session_outcome = asyncio.run(_generate_case(ANTHROPIC_PROFILE, route))
    assert outcome["status"] == "COMPLETE"
    assert outcome["value"].usage == {"input": None, "output": 2, "total": None, "kind": "observed"}
    detail = state["details"][0]
    assert detail["authorization"] is None
    assert detail["xApiKey"] == "<redacted>"
    assert detail["anthropicVersion"] == "2023-06-01"
    assert "test-credential" not in json.dumps(events)


def test_element_generate_credential_failure_never_reaches_http() -> None:
    effects: list[str] = []

    def credential() -> str:
        effects.append("credential")
        raise RuntimeError("credential unavailable")

    outcome, _events, state, _fx, _session_outcome = asyncio.run(_generate_case(OPENAI_PROFILE, {"body": "{}"}, credential_override=credential))
    assert outcome["status"] == "FAILED"
    assert outcome["reason"] == {"code": "MODEL_CREDENTIAL_FAILED", "message": "Model request did not complete"}
    assert state["requests"] == 0
    assert effects == ["credential"]


def test_element_generate_credential_shape_rejections() -> None:
    overrides = (
        (lambda: "", "empty"),
        (lambda: "first\nsecond", "newline"),
        (lambda: "x" * 8193, "long"),
        (lambda: 7, "non-string"),
    )
    for credential, label in overrides:
        outcome, _events, state, fx_calls, _session_outcome = asyncio.run(_generate_case(OPENAI_PROFILE, {"body": "{}"}, credential_override=credential))
        assert outcome["status"] == "FAILED", label
        assert outcome["reason"]["code"] == "MODEL_CREDENTIAL_FAILED", label
        assert state["requests"] == 0, label
        assert fx_calls == ["credential"], label


def test_element_generate_status_code_boundaries() -> None:
    cases = [
        ({"firstStatus": 302, "headers": {"location": "/target"}, "body": "redirect"}, "MODEL_REDIRECT"),
        ({"firstStatus": 429}, "MODEL_RATE_LIMIT"),
        ({"firstStatus": 401}, "MODEL_AUTH_FAILED"),
        ({"firstStatus": 403}, "MODEL_AUTH_FAILED"),
        ({"firstStatus": 500}, "MODEL_PROVIDER_FAILED"),
        ({"firstStatus": 404}, "MODEL_HTTP_FAILED"),
    ]
    for route, expected_code in cases:
        outcome, _events, state, _fx, _session_outcome = asyncio.run(_generate_case(OPENAI_PROFILE, route))
        assert outcome["status"] == "FAILED", expected_code
        assert outcome["reason"]["code"] == expected_code, expected_code
        assert state["requests"] == 1, expected_code


def test_element_generate_timeout_maps_to_model_timeout() -> None:
    outcome, _events, state, _fx, _session_outcome = asyncio.run(
        _generate_case(OPENAI_PROFILE, {"holdMs": 4000}, limits_patch={"timeoutMs": 60})
    )
    assert outcome["status"] == "FAILED"
    assert outcome["reason"]["code"] == "MODEL_TIMEOUT"
    assert state["requests"] == 1


def test_element_generate_connection_destroy_maps_to_execution_failed() -> None:
    outcome, _events, state, _fx, _session_outcome = asyncio.run(_generate_case(OPENAI_PROFILE, {"destroy": True}))
    assert outcome["status"] == "FAILED"
    assert outcome["reason"]["code"] == "MODEL_EXECUTION_FAILED"
    assert state["requests"] == 1


def test_element_generate_invalid_json_body_and_byte_limit() -> None:
    outcome, _events, state, _fx, _session_outcome = asyncio.run(_generate_case(OPENAI_PROFILE, {"body": "not-json-at-all"}))
    assert outcome["status"] == "FAILED"
    assert outcome["reason"]["code"] == "MODEL_INVALID_JSON"

    outcome, _events, state, _fx, _session_outcome = asyncio.run(_generate_case(OPENAI_PROFILE, {"body": "x" * 5000}))
    assert outcome["status"] == "FAILED"
    assert outcome["reason"]["code"] == "MODEL_BYTE_LIMIT"
    assert state["requests"] == 1


def test_element_generate_truncated_finish_refusal_and_reasoning() -> None:
    truncated = json.dumps({"choices": [{"message": {"role": "assistant", "content": "partial"}, "finish_reason": "length"}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})
    outcome, _events, _state, _fx, _session_outcome = asyncio.run(_generate_case(OPENAI_PROFILE, {"body": truncated}))
    assert outcome["status"] == "FAILED"
    assert outcome["reason"]["code"] == "MODEL_FINISH_REJECTED"

    refusal = json.dumps({"choices": [{"message": {"role": "assistant", "content": None, "refusal": "cannot"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})
    outcome, _events, _state, _fx, _session_outcome = asyncio.run(_generate_case(OPENAI_PROFILE, {"body": refusal}))
    assert outcome["reason"]["code"] == "MODEL_REFUSED"

    reasoning = json.dumps({"choices": [{"message": {"role": "assistant", "content": "ok", "reasoning_content": "thought"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})
    outcome, _events, _state, _fx, _session_outcome = asyncio.run(_generate_case(OPENAI_PROFILE, {"body": reasoning}))
    assert outcome["reason"]["code"] == "MODEL_UNSUPPORTED_BLOCK"


def test_element_generate_usage_overrun_stops_the_root() -> None:
    body = json.dumps({"choices": [{"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 2, "completion_tokens": 33, "total_tokens": 35}})
    outcome, events, _state, _fx, _session_outcome = asyncio.run(_generate_case(OPENAI_PROFILE, {"body": body}))
    assert outcome["status"] == "FAILED"
    assert outcome["reason"]["code"] == "MODEL_OUTPUT_OVERRUN"
    assert _result_event(events)["detail"]["code"] == "MODEL_OUTPUT_OVERRUN"
    assert "test-credential" not in json.dumps(events)


def test_element_generate_missing_usage_is_unavailable_and_still_completes() -> None:
    body = json.dumps({"content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn"})
    outcome, _events, _state, _fx, _session = asyncio.run(_generate_case(ANTHROPIC_PROFILE, {"body": body}))
    assert outcome["status"] == "COMPLETE"
    assert outcome["value"].usage == {"input": None, "output": None, "total": None, "kind": "unavailable"}


def test_element_generate_session_reject_is_not_completing() -> None:
    def validate(value: Any, view: Any) -> dict[str, Any]:
        return {"status": "FAILED", "reason": {"code": "VALIDATE_REJECTED", "message": "probe reject"}}

    body = json.dumps({"choices": [{"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12}})
    outcome, _events, _state, _fx, session_outcome = asyncio.run(_generate_case(OPENAI_PROFILE, {"body": body}, validate=validate))
    # 模型轮次本身 COMPLETE，但会话层的验证拒绝绝不折叠成 COMPLETE。
    assert outcome["status"] == "COMPLETE"
    assert outcome["value"].text == "ok"
    assert session_outcome["status"] == "FAILED"
    assert session_outcome["reason"]["code"] == "VALIDATE_REJECTED"


def test_element_generate_tool_suggestions_are_data_only() -> None:
    tool_call_body = json.dumps({"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [
        {"id": "call-A", "type": "function", "function": {"name": "quote", "arguments": '{"offer":"A"}'}}
    ]}, "finish_reason": "tool_calls"}], "usage": {"prompt_tokens": 9, "completion_tokens": 3, "total_tokens": 12}})
    request = {**BASE_REQUEST, "tools": [TOOL_SPEC]}
    outcome, _events, state, fx_calls, _session_outcome = asyncio.run(_generate_case(OPENAI_PROFILE, {"body": tool_call_body}, request))
    assert outcome["status"] == "COMPLETE"
    assert outcome["value"].calls == ({"id": "call-A", "name": "quote", "input": {"offer": "A"}},)
    # 没有任何工具被执行：副作用恰为一次凭据与一次 HTTP。
    assert fx_calls.count("credential") == 1
    assert fx_calls.count("http-request") == 1
    assert state["requests"] == 1




def test_wire_text_trim_follows_ecmascript_whitespace_set() -> None:
    """``model-wire.ts:38`` ``s.trim()`` 按 ECMAScript 空白集合（不能用 ``str.strip()``）。

    改回 ``s.strip()`` 即失败：U+FEFF-only 会从 MODEL_INVALID_REQUEST 变 MODEL_INVALID_TOOL，
    U+0085/U+001C-only 会从 MODEL_INVALID_TOOL 变 MODEL_INVALID_REQUEST。
    """
    profile = {**OPENAI_PROFILE}
    bom = chr(0xFEFF)
    nel = chr(0x0085)
    file_separator = chr(0x001C)
    ideographic_space = chr(0x3000)

    def tool_name_code(name: str) -> str:
        try:
            model.prepare(profile, {**BASE_REQUEST, "tools": [{**TOOL_SPEC, "name": name}]}, "run-1", "scope-1", "stamp-1")
        except ModelJsonError as error:
            return error.code
        return "<accepted>"

    # U+FEFF（BOM）在 JS 是空白：BOM-only 文本判空 -> MODEL_INVALID_REQUEST
    assert tool_name_code(bom) == "MODEL_INVALID_REQUEST"
    assert tool_name_code(bom + "quote") == "MODEL_INVALID_TOOL"  # 去掉 BOM 后 "quote" 合法
    # U+0085（NEL）与 U+001C-U+001F 在 JS 不是空白：文本非空，走名字字符集检查
    assert tool_name_code(nel) == "MODEL_INVALID_TOOL"
    assert tool_name_code(file_separator) == "MODEL_INVALID_TOOL"
    assert tool_name_code(chr(0x001F)) == "MODEL_INVALID_TOOL"
    # 对照：ECMA 集合内的普通空白判空
    assert tool_name_code(" ") == "MODEL_INVALID_REQUEST"
    assert tool_name_code(ideographic_space) == "MODEL_INVALID_REQUEST"


def test_wire_text_length_measured_in_utf16_units_and_bytes() -> None:
    """``str`` 上限按 UTF-16 码元数与 UTF-8 字节数双界（``base.str_value``）。

    非 BMP 字符的字节界总是先于码元界触发（TS ``Buffer.byteLength`` 同样如此）：
    17 个 emoji（34 码元 <= 64 但 68 字节 > 64）-> MODEL_INVALID_JSON；
    16 个 emoji（32 码元、64 字节，双界都在界内）-> 走名字字符集检查 MODEL_INVALID_TOOL。
    改回 ``len()`` 码点计数即失败：17 个 emoji 的码点数 17 <= 64 会放行。
    """
    profile = {**OPENAI_PROFILE}
    emoji = chr(0x1F680)
    with pytest.raises(ModelJsonError) as err:
        model.prepare(profile, {**BASE_REQUEST, "tools": [{**TOOL_SPEC, "name": emoji * 17}]}, "run-1", "scope-1", "stamp-1")
    assert err.value.code == "MODEL_INVALID_JSON"
    with pytest.raises(ModelJsonError) as err:
        model.prepare(profile, {**BASE_REQUEST, "tools": [{**TOOL_SPEC, "name": emoji * 16}]}, "run-1", "scope-1", "stamp-1")
    assert err.value.code == "MODEL_INVALID_TOOL"


def test_decode_call_id_blank_judged_by_ecmascript_trim() -> None:
    profile = model.capture_profile(dict(OPENAI_PROFILE))
    prepared = model.prepare(profile, {**BASE_REQUEST, "tools": [TOOL_SPEC]}, "run-1", "scope-1", "stamp-1")
    with pytest.raises(ModelJsonError) as err:
        model.decode(
            profile,
            {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [
                {"id": chr(0xFEFF), "type": "function", "function": {"name": "quote", "arguments": '{"offer":"A"}'}}
            ]}, "finish_reason": "tool_calls"}]},
            prepared, "req-fixed-1", 1, {"input": None, "output": None, "total": None, "kind": "unavailable"},
        )
    assert err.value.code == "MODEL_INVALID_REQUEST"


@pytest.mark.parametrize("prefix", ["https:", "https:/", "https:////", "https:\\"])
def test_normalized_endpoint_must_reject_credentials(prefix):
    with pytest.raises(ModelJsonError) as err:
        model.capture_profile({**OPENAI_PROFILE, "endpoint": prefix + "u:p@example.org/v1/chat/completions"})
    assert err.value.code == "MODEL_INVALID_ENDPOINT"
