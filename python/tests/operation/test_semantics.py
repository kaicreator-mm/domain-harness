"""D02 语义/行为测试：按族覆盖 L3 验证入口，每条关键断言都能识别一个错误实现。

预期全部来自 TS 源码（``durable-operation.ts``，行号见各断言）或独立推导（``hashlib`` 现算），
不从 Python 候选输出反推。TS 观察类行为已由参照（``test_reference.py``）逐条对照；本文件
补齐参照之外的确定性边界：ECMAScript trim/字节长度四类边界、undefined 与 JSON null 的分岔、
TS-OBS-4、快照语义、路由弱表语义与身份幂等的独立复核。
"""
from __future__ import annotations

import asyncio
import dataclasses
import gc
import hashlib
import weakref
from typing import Any

import pytest
from dh_oracle.tagged import UNDEFINED as ORACLE_UNDEFINED
from dh_oracle.tagged import JsBigInt
from domain_harness.base import UNDEFINED
from domain_harness.codec import DurableRebindManifest, default_durable_store_limits

from ._support import _Root, build_adapter, declare_manifest

INPUT = {"amount": 7}


def _spec(**over: Any) -> dict[str, Any]:
    spec: dict[str, Any] = {
        "providerId": "prov-1",
        "adapterId": "adapter-1",
        "adapterPin": "pin-1",
        "replay": "never",
        "input": {"id": "op-input-v1", "version": 1, "mode": "identity"},
        "descriptor": {"id": "op-desc-v1", "version": 1, "mode": "identity"},
        "output": {"id": "op-out-v1", "version": 1, "mode": "identity"},
        "resourceNamespace": "ns-1",
        "resourceKey": "key-1",
        "descriptorValue": {"entity": "ticket", "op": "create"},
        "classify": {"mode": "committed", "receipt": "receipt-1"},
    }
    spec.update(over)
    return spec


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _intent(spec: dict[str, Any] | None = None, root_id: Any = "run-1", occurrence_id: Any = "occ-1",
            slot: Any = "slot-1", input: Any = INPUT):
    import domain_harness.operation as op

    resolved = spec if spec is not None else _spec()
    adapter = build_adapter(resolved)
    manifest = declare_manifest(resolved, adapter)
    return op.operation_intent(manifest, root_id, occurrence_id, slot, input, adapter,
                               default_durable_store_limits())


# ---------------------------------------------------------------- 意图与身份

def test_intent_success_derives_identity_independently() -> None:
    """成功意图的四件套逐字节独立复核（hashlib 现算，不取自参照）。"""
    reply = _intent()
    assert reply["kind"] == "accepted"
    value = reply["value"]
    ref = value["ref"]
    assert ref["operationId"] == _sha256('["dh-operation-v1","run-1","occ-1","slot-1"]')
    assert ref["inputDigest"] == _sha256('{"amount":7}')
    assert ref == {"operationId": ref["operationId"], "providerId": "prov-1",
                   "resourceNamespace": "ns-1", "inputDigest": ref["inputDigest"],
                   "resourceKey": "key-1", "operationSlot": "slot-1"}
    # descriptorJson：readback 的规范 JSON（键按 UTF-16 升序、无空白），可独立现算。
    expected_descriptor_json = (
        '{"descriptor":{"entity":"ticket","op":"create"},'
        '"original":{"inputDigest":"%s","operationId":"%s","operationSlot":"slot-1",'
        '"providerId":"prov-1","resourceKey":"key-1","resourceNamespace":"ns-1"}}'
        % (ref["inputDigest"], ref["operationId"])
    )
    assert value["descriptorJson"] == expected_descriptor_json
    assert value["descriptorDigest"] == _sha256(expected_descriptor_json)
    assert value["descriptorCodec"] == '["op-desc-v1",1]'
    assert value["descriptor"] == {"original": dict(ref), "descriptor": {"entity": "ticket", "op": "create"}}


def test_identity_is_bound_to_triple_not_incarnation_or_caller() -> None:
    """身份只绑 (rootId, occurrenceId, slot)（durable-operation.ts:22）：不同清单、不同适配器
    对象（同结构不同身份）与不同调用者得到同一 operationId；三元组任一不同则不同。"""
    first = _intent()
    second = _intent()  # 全新 adapter/manifest（ incarnation 不同）
    assert first["value"]["ref"]["operationId"] == second["value"]["ref"]["operationId"]
    assert first["value"]["ref"]["inputDigest"] == second["value"]["ref"]["inputDigest"]
    for changed in ({"root_id": "run-2"}, {"occurrence_id": "occ-2"}, {"slot": "slot-2"}):
        assert _intent(**changed)["value"]["ref"]["operationId"] != first["value"]["ref"]["operationId"]


def test_ref_is_frozen_like_object_freeze() -> None:
    """ref 被 ``Object.freeze``（durable-operation.ts:22）：写入抛 TypeError。"""
    ref = _intent()["value"]["ref"]
    with pytest.raises(TypeError):
        ref["operationId"] = "x"
    with pytest.raises(TypeError):
        ref["extra"] = 1


def test_registration_and_key_check_precede_input_encoding() -> None:
    """顺序（durable-operation.ts:17-18）：登记+键检查（PIN_MISMATCH）先于输入编码
    （CODEC_INVALID）；编码抛错的 codec 也不能把登记失败变成 CODEC_INVALID。"""
    throwing = _spec(input={"id": "op-input-v1", "version": 1, "mode": "encode-throw"})
    # 未登记（结构相同的克隆）：即使键全合法也是 PIN_MISMATCH，且不触达 encode。
    adapter = build_adapter(throwing)
    manifest = declare_manifest(throwing, adapter)
    import domain_harness.operation as op

    reply = op.operation_intent(manifest, "run-1", "occ-1", "slot-1", INPUT, dict(adapter),
                                default_durable_store_limits())
    assert reply == {"kind": "rejected", "code": "PIN_MISMATCH"}
    # 已登记但键非法：PIN_MISMATCH 先于 encode-throw 的 CODEC_INVALID。
    assert _intent(throwing, root_id="   ") == {"kind": "rejected", "code": "PIN_MISMATCH"}
    assert _intent(throwing, slot="s\0-1") == {"kind": "rejected", "code": "PIN_MISMATCH"}
    # 键全部合法时 encode-throw 才落到 CODEC_INVALID。
    assert _intent(throwing) == {"kind": "rejected", "code": "CODEC_INVALID"}


