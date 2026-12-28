"""D01 语义/行为测试：L3 验证入口逐项覆盖，每条关键断言都能识别一个错误实现。

覆盖三类此前参照只间接钉住的语义：ECMAScript ``trim()`` 空白集合与 UTF-8 字节口径
（#1986 CTRL-OBS-7）、``undefined ≠ null``（键缺失 / 显式 null / undefined 哨兵三向；
#1986 RV2-W02-3）、错误通道（拒绝是 ``rejected`` 对象而不是抛异常或 ``accepted``）。
"""
from __future__ import annotations

import math
from typing import Any

import pytest

from domain_harness.base import UNDEFINED
from domain_harness.codec import (
    DurableRebindManifest,
    artifact_identity,
    attach_durable_artifacts,
    canonical_durable_json,
    decode_durable_value,
    default_durable_store_limits,
    definition_pin_digest,
    durable_digest,
    intersect_durable_limits,
    resolve_durable_limits,
    snapshot_definition_pin,
    validate_artifact_reference,
)
from domain_harness.codec._js import JS_TRIM_CHARS

BOUNDS = {"maxDepth": 64, "maxJsonItems": 16384, "maxKeyBytes": 256}


def _accepted(value: dict[str, Any]) -> Any:
    assert value["kind"] == "accepted", value
    return value["value"]


def _code(value: dict[str, Any]) -> str:
    assert value["kind"] == "rejected", value
    assert set(value) == {"kind", "code"}, "rejection is a plain {kind, code} object"
    return value["code"]


# ---------------------------------------------------------------- canonical JSON 字节语义

def test_canonical_key_sort_is_utf16_code_unit_order() -> None:
    """astral（代理对 0xD83D…）排在 U+E000/U+FFFF 之前；按 Python 码点排序会把 astral
    放到最后——改坏排序即失败。"""
    result = canonical_durable_json({"\uffff": 1, "\U0001f601": 2, "\ue000": 3, "a": 4}, BOUNDS, 1000)
    text = _accepted(result)
    assert text == '{"a":4,"😁":2,"\ue000":3,"\uffff":1}'


def test_canonical_escapes_match_json_stringify() -> None:
    """控制字符短形式、``"``/``\\``、DEL 不转义、非 ASCII 不转义。"""
    text = "\x01\t\"\\\x7f\U0001f601中"
    result = canonical_durable_json(text, BOUNDS, 1000)
    assert _accepted(result) == '"\\u0001\\t\\"\\\\\x7f\U0001f601中"'


def test_canonical_rejects_neg_zero_and_non_finite_but_accepts_null_bool() -> None:
    assert _code(canonical_durable_json(-0.0, BOUNDS, 1000)) == "CODEC_INVALID"
    assert _code(canonical_durable_json(float("nan"), BOUNDS, 1000)) == "CODEC_INVALID"
    assert _code(canonical_durable_json(float("inf"), BOUNDS, 1000)) == "CODEC_INVALID"
    assert _code(canonical_durable_json(UNDEFINED, BOUNDS, 1000)) == "CODEC_INVALID"
    assert _accepted(canonical_durable_json(None, BOUNDS, 1000)) == "null"
    assert _accepted(canonical_durable_json(True, BOUNDS, 1000)) == "true"


def test_canonical_number_text_matches_ecmascript() -> None:
    assert _accepted(canonical_durable_json(1e21, BOUNDS, 1000)) == "1e+21"
    assert _accepted(canonical_durable_json(1e-7, BOUNDS, 1000)) == "1e-7"
    assert _accepted(canonical_durable_json(9007199254740991, BOUNDS, 1000)) == "9007199254740991"
    assert _accepted(canonical_durable_json(2.0**53, BOUNDS, 1000)) == "9007199254740992"


def test_canonical_undefined_member_and_explicit_null_diverge() -> None:
    """``undefined ≠ null``：显式 null 是数据（规范化为 ``null``）；undefined 值成员非法。"""
    assert _accepted(canonical_durable_json({"a": None}, BOUNDS, 1000)) == '{"a":null}'
    assert _code(canonical_durable_json({"a": UNDEFINED}, BOUNDS, 1000)) == "CODEC_INVALID"
    assert _accepted(canonical_durable_json({}, BOUNDS, 1000)) == "{}"


def test_canonical_max_bytes_boundaries() -> None:
    """2^53-1（本 Node 构建的 buffer.constants.MAX_LENGTH）可接受；2^53 拒绝；文本字节预算精确。"""
    assert canonical_durable_json(1, BOUNDS, 2**53 - 1)["kind"] == "accepted"
    assert _code(canonical_durable_json(1, BOUNDS, 2.0**53)) == "BOUND_EXCEEDED"
    assert canonical_durable_json("ab", BOUNDS, 4)["kind"] == "accepted"
    assert _code(canonical_durable_json("ab", BOUNDS, 3)) == "BOUND_EXCEEDED"
    assert canonical_durable_json({"a": "b"}, BOUNDS, 9)["kind"] == "accepted"
    assert _code(canonical_durable_json({"a": "b"}, BOUNDS, 8)) == "BOUND_EXCEEDED"


def test_canonical_forbidden_and_sparse_and_cycle() -> None:
    assert _code(canonical_durable_json({"__proto__": 1}, BOUNDS, 1000)) == "CODEC_INVALID"
    assert _code(canonical_durable_json({"constructor": 1}, BOUNDS, 1000)) == "CODEC_INVALID"
    loop: dict[str, Any] = {}
    loop["self"] = loop
    assert _code(canonical_durable_json(loop, BOUNDS, 1000)) == "CODEC_INVALID"


# ---------------------------------------------------------------- trim 集合与字节口径（CTRL-OBS-7）

def test_js_trim_set_differs_from_python_strip() -> None:
    """ECMAScript trim 集合：含 U+FEFF、不含 U+0085 与 U+001C–001F——与 ``str.strip()`` 相反。"""
    assert "\ufeff".strip(JS_TRIM_CHARS) == "", "JS trims U+FEFF; str.strip() would keep it"
    assert "\u0085".strip(JS_TRIM_CHARS) == "\u0085", "JS keeps U+0085; str.strip() would drop it"
    assert "\u001c".strip(JS_TRIM_CHARS) == "\u001c"
    assert "\u001f".strip(JS_TRIM_CHARS) == "\u001f"
    assert "\u3000a\u2028".strip(JS_TRIM_CHARS) == "a"
    # str.strip() 的差异面（实现改回 strip() 时下列断言即失败）
    assert "\ufeff".strip() != ""
    assert "\u0085".strip() == ""
    assert "\u001c".strip() == ""


