"""M01 round-2 additions: VAL coverage gaps, json_stringify byte tests, degraded inputs,
turns registry weakref, unavailable immutability."""
from __future__ import annotations

from collections import Counter

import pytest

from dh_oracle import manifest as manifest_mod

from domain_harness import model
from domain_harness.base import ModelJsonError
from domain_harness.model import ModelTurn

from ._driver import OPENAI_FEATURES
from .conftest import EXPECTED_CASES, REFERENCE_DIR, WHITELIST_PATH
from .test_reference_integrity import _loaded, _whitelist

OPENAI_PROFILE = {
    "id": "openai-chat", "protocol": "openai-chat", "endpoint": "http://127.0.0.1:9/v1/chat/completions",
    "model": "fixture-model", "credential": lambda: "test-credential",
    "features": {"tools": True, "jsonSchema": True, "toolsWithJsonSchema": True},
    "limits": {"requestBytes": 4096, "responseBytes": 4096, "maxOutputTokens": 32, "timeoutMs": 1000},
    "tokenField": "max_completion_tokens",
}
TOOL_SPEC = {
    "name": "quote", "description": "actual current quote",
    "inputSchema": {"type": "object", "properties": {"offer": {"type": "string"}}, "required": ["offer"], "additionalProperties": False},
}
BASE_REQUEST = {
    "system": "Use current authority", "input": [{"role": "user", "text": "Compare offers"}], "tools": [],
    "output": {"kind": "text"}, "maxOutputTokens": 32, "requestKey": "first", "action": "initial", "reason": "actual domain request",
}


def test_prepare_pending_tool_calls_at_end_rejected() -> None:
    """``model-wire.ts:115`` ``if(pending||...)``：以带未回应 tool call 的 assistant 轮结尾
    -> MODEL_TOOL_CORRELATION。变异：去掉该守卫 -> 本用例不再抛错。
    """
    profile = model.capture_profile(dict(OPENAI_PROFILE))
    turn = {"requestId": "req-1", "attempt": 1, "text": "", "calls": [{"id": "call-A", "name": "quote", "input": {"offer": "A"}}], "usage": {"input": 1, "output": 1, "total": 2, "kind": "observed"}}
    wire_msg = {"role": "assistant", "content": None, "tool_calls": [{"id": "call-A", "type": "function", "function": {"name": "quote", "arguments": '{"offer":"A"}'}}]}
    checkpoint_prefix = '{"system":"Use current authority","messages":[{"role":"system","content":"Use current authority"},{"role":"user","content":"Compare offers"}]}'
    model.turns.set(turn, {"profile": profile, "runId": "run-1", "scopeId": "scope-1", "wire": wire_msg, "turn": turn, "stamp": "stamp-1", "prefix": checkpoint_prefix})
    request = {**BASE_REQUEST, "action": "continue", "requestKey": "next", "tools": [TOOL_SPEC],
               "input": [{"role": "user", "text": "Compare offers"}, {"role": "assistant", "turn": turn}]}
    with pytest.raises(ModelJsonError) as err:
        model.prepare(profile, request, "run-1", "scope-1", "stamp-1")
    assert err.value.code == "MODEL_TOOL_CORRELATION"


# ---------------------------------------------------------------- VAL-M01-1 缺口 B：manifest families
def test_manifest_families_is_record_scenario_histogram() -> None:
    """``manifest.json`` 的 ``families`` 必须等于按 ``record.scenario`` 统计的族直方图，且总数 = EXPECTED_CASES。

    变异：把 manifest 里某个族计数改掉 -> 本断言失败。
    """
    loaded = _loaded()
    manifest = manifest_mod.verify_manifest(REFERENCE_DIR, whitelist=_whitelist())
    histogram = Counter(r.scenario for r in loaded)
    assert sum(histogram.values()) == EXPECTED_CASES
    assert manifest["families"] == dict(histogram)


# ---------------------------------------------------------------- RV-M01-2：JSON.stringify 字节精确
def test_json_stringify_float_1e_minus_6_decimal_form() -> None:
    """Node JSON.stringify(1e-6) -> '0.000001'；session 的 repr 分支会给 '1e-06'。
    待 W02-fix 合入后通过。"""
    from domain_harness.session._runtime import json_stringify
    assert json_stringify(1e-6) == "0.000001"