def test_key_rejects_blank_nul_and_oversize_like_ts_key() -> None:
    """``key(v,p)``（durable-operation.ts:12）：trim 非空、无 NUL、UTF-8 字节 ≤ 256。"""
    assert _intent(root_id=" \t\r\n") == {"kind": "rejected", "code": "PIN_MISMATCH"}
    assert _intent(slot="a\0b") == {"kind": "rejected", "code": "PIN_MISMATCH"}
    assert _intent(occurrence_id="x" * 256)["kind"] == "accepted"
    assert _intent(occurrence_id="x" * 257) == {"kind": "rejected", "code": "PIN_MISMATCH"}


def test_key_uses_ecmascript_trim_set_not_python_strip() -> None:
    """ECMAScript trim 空白集 ≠ Python ``str.strip()``（CTRL-OBS-7）：U+0085 与 U+001C–U+001F
    是 JS 非空白（纯此类字符的键合法）、U+FEFF 与 U+00A0/U+2028/U+2029/U+3000 是 JS 空白
    （纯此类字符的键非法）；改回 ``strip()`` 即失败。"""
    # U+0085：JS 不裁剪 → trim 非空 → 合法键；Python strip() 会裁空 → 误判 PIN_MISMATCH。
    assert _intent(occurrence_id="\u0085")["kind"] == "accepted"
    # U+001C–U+001F：JS 不裁剪 → 纯控制符键合法；Python strip() 会裁空 → 误拒。
    assert _intent(slot="\u001c\u001e")["kind"] == "accepted"
    # U+FEFF：JS 裁剪 → 纯 FEFF 键非法（Python strip() 不裁 FEFF → 误收）。
    assert _intent(root_id="\ufeff\ufeff") == {"kind": "rejected", "code": "PIN_MISMATCH"}
    # U+00A0 / U+2028 / U+2029 / U+3000 同属 JS 空白：纯空白串非法。
    for blank in ("\u00a0", "\u2028\u2029", "\u3000\u00a0"):
        assert _intent(occurrence_id=blank) == {"kind": "rejected", "code": "PIN_MISMATCH"}
    # 正文夹空白：JS 裁掉两端 U+FEFF/U+3000 后仍有正文 → 合法。
    assert _intent(root_id="\ufeff\u3000run-1\ufeff")["kind"] == "accepted"


def test_key_counts_utf8_bytes_not_code_points() -> None:
    """长度按 UTF-8 字节（``Buffer.byteLength``）：非 BMP emoji 每个码点 4 字节、含上下界；
    改回 ``len()``（码点数）即失败。"""
    sixty_four = "\U0001f600" * 64  # 恰 256 字节 == maxKeyBytes（含界）→ 合法
    sixty_five = "\U0001f600" * 65  # 260 字节 > 256，而码点数 65 ≤ 256
    assert len(sixty_four) == 64 and len(sixty_five) == 65
    assert _intent(slot=sixty_four)["kind"] == "accepted"
    assert _intent(slot=sixty_five) == {"kind": "rejected", "code": "PIN_MISMATCH"}


def _classify_with_bound(bound: Any) -> dict[str, Any]:
    """receiptRef 合法性检查承受 bound 形态（与 Controller 探针同形：classifyOperation 无需
    manifest，登记守卫不先行）。"""
    import domain_harness.operation as op

    adapter = build_adapter(_spec())
    original = {"original": {"operationId": "op-1"}, "descriptor": {}}
    limits = dict(default_durable_store_limits(), maxKeyBytes=bound)
    return op.classify_operation(adapter, original,
                                 {"status": "COMPLETE", "value": {"remaining": 17}}, limits)


def test_key_bound_follows_ecmascript_relational_comparison() -> None:
    """``count <= bound`` 是 ECMAScript 抽象关系比较（durable-operation.ts:12；与 Node
    v22.23.3 直调 dist 的 25 形态矩阵逐形态一致，numObj/strObj 无 Python 模型标 N/A）：
    右操作数 ToPrimitive → BigInt 按数值比（关系比较允许混比，不抛）→ ToNumber 全文法
    （trim、0x/0o/0b、Infinity、十进制）。改回简化文法（只认 ASCII 十进制、非数值一律
    False）即失败。"""
    from domain_harness.operation._runtime import _le_bytes

    passes_one = (" 256 ", "0x100", ".1e3", [256], {"valueOf": lambda: 256},
                  {"valueOf": lambda: "256"}, {"toString": lambda: "256"},
                  JsBigInt(256), JsBigInt(1), True, float("inf"))
    fails_one = (float("nan"), None, UNDEFINED, ORACLE_UNDEFINED, "256n", {}, False, -1,
                 JsBigInt(0))
    for bound in passes_one:
        assert _le_bytes(1, bound) is True, f"bound={bound!r}: 1 字节应通过"
    for bound in fails_one:
        assert _le_bytes(1, bound) is False, f"bound={bound!r}: 1 字节应不通过"
    for bound in (" 256 ", "0x100", [256], {"valueOf": lambda: 256}, JsBigInt(256),
                  float("inf")):
        assert _le_bytes(256, bound) is True, f"bound={bound!r}: 256 字节应通过（含界）"
    assert _le_bytes(256, ".1e3") is False and _le_bytes(256, True) is False \
        and _le_bytes(256, JsBigInt(1)) is False