def test_pin_string_fields_use_js_trim_and_utf8_bytes() -> None:
    """U+FEFF 单独作为 definitionId → trim 后为空 → 拒绝（改回 ``strip()`` 反而会接受）；
    U+0085 / U+001C 单独 → JS trim 后非空 → 接受（改回 ``strip()`` 会拒绝）。"""
    def pin(definition_id: str) -> dict[str, Any]:
        return {"definitionId": definition_id, "version": "1", "packageId": "p",
                "packageDigest": "a" * 64, "schemaVersion": 1, "codecId": "c",
                "codecVersion": 1, "codecManifestDigest": "b" * 64}

    assert _code(snapshot_definition_pin(pin("\ufeff"), 256)) == "INVALID_DEFINITION"
    assert snapshot_definition_pin(pin("\u0085"), 256)["kind"] == "accepted"
    assert snapshot_definition_pin(pin("\u001c"), 256)["kind"] == "accepted"
    assert snapshot_definition_pin(pin("  "), 256)["kind"] == "rejected"
    # 非 BMP（emoji）：UTF-8 每字 4 字节——按 ``len()`` 计数会把 64 字符当 64 字节，边界错位。
    assert snapshot_definition_pin(pin("🙂" * 64), 256)["kind"] == "accepted"
    assert _code(snapshot_definition_pin(pin("🙂" * 65), 256)) == "INVALID_DEFINITION"
    # CJK：每字 3 字节——85 字 = 255 字节接受、86 字 = 258 字节拒绝（len() 口径两者都接受）。
    assert snapshot_definition_pin(pin("中" * 85), 256)["kind"] == "accepted"
    assert _code(snapshot_definition_pin(pin("中" * 86), 256)) == "INVALID_DEFINITION"


def test_definition_pin_digest_is_key_order_insensitive_and_version_sensitive() -> None:
    base = {"definitionId": "catalog-order", "version": "1", "packageId": "catalog",
            "packageDigest": "a" * 64, "schemaVersion": 1, "codecId": "catalog-state",
            "codecVersion": 1, "codecManifestDigest": "b" * 64}
    direct = _accepted(definition_pin_digest(base, 256))
    reversed_input = dict(reversed(list(base.items())))
    assert _accepted(definition_pin_digest(reversed_input, 256)) == direct
    changed = dict(base, version="2")
    assert _accepted(definition_pin_digest(changed, 256)) != direct
    assert len(direct) == 64 and direct == direct.lower()


def test_policy_digest_prefix_and_delimiter() -> None:
    """``policy_digest`` = sha256("dh-store-policy-v1\\0" + canonical)；前缀串与 \\0 分隔可复算。"""
    import hashlib

    from domain_harness.codec import canonical_policy

    limits = default_durable_store_limits()
    expected = hashlib.sha256(
        b"dh-store-policy-v1\0" + canonical_policy(limits).encode("utf-8")).hexdigest()
    from domain_harness.codec import policy_digest

    assert policy_digest(limits) == expected


