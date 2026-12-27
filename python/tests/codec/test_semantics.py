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