def test_key_bound_end_to_end_matches_node_classify_probe() -> None:
    """端到端与 Node 直调 classifyOperation 的观察一致：key 守卫通过的非安全整数 bound 由
    canonical bounds 检查拒为 BOUND_EXCEEDED（不是 PIN_MISMATCH——那是「守卫通过」的证据）；
    守卫失败是 PROVIDER_UNKNOWN。用户回调抛异常从 ``_le_bytes`` 原样穿出（TS 关系比较同样
    抛）。"""
    from domain_harness.operation._runtime import _le_bytes

    for bound in (" 256 ", "0x100", ".1e3", [256], {"valueOf": lambda: 256},
                  {"valueOf": lambda: "256"}, {"toString": lambda: "256"},
                  JsBigInt(256), float("inf")):
        assert _classify_with_bound(bound) == {"kind": "rejected", "code": "BOUND_EXCEEDED"}, \
            f"bound={bound!r}: 守卫通过 → BOUND_EXCEEDED"
    for bound in (float("nan"), None, UNDEFINED, ORACLE_UNDEFINED, "256n", {}, False, -1,
                  JsBigInt(0)):
        assert _classify_with_bound(bound) == {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}, \
            f"bound={bound!r}: 守卫失败 → PROVIDER_UNKNOWN"

    def throwing_value_of() -> Any:
        raise ZeroDivisionError("PRIVATE_VALUEOF")

    with pytest.raises(ZeroDivisionError):
        _le_bytes(1, {"valueOf": throwing_value_of})


def test_undefined_input_is_rejected_but_json_null_is_a_value() -> None:
    """undefined ≠ null（#1986）：JS ``undefined`` 输入不可规范化（CODEC_INVALID），JSON
    ``null`` 是显式提供的值（成功，摘要为 ``"null"`` 的 sha256）。"""
    reply_null = _intent(input=None)
    assert reply_null["kind"] == "accepted"
    assert reply_null["value"]["input"] is None
    assert reply_null["value"]["ref"]["inputDigest"] == _sha256("null")
    import domain_harness.operation as op

    reply_undefined = _intent(input=UNDEFINED)
    assert reply_undefined == {"kind": "rejected", "code": "CODEC_INVALID"}
    oracle_singleton = _intent(input=ORACLE_UNDEFINED)
    assert oracle_singleton == {"kind": "rejected", "code": "CODEC_INVALID"}


def test_encode_failures_return_their_own_rejected_code() -> None:
    """编码产物的分岔（durable-operation.ts:18-19,24-26）：encode 抛 → CODEC_INVALID；
    encode 产出含 undefined 成员 → CODEC_INVALID（canonical 拒绝）；输入超 maxRecordBytes
    → BOUND_EXCEEDED（70000 > 65536）。decode 的 OWNER_BUSY 被归一为 CODEC_INVALID，不透传。"""
    assert _intent(_spec(input={"id": "op-input-v1", "version": 1, "mode": "encode-undefined"})) \
        == {"kind": "rejected", "code": "CODEC_INVALID"}
    assert _intent(input={"blob": "y" * 70000}) == {"kind": "rejected", "code": "BOUND_EXCEEDED"}
    decode_reject = _spec(input={"id": "op-input-v1", "version": 1, "mode": "decode-reject"})
    assert _intent(decode_reject) == {"kind": "rejected", "code": "CODEC_INVALID"}
    decode_add = _spec(input={"id": "op-input-v1", "version": 1, "mode": "decode-add-field"})
    assert _intent(decode_add) == {"kind": "rejected", "code": "CODEC_INVALID"}


def test_resource_namespace_and_key_guards() -> None:
    """资源命名空间/键由适配器从解码后输入计算（durable-operation.ts:20-21）：非法键 →
    INVALID_DEFINITION；回调抛异常 → 外层 catch → CODEC_INVALID。"""
    assert _intent(_spec(resourceNamespace="   ")) == {"kind": "rejected", "code": "INVALID_DEFINITION"}
    assert _intent(_spec(resourceKey="k\0-1")) == {"kind": "rejected", "code": "INVALID_DEFINITION"}
    throwing_ns = _spec(resourceNamespace={"mode": "throw"})
    assert _intent(throwing_ns) == {"kind": "rejected", "code": "CODEC_INVALID"}
    throwing_key = _spec(resourceKey={"mode": "throw"})
    assert _intent(throwing_key) == {"kind": "rejected", "code": "CODEC_INVALID"}
    make_readback = _spec(makeReadback="throw")
    assert _intent(make_readback) == {"kind": "rejected", "code": "CODEC_INVALID"}


def test_reencode_instability_and_midflight_mutation_are_pin_mismatch() -> None:
    """第三次编码不稳或 encode 期间变异适配器（durable-operation.ts:27-28）→ PIN_MISMATCH。"""
    flip = _spec(input={"id": "op-input-v1", "version": 1, "mode": "flip-after-two"})
    assert _intent(flip) == {"kind": "rejected", "code": "PIN_MISMATCH"}
    mutate = _spec(mutatePinTo="pin-2")
    assert _intent(mutate) == {"kind": "rejected", "code": "PIN_MISMATCH"}


def test_descriptor_codec_failures() -> None:
    """描述符通道（durable-operation.ts:24-26）：encode 抛 / decode 拒 → rejected 原样透传。"""
    assert _intent(_spec(descriptor={"id": "op-desc-v1", "version": 1, "mode": "encode-throw"})) \
        == {"kind": "rejected", "code": "CODEC_INVALID"}
    assert _intent(_spec(descriptor={"id": "op-desc-v1", "version": 1, "mode": "decode-reject"})) \
        == {"kind": "rejected", "code": "CODEC_INVALID"}