def test_durable_digest_is_utf8_sha256() -> None:
    import hashlib

    assert durable_digest("🙂") == hashlib.sha256("🙂".encode("utf-8")).hexdigest()
    assert durable_digest("") == hashlib.sha256(b"").hexdigest()
    assert durable_digest("中a") == hashlib.sha256("中a".encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- resolve/intersect 交叉约束

def test_resolve_rejects_store_only_override_at_run_level() -> None:
    limits = default_durable_store_limits()
    assert _code(resolve_durable_limits({"maxRuns": 1}, limits, "run")) == "BOUND_EXCEEDED"
    assert _code(resolve_durable_limits({"maxRuns": 1}, limits, "workflow")) == "BOUND_EXCEEDED"
    below = dict(resolve_durable_limits({"maxRecordBytes": 32768}, limits, "run")["value"])
    assert below["maxRecordBytes"] == 32768


def test_resolve_rejects_values_above_base_at_run_level() -> None:
    limits = default_durable_store_limits()
    assert _code(resolve_durable_limits({"maxRecordBytes": 65537}, limits, "run")) == "BOUND_EXCEEDED"
    assert resolve_durable_limits({"maxRecordBytes": 65536}, limits, "run")["kind"] == "accepted"


def test_resolve_null_vs_missing_override() -> None:
    """``undefined ≠ null``：override 显式 null → INVALID_DEFINITION；缺失（undefined）→ 纯 base。"""
    limits = default_durable_store_limits()
    assert _code(resolve_durable_limits(None, limits, "store")) == "INVALID_DEFINITION"
    result = resolve_durable_limits(UNDEFINED, limits, "store")
    assert result["kind"] == "accepted"
    assert dict(result["value"]) == dict(limits)


def test_resolve_value_type_matrix() -> None:
    """布尔不是数字、字符串不是数字、NaN/Inf 非安全整数、小数非整数——全部 BOUND_EXCEEDED。"""
    limits = default_durable_store_limits()
    for bad in (True, False, "1000", float("nan"), float("inf"), 1.5, UNDEFINED):
        assert _code(resolve_durable_limits({"maxRuns": bad}, limits, "store")) == "BOUND_EXCEEDED", bad
    assert resolve_durable_limits({"maxRuns": 500}, limits, "store")["kind"] == "accepted"
    assert _code(resolve_durable_limits({"unexpected": 1}, limits, "store")) == "INVALID_DEFINITION"


def test_resolve_min_and_int31_matrix() -> None:
    limits = default_durable_store_limits()
    assert resolve_durable_limits({"maxSafeRetries": 0}, limits, "store")["kind"] == "accepted"
    assert resolve_durable_limits({"maxRetainedBackups": 0}, limits, "store")["kind"] == "accepted"
    assert _code(resolve_durable_limits({"maxSafeRetries": -1}, limits, "store")) == "BOUND_EXCEEDED"
    assert _code(resolve_durable_limits({"maxRuns": 0}, limits, "store")) == "BOUND_EXCEEDED"
    # 非字节键 ≤ 2^31-1；字节键可以超过 2^31-1（≤ 2^53-1）。
    assert _code(resolve_durable_limits(
        {"maxRuns": 2**31, "maxStageSubjects": 2**31}, limits, "store")) == "BOUND_EXCEEDED"
    big = {"maxPayloadBytes": 2**32, "maxPhysicalBytes": 2**32}
    assert resolve_durable_limits(big, limits, "store")["kind"] == "accepted"
    assert _code(resolve_durable_limits(
        {"maxRuns": 9007199254740993, "maxStageSubjects": 9007199254740993},
        limits, "store")) == "BOUND_EXCEEDED"


def test_resolve_cross_constraints_exact_and_over() -> None:
    limits = default_durable_store_limits()
    pairs = [
        ({"maxDepth": 1000}, {"maxDepth": 1001}),
        ({"maxReturnItems": 1000}, {"maxReturnItems": 1001}),
        ({"maxReconcileSubjectsPerCall": 100, "maxReturnItems": 100}, {"maxReconcileSubjectsPerCall": 101}),
        ({"maxRecordBytes": 1048576}, {"maxRecordBytes": 1048577}),
        ({"maxCheckpointBytes": 268435456}, {"maxCheckpointBytes": 268435457}),
        ({"maxLocalMemoryBytes": 268435456}, {"maxLocalMemoryBytes": 268435457}),
        ({"maxPayloadBytes": 536870912}, {"maxPayloadBytes": 536870913}),
        ({"maxKeyBytes": 65536}, {"maxKeyBytes": 65537}),
        ({"maxStageSubjects": 10000}, {"maxMemoryRecords": 20001}),
        ({"maxRetainedBackups": 32}, {"maxRetainedBackups": 33}),
        ({"activeSliceMs": 2000}, {"activeSliceMs": 2001}),
        ({"busyTimeoutMs": 2000}, {"busyTimeoutMs": 2001}),
    ]
    for exact, over in pairs:
        assert resolve_durable_limits(exact, limits, "store")["kind"] == "accepted", exact
        assert _code(resolve_durable_limits(over, limits, "store")) == "BOUND_EXCEEDED", over


# ---------------------------------------------------------------- decode 非规范编码拒绝

def test_decode_rejects_non_canonical_encodings() -> None:
    codec = {"id": "string-v1", "version": 1, "encode": lambda v: v,
             "decode": lambda v: {"kind": "accepted", "value": v} if isinstance(v, str)
             else {"kind": "rejected", "code": "CODEC_INVALID"}}
    for text in (' "x"', '"x" ', '{"b":1,"a":2}', '{"a":1, "b":2}', "1.0", "1e2", "{"):
        result = decode_durable_value(codec, text, BOUNDS, 1000)
        assert result == {"kind": "rejected", "code": "CODEC_INVALID"}, text
    assert _accepted(decode_durable_value(codec, '"x"', BOUNDS, 1000)) == "x"
    # text 不是字符串 → BOUND_EXCEEDED（显式类型拒绝，不做隐式转换）
    assert _code(decode_durable_value(codec, 5, BOUNDS, 1000)) == "BOUND_EXCEEDED"


def test_decode_roundtrip_stability() -> None:
    """decode 后必须能再次编码回同一文本（值变化的 codec 不算往返稳定）。"""
    double = {"id": "dd", "version": 1, "encode": lambda v: v,
              "decode": lambda v: {"kind": "accepted", "value": v * 2}
              if isinstance(v, (int, float)) else {"kind": "rejected", "code": "CODEC_INVALID"}}
    assert _code(decode_durable_value(double, "21", BOUNDS, 1000)) == "CODEC_INVALID"


# ---------------------------------------------------------------- 声明非法与一次性注册器

def _noop_build() -> Any:
    return None


def test_declare_rejects_value_returning_build() -> None:
    with pytest.raises(Exception, match=r"^DH_DURABLE_INVALID_DEFINITION$"):
        DurableRebindManifest.declare(lambda _r: 42)
    with pytest.raises(Exception, match=r"^DH_DURABLE_INVALID_DEFINITION$"):
        DurableRebindManifest.declare(lambda _r: {"kind": "accepted"})


def test_declare_rejects_async_and_awaitable_build() -> None:
    async def build(_r: Any) -> None:
        return None

    with pytest.raises(Exception, match=r"^DH_DURABLE_INVALID_DEFINITION$"):
        DurableRebindManifest.declare(build)
    with pytest.raises(Exception, match=r"^DH_DURABLE_INVALID_DEFINITION$"):
        DurableRebindManifest.declare(lambda _r: build(_r=None) if False else build(None))


def test_late_registrar_is_invalid_and_duplicate_throws_stay_fatal() -> None:
    holder: dict[str, Any] = {}

    def capture(r: Any) -> None:
        holder["r"] = r

    DurableRebindManifest.declare(capture)
    codec = {"id": "string-v1", "version": 1, "encode": lambda v: v,
             "decode": lambda v: {"kind": "accepted", "value": v}}
    wait = {"id": "late", "pin": "p", "codec": codec,
            "verify": lambda _event: {"kind": "rejected", "code": "SCOPE_DENIED"}}
    with pytest.raises(Exception, match=r"^DH_DURABLE_INVALID_DEFINITION$"):
        holder["r"].wait(wait)
    dup = dict(wait, id="dup")

    def duplicate_build(r: Any) -> None:
        r.wait(dup)
        try:
            r.wait(dup)
        except Exception:
            pass

    with pytest.raises(Exception, match=r"^DH_DURABLE_INVALID_DEFINITION$"):
        DurableRebindManifest.declare(duplicate_build)


def test_constructor_is_private() -> None:
    with pytest.raises(Exception, match=r"^DH_DURABLE_INVALID_DEFINITION$"):
        DurableRebindManifest(object())


def test_declared_wait_identity_and_lookup() -> None:
    from domain_harness.codec import lookup_wait_source, registered_wait_source

    limits = default_durable_store_limits()
    codec = {"id": "string-v1", "version": 1, "encode": lambda v: v,
             "decode": lambda v: {"kind": "accepted", "value": v} if isinstance(v, str)
             else {"kind": "rejected", "code": "CODEC_INVALID"}}

    def make_verify(event: dict[str, Any]) -> dict[str, Any]:
        return {"kind": "rejected", "code": "SCOPE_DENIED"}

    wait = {"id": "approval", "pin": "v1", "codec": codec, "verify": make_verify}
    manifest = DurableRebindManifest.declare(lambda r: r.wait(wait))
    assert registered_wait_source(manifest, wait, limits) is True
    assert registered_wait_source(manifest, dict(wait), limits) is False, \
        "同 id/pin 的新对象不能替代真实注册对象"
    assert _accepted(lookup_wait_source(manifest, "approval", limits)) is wait
    assert _code(lookup_wait_source(manifest, "zz", limits)) == "PIN_MISMATCH"


# ---------------------------------------------------------------- 工件引用

BASE_REF = {"id": "a1", "owner": {"kind": "app", "id": "app-scope"}, "runId": "r1",
            "occurrenceId": "r1", "resourceKind": "file", "version": "v1"}


def test_artifact_identity_digest_missing_vs_explicit_null() -> None:
    """``undefined ≠ null``：digest 键缺失 → 接受；digest 显式 null → STALE（null 是显式值）。"""
    limits = default_durable_store_limits()
    assert artifact_identity(dict(BASE_REF), "r1", "app-scope", limits)["kind"] == "accepted"
    with_null = dict(BASE_REF, digest=None)
    assert _code(artifact_identity(with_null, "r1", "app-scope", limits)) == "ARTIFACT_STALE"
    with_digest = dict(BASE_REF, digest="d" * 64)
    assert artifact_identity(with_digest, "r1", "app-scope", limits)["kind"] == "accepted"


def test_artifact_identity_rejects_mismatch_and_extra_fields() -> None:
    limits = default_durable_store_limits()
    assert artifact_identity(dict(BASE_REF, runId="r2"), "r1", "app-scope", limits) == \
        {"kind": "rejected", "code": "ARTIFACT_STALE"}
    assert artifact_identity(dict(BASE_REF, owner={"kind": "user", "id": "app-scope"}),
                             "r1", "app-scope", limits)["code"] == "ARTIFACT_STALE"
    assert artifact_identity(dict(BASE_REF, note="x"), "r1", "app-scope", limits)["code"] == \
        "ARTIFACT_STALE"
    assert artifact_identity("zz", "r1", "app-scope", limits)["code"] == "ARTIFACT_STALE"
    # 非法键值不得进入恢复：空串、空白、NUL、超 maxKeyBytes 字节。
    for bad in ("", "   ", "a\0b", "a" * 257):
        assert artifact_identity(dict(BASE_REF, id=bad), "r1", "app-scope", limits)["code"] == \
            "ARTIFACT_STALE", bad


def test_validate_without_runner_is_rejected_not_thrown() -> None:
    import asyncio

    async def verify(_ref: Any) -> dict[str, Any]:
        return {"kind": "accepted", "value": "x"}

    outcome = asyncio.run(validate_artifact_reference({}, dict(BASE_REF), verify))
    assert outcome == {"kind": "rejected", "code": "CONTROL_STOPPED"}


def test_attach_twice_throws_and_detach_restores() -> None:
    import asyncio

    async def runner(_ref: Any, _verify: Any) -> dict[str, Any]:
        return {"kind": "rejected", "code": "ARTIFACT_STALE"}

    root: dict[str, Any] = {}
    attach_durable_artifacts(root, runner)
    with pytest.raises(Exception, match=r"^DH_ARTIFACT_SCOPE$"):
        attach_durable_artifacts(root, runner)
    root2: dict[str, Any] = {}
    detach = attach_durable_artifacts(root2, runner)
    detach()

    async def verify(_ref: Any) -> dict[str, Any]:
        return {"kind": "accepted", "value": "x"}

    outcome = asyncio.run(validate_artifact_reference(root2, dict(BASE_REF), verify))
    assert outcome == {"kind": "rejected", "code": "CONTROL_STOPPED"}
    assert not math.isnan(1.0)  # 占位保持模块导入完整（不使用警告过滤）


def test_error_codes_are_contract_data_not_exceptions() -> None:
    """25 个码都是 ``rejected`` 普通对象的运行值；错误码集合闭合。"""
    from domain_harness.codec import DURABLE_ERROR_CODES, rejected

    assert len(DURABLE_ERROR_CODES) == 25
    for code in DURABLE_ERROR_CODES:
        assert rejected(code) == {"kind": "rejected", "code": code}


def test_fake_slot_with_matching_shape_is_rejected() -> None:
    """「不能用结构相同的普通对象替代原生 Slot」：带 id 与 accepts 的伪造 Slot（不是
    ``create_workflow_slot`` 签发的真对象）在 declare 时必须抛错——真实签发身份检查独立于
    accepts 同步性检查（durable-codec.ts:244-245）。"""
    fake_slot = {"id": "fake", "accepts": lambda _value: True}
    codec = {"id": "string-v1", "version": 1, "encode": lambda v: v,
             "decode": lambda v: {"kind": "accepted", "value": v}}
    declaration = {"key": "k", "slot": fake_slot, "codec": codec}
    with pytest.raises(Exception, match=r"^DH_DURABLE_INVALID_DEFINITION$"):
        DurableRebindManifest.declare(lambda r: r.slot(declaration))


# ---------------------------------------------------------------- 冻结合同常量与 ToNumber/Math.min（r2）

def test_max_string_length_constant_matches_node_runtime() -> None:
    """``buffer.constants.MAX_STRING_LENGTH`` 在 Node v22.23.3 实测为 536870888（2^29 − 24）；
    ``MAX_LENGTH`` 为 9007199254740991（2^53 − 1）。冻结合同常量按基线运行时取值。"""
    from domain_harness.codec._js import MAX_LENGTH, MAX_STRING_LENGTH

    assert MAX_STRING_LENGTH == 536870888 == 2**29 - 24
    assert MAX_LENGTH == 9007199254740991 == 2**53 - 1


def _js_bigint(value: int) -> Any:
    return type("JsBigInt", (int,), {})(value)


def test_to_number_string_grammar() -> None:
    """ECMAScript ``StringNumericLiteral``：十进制（含符号/前导零/指数/纯小数）、
    ``0x``/``0o``/``0b``（无符号）、``Infinity``、空串 → 0、全 JS 空白集裁剪；
    ``1_0`` / ``inf`` / ``nan`` / ``1e`` / ``-0x10`` → NaN。"""
    from domain_harness.codec._js import to_number

    assert to_number("50") == 50
    assert to_number("+50") == 50
    assert to_number("-5") == -5
    assert to_number("050") == 50
    assert to_number("5e1") == 50
    assert to_number("50.0") == 50
    assert to_number(".5") == 0.5
    assert to_number(" 50 ") == 50
    assert to_number(" 50") == 50  # U+00A0 前缀（JS 空白集，str.strip() 也会裁）
    assert to_number("﻿50") == 50  # U+FEFF 前缀（JS 空白集；str.strip() 不裁——差异面）
    assert to_number("0x10") == 16
    assert to_number("0o62") == 50
    assert to_number("0b110010") == 50
    assert to_number("Infinity") == math.inf
    assert to_number("+Infinity") == math.inf
    assert to_number("-Infinity") == -math.inf
    assert to_number("") == 0
    assert to_number("1e999") == math.inf
    for bad in ("1_0", "inf", "nan", "1e", "-0x10", "50x", "0x", "五十"):
        assert to_number(bad) != to_number(bad) or to_number(bad) == math.nan, bad  # NaN


def test_to_number_rejects_unicode_digits() -> None:
    """StringNumericLiteral 只认 ASCII 数字：阿拉伯-印度数字（U+0663）与全角数字（U+FF11
    U+FF10）→ NaN（Python ``float``/``re`` 的 ``\\d`` 会接受 Unicode 数字——TS 不接受，
    r3 修正的回归钉子）。"""
    from domain_harness.codec._js import to_number

    arabic_indic = "٣"  # U+0663 ARABIC-INDIC DIGIT THREE
    fullwidth = "１０"  # U+FF11 U+FF10 FULLWIDTH DIGIT ONE / ZERO
    assert float(arabic_indic) == 3  # Python float 本身接受——守卫确认差异面真实存在
    assert to_number(arabic_indic) != to_number(arabic_indic)  # NaN
    assert to_number(fullwidth) != to_number(fullwidth)  # NaN
    assert to_number(f"{arabic_indic}0") != to_number(f"{arabic_indic}0")  # "٣0" → NaN

    limits = default_durable_store_limits()
    for value in (arabic_indic, fullwidth):
        original = dict(limits)
        original["maxDepth"] = value
        assert intersect_durable_limits(original, limits) == \
            {"kind": "rejected", "code": "BOUND_EXCEEDED"}, value


def test_to_number_valueof_exception_propagates() -> None:
    """用户 ``valueOf`` 抛出的异常按 JS ``ToPrimitive`` 语义**原样穿出**
    ``to_number`` 与 ``intersect_durable_limits``（TS 侧同步异常穿出，无 try/catch）。"""

    class RangeError(Exception):
        """镜像 JS ``new RangeError("boom")``。"""

        name = "RangeError"

    class ValueOfThrows:
        def valueOf(self) -> int:
            raise RangeError("boom")

    limits = default_durable_store_limits()
    original = dict(limits)
    original["maxDepth"] = ValueOfThrows()
    with pytest.raises(RangeError, match=r"^boom$"):
        intersect_durable_limits(original, limits)


def test_to_number_null_undefined_bool_bigint() -> None:
    """``null`` → 0；``undefined`` → NaN；布尔 → 0/1；bigint → 抛 V8 文案的 TypeError。"""
    from domain_harness.codec._js import to_number

    assert to_number(None) == 0
    assert to_number(UNDEFINED) != to_number(UNDEFINED)  # NaN
    assert to_number(True) == 1
    assert to_number(False) == 0
    assert to_number(50) == 50 and to_number(50.0) == 50.0
    with pytest.raises(TypeError, match=r"^Cannot convert a BigInt value to a number$"):
        to_number(_js_bigint(50))


def test_to_number_array_and_objects() -> None:
    """数组 → ``Array.prototype.toString``（null/undefined → 空串、嵌套递归、逗号连接）→
    字符串文法；其它对象 → ``ToPrimitive`` hint number：``valueOf()`` 原始值优先，
    否则 ``toString()`` / ``__str__``。"""
    from domain_harness.codec._js import to_number

    assert to_number([50]) == 50
    assert to_number([]) == 0
    assert to_number([None, "2"]) != to_number([None, "2"])  # ",2" → NaN
    assert to_number([" 50"]) == 50  # 单元素 " 50" → 字符串文法裁剪 → 50
    assert to_number([[50]]) == 50
    assert to_number([True]) != to_number([True])  # "true" 不是数值字面量 → NaN（与 TS 一致）

    class ValueOnly:
        def valueOf(self) -> int:
            return 50

    assert to_number(ValueOnly()) == 50

    class StringOnly:
        def __str__(self) -> str:
            return " 50 "

    assert to_number(StringOnly()) == 50

    class ValueReturnsObject:
        def valueOf(self) -> Any:
            return self

        def __str__(self) -> str:
            return "25"

    assert to_number(ValueReturnsObject()) == 25

    class Neither:
        pass

    assert to_number(Neither()) != to_number(Neither())  # str(Neither()) → NaN


def test_js_min_returns_converted_numbers() -> None:
    """``Math.min`` 恒返回数字：``"50"`` 参与 min 得数字 50（不再把原字符串放回 result）。"""
    from domain_harness.codec._js import js_min

    result = js_min("50", 64)
    assert isinstance(result, (int, float)) and not isinstance(result, bool)
    assert result == 50
    assert js_min(3, "0x10") == 3
    assert js_min(True, 64) == 1
    assert js_min([50], 64) == 50
    assert js_min(UNDEFINED, 64) != js_min(UNDEFINED, 64)  # NaN
    assert js_min(None, 64) == 0
    with pytest.raises(TypeError, match="Cannot convert a BigInt value to a number"):
        js_min(_js_bigint(50), 64)
    neg_zero = js_min(-0.0, 0)
    assert neg_zero == 0 and math.copysign(1.0, neg_zero) < 0  # Math.min(-0, +0) = -0


#: Controller 22 形态矩阵（Node v22.23.3 实测 `intersectDurableLimits`，见
#: `D:\xDev\_tmp\dh-py010-controller\probes\d01\intersect_node.mjs`；TS 基线 7775242a）。
#: 形态：`defaultDurableStoreLimits()` 副本把 `maxDepth` 换成该值后调 intersect。
_TS_INTERSECT_MATRIX = [
    ("str50", "50", "accepted 50"),
    ("und", "1_0", "rejected BOUND_EXCEEDED"),
    ("inf", "inf", "rejected BOUND_EXCEEDED"),
    ("hex", "0x10", "accepted 16"),
    ("nbsp", " 50", "accepted 50"),
    ("spaced", " 50 ", "accepted 50"),
    ("nul", None, "rejected BOUND_EXCEEDED"),
    ("undef", UNDEFINED, "rejected BOUND_EXCEEDED"),
    ("bool", True, "accepted 1"),
    ("arr", [50.0], "accepted 50"),
    ("big", None, "throw TypeError"),
    ("nan", "nan", "rejected BOUND_EXCEEDED"),
    ("empty", "", "rejected BOUND_EXCEEDED"),
    ("Infinity", "Infinity", "accepted 64"),
    ("neg", "-5", "rejected BOUND_EXCEEDED"),
    ("exp", "5e1", "accepted 50"),
    ("dot", "50.0", "accepted 50"),
    ("octal", "0o62", "accepted 50"),
    ("bin", "0b110010", "accepted 50"),
    ("plus", "+50", "accepted 50"),
    ("zero", "050", "accepted 50"),
]


def test_intersect_to_number_matrix_matches_node_probe() -> None:
    """22 形态逐项与 Node 实测一致（第一轮 13 个分歧全部收敛；`big` 形态在 Python 侧补
    ``valueOf`` 对象形态单列——两端的 throw 位置在第一个 ``js_min`` 相同）。"""
    limits = default_durable_store_limits()

    class ValueOnly:
        def valueOf(self) -> int:
            return 50

    variants = list(_TS_INTERSECT_MATRIX) + [("obj", ValueOnly(), "accepted 50")]
    assert len(variants) == 22
    for name, value, expected in variants:
        original = dict(limits)
        if name == "big":
            original["maxDepth"] = _js_bigint(50)
            with pytest.raises(TypeError, match="Cannot convert a BigInt value to a number"):
                intersect_durable_limits(original, limits)
            continue
        original["maxDepth"] = value
        outcome = intersect_durable_limits(original, limits)
        if expected.startswith("accepted"):
            assert outcome["kind"] == "accepted", f"{name}: {outcome}"
            assert outcome["value"]["maxDepth"] == int(expected.split()[1]), name
        else:
            assert outcome == {"kind": "rejected", "code": "BOUND_EXCEEDED"}, \
                f"{name}: {outcome} != {expected}"


def test_intersect_bigint_throws_v8_typeerror() -> None:
    """``Math.min`` 混 BigInt：同步 TypeError（V8 文案）穿出 ``intersect_durable_limits``
    （该函数没有 try/catch，与 TS 一致）。"""
    limits = default_durable_store_limits()
    original = dict(limits)
    original["maxDepth"] = _js_bigint(50)
    with pytest.raises(TypeError) as excinfo:
        intersect_durable_limits(original, limits)
    assert str(excinfo.value) == \
        "Cannot convert a BigInt value to a number"


def test_canonical_checks_max_bytes_before_bounds() -> None:
    """TS ``durable-codec.ts:19`` 先判 ``maxBytes > MAX_LENGTH`` 再读 ``bounds.maxDepth``：
    ``bounds=None`` 且 maxBytes 超界 → BOUND_EXCEEDED（不是 TypeError）；maxBytes 合法而
    bounds 非对象 → TypeError（与 V8 一致）。"""
    assert canonical_durable_json(1, None, 2.0**53)["code"] == "BOUND_EXCEEDED"
    with pytest.raises(TypeError):
        canonical_durable_json(1, None, 1000)


# ---------------------------------------------------------------- F1（RV-D01-1）Object.is 原始值按值

def _js_bigint_cls() -> type:
    return type("JsBigInt", (int,), {})


def test_same_value_primitive_semantics() -> None:
    """JS ``Object.is``：原始值按值——运行时拼出的等值新串判等（长度 7/100/4096、CJK、
    astral）、相等 ``JsBigInt`` 判等（正/负）、BigInt vs number 恒 false；``Undefined``
    单例两次构造同对象（``base/_sentinel.__new__`` 复用），``same_value`` 走 ``is`` 为真。"""
    from domain_harness.base import Undefined
    from domain_harness.codec._js import same_value

    build = lambda n, seed: "".join([seed] * n)  # noqa: E731  运行时拼接，不用字面量
    for n in (1, 7, 100, 4096):
        assert same_value(build(n, "q"), build(n, "q")) is True, n
    assert same_value(build(7, "q"), build(7, "Q")) is False
    assert same_value(build(3, "漢"), build(3, "漢")) is True
    assert same_value(build(2, "\U0001F600"), build(2, "\U0001F600")) is True
    big = 123456789012345678901234567890
    js_bigint = _js_bigint_cls()
    assert same_value(js_bigint(big), js_bigint(big)) is True
    assert same_value(js_bigint(-5), js_bigint(-5)) is True
    assert same_value(js_bigint(5), 5) is False  # BigInt vs number 恒 false
    assert same_value(5, js_bigint(5)) is False
    assert Undefined() is Undefined(), "Undefined 单例前提（依赖 _sentinel.__new__）"
    assert same_value(Undefined(), Undefined()) is True
    assert same_value(build(3, "x"), 1) is False  # str vs 非 str


def _declared_wait_manifest(api: Any) -> tuple[Any, dict[str, Any]]:
    codec = {"id": "c", "version": 1, "encode": lambda v: v,
             "decode": lambda v: {"kind": "accepted", "value": v}}
    big = 123456789012345678901234567890
    wait = {"id": "w", "pin": "".join(["q"] * 4096), "tag": _js_bigint_cls()(big),
            "codec": codec, "verify": lambda _event: {"kind": "rejected", "code": "SCOPE_DENIED"}}
    manifest = api.DurableRebindManifest.declare(lambda r: r.wait(wait))
    return manifest, wait


def test_snapshot_own_equal_value_reassignment_accepted() -> None:
    """RV-D01-1 manifest 级（``snapshotOwn``）：等值新串（``pin``/``id``）与相等 ``JsBigInt``
    （``tag``）重赋后 ``inspect`` 仍 accepted 且摘要不变；真改值 → ``PIN_MISMATCH``
    （durable-codec.ts:155 ``Object.is``：原始值按值）。"""
    import domain_harness.codec as codec_mod

    api = codec_mod
    manifest, wait = _declared_wait_manifest(api)
    p = default_durable_store_limits()
    before = api.inspect_rebind_manifest(manifest, p)
    assert before["kind"] == "accepted"
    wait["pin"] = "".join(["q"] * 4096)  # 等值新串（非同一对象）
    wait["tag"] = _js_bigint_cls()(123456789012345678901234567890)  # 相等 BigInt
    wait["id"] = "".join(["w"])  # 等值新串
    after = api.inspect_rebind_manifest(manifest, p)
    assert after == before, "等值重赋必须 accepted 且摘要不变"
    wait["pin"] = "".join(["Q"] * 4096)  # 真改值
    assert api.inspect_rebind_manifest(manifest, p) == \
        {"kind": "rejected", "code": "PIN_MISMATCH"}


def test_snapshot_array_equal_value_reassignment_accepted() -> None:
    """RV-D01-1 manifest 级（``snapshotArray``）：数组元素**原位**等值重赋（同一 list 对象、
    等值新串元素）→ ``inspect`` accepted；真改值 → ``PIN_MISMATCH``（durable-codec.ts:172
    逐元素 ``Object.is``）。"""
    import domain_harness.codec as codec_mod

    api = codec_mod
    p = default_durable_store_limits()
    codec = {"id": "c", "version": 1, "encode": lambda v: v,
             "decode": lambda v: {"kind": "accepted", "value": v}}

    async def run_stage(_stage: Any, _input: Any, _root: Any) -> dict[str, Any]:
        return {"status": "COMPLETE", "value": 1.0}

    actor = {"key": "a", "pin": {"definitionId": "d", "version": "1", "packageId": "p",
                                 "packageDigest": "a" * 64, "schemaVersion": 1,
                                 "codecId": "c", "codecVersion": 1,
                                 "codecManifestDigest": "b" * 64},
             "input": codec, "output": codec, "stages": ["prepare"],
             "validateStage": lambda _s, _i: {"kind": "accepted", "value": UNDEFINED},
             "runStage": run_stage}
    manifest = api.DurableRebindManifest.declare(lambda r: r.actor(actor))
    before = api.inspect_rebind_manifest(manifest, p)
    assert before["kind"] == "accepted"
    actor["stages"][0] = "".join(["prep", "are"])  # 原位等值重赋（"prepare"）
    after = api.inspect_rebind_manifest(manifest, p)
    assert after == before, "数组元素等值重赋必须 accepted"
    actor["stages"][0] = "finish"  # 真改值
    assert api.inspect_rebind_manifest(manifest, p) == \
        {"kind": "rejected", "code": "PIN_MISMATCH"}


# ---------------------------------------------------------------- F2（RV-D01-2）抽象关系比较

def test_in_base_gt_relational_table() -> None:
    """RV-D01-2 Controller 表逐行：``_in_base_gt(32768, rhs)`` 按 JS 抽象关系比较
    （BigInt 数值比较不抛 TypeError；字符串/数组/对象走 ToPrimitive + ToNumber）。"""
    from domain_harness.codec._contract import _in_base_gt

    class ValueOf:
        def valueOf(self) -> int:
            return 50

    cases = [
        (None, True), (UNDEFINED, False), ("50", True), (" 50 ", True), ("", True),
        ("abc", False), (True, True), (False, True), (_js_bigint_cls()(50), True),
        (_js_bigint_cls()(32769), False), (_js_bigint_cls()(32767), True),
        ([], True), ([50.0], True), (ValueOf(), True), ({}, False),
    ]
    for rhs, expected in cases:
        assert _in_base_gt(32768, rhs) is expected, (rhs, expected)


def test_resolve_base_comparison_levels() -> None:
    """resolve 级：run/workflow 的 ``null`` / ``\"50\"`` / ``50n`` base → rejected（TS 一致）；
    键缺失（undefined）→ 不做 base 拒绝 → accepted；``maxSafeRetries: 0`` 配 null base →
    accepted（``0 > 0`` 假）、``1`` → rejected；store 级不做 base 比较；``valueOf`` 抛异常
    原样穿出。"""
    limits = dict(default_durable_store_limits())

    def level_outcome(level: str, override: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
        base = dict(limits)
        base.update(patch)
        return resolve_durable_limits(override, base, level)

    assert level_outcome("run", {"maxRecordBytes": 32768}, {"maxRecordBytes": None}) == \
        {"kind": "rejected", "code": "BOUND_EXCEEDED"}
    assert level_outcome("workflow", {"maxRecordBytes": 32768}, {"maxRecordBytes": None}) == \
        {"kind": "rejected", "code": "BOUND_EXCEEDED"}
    # 键缺失（undefined）：base 比较恒假，覆盖值本身合法 → accepted
    base_without = {k: v for k, v in limits.items() if k != "maxRecordBytes"}
    assert resolve_durable_limits({"maxRecordBytes": 32768}, base_without, "run")["kind"] == "accepted"
    assert level_outcome("run", {"maxDepth": 2}, {"maxDepth": None}) == \
        {"kind": "rejected", "code": "BOUND_EXCEEDED"}
    assert level_outcome("run", {"maxSafeRetries": 0}, {"maxSafeRetries": None})["kind"] == "accepted"
    assert level_outcome("run", {"maxSafeRetries": 1}, {"maxSafeRetries": None}) == \
        {"kind": "rejected", "code": "BOUND_EXCEEDED"}
    assert level_outcome("run", {"maxRecordBytes": 32768}, {"maxRecordBytes": "50"}) == \
        {"kind": "rejected", "code": "BOUND_EXCEEDED"}
    assert level_outcome("run", {"maxRecordBytes": 32768}, {"maxRecordBytes": _js_bigint_cls()(50)}) == \
        {"kind": "rejected", "code": "BOUND_EXCEEDED"}
    assert level_outcome("run", {"maxRecordBytes": 32768}, {"maxRecordBytes": True}) == \
        {"kind": "rejected", "code": "BOUND_EXCEEDED"}
    assert level_outcome("run", {"maxRecordBytes": 32768}, {"maxRecordBytes": {}})["kind"] == "accepted"
    # store 级不做 base 比较：base 是字符串也不拒（覆盖值本身合法）
    assert level_outcome("store", {"maxRecordBytes": 65536}, {"maxRecordBytes": "50"})["kind"] == "accepted"

    class RangeError(Exception):
        name = "RangeError"

    class ValueOfThrows:
        def valueOf(self) -> int:
            raise RangeError("boom")

    base = dict(limits)
    base["maxRecordBytes"] = ValueOfThrows()
    with pytest.raises(RangeError, match=r"^boom$"):
        resolve_durable_limits({"maxRecordBytes": 32768}, base, "run")


# ---------------------------------------------------------------- F3（RV-D01-4）调用方 dict 子类拒绝

def test_plain_mapping_rejects_caller_dict_subclass() -> None:
    """README 已解释差异 1 的负例钉子：``__module__`` 不以 ``domain_harness.`` 开头的
    dict 子类不是普通对象——``is_plain_mapping`` 拒绝，pin 门给出 INVALID_DEFINITION
    （门实现不改，架构调整留后续卫生轮）。"""
    from domain_harness.codec._js import is_plain_mapping

    class UserRecord(dict):
        """调用方自定义 dict 子类（tests.codec.test_semantics 模块内定义）。"""

    record = UserRecord({"definitionId": "d", "version": "1", "packageId": "p",
                         "packageDigest": "a" * 64, "schemaVersion": 1, "codecId": "c",
                         "codecVersion": 1, "codecManifestDigest": "b" * 64})
    assert is_plain_mapping(record) is False
    assert type(record).__module__.startswith("domain_harness.") is False
    assert snapshot_definition_pin(record, 256) == \
        {"kind": "rejected", "code": "INVALID_DEFINITION"}


# ---------------------------------------------------------------- r4b：toString 步 TypeError

def test_tostring_member_not_callable_raises() -> None:
    """``toString`` 成员**存在但不可调用**、或调用结果为对象 → ``OrdinaryToPrimitive``
    抛 ``TypeError("Cannot convert object to primitive value")``（V8 文案，Node 22.23.3
    实测）；``_in_base_gt`` / ``resolve_durable_limits`` / ``js_min`` /
    ``intersect_durable_limits`` 原样抛出（修复前 fail-open false）。"""
    from domain_harness.codec._contract import _in_base_gt
    from domain_harness.codec._js import js_min

    shapes = (
        {"toString": 5},
        {"valueOf": 5, "toString": "x"},
        {"valueOf": (lambda: {}), "toString": 5},
    )
    for rhs in shapes:
        with pytest.raises(TypeError, match=r"^Cannot convert object to primitive value$"):
            _in_base_gt(32768, rhs)
    limits = dict(default_durable_store_limits())
    for key, rhs in (("maxRecordBytes", shapes[0]), ("maxDepth", shapes[0])):
        base = dict(limits)
        base[key] = rhs
        override = {"maxRecordBytes": 32768} if key == "maxRecordBytes" else {"maxDepth": 2}
        with pytest.raises(TypeError, match=r"^Cannot convert object to primitive value$"):
            resolve_durable_limits(override, base, "run")
    with pytest.raises(TypeError, match=r"^Cannot convert object to primitive value$"):
        js_min(32768, shapes[0])
    base = dict(limits)
    base["maxDepth"] = shapes[0]
    with pytest.raises(TypeError, match=r"^Cannot convert object to primitive value$"):
        intersect_durable_limits(base, limits)


def test_tostring_member_control_rows() -> None:
    """对照组：``{"valueOf": 5}``（不可调用 valueOf 按 OrdinaryToPrimitive 跳过、继承
    toString → NaN）方向不变；``{valueOf: () => ({}), toString: "50"}`` → true。"""
    from domain_harness.codec._contract import _in_base_gt
    from domain_harness.codec._js import to_number

    assert _in_base_gt(32768, {"valueOf": 5}) is False
    assert to_number({"valueOf": 5}) != to_number({"valueOf": 5})  # NaN
    assert to_number({}) != to_number({})  # str({}) → NaN（继承 toString 镜像）

    class ValueOfObj:
        def valueOf(self) -> dict:
            return {}

        def toString(self) -> str:
            return "50"

    assert _in_base_gt(32768, ValueOfObj()) is True
    assert to_number(ValueOfObj()) == 50


def test_frozen_mapping_classes_accepted_at_codec_gate() -> None:
    """B/C（RV-D01-4）：SDK 内部四个冻结记录类带显式 opt-in 类属性标记
    ``__dh_frozen_mapping__ = True``，进入 codec 的普通对象门被接受（外部三个类实例
    直接过 ``snapshot_definition_pin`` 门；``mappingproxy`` 行为不变）。"""

    class _Prep:
        maxBindings = 2
        child = None
        current = None
        input = None
        encode = None
        knownProofWork = None
        predecessorFence = None
        occurrence = None

    from domain_harness.codec._js import is_plain_mapping
    from domain_harness.database._durable import _FrozenOptions
    from domain_harness.region._capabilities import _HybridBinding
    from domain_harness.region._common import _Frozen as RegionFrozen

    pin = {"definitionId": "d", "version": "1", "packageId": "p",
           "packageDigest": "a" * 64, "schemaVersion": 1, "codecId": "c",
           "codecVersion": 1, "codecManifestDigest": "b" * 64}
    for maker in (_FrozenOptions, RegionFrozen):
        instance = maker(dict(pin))
        assert is_plain_mapping(instance) is True, maker
        assert snapshot_definition_pin(instance, 256)["kind"] == "accepted", maker
    hybrid = _HybridBinding(_Prep())
    assert is_plain_mapping(hybrid) is True
    for cls in (_FrozenOptions, RegionFrozen, _HybridBinding):
        assert getattr(cls, "__dh_frozen_mapping__", False) is True, cls

    import types

    proxy = types.MappingProxyType(dict(pin))
    assert is_plain_mapping(proxy) is True
    assert snapshot_definition_pin(proxy, 256)["kind"] == "accepted"


def test_frozen_mapping_marker_defeats_module_prefix_forgery() -> None:
    """B（RV-D01-4）红→绿负例：调用方 dict 子类把 ``__module__`` 伪造成
    ``domain_harness.x``，在旧的前缀规则下会被接受（fail-open），显式标记规则下必须
    拒绝。无标记的调用方子类仍拒绝（既有用例）。"""

    class ForgedPrefix(dict):
        """调用方子类，伪造 ``__module__`` 前缀（旧规则的绕过路径）。"""

    ForgedPrefix.__module__ = "domain_harness.x"
    from domain_harness.codec._js import is_plain_mapping

    assert is_plain_mapping(ForgedPrefix({"a": 1})) is False, "伪造前缀必须被拒"

    class Unmarked(dict):
        """无标记的调用方子类。"""

    assert is_plain_mapping(Unmarked({"a": 1})) is False


def test_plain_mapping_marker_is_own_class_attribute_and_types_are_exact() -> None:
    """收紧（HYG5 复核）：标记只认**自有类属性**（`cls.__dict__`，不沿 MRO 继承）——
    继承标记的用户子类与 opt-out `= False` 的用户子类一律 False；dict / mappingproxy
    按**类型同一性**判定——用户类取名 `mappingproxy` 不能冒名。四个 SDK 冻结类本身
    （走自有标记）仍 True。"""
    from types import MappingProxyType

    from domain_harness.codec._js import _Frozen as CodecFrozen
    from domain_harness.codec._js import is_plain_mapping
    from domain_harness.database._durable import _FrozenOptions
    from domain_harness.region._capabilities import _HybridBinding
    from domain_harness.region._common import _Frozen as RegionFrozen

    def bare(cls: type) -> Any:
        return cls.__new__(cls)

    for cls in (CodecFrozen, _FrozenOptions, RegionFrozen, _HybridBinding):
        assert is_plain_mapping(bare(cls)) is True, cls

    class EvilCodec(CodecFrozen):
        """继承标记的用户子类。"""

    class EvilRegion(RegionFrozen):
        """继承标记的用户子类。"""

    class EvilOptions(_FrozenOptions):
        """继承标记的用户子类。"""

    class EvilHybrid(_HybridBinding):
        """继承标记的用户子类。"""

    for cls in (EvilCodec, EvilRegion, EvilOptions, EvilHybrid):
        assert is_plain_mapping(bare(cls)) is False, cls

    class OptOut(CodecFrozen):
        """显式 opt-out：标记 = False 的用户子类。"""

        __dh_frozen_mapping__ = False

    assert is_plain_mapping(bare(OptOut)) is False, "opt-out 子类必须拒绝"

    class mappingproxy(dict):  # noqa: A001 - 故意与类型同名（冒名形态）
        """按名字冒充 mappingproxy 的用户 dict 子类。"""

    assert is_plain_mapping(bare(mappingproxy)) is False, "按 __name__ 冒名必须拒绝"
    assert is_plain_mapping(MappingProxyType({"a": 1})) is True
    assert is_plain_mapping({"a": 1}) is True


def test_bigint_to_number_message_is_to_number_not_arithmetic() -> None:
    """A1（RV-D01-9）：ToNumber 对 BigInt 的 TypeError 文案是 "Cannot convert a BigInt
    value to a number"（Node 22.23.3 实测 Math.min(5n) / +5n 原始输出）；
    "Cannot mix BigInt and other types, use explicit conversions" 是 5n + 1 这类算术混用
    文案，不是 ToNumber 的。"""
    from domain_harness.codec._js import to_number

    with pytest.raises(TypeError) as excinfo:
        to_number(_js_bigint(5))
    assert str(excinfo.value) == "Cannot convert a BigInt value to a number"
    assert "Cannot mix BigInt" not in str(excinfo.value)


def test_canonical_bounds_argument_gate() -> None:
    """A2（RV-D01-8）：TS durable-codec.ts:19 只做属性读取——bounds 为 null / undefined
    → 裸 TypeError（V8 文案按 Node 22.23.3 实测）；其余非对象或缺键 → 属性 undefined →
    BOUND_EXCEEDED；带三键的对象 / 数组（属性形态）→ accepted；encode / decode 路径的
    误差码与 TS 一致（null bounds 的 TypeError 被 encode/decode 捕获 → CODEC_INVALID；
    非 null 非对象的 BOUND_EXCEEDED 原样返回）。"""
    from domain_harness.codec import decode_durable_value, encode_durable_value
    from domain_harness.codec._js import freeze

    with pytest.raises(TypeError, match=r"^Cannot read properties of null \(reading 'maxDepth'\)$"):
        canonical_durable_json(1, None, 1000)
    with pytest.raises(TypeError, match=r"^Cannot read properties of undefined \(reading 'maxDepth'\)$"):
        canonical_durable_json(1, UNDEFINED, 1000)
    for bounds in ("x", 5, True, {}, [], [1]):
        assert canonical_durable_json(1, bounds, 1000) == \
            {"kind": "rejected", "code": "BOUND_EXCEEDED"}, bounds
    assert canonical_durable_json(
        1, {"maxDepth": 64, "maxJsonItems": 16384, "maxKeyBytes": 256}, 1000
    ) == {"kind": "accepted", "value": "1"}
    assert canonical_durable_json(
        1, freeze({"maxDepth": 64, "maxJsonItems": 16384, "maxKeyBytes": 256}), 1000
    ) == {"kind": "accepted", "value": "1"}

    class ArrayBounds(list):
        """TS Object.assign([], {...}) 的 Python 镜像：带属性的 list 子类。"""

    array_bounds = ArrayBounds([1])
    array_bounds.maxDepth = 64
    array_bounds.maxJsonItems = 16384
    array_bounds.maxKeyBytes = 256
    assert canonical_durable_json(1, array_bounds, 1000) == {"kind": "accepted", "value": "1"}

    codec = {"id": "c", "version": 1, "encode": lambda v: v,
             "decode": lambda v: {"kind": "accepted", "value": v}}
    assert encode_durable_value(codec, "x", None, 1000) == \
        {"kind": "rejected", "code": "CODEC_INVALID"}
    assert decode_durable_value(codec, '"x"', None, 1000) == \
        {"kind": "rejected", "code": "CODEC_INVALID"}
    assert encode_durable_value(codec, "x", "x", 1000) == \
        {"kind": "rejected", "code": "BOUND_EXCEEDED"}