def test_json_stringify_float_1e_minus_7_exponent_form() -> None:
    """Node JSON.stringify(1e-7) -> '1e-7'；当前 repr 分支已正确。"""
    from domain_harness.session._runtime import json_stringify
    assert json_stringify(1e-7) == "1e-7"


def test_json_stringify_float_1p5e_minus_7() -> None:
    from domain_harness.session._runtime import json_stringify
    assert json_stringify(1.5e-7) == "1.5e-7"


def test_json_stringify_integer_shaped_keys_sorted_before_string_keys() -> None:
    """Node JSON.stringify({"2":1,"1":2,"x":3,"10":4}) -> '{"1":2,"2":1,"10":4,"x":3}'
    整数形态键按数值升序排在字符串键之前。待 W02-fix 合入后通过。"""
    from domain_harness.session._runtime import json_stringify
    assert json_stringify({"2": 1, "1": 2, "x": 3, "10": 4}) == '{"1":2,"2":1,"10":4,"x":3}'


def test_json_stringify_out_of_safe_range_int_rounds_to_binary64() -> None:
    """Node JSON.stringify(9007199254740993) -> '9007199254740992'（binary64 舍入）。
    待 W02-fix 合入后通过。"""
    from domain_harness.session._runtime import json_stringify
    assert json_stringify(9007199254740993) == "9007199254740992"


# ---------------------------------------------------------------- RV-M01-3：退化输入
def test_prepare_tools_with_non_dict_rejected_as_model_invalid_json() -> None:
    """TS 实测（model-wire.ts:71-72 t.name on 5）：Error MODEL_INVALID_JSON。"""
    profile = model.capture_profile(dict(OPENAI_PROFILE))
    with pytest.raises(ModelJsonError) as err:
        model.prepare(profile, {**BASE_REQUEST, "tools": [5]}, "run-1", "scope-1", "stamp-1")
    assert err.value.code == "MODEL_INVALID_JSON"


def test_prepare_input_with_none_raises_v8_style_type_error() -> None:
    """TS 实测（model-wire.ts:93 part.role on null）：TypeError 'Cannot read properties of null (reading role)'。"""
    profile = model.capture_profile(dict(OPENAI_PROFILE))
    with pytest.raises(TypeError) as err:
        model.prepare(profile, {**BASE_REQUEST, "input": [None]}, "run-1", "scope-1", "stamp-1")
    assert "null" in str(err.value) and "role" in str(err.value)


def test_capture_profile_missing_limits_raises_v8_style_type_error() -> None:
    """TS 实测（model-wire.ts:52 l.requestBytes on undefined）：TypeError 'Cannot read properties of undefined (reading requestBytes)'。"""
    spec = {k: v for k, v in OPENAI_PROFILE.items() if k != "limits"}
    with pytest.raises(TypeError) as err:
        model.capture_profile(spec)
    assert "requestBytes" in str(err.value)


# ---------------------------------------------------------------- RV-M01-4：turns 弱引用
def test_turns_registry_releases_weakly_referenced_turns() -> None:
    """del + gc.collect() 后登记表条目消失（与 TS WeakMap 键亡条目亡一致）。

    变异：去掉 finalize -> 本断言失败。
    """
    import gc
    profile = model.capture_profile(dict(OPENAI_PROFILE))
    turn = ModelTurn(requestId="req-gc", attempt=1, text="", calls=(), usage={"input": None, "output": None, "total": None, "kind": "unavailable"})
    model.turns.set(turn, {"profile": profile, "runId": "run-1", "scopeId": "scope-1", "wire": {}, "turn": turn, "stamp": "s", "prefix": ""})
    assert model.turns.get(turn) is not None
    before = len(model.turns)
    del turn
    gc.collect()
    assert len(model.turns) == before - 1


# ---------------------------------------------------------------- RV-M01-6：unavailable 不可变
def test_unavailable_is_immutable_mapping() -> None:
    """TS Object.freeze：调用方改动不会污染全局 unavailable。"""
    import types
    assert isinstance(model.unavailable, types.MappingProxyType)
    with pytest.raises(TypeError):
        model.unavailable["input"] = 42
    assert model.unavailable["input"] is None