# ---------------------------------------------------------------- 分类与快照

def test_classify_accepts_the_three_authoritative_kinds() -> None:
    """三种权威 kind（durable-operation.ts:38,41）：committed / authoritative-no-effect /
    definitively-never-committed → accepted，receipt 来自 receiptRef，输出经 encode/decode。"""
    for mode in ("committed", "no-effect", "never-committed"):
        reply = _classify(spec=_spec(classify={"mode": mode, "receipt": "receipt-9"}))
        assert reply["kind"] == "accepted", mode
        value = reply["value"]
        assert value["kind"] == {"committed": "committed", "no-effect": "authoritative-no-effect",
                                 "never-committed": "definitively-never-committed"}[mode]
        assert value["receipt"] == "receipt-9"
        assert value["output"] == '{"remaining":17}'
        assert value["value"] == {"remaining": 17}


_NO_OUTCOME = object()


def _classify(spec: dict[str, Any], outcome: Any = _NO_OUTCOME,
              original: Any = None) -> dict[str, Any]:
    import domain_harness.operation as op

    if original is None:
        original = {"original": {"operationId": "op-1", "providerId": "prov-1",
                                 "resourceNamespace": "ns-1", "inputDigest": "dig-1",
                                 "resourceKey": "key-1", "operationSlot": "slot-1"},
                    "descriptor": {"entity": "ticket", "op": "create"}}
    adapter = build_adapter(spec)
    actual_outcome = ({"status": "COMPLETE", "value": {"remaining": 17}}
                      if outcome is _NO_OUTCOME else outcome)
    return op.classify_operation(adapter, original, actual_outcome, default_durable_store_limits())


def test_classify_guard_each_failure_is_provider_unknown() -> None:
    """守卫四条件（durable-operation.ts:38）各配一条拒绝例：operationId 不等、kind unknown、
    receiptRef 非法键、快照非 COMPLETE。"""
    guard = {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}
    assert _classify(_spec(classify={"mode": "wrong-id"})) == guard
    assert _classify(_spec(classify={"mode": "unknown"})) == guard
    assert _classify(_spec(classify={"mode": "committed", "receipt": "  "})) == guard
    assert _classify(_spec(classify={"mode": "committed", "receipt": "r\0"})) == guard
    assert _classify(_spec(), outcome={"status": "FAILED",
                                       "reason": {"code": "DOWN", "message": "x"}}) == guard
    assert _classify(_spec(), outcome={"status": "UNKNOWN",
                                       "reason": {"code": "K", "message": "m"}}) == guard
    assert _classify(_spec(), outcome={"status": "COMPLETE"}) == guard  # 缺 value 键 → 快照 FAILED


def test_dispatch_success_alone_never_yields_completion() -> None:
    """dispatch 返回值不等于权威证据：UNKNOWN 结果即使适配器声称 committed 也保持 UNKNOWN。"""
    guard = {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}
    outcome = {"status": "UNKNOWN", "reason": {"code": "COMMIT_UNKNOWN", "message": "lost",
                                               "extra": "x"}}
    reply = _classify(_spec(), outcome=outcome)
    assert reply == guard


def test_classify_kind_unknown_guard_fires_alone() -> None:
    """``c.kind === 'unknown'`` 守卫独立落点（durable-operation.ts:38，送审复核补钉）：适配器
    分类值是 ``{kind:'unknown', operationId 与 original 相等, receiptRef 合法}`` 且快照
    COMPLETE——其余守卫条件全部干净，只有 kind 守卫触发 → PROVIDER_UNKNOWN。缺此守卫会把
    UNKNOWN 包成 ``accepted({kind:'unknown', …})`` 权威结论。"""
    guard = {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}
    spec = _spec(classify={"mode": "unknown-kind", "receipt": "receipt-1"})
    assert _classify(spec) == guard


def test_classify_kind_unknown_and_status_guards_trigger_independently() -> None:
    """同一 unknown-kind 分类在非 COMPLETE 快照下同样 PROVIDER_UNKNOWN：kind 守卫与
    COMPLETE 守卫各自独立触发（对照 Node 22.23.3 dist 实测的两条形态）。"""
    guard = {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}
    spec = _spec(classify={"mode": "unknown-kind", "receipt": "receipt-1"})
    assert _classify(spec, outcome={"status": "FAILED",
                                    "reason": {"code": "DOWN", "message": "x"}}) == guard
    assert _classify(spec, outcome={"status": "UNKNOWN",
                                    "reason": {"code": "K", "message": "m"}}) == guard


def test_classify_kind_unknown_control_committed_is_accepted() -> None:
    """对照组：同一输入形状只把分类值换成 ``kind:'committed'`` → accepted（证明上面的
    PROVIDER_UNKNOWN 来自 kind 守卫，不是输入或编解码差异）。"""
    reply = _classify(_spec(classify={"mode": "committed", "receipt": "receipt-1"}))
    assert reply["kind"] == "accepted"
    assert reply["value"] == {"kind": "committed", "receipt": "receipt-1",
                              "output": '{"remaining":17}', "value": {"remaining": 17}}


def test_classify_sees_snapshot_not_raw_outcome() -> None:
    """适配器看到的是 ``snapshot_outcome`` 快照（durable-operation.ts:35）：多余字段被丢弃、
    对象身份不同。"""
    import domain_harness.operation as op

    seen: list[Any] = []

    def classify(original: Any, observed: Any) -> dict[str, Any]:
        seen.append(observed)
        return {"kind": "accepted", "value": {"kind": "committed",
                                              "operationId": original["original"]["operationId"],
                                              "receiptRef": "receipt-1"}}

    adapter = build_adapter(_spec())
    adapter["classify"] = classify
    raw = {"status": "COMPLETE", "value": {"remaining": 17}, "extra": "x"}
    original = {"original": {"operationId": "op-1"}, "descriptor": {}}
    op.classify_operation(adapter, original, raw, default_durable_store_limits())
    assert len(seen) == 1
    assert seen[0] is not raw
    assert seen[0] == {"status": "COMPLETE", "value": {"remaining": 17}}


def _classify_with_observed_tamper(outcome: dict[str, Any], tamper: Any) -> tuple[Any, Any]:
    """让适配器先观察、再篡改快照，最后给出其它守卫全部干净的 committed 分类。"""
    import domain_harness.operation as op

    seen: list[Any] = []
    adapter = build_adapter(_spec())

    def classify(original: Any, observed: Any) -> dict[str, Any]:
        seen.append(observed)
        tamper(observed)
        return {"kind": "accepted", "value": {"kind": "committed",
                                              "operationId": original["original"]["operationId"],
                                              "receiptRef": "receipt-1"}}

    adapter["classify"] = classify
    original = {"original": {"operationId": "op-1"}, "descriptor": {}}
    reply = op.classify_operation(adapter, original, outcome, default_durable_store_limits())
    assert len(seen) == 1
    return reply, seen[0]


def test_frozen_operation_records_remain_plain_mappings_for_durable_codec() -> None:
    """HYG5 合并接缝：D02 的冻结记录对应 TS 普通冻结对象，必须带自有
    ``__dh_frozen_mapping__`` 标记，才能继续通过公开 canonical；缺标记时 intent 会整体
    退化为 CODEC_INVALID（试合并回归曾抓到此跨模块冲突）。"""
    from domain_harness.codec import canonical_durable_json

    limits = default_durable_store_limits()
    ref = _intent()["value"]["ref"]
    _reply, observed = _classify_with_observed_tamper(
        {"status": "UNKNOWN", "reason": {"code": "COMMIT_UNKNOWN", "message": "lost"}},
        lambda _observed: None)
    for value in (ref, observed, observed["reason"]):
        reply = canonical_durable_json(value, limits, limits["maxRecordBytes"])
        assert reply["kind"] == "accepted", (type(value), reply)


def _promote_observed_to_complete(observed: dict[str, Any]) -> None:
    observed["status"] = "COMPLETE"
    observed["value"] = {"remaining": 17}


def _delete_observed_value(observed: dict[str, Any]) -> None:
    del observed["value"]


def test_classify_snapshot_tampering_cannot_promote_unknown_or_failed() -> None:
    """RV-D02-1：TS 在冻结快照上写入即抛 TypeError → PROVIDER_UNKNOWN；可写快照会把
    UNKNOWN/FAILED 提升为 committed。赋值与 Object.assign 对应物都必须封死该通路。"""
    guard = {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}
    outcomes = ({"status": "UNKNOWN", "reason": {"code": "COMMIT_UNKNOWN", "message": "lost"}},
                {"status": "FAILED", "reason": {"code": "PROVIDER_DOWN", "message": "down"}})
    tampers = (_promote_observed_to_complete,
               lambda observed: observed.update({"status": "COMPLETE", "value": {"remaining": 17}}))
    for outcome in outcomes:
        expected_observed = {"status": outcome["status"], "reason": dict(outcome["reason"])}
        for tamper in tampers:
            reply, observed = _classify_with_observed_tamper(outcome, tamper)
            assert reply == guard
            assert observed == expected_observed


def test_classify_complete_snapshot_rejects_writes_and_strict_delete() -> None:
    """COMPLETE 外壳同样冻结：即使写入相同的 status 也抛错（严格模式赋值语义），覆盖
    assignment / update / 严格 delete；未篡改对照组保持 accepted。"""
    guard = {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}
    raw = {"status": "COMPLETE", "value": {"remaining": 17}}
    tampers = (lambda observed: observed.__setitem__("status", "COMPLETE"),
               lambda observed: observed.__setitem__("value", {"remaining": 99}),
               lambda observed: observed.update({"status": "UNKNOWN"}),
               _delete_observed_value)
    for tamper in tampers:
        reply, observed = _classify_with_observed_tamper(raw, tamper)
        assert reply == guard
        assert observed == raw
    reply, observed = _classify_with_observed_tamper(raw, lambda _observed: None)
    assert reply["kind"] == "accepted"
    assert reply["value"]["value"] == {"remaining": 17}
    assert observed == raw


def test_classify_reflect_delete_property_is_nonthrowing_noop() -> None:
    """``Reflect.deleteProperty(frozen, 'value')`` 返回 false、不抛错且快照不变（Node 22
    实测后续 accepted）；Python 对应物 ``pop`` 同样不改动，不能与严格 ``delete`` 混淆。"""
    removed: list[Any] = []

    def reflect_delete(observed: dict[str, Any]) -> None:
        removed.append(observed.pop("value", None))

    raw = {"status": "COMPLETE", "value": {"remaining": 17}}
    reply, observed = _classify_with_observed_tamper(raw, reflect_delete)
    assert removed == [False]
    assert observed == raw
    assert reply["kind"] == "accepted"
    assert reply["value"]["output"] == '{"remaining":17}'
    assert reply["value"]["value"] == {"remaining": 17}


def test_classify_snapshot_reason_is_frozen_independently() -> None:
    """非 COMPLETE 快照的 ``reason`` 也被单独 Object.freeze（:51）：改写 code 抛错且
    适配器已保存的观察仍保持原 code，不能借篡改原因文本影响权威结论。"""
    guard = {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}
    for raw in ({"status": "UNKNOWN", "reason": {"code": "COMMIT_UNKNOWN", "message": "lost"}},
                {"status": "FAILED", "reason": {"code": "PROVIDER_DOWN", "message": "down"}}):
        reply, observed = _classify_with_observed_tamper(
            raw, lambda value: value["reason"].__setitem__("code", "MUTATED"))
        assert reply == guard
        assert observed == raw
        assert observed["reason"] is not raw["reason"]


def test_classify_snapshot_does_not_copy_or_freeze_business_value() -> None:
    """TS 注释明确不递归复制原生业务值：外壳冻结不冻结 ``value``，其对象身份保持不变；
    可信适配器对嵌套业务对象的修改会进入后续输出编码。"""
    raw = {"status": "COMPLETE", "value": {"remaining": 17}}

    def mutate_business_value(observed: dict[str, Any]) -> None:
        observed["value"]["remaining"] = 99

    reply, observed = _classify_with_observed_tamper(raw, mutate_business_value)
    assert observed["value"] is raw["value"]
    assert observed["value"] == {"remaining": 99}
    assert reply["kind"] == "accepted"
    assert reply["value"]["output"] == '{"remaining":99}'
    assert reply["value"]["value"] == {"remaining": 99}


def test_ts_obs_4_only_unknown_kind_is_rejected_at_runtime() -> None:
    """TS-OBS-4（Controller 裁定）：运行时只拒绝 ``kind === 'unknown'``，其它非法 kind 原样
    透传为 accepted——TS 类型联合在运行时未强制，Python 不做 TS 没有的运行时拒绝。"""
    reply = _classify(_spec(classify={"mode": "bogus-kind"}))
    assert reply["kind"] == "accepted"
    assert reply["value"]["kind"] == "fulfilled"


def _classify_ids(x_original: Any, x_classified: Any) -> dict[str, Any]:
    """手工 readback（original.operationId = x_original）+ 分类返回 operationId = x_classified
    （kind committed、receiptRef 合法、快照 COMPLETE），只让 operationId 比较起作用。"""
    import domain_harness.operation as op

    adapter = build_adapter(_spec())

    def classify(_original: Any, _observed: Any) -> dict[str, Any]:
        return {"kind": "accepted",
                "value": {"kind": "committed", "operationId": x_classified,
                          "receiptRef": "receipt-1"}}

    adapter["classify"] = classify
    original = {"original": {"operationId": x_original}, "descriptor": {}}
    return op.classify_operation(adapter, original,
                                 {"status": "COMPLETE", "value": {"remaining": 17}},
                                 default_durable_store_limits())


def test_classify_operation_id_compares_js_strict_inequality() -> None:
    """operationId 比较是 JS ``!==``（durable-operation.ts:38），不是 Python ``!=``（两端
    实测）：值相等的不同对象、``true`` vs ``1``、BigInt vs number 都**不相等** →
    PROVIDER_UNKNOWN——不能把非身份的 operationId 包成权威结论。改回 ``!=`` 即失败。"""
    guard = {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}
    assert _classify_ids({}, {}) == guard                       # dict 按值相等但身份不同
    assert _classify_ids([1], [1]) == guard                     # list 同上
    assert _classify_ids(True, 1) == guard                      # bool 与 number 跨类型
    assert _classify_ids(JsBigInt(256), 256) == guard           # BigInt 与 number 跨类型


def test_classify_operation_id_strict_equal_forms_continue() -> None:
    """严格相等的形态走后续流程（accepted）：``0`` 与 ``-0.0`` 相等（``===`` 口径）、
    None/None、undefined/undefined、相同字符串。"""
    for x_original, x_classified in ((0, -0.0), (None, None), (UNDEFINED, UNDEFINED),
                                     (ORACLE_UNDEFINED, ORACLE_UNDEFINED), ("op", "op")):
        reply = _classify_ids(x_original, x_classified)
        assert reply["kind"] == "accepted", f"{x_original!r} vs {x_classified!r} 应相等"
        assert reply["value"]["output"] == '{"remaining":17}'


def test_classify_adapter_rejection_and_throw_paths() -> None:
    """非 accepted 分类原样返回（rejected 透传）；适配器异常 → PROVIDER_UNKNOWN。"""
    rejected = _classify(_spec(classify={"mode": "rejected", "code": "OWNER_UNPROVEN"}))
    assert rejected == {"kind": "rejected", "code": "OWNER_UNPROVEN"}
    assert _classify(_spec(classify={"mode": "throw"})) == {"kind": "unknown",
                                                            "code": "PROVIDER_UNKNOWN"}


def test_classify_output_codec_failures_are_rejected_not_unknown() -> None:
    """守卫通过后的输出编码失败走 rejected 通道（durable-operation.ts:39-40），不是 unknown。"""
    output_throw = _spec(output={"id": "op-out-v1", "version": 1, "mode": "encode-throw"})
    assert _classify(output_throw) == {"kind": "rejected", "code": "CODEC_INVALID"}
    output_add = _spec(output={"id": "op-out-v1", "version": 1, "mode": "decode-add-field"})
    assert _classify(output_add) == {"kind": "rejected", "code": "CODEC_INVALID"}


def test_classify_outcome_null_and_undefined_reasons() -> None:
    """undefined ≠ null（#1986）：reason 为 JSON null 或键缺失都不是管理形态 → 快照 FAILED →
    unknown；COMPLETE value 为 null 是显式值 → 输出编码为 ``"null"`` 且 value 为 None。"""
    guard = {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}
    assert _classify(_spec(), outcome={"status": "UNKNOWN", "reason": None}) == guard
    assert _classify(_spec(), outcome={"status": "REJECT", "reason": None}) == guard
    reply = _classify(_spec(), outcome={"status": "COMPLETE", "value": None})
    assert reply["kind"] == "accepted"
    assert reply["value"]["output"] == "null"
    assert reply["value"]["value"] is None


def test_classify_non_dict_outcome_becomes_managed_failure() -> None:
    """非管理形态 outcome（str/None/undefined）→ 快照 FAILED/WORKFLOW_INVALID_OUTCOME →
    unknown 变体（异常不会变成 COMPLETE）。"""
    guard = {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}
    for bad in ("str-outcome", None, UNDEFINED, ORACLE_UNDEFINED, 7):
        assert _classify(_spec(), outcome=bad) == guard


# ---------------------------------------------------------------- 路由

def test_execute_without_runner_returns_exact_unknown_constant() -> None:
    """无 runner 的根（durable-operation.ts:54-56）：已解决的固定 UNKNOWN，文案逐字节一致。"""
    import domain_harness.operation as op

    result = asyncio.run(op.execute_durable_operation(_Root("fresh"), "slot-1", INPUT,
                                                      build_adapter(_spec())))
    assert result == {"status": "UNKNOWN",
                      "reason": {"code": "WORKFLOW_OPERATION_UNKNOWN",
                                 "message": "Original operation not authoritatively settled"}}
    assert op.operation_unknown() == result


def test_execute_routes_to_the_attached_runner_with_exact_arguments() -> None:
    """登记的 runner 收到确切的 (slot, input, adapter)（durable-operation.ts:56）并透传六态。"""
    import domain_harness.operation as op

    calls: list[tuple[Any, Any, Any]] = []
    adapter = build_adapter(_spec())

    async def runner(slot: Any, input: Any, runner_adapter: Any) -> dict[str, Any]:
        calls.append((slot, input, runner_adapter))
        return {"status": "REJECT", "reason": {"code": "DENIED", "message": "no"}}

    root = _Root("routed")
    op.attach_durable_operations(root, runner)
    result = asyncio.run(op.execute_durable_operation(root, "slot-9", INPUT, adapter))
    assert result == {"status": "REJECT", "reason": {"code": "DENIED", "message": "no"}}
    assert calls == [("slot-9", INPUT, adapter)]
    for status in ({"status": "ASK", "reason": {"code": "I", "message": "m"}},
                   {"status": "WAIT", "reason": {"code": "E", "message": "m"}},
                   {"status": "FAILED", "reason": {"code": "F", "message": "m"}}):
        async def passthrough(_slot: Any, _input: Any, _adapter: Any,
                              _status: dict[str, Any] = status) -> Any:
            return _status

        fresh = _Root("routed")
        op.attach_durable_operations(fresh, passthrough)
        assert asyncio.run(op.execute_durable_operation(fresh, "s", INPUT, adapter)) == status


def test_execute_runner_awaitable_and_plain_returns_both_pass_through() -> None:
    """runner 返回 awaitable 或普通值都透传（TS async return 包装语义），None 不被改写。"""
    import domain_harness.operation as op

    async def async_runner(_slot: Any, _input: Any, _adapter: Any) -> dict[str, Any]:
        return {"status": "COMPLETE", "value": 1}

    root = _Root("awaitable")
    op.attach_durable_operations(root, async_runner)
    assert asyncio.run(op.execute_durable_operation(root, "s", INPUT, None)) == {
        "status": "COMPLETE", "value": 1}

    def sync_runner(_slot: Any, _input: Any, _adapter: Any) -> Any:
        return {"status": "COMPLETE", "value": 2}

    root2 = _Root("plain")
    op.attach_durable_operations(root2, sync_runner)
    assert asyncio.run(op.execute_durable_operation(root2, "s", INPUT, None)) == {
        "status": "COMPLETE", "value": 2}


def test_attach_twice_raises_scope_error_and_detach_is_idempotent() -> None:
    """重复登记抛 ``Error('DH_OPERATION_SCOPE')``（name='Error'）；取消挂钩幂等；挂钩后回
    UNKNOWN；同一根可重新登记（durable-operation.ts:47-49）。"""
    import domain_harness.operation as op

    async def runner(_slot: Any, _input: Any, _adapter: Any) -> dict[str, Any]:
        return {"status": "COMPLETE", "value": 1}

    root = _Root("scope")
    hook = op.attach_durable_operations(root, runner)
    with pytest.raises(Exception) as exc_info:
        op.attach_durable_operations(root, runner)
    assert getattr(exc_info.value, "name", None) == "Error"
    assert str(exc_info.value) == "DH_OPERATION_SCOPE"
    hook()
    hook()  # 幂等
    assert asyncio.run(op.execute_durable_operation(root, "s", INPUT, None)) == \
        op.operation_unknown()
    hook_again = op.attach_durable_operations(root, runner)  # 挂钩后可重新登记
    assert asyncio.run(op.execute_durable_operation(root, "s", INPUT, None)) == {
        "status": "COMPLETE", "value": 1}
    hook_again()


def test_attach_routes_are_independent_per_root() -> None:
    """路由按根作用域隔离：两个根各自的 runner 互不影响。"""
    import domain_harness.operation as op

    async def runner_a(_slot: Any, _input: Any, _adapter: Any) -> dict[str, Any]:
        return {"status": "COMPLETE", "value": "a"}

    async def runner_b(_slot: Any, _input: Any, _adapter: Any) -> dict[str, Any]:
        return {"status": "COMPLETE", "value": "b"}

    root_a = _Root("a")
    root_b = _Root("b")
    op.attach_durable_operations(root_a, runner_a)
    op.attach_durable_operations(root_b, runner_b)
    assert asyncio.run(op.execute_durable_operation(root_a, "s", INPUT, None))["value"] == "a"
    assert asyncio.run(op.execute_durable_operation(root_b, "s", INPUT, None))["value"] == "b"


def test_non_object_roots_match_weakmap_semantics() -> None:
    """TS ``WeakMap``：``set`` 非对象键抛 TypeError（Node v22.23.3 实测文案
    ``Invalid value used as weak map key``）；``get`` 非对象键得 undefined → UNKNOWN。"""
    import domain_harness.operation as op

    async def runner(_slot: Any, _input: Any, _adapter: Any) -> dict[str, Any]:
        return {"status": "COMPLETE", "value": 1}

    for bad_root in (7, "root", ("t",), True):
        with pytest.raises(TypeError, match="Invalid value used as weak map key"):
            op.attach_durable_operations(bad_root, runner)
        assert asyncio.run(op.execute_durable_operation(bad_root, "s", INPUT, None)) == \
            op.operation_unknown()


def test_execute_falsy_runner_resolves_unknown_like_unattached() -> None:
    """``runner ?`` 是 JS 真值判断（durable-operation.ts:55，两端实测）：登记假值 runner
    （0 / '' / false / null / undefined / NaN / 0n）与未登记一样解析为 operationUnknown；
    真值但不可调用（``[]``——JS 真值）按 TS 抛 ``TypeError('runner is not a function')``。
    改回 ``is None`` 判断即失败。"""
    import domain_harness.operation as op

    for falsy in (0, 0.0, "", False, None, UNDEFINED, ORACLE_UNDEFINED, float("nan"), JsBigInt(0)):
        root = _Root("falsy")
        op.attach_durable_operations(root, falsy)
        result = asyncio.run(op.execute_durable_operation(root, "s", INPUT, None))
        assert result == op.operation_unknown(), f"runner={falsy!r} 应解析为 UNKNOWN"
    truthy_uncallable: list[Any] = []
    root = _Root("uncallable")
    op.attach_durable_operations(root, truthy_uncallable)
    with pytest.raises(TypeError, match="runner is not a function"):
        asyncio.run(op.execute_durable_operation(root, "s", INPUT, None))


@dataclasses.dataclass(frozen=True)
class _EqRoot:
    """值相等的不同实例（冻结记录类）：``__eq__`` 为真但对象身份不同。"""

    name: str


@dataclasses.dataclass
class _PlainRoot:
    """普通数据类：有 ``__eq__`` → ``__hash__`` 为 None（不可哈希），但可弱引用。"""

    name: str


def test_runners_table_is_identity_keyed_like_weakmap() -> None:
    """``liveRunners``（durable-operation.ts:46）是身份键 ``WeakMap``，不用哈希/相等（两端
    实测）：值相等的不同根各登各的；不可哈希但可弱引用的根可登记可执行；同一根二次登记
    仍抛 ``DH_OPERATION_SCOPE``。改回 ``WeakKeyDictionary``（哈希/相等键）即失败。"""
    import domain_harness.operation as op

    async def runner_a(_slot: Any, _input: Any, _adapter: Any) -> dict[str, Any]:
        return {"status": "COMPLETE", "value": "a"}

    async def runner_b(_slot: Any, _input: Any, _adapter: Any) -> dict[str, Any]:
        return {"status": "REJECT", "reason": {"code": "DENIED", "message": "b"}}

    root_a = _EqRoot("same")
    root_b = _EqRoot("same")
    assert root_a == root_b and root_a is not root_b
    op.attach_durable_operations(root_a, runner_a)
    op.attach_durable_operations(root_b, runner_b)  # 不抛 DH_OPERATION_SCOPE
    assert asyncio.run(op.execute_durable_operation(root_a, "s", INPUT, None))["status"] == "COMPLETE"
    assert asyncio.run(op.execute_durable_operation(root_b, "s", INPUT, None))["status"] == "REJECT"
    with pytest.raises(Exception) as exc_info:
        op.attach_durable_operations(root_a, runner_a)
    assert str(exc_info.value) == "DH_OPERATION_SCOPE"

    plain = _PlainRoot("p")
    with pytest.raises(TypeError):
        hash(plain)  # 不可哈希
    op.attach_durable_operations(plain, runner_a)  # 可弱引用 → 可登记
    assert asyncio.run(op.execute_durable_operation(plain, "s", INPUT, None))["status"] == "COMPLETE"


def test_collected_root_entry_is_removed_by_weakref_callback() -> None:
    """根被回收后弱表条目由 ``weakref`` 回调删除（防 id 复用串号）：不保留取消挂钩时根可
    被 GC，条目消失。"""
    import domain_harness.operation as op

    async def runner(_slot: Any, _input: Any, _adapter: Any) -> dict[str, Any]:
        return {"status": "COMPLETE", "value": 1}

    root = _Root("collected")
    key = id(root)
    op.attach_durable_operations(root, runner)  # 刻意不保留返回的挂钩（挂钩闭包会强引用 root）
    assert key in op._runtime._RUNNERS
    tag = weakref.ref(root)
    del root
    gc.collect()
    assert tag() is None, "根应可被回收（表不得强引用根）"
    assert key not in op._runtime._RUNNERS, "回收回调应已删除条目"


@pytest.mark.parametrize("factory", [dict, list])
def test_builtin_roots_have_distinct_bindings_and_idempotent_release(factory):
    import domain_harness.operation as op

    async def runner(*args):
        return {"status": "COMPLETE", "value": 1}

    a, b = factory(), factory()
    release = op.attach_durable_operations(a, runner)
    try:
        with pytest.raises(Exception, match="DH_OPERATION_SCOPE"):
            op.attach_durable_operations(a, runner)
        assert asyncio.run(op.execute_durable_operation(b, "s", INPUT, None)) == op.operation_unknown()
    finally:
        release()
    release_again = op.attach_durable_operations(a, runner)
    try:
        release()
        assert asyncio.run(op.execute_durable_operation(a, "s", INPUT, None))["value"] == 1
    finally:
        release_again()
    assert asyncio.run(op.execute_durable_operation(a, "s", INPUT, None)) == op.operation_unknown()
