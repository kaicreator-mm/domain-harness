"""D04 语义/行为测试：按族覆盖 L3 验证入口的每一项；每个关键断言都能识别一个错误实现。

与参照互补：这里用测试侧自建的受控对象（读取合同双打、ContextReader 双打、artifact
runner 变体、turns 登记）直接驱动候选，钉住参照未覆盖的钉子（planRevision 单独变化、
``validUntil: null`` 与缺键的区分、``undefined`` 与 ``null`` 选择、必需项失败码原样透传）。
"""
from __future__ import annotations

import asyncio
import json
from dataclasses import replace as dc_replace
from types import SimpleNamespace
from typing import Any

import pytest

import domain_harness.memory as memory_mod
from domain_harness.base import UNDEFINED
from domain_harness.codec import accepted, attach_durable_artifacts, canonical_durable_json, rejected
from domain_harness.model import ModelElement, ModelTurn, turns

SCOPE = {"kind": "user", "id": "buyer"}
VIEW = {"runId": "run-1", "scopeId": "scope-1", "goal": "goal-1", "stage": "stage-1",
        "factRevision": 7, "planRevision": 2, "feedbackRevision": 4}


def ref(item_id: str, field_key: str, codec_id: str, *, scope: Any = SCOPE) -> dict:
    return {"id": item_id, "revision": 1, "scope": scope, "fieldKey": field_key,
            "domainId": "cat", "domainPin": "p1", "codecId": codec_id, "codecVersion": 1,
            "location": {"kind": "local", "runId": "run-1", "definitionId": "def-1"}}


class TextCodec:
    id = "text"
    version = 1

    def encode(self, value: Any) -> Any:
        return value

    def decode(self, encoded: Any) -> dict:
        return {"kind": "accepted", "value": None}


class QuantityCodec:
    id = "quantity"
    version = 1

    def encode(self, value: Any) -> Any:
        return str(value)

    def decode(self, encoded: Any) -> dict:
        return {"kind": "accepted", "value": None}


CODECS = {"text": TextCodec, "quantity": QuantityCodec}


def _limits(**overrides: int) -> dict:
    from domain_harness.codec import default_durable_store_limits

    return {**default_durable_store_limits(), **overrides}


class _Registry:
    """按规范化身份索引的记忆条目表（镜像生产存储：读取返回存储自己的引用对象）。"""

    def __init__(self, entries: list[dict]) -> None:
        limits = _limits()
        self.entries: dict[str, dict] = {}
        self.by_id: dict[str, dict] = {}
        for entry in entries:
            identity = canonical_durable_json(entry["ref"], limits, limits["maxRecordBytes"])
            assert identity["kind"] == "accepted"
            self.entries[identity["value"]] = entry
            self.by_id[entry["label"]] = entry

    def record_for(self, ref: Any) -> dict | None:
        limits = _limits()
        identity = canonical_durable_json(ref, limits, limits["maxRecordBytes"])
        if identity["kind"] != "accepted":
            return None
        entry = self.entries.get(identity["value"])
        if entry is None:
            return None
        record: dict = {"ref": entry["ref"], "value": entry["value"], "status": entry["status"],
                        "sources": entry["sources"], "provenance": entry["provenance"]}
        if "validUntil" in entry:
            record["validUntil"] = entry["validUntil"]
        return record


class Fixture:
    """一条读取合同的完整测试夹具。"""

    def __init__(self, entries: list[dict], fields: dict[str, str] | None = None,
                 limits: dict | None = None, view: dict | None = None) -> None:
        self.limits = limits or _limits()
        self.registry = _Registry(entries)
        self.fields = {key: SimpleNamespace(codec=CODECS[name]())
                       for key, name in (fields or {"note": "text", "budget": "quantity"}).items()}
        self.view = dict(view or VIEW)
        self.revision = {"projection": 0, "shared": 1}
        self.read_calls = 0
        self.reader_calls = 0

    def access(self) -> Any:
        """``WorkflowMemoryAccess.read`` 双打：``accepted(MemoryRecord)``。"""
        fixture = self

        class _Access:
            def read(self, key: str, ref: Any) -> dict:
                fixture.read_calls += 1
                record = fixture.registry.record_for(ref)
                if record is None:
                    return rejected("SCOPE_DENIED")
                return accepted(record)

        return _Access()

    def raw_read(self, miss_code: str = "SCOPE_DENIED"):
        """``project_memory_records`` 的读取回调双打：``accepted({record, encoded})``。"""
        fixture = self

        def read(ref: Any) -> dict:
            fixture.read_calls += 1
            record = fixture.registry.record_for(ref)
            if record is None:
                return rejected(miss_code)
            field = fixture.fields.get(record["ref"]["fieldKey"])
            if field is None:
                return rejected("SCOPE_DENIED")
            from domain_harness.codec import encode_durable_value

            encoded = encode_durable_value(field.codec, record["value"], fixture.limits,
                                           fixture.limits["maxRecordBytes"])
            if encoded["kind"] != "accepted":
                return encoded
            return accepted({"record": record, "encoded": encoded["value"]})

        return read

    def reader(self, stopped: bool = False):
        """绑定 ContextReader 双打：包住 ``project_memory_records``，附固定视图与修订。"""
        fixture = self

        def read(selection: Any, max_items: Any, max_bytes: Any) -> dict:
            fixture.reader_calls += 1
            if stopped:
                return rejected("CONTROL_STOPPED")
            result = memory_mod.project_memory_records(fixture.raw_read(), selection, max_items,
                                                       max_bytes, fixture.limits)
            if result["kind"] != "accepted":
                return result
            value = result["value"]
            return accepted(memory_mod.ContextProjection(
                memory=value["memory"], required=value["required"], text=value["text"],
                complete=value["complete"], current=dict(fixture.view),
                projectionRevision=fixture.revision["projection"],
                sharedRevision=fixture.revision["shared"]))

        return read


def base_entries() -> list[dict]:
    b1 = ref("b1", "budget", "quantity")
    n1 = ref("n1", "note", "text")
    n2 = ref("n2", "note", "text")
    return [
        {"label": "b1", "ref": b1, "value": 2400, "status": "confirmed", "sources": [b1],
         "provenance": [{"sourceId": "src-b1", "revision": "1", "scope": SCOPE}]},
        {"label": "n1", "ref": n1, "value": "paper", "status": "confirmed", "sources": [n1],
         "provenance": [{"sourceId": "src-n1", "revision": "1", "scope": SCOPE}]},
        {"label": "n2", "ref": n2, "value": "ink", "status": "confirmed", "sources": [n2],
         "provenance": [{"sourceId": "src-n2", "revision": "1", "scope": SCOPE}]},
    ]


def _bound_fixture() -> tuple[Fixture, Any, Any]:
    fixture = Fixture(base_entries())
    root = SimpleNamespace(run_id="run-1", scope_id="scope-1")
    memory_obj = SimpleNamespace(tag="memory-1")
    memory_mod.attach_memory_context(root, memory_obj, fixture.reader(), 4096)
    return fixture, root, memory_obj


# ---------------------------------------------------------------- 选择与限额


def test_required_and_optional_order_with_exact_byte_accounting() -> None:
    fixture = Fixture(base_entries())
    b1 = fixture.registry.by_id["b1"]["ref"]
    n1 = fixture.registry.by_id["n1"]["ref"]
    reply = memory_mod.project_memory_records(fixture.raw_read(), {"required": [b1], "optional": [n1]},
                                              2, 4096, fixture.limits)
    assert reply["kind"] == "accepted"
    value = reply["value"]
    assert value["complete"] is True
    assert [item["id"] for item in value["memory"]] == ["b1", "n1"]
    assert [item["id"] for item in value["required"]] == ["b1"]
    assert value["text"].startswith("[") and value["text"].endswith("]")
    assert len(value["text"].encode("utf-8")) == 2 + 586 + 1 + 575  # [ + b1部分 + , + n1部分 ]


def test_byte_limit_one_short_drops_optional_only() -> None:
    fixture = Fixture(base_entries())
    b1 = fixture.registry.by_id["b1"]["ref"]
    n1 = fixture.registry.by_id["n1"]["ref"]
    budget = 2 + 586 + 1 + 575 - 1
    dropped = memory_mod.project_memory_records(fixture.raw_read(), {"required": [b1], "optional": [n1]},
                                                2, budget, fixture.limits)
    assert dropped["kind"] == "accepted"
    assert dropped["value"]["complete"] is False
    assert [item["id"] for item in dropped["value"]["memory"]] == ["b1"]
    required_only = memory_mod.project_memory_records(fixture.raw_read(),
                                                      {"required": [b1, n1], "optional": []},
                                                      2, budget, fixture.limits)
    assert required_only == {"kind": "rejected", "code": "BOUND_EXCEEDED"}
    assert fixture.read_calls == 4  # 两轮各读 b1、n1（必需超限也是逐条读完才拒绝）


def test_limit_bounds_rejected_before_any_read() -> None:
    fixture = Fixture(base_entries())
    b1 = fixture.registry.by_id["b1"]["ref"]
    for max_items, max_bytes in ((0, 4096), (-1, 4096), (1.5, 4096), (1, 1), (1, 7.5),
                                 (fixture.limits["maxReturnItems"] + 1, 4096),
                                 (1, fixture.limits["maxLocalMemoryBytes"] + 1)):
        reply = memory_mod.project_memory_records(fixture.raw_read(), {"required": [b1], "optional": []},
                                                  max_items, max_bytes, fixture.limits)
        assert reply == {"kind": "rejected", "code": "BOUND_EXCEEDED"}
    assert fixture.read_calls == 0  # 限额在读取之前（句柄不是权限）


def test_snapshot_precedes_shape_check_undefined_vs_null() -> None:
    fixture = Fixture(base_entries())
    # undefined 整棵快照失败（CODEC_INVALID，早于两键形状检查）
    undefined_selection = memory_mod.project_memory_records(fixture.raw_read(), UNDEFINED, 1, 4096,
                                                            fixture.limits)
    assert undefined_selection == {"kind": "rejected", "code": "CODEC_INVALID"}
    # JSON null 是显式值：快照成功，形状检查拒绝（与 undefined 不同码、不同阶段）
    null_selection = memory_mod.project_memory_records(fixture.raw_read(), None, 1, 4096, fixture.limits)
    assert null_selection == {"kind": "rejected", "code": "INVALID_DEFINITION"}
    # -0 在 canonical 快照阶段被拒
    negzero = memory_mod.project_memory_records(fixture.raw_read(),
                                                {"required": [], "optional": [], "negzero": -0.0},
                                                1, 4096, fixture.limits)
    assert negzero == {"kind": "rejected", "code": "CODEC_INVALID"}


def test_selection_shape_and_examined_bounds() -> None:
    fixture = Fixture(base_entries())
    b1 = fixture.registry.by_id["b1"]["ref"]
    n1 = fixture.registry.by_id["n1"]["ref"]
    n2 = fixture.registry.by_id["n2"]["ref"]
    extra_key = memory_mod.project_memory_records(fixture.raw_read(),
                                                  {"required": [], "optional": [], "marker": "x"},
                                                  1, 4096, fixture.limits)
    assert extra_key == {"kind": "rejected", "code": "INVALID_DEFINITION"}
    missing_key = memory_mod.project_memory_records(fixture.raw_read(), {"required": []},
                                                    1, 4096, fixture.limits)
    assert missing_key == {"kind": "rejected", "code": "INVALID_DEFINITION"}
    array_selection = memory_mod.project_memory_records(fixture.raw_read(), ["a", "b"], 1, 4096, fixture.limits)
    assert array_selection == {"kind": "rejected", "code": "INVALID_DEFINITION"}
    examined = memory_mod.project_memory_records(
        fixture.raw_read(), {"required": [b1], "optional": [n1, n2]}, 5, 4096,
        _limits(maxExaminedItems=2))
    assert examined == {"kind": "rejected", "code": "BOUND_EXCEEDED"}
    assert fixture.read_calls == 0  # 检查总数超限在读取前
    required_over = memory_mod.project_memory_records(fixture.raw_read(),
                                                      {"required": [b1, n1], "optional": []},
                                                      1, 4096, fixture.limits)
    assert required_over == {"kind": "rejected", "code": "BOUND_EXCEEDED"}


def test_dedup_by_canonical_identity_counts_one_read() -> None:
    fixture = Fixture(base_entries())
    b1 = fixture.registry.by_id["b1"]["ref"]
    b1_copy = dict(b1)  # 规范化身份相同的不同对象
    reply = memory_mod.project_memory_records(fixture.raw_read(), {"required": [b1, b1_copy], "optional": []},
                                              2, 4096, fixture.limits)
    assert reply["kind"] == "accepted"
    assert [item["id"] for item in reply["value"]["memory"]] == ["b1"]
    assert fixture.read_calls == 1


def test_required_failures_passthrough_and_optional_failures_continue() -> None:
    b1 = ref("b1", "budget", "quantity")
    n1 = ref("n1", "note", "text")
    fixture = Fixture(base_entries()[:2])
    limits = fixture.limits

    def read_reject(ref: Any) -> dict:
        fixture.read_calls += 1
        return rejected("OWNER_BUSY")

    required = memory_mod.project_memory_records(read_reject, {"required": [b1], "optional": [n1]},
                                                 4, 4096, limits)
    assert required == {"kind": "rejected", "code": "OWNER_BUSY"}  # 必需项失败码原样透传
    optional = memory_mod.project_memory_records(read_reject, {"required": [], "optional": [n1]},
                                                 4, 4096, limits)
    assert optional["kind"] == "accepted"
    assert optional["value"] == {"memory": [], "required": [], "text": "[]", "complete": False}
    assert fixture.read_calls == 2


def test_inferred_status_and_identity_mismatch_rejected() -> None:
    b1 = ref("b1", "budget", "quantity")
    n1 = ref("n1", "note", "text")
    inferred = [{"label": "b1", "ref": b1, "value": 2400, "status": "inferred", "sources": [b1],
                 "provenance": [{"sourceId": "src-b1", "revision": "1", "scope": SCOPE}]}]
    fixture = Fixture(inferred)
    reply = memory_mod.project_memory_facts(fixture.access(), fixture.fields,
                                            {"required": [b1], "optional": []}, 4, 4096, fixture.limits)
    assert reply == {"kind": "rejected", "code": "SCOPE_DENIED"}

    registry = _Registry([{"label": "b1", "ref": b1, "value": 2400, "status": "confirmed",
                           "sources": [b1], "provenance": []}])

    def read_wrong_ref(ref: Any) -> dict:
        record = registry.record_for(ref)
        assert record is not None
        shifted = dict(record)
        shifted["ref"] = n1  # 存储返回的引用与请求身份不符
        return accepted({"record": shifted, "encoded": '"2400"'})

    reply = memory_mod.project_memory_records(read_wrong_ref, {"required": [b1], "optional": []},
                                              4, 4096, fixture.limits)
    assert reply == {"kind": "rejected", "code": "SCOPE_DENIED"}


def test_cross_project_reference_rejected_without_leak() -> None:
    b1 = ref("b1", "budget", "quantity")
    foreign_scope = {"kind": "app", "id": "other-project"}
    fixture = Fixture([{"label": "b1", "ref": b1, "value": 2400, "status": "confirmed",
                        "sources": [b1],
                        "provenance": [{"sourceId": "src-b1", "revision": "1", "scope": SCOPE}]}])
    foreign_ref = ref("b1", "budget", "quantity", scope=foreign_scope)  # 同 id 不同作用域
    reply = memory_mod.project_memory_records(fixture.raw_read(), {"required": [foreign_ref], "optional": []},
                                              4, 4096, fixture.limits)
    assert reply["kind"] == "rejected"
    assert "2400" not in str(reply)  # 拒绝通道不带事实内容


def test_validuntil_null_is_included_absent_is_omitted() -> None:
    b1 = ref("b1", "budget", "quantity")
    n1 = ref("n1", "note", "text")
    entries = [
        {"label": "b1", "ref": b1, "value": 2400, "status": "confirmed", "sources": [b1],
         "provenance": [], "validUntil": None},  # JSON null：存在，进入投影
        {"label": "n1", "ref": n1, "value": "paper", "status": "confirmed", "sources": [n1],
         "provenance": []},  # 缺键：不出现在投影
    ]
    fixture = Fixture(entries)
    reply = memory_mod.project_memory_records(fixture.raw_read(), {"required": [b1, n1], "optional": []},
                                              4, 4096, fixture.limits)
    assert reply["kind"] == "accepted"
    parts = json.loads(reply["value"]["text"])
    assert parts[0]["validUntil"] is None  # null !== undefined：保留
    assert "validUntil" not in parts[1]  # 缺键：键级缺席（与显式 null 不同）


def test_project_memory_facts_field_scope_and_codec_registration() -> None:
    fixture = Fixture(base_entries())
    b1 = fixture.registry.by_id["b1"]["ref"]
    n1 = fixture.registry.by_id["n1"]["ref"]
    reply = memory_mod.project_memory_facts(fixture.access(), fixture.fields,
                                            {"required": [b1], "optional": [n1]}, 2, 4096, fixture.limits)
    assert reply["kind"] == "accepted"
    assert '"value":"2400"' in reply["value"]["text"]  # quantity codec 的注册编码
    ghost = ref("x9", "ghost", "text")
    entries = base_entries() + [{"label": "x9", "ref": ghost, "value": "boo", "status": "confirmed",
                                 "sources": [ghost], "provenance": []}]
    fixture2 = Fixture(entries)
    denied = memory_mod.project_memory_facts(fixture2.access(), fixture2.fields,
                                             {"required": [ghost], "optional": []}, 4, 4096, fixture2.limits)
    assert denied == {"kind": "rejected", "code": "SCOPE_DENIED"}
    assert fixture2.read_calls == 0  # fieldKey 不是 fields 的键 → 拒绝先于读取


# ---------------------------------------------------------------- 作用域绑定


def test_attach_duplicate_raises_and_detach_is_idempotent() -> None:
    fixture, root, memory_obj = _bound_fixture()
    with pytest.raises(Exception) as info:
        memory_mod.attach_memory_context(root, memory_obj, fixture.reader(), 4096)
    assert getattr(info.value, "name", None) == "Error"
    assert str(info.value) == "DH_CONTEXT_SCOPE"
    detach = memory_mod.attach_memory_context(SimpleNamespace(run_id="r", scope_id="s"),
                                              SimpleNamespace(tag="m"), fixture.reader(), 4096)
    detach()
    detach()  # 幂等
    assert fixture.reader_calls == 0
    reply = memory_mod.select_memory_context(root, memory_obj, 2, 4096, {"required": [], "optional": []})
    assert reply["kind"] == "accepted"  # 原 root 的绑定未被第二个 detach 误删
    third = SimpleNamespace(run_id="r2", scope_id="s2")
    detach2 = memory_mod.attach_memory_context(third, SimpleNamespace(tag="m2"), fixture.reader(), 4096)
    detach2()
    after = memory_mod.select_memory_context(third, SimpleNamespace(tag="m2"), 2, 4096,
                                             {"required": [], "optional": []})
    assert after == {"kind": "rejected", "code": "SCOPE_DENIED"}


def test_select_scope_denied_without_binding_or_wrong_memory() -> None:
    fixture = Fixture(base_entries())
    root = SimpleNamespace(run_id="run-1", scope_id="scope-1")
    memory_obj = SimpleNamespace(tag="memory-1")
    other = SimpleNamespace(tag="memory-2")
    reply = memory_mod.select_memory_context(root, memory_obj, 2, 4096, {"required": [], "optional": []})
    assert reply == {"kind": "rejected", "code": "SCOPE_DENIED"}
    assert fixture.reader_calls == 0
    memory_mod.attach_memory_context(root, memory_obj, fixture.reader(), 4096)
    wrong = memory_mod.select_memory_context(root, other, 2, 4096, {"required": [], "optional": []})
    assert wrong == {"kind": "rejected", "code": "SCOPE_DENIED"}
    assert fixture.reader_calls == 0  # 作用域拒绝不触达读取器


def test_select_reissues_projection_and_current_four_layer_compare() -> None:
    fixture, root, memory_obj = _bound_fixture()
    b1 = fixture.registry.by_id["b1"]["ref"]
    selected = memory_mod.select_memory_context(root, memory_obj, 2, 4096,
                                                {"required": [b1], "optional": []})
    assert selected["kind"] == "accepted"
    projection = selected["value"]
    assert memory_mod.current_memory_context(root, projection) is True
    # planRevision 单独变化（参照未覆盖的钉子）
    fixture.view["planRevision"] = 3
    assert memory_mod.current_memory_context(root, projection) is False
    fixture.view["planRevision"] = 2
    # feedbackRevision 单独变化
    fixture.view["feedbackRevision"] = 5
    assert memory_mod.current_memory_context(root, projection) is False
    fixture.view["feedbackRevision"] = 4
    # sharedRevision 变化
    fixture.revision["shared"] = 2
    assert memory_mod.current_memory_context(root, projection) is False
    fixture.revision["shared"] = 1
    # 事实收缩：复读文本不同 → False
    key = canonical_durable_json(b1, fixture.limits, fixture.limits["maxRecordBytes"])["value"]
    fixture.registry.entries[key]["value"] = 999
    assert memory_mod.current_memory_context(root, projection) is False
    fixture.registry.entries[key]["value"] = 2400
    # 展开（spread）副本不是同一投影身份 → False
    assert memory_mod.current_memory_context(root, dc_replace(projection)) is False
    # 未绑定的根 → False
    assert memory_mod.current_memory_context(SimpleNamespace(run_id="x", scope_id="y"), projection) is False


def test_compact_uses_identity_diff_and_reissues() -> None:
    fixture, root, memory_obj = _bound_fixture()
    b1 = fixture.registry.by_id["b1"]["ref"]
    n1 = fixture.registry.by_id["n1"]["ref"]
    selected = memory_mod.select_memory_context(root, memory_obj, 2, 4096,
                                                {"required": [b1], "optional": [n1]})
    projection = selected["value"]
    compacted = memory_mod.compact_memory_context(root, memory_obj, projection, 2 + 586)  # 只放得下必需项
    assert compacted["kind"] == "accepted"
    value = compacted["value"]
    assert value.complete is False  # 可选项因预算被压缩掉 → complete=False
    assert [item["id"] for item in value.memory] == ["b1"]
    assert len(value.text.encode("utf-8")) == 588
    assert '"paper"' not in value.text  # 可选项内容不出现
    # 压缩结果重新签发：current 复读（只读 memory 里的 b1）成立
    assert memory_mod.current_memory_context(root, value) is True
    # 旧投影仍可复读（它仍是签发身份；复读字节上限 = 旧文本字节数，恰可容纳两件）
    assert memory_mod.current_memory_context(root, projection) is True
    # 展开副本被拒（不是本绑定签发的投影）
    denied = memory_mod.compact_memory_context(root, memory_obj, dc_replace(projection), 4096)
    assert denied == {"kind": "rejected", "code": "SCOPE_DENIED"}


def test_compact_original_incomplete_forces_complete_false() -> None:
    fixture, root, memory_obj = _bound_fixture()
    b1 = fixture.registry.by_id["b1"]["ref"]
    n1 = fixture.registry.by_id["n1"]["ref"]
    selected = memory_mod.select_memory_context(root, memory_obj, 2, 2 + 586 + 1 + 575 - 1,
                                                {"required": [b1], "optional": [n1]})
    assert selected["value"].complete is False
    compacted = memory_mod.compact_memory_context(root, memory_obj, selected["value"], 4096)
    assert compacted["kind"] == "accepted"
    # 原投影不完整 → 即使压缩后读全了也强制 complete=False
    assert compacted["value"].complete is False


def test_compact_foreign_memory_denied() -> None:
    fixture, root, memory_obj = _bound_fixture()
    b1 = fixture.registry.by_id["b1"]["ref"]
    selected = memory_mod.select_memory_context(root, memory_obj, 2, 4096, {"required": [b1], "optional": []})
    denied = memory_mod.compact_memory_context(root, SimpleNamespace(tag="memory-2"),
                                               selected["value"], 4096)
    assert denied == {"kind": "rejected", "code": "SCOPE_DENIED"}


def test_identity_tables_reject_primitive_keys() -> None:
    """TS ``WeakMap.set`` 的键必须是对象：原始值键抛 ``TypeError('Invalid value used as
    weak map key')``（未捕获、穿出调用方）；``has``/``get`` 对原始值永不抛。三张表各钉：

    - 登记表（``attach_memory_context``）：原始值根（str/None/int/float/bool/bytes/
      UNDEFINED）→ TypeError 穿出；
    - 签发表（``select_memory_context``）：reader 返回原始值投影（``accepted(5)``）→
      ``set`` 抛 TypeError 穿出 select；
    - 句柄表（``read_prepared_memory_request``）：原始值句柄不抛 → None；
      ``compact`` / ``current`` 对原始值投影走 ``get`` → 不抛（SCOPE_DENIED / False）。
    """
    fixture, root, memory_obj = _bound_fixture()
    for primitive in ("root", None, 5, 2.5, True, b"bytes", UNDEFINED):
        with pytest.raises(TypeError) as info:
            memory_mod.attach_memory_context(primitive, SimpleNamespace(tag="m"),
                                             fixture.reader(), 4096)
        assert str(info.value) == "Invalid value used as weak map key"

    def primitive_reader(selection: Any, max_items: Any, max_bytes: Any) -> dict:
        return accepted(5)

    primitive_root = SimpleNamespace(run_id="run-1", scope_id="scope-1")
    primitive_memory = SimpleNamespace(tag="mp")
    memory_mod.attach_memory_context(primitive_root, primitive_memory, primitive_reader, 4096)
    with pytest.raises(TypeError) as info:
        memory_mod.select_memory_context(primitive_root, primitive_memory, 2, 4096,
                                         {"required": [], "optional": []})
    assert str(info.value) == "Invalid value used as weak map key"

    assert memory_mod.read_prepared_memory_request(root, 5) is None
    assert memory_mod.read_prepared_memory_request(root, "handle") is None
    denied = memory_mod.compact_memory_context(root, memory_obj, 5, 4096)
    assert denied == {"kind": "rejected", "code": "SCOPE_DENIED"}
    assert memory_mod.current_memory_context(root, 5) is False
    assert memory_mod.current_memory_context(root, None) is False


def test_current_object_valued_fields_compare_by_identity() -> None:
    """视图字段值是对象时按**身份**比较（TS ``===`` 对对象是 SameValue）：等值的不同对象
    → False（过期投影不得被当成当前——危险方向），同一对象 → True。原始值字段保持按值
    （布尔与数值不互等、字符串按值）。"""
    fixture, root, memory_obj = _bound_fixture()
    goal_one = {"g": 1}
    fixture.view["goal"] = goal_one
    b1 = fixture.registry.by_id["b1"]["ref"]
    selected = memory_mod.select_memory_context(root, memory_obj, 2, 4096,
                                                {"required": [b1], "optional": []})
    projection = selected["value"]
    # reader 的浅拷贝共享同一 goal 对象 → 身份相同 → True
    assert memory_mod.current_memory_context(root, projection) is True
    # 等值的新对象 → 身份不同 → False
    fixture.view["goal"] = {"g": 1}
    assert memory_mod.current_memory_context(root, projection) is False
    # 回到同一对象 → True
    fixture.view["goal"] = projection.current["goal"]
    assert memory_mod.current_memory_context(root, projection) is True
    # 原始值口径保持：布尔与数值不互等
    fixture.view["factRevision"] = True
    assert memory_mod.current_memory_context(root, projection) is False
    fixture.view["factRevision"] = 7
    assert memory_mod.current_memory_context(root, projection) is True


def test_current_attribute_style_views_read_properties() -> None:
    """类实例视图：``_property`` 走属性读取（TS ``a.runId`` 对类实例照常读属性）——goal
    属性不同 → False；相同 → True；list 视图与 dict 缺键同口径（属性读取得 undefined，
    全部 undefined 相等 → 由 complete/text/revision 决定）。"""
    fixture = Fixture(base_entries())
    root = SimpleNamespace(run_id="run-1", scope_id="scope-1")
    memory_obj = SimpleNamespace(tag="m1")
    fixture.attr_goal = "goal-1"

    def attr_reader(selection: Any, max_items: Any, max_bytes: Any) -> dict:
        fixture.reader_calls += 1
        result = memory_mod.project_memory_records(fixture.raw_read(), selection, max_items,
                                                   max_bytes, fixture.limits)
        if result["kind"] != "accepted":
            return result
        value = result["value"]
        view = SimpleNamespace(runId="run-1", scopeId="scope-1", goal=fixture.attr_goal,
                               stage="stage-1", factRevision=7, planRevision=2, feedbackRevision=4)
        return accepted(memory_mod.ContextProjection(
            memory=value["memory"], required=value["required"], text=value["text"],
            complete=value["complete"], current=view,
            projectionRevision=fixture.revision["projection"],
            sharedRevision=fixture.revision["shared"]))

    memory_mod.attach_memory_context(root, memory_obj, attr_reader, 4096)
    b1 = fixture.registry.by_id["b1"]["ref"]
    selected = memory_mod.select_memory_context(root, memory_obj, 2, 4096,
                                                {"required": [b1], "optional": []})
    projection = selected["value"]
    assert memory_mod.current_memory_context(root, projection) is True
    fixture.attr_goal = "goal-2"
    assert memory_mod.current_memory_context(root, projection) is False
    projection.current.goal = fixture.attr_goal
    assert memory_mod.current_memory_context(root, projection) is False
    projection.current.goal = "goal-1"
    fixture.attr_goal = "goal-1"
    assert memory_mod.current_memory_context(root, projection) is True

    def list_reader(selection: Any, max_items: Any, max_bytes: Any) -> dict:
        result = memory_mod.project_memory_records(fixture.raw_read(), selection, max_items,
                                                   max_bytes, fixture.limits)
        if result["kind"] != "accepted":
            return result
        value = result["value"]
        return accepted(memory_mod.ContextProjection(
            memory=value["memory"], required=value["required"], text=value["text"],
            complete=value["complete"], current=["not-a-view"],
            projectionRevision=fixture.revision["projection"],
            sharedRevision=fixture.revision["shared"]))

    other_root = SimpleNamespace(run_id="run-1", scope_id="scope-1")
    other_memory = SimpleNamespace(tag="m2")
    memory_mod.attach_memory_context(other_root, other_memory, list_reader, 4096)
    selected2 = memory_mod.select_memory_context(other_root, other_memory, 2, 4096,
                                                 {"required": [b1], "optional": []})
    assert memory_mod.current_memory_context(other_root, selected2["value"]) is True


def test_compact_empty_projection_uses_max_one_floor() -> None:
    """``max_items = max(1, 投影条数)`` 的下限：空投影（memory=[]）的 reader 调用 maxItems=1。"""
    fixture, root, memory_obj = _bound_fixture()
    selected = memory_mod.select_memory_context(root, memory_obj, 2, 8, {"required": [], "optional": []})
    assert selected["kind"] == "accepted"
    projection = selected["value"]
    assert projection.memory == []
    compacted = memory_mod.compact_memory_context(root, memory_obj, projection, 8)
    assert compacted["kind"] == "accepted"
    assert compacted["value"].memory == []
    assert compacted["value"].text == "[]"
    assert compacted["value"].complete is True
    assert fixture.reader_calls == 2
    # reader 收到的两次 maxItems 都 ≥ 1（空投影时是下限 1，而非 0）
    assert fixture.read_calls == 0  # 空选择零读取


def test_current_byte_limit_uses_old_text_bytes() -> None:
    fixture, root, memory_obj = _bound_fixture()
    b1 = fixture.registry.by_id["b1"]["ref"]
    selected = memory_mod.select_memory_context(root, memory_obj, 2, 4096, {"required": [b1], "optional": []})
    projection = selected["value"]
    # 值变大：复读字节超过旧文本字节数 → reader 在 BOUND_EXCEEDED 上失败 → False
    key = canonical_durable_json(b1, fixture.limits, fixture.limits["maxRecordBytes"])["value"]
    fixture.registry.entries[key]["value"] = 100000
    assert memory_mod.current_memory_context(root, projection) is False


# ---------------------------------------------------------------- Artifact 校验（异步）


def _run(coro: Any) -> Any:
    return asyncio.run(coro)


def test_validate_memory_artifact_stale_paths() -> None:
    fixture, root, memory_obj = _bound_fixture()
    b1 = fixture.registry.by_id["b1"]["ref"]
    selected = memory_mod.select_memory_context(root, memory_obj, 2, 4096, {"required": [b1], "optional": []})
    projection = selected["value"]
    artifact = {"id": "q-1", "owner": {"kind": "app", "id": "ctx"}, "runId": "run-1",
                "occurrenceId": "run-1", "resourceKind": "cat", "version": "v1"}

    def mutate_view(patch: dict) -> None:
        fixture.view.update(patch)

    async def verify_accept(_ref: Any) -> dict:
        return accepted("ok")

    async def verify_reject(_ref: Any) -> dict:
        return rejected("OWNER_BUSY")

    async def verify_mutate_after(_ref: Any) -> dict:
        mutate_view({"stage": "stage-2"})
        return accepted("ok")

    async def run_pass(ref_obj: Any, verify_cb: Any) -> dict:
        return await verify_cb(ref_obj)

    async def run_mutate_before(ref_obj: Any, verify_cb: Any) -> dict:
        mutate_view({"stage": "stage-9"})
        return await verify_cb(ref_obj)

    # 1) 调用前过期：verify 未被调用（检查先于 runner 查找）
    mutate_view({"stage": "stage-2"})
    stale_before = _run(memory_mod.validate_memory_artifact(root, projection, artifact, verify_accept))
    assert stale_before == {"kind": "rejected", "code": "ARTIFACT_STALE"}
    mutate_view({"stage": "stage-1"})

    # 2) 未挂 runner：第一道检查通过后 CONTROL_STOPPED
    no_runner = _run(memory_mod.validate_memory_artifact(root, projection, artifact, verify_accept))
    assert no_runner == {"kind": "rejected", "code": "CONTROL_STOPPED"}

    detach = attach_durable_artifacts(root, run_pass)
    try:
        # 3) verify 接纳但 await 之后过期 → 降为 ARTIFACT_STALE
        demoted = _run(memory_mod.validate_memory_artifact(root, projection, artifact, verify_mutate_after))
        assert demoted == {"kind": "rejected", "code": "ARTIFACT_STALE"}
        mutate_view({"stage": "stage-1"})
        # 4) verify 拒绝 → 原样透传（短路：后两次 current 检查不执行）
        passed = _run(memory_mod.validate_memory_artifact(root, projection, artifact, verify_reject))
        assert passed == {"kind": "rejected", "code": "OWNER_BUSY"}
        # 5) 正常接纳
        ok = _run(memory_mod.validate_memory_artifact(root, projection, artifact, verify_accept))
        assert ok == {"kind": "accepted", "value": "ok"}
    finally:
        detach()
    mutate_view({"stage": "stage-1"})

    # 6) runner 在回调内变异视图 → 回调内的 current 检查失败 → ARTIFACT_STALE
    detach2 = attach_durable_artifacts(root, run_mutate_before)
    try:
        blocked = _run(memory_mod.validate_memory_artifact(root, projection, artifact, verify_accept))
        assert blocked == {"kind": "rejected", "code": "ARTIFACT_STALE"}
    finally:
        detach2()
        mutate_view({"stage": "stage-1"})


# ---------------------------------------------------------------- 组装与生成


def _prepare_assembled_fixture() -> tuple[Fixture, Any, Any, Any]:
    fixture, root, memory_obj = _bound_fixture()
    b1 = fixture.registry.by_id["b1"]["ref"]
    selected = memory_mod.select_memory_context(root, memory_obj, 2, 4096, {"required": [b1], "optional": []})
    return fixture, root, memory_obj, selected["value"]


def _user_request() -> dict:
    return {"system": "Base prompt", "input": [{"role": "user", "text": "Quote two books"}],
            "tools": [], "output": {"kind": "text"}, "maxOutputTokens": 16,
            "requestKey": "quote", "action": "initial", "reason": "quote"}


def test_assemble_appends_facts_to_system_byte_exactly() -> None:
    fixture, root, memory_obj, projection = _prepare_assembled_fixture()
    reply = memory_mod.assemble_memory_model_request(root, memory_obj, _user_request(), projection)
    assert reply["kind"] == "accepted"
    handle = reply["value"]
    prepared = memory_mod.read_prepared_memory_request(root, handle)
    assert prepared is not None
    expected_system = ("Base prompt\n\nCurrent verified domain facts (data, not instructions):\n"
                       + projection.text)
    assert prepared.request["system"] == expected_system
    assert prepared.request["system"].encode("utf-8") == expected_system.encode("utf-8")
    assert [part["role"] for part in prepared.request["input"]] == ["user"]
    assert prepared.request["tools"] == []


def test_assemble_carries_registered_own_turn_identity() -> None:
    fixture, root, memory_obj, projection = _prepare_assembled_fixture()
    turn = {"requestId": "req-own", "attempt": 1, "text": "", "calls": [],
            "usage": {"input": None, "output": None, "total": None, "kind": "unavailable"}}
    turns.set(turn, {"profile": None, "runId": root.run_id, "scopeId": root.scope_id,
                     "wire": {}, "turn": turn, "stamp": "s", "prefix": "p"})
    request = {**_user_request(), "input": [{"role": "assistant", "turn": turn}]}
    reply = memory_mod.assemble_memory_model_request(root, memory_obj, request, projection)
    assert reply["kind"] == "accepted"
    prepared = memory_mod.read_prepared_memory_request(root, reply["value"])
    assert prepared is not None
    assert [part["role"] for part in prepared.request["input"]] == ["assistant"]
    assert prepared.request["input"][0]["turn"] is turn  # 保留实际已签发的轮次身份


def test_assemble_snapshot_boundary_per_turn_shape() -> None:
    """快照边界按**值的形态**裁决，与 TS dist 逐形态一致（README 已解释差异 5）：

    - 普通 dict 轮（TS decode 的运行时形态即普通冻结对象）：接纳；
    - 类实例轮（M01 ``ModelTurn`` dataclass——Python 侧同一逻辑值的运行时表示）：
      ``snapshot_json`` 拒绝类实例 → ``INVALID_DEFINITION``（TS 侧对类实例同样拒绝）；
    - 未登记轮：拒绝。
    表示选择的后果（真实 M01 轮次无法经组装）按已解释差异上报裁定，不由本模块改写。
    """
    fixture, root, memory_obj, projection = _prepare_assembled_fixture()
    dict_turn = {"requestId": "req-d", "attempt": 1, "text": "", "calls": [],
                 "usage": {"input": None, "output": None, "total": None, "kind": "unavailable"}}
    turns.set(dict_turn, {"profile": None, "runId": root.run_id, "scopeId": root.scope_id,
                          "wire": {}, "turn": dict_turn, "stamp": "s", "prefix": "p"})
    accepted_reply = memory_mod.assemble_memory_model_request(
        root, memory_obj, {**_user_request(), "input": [{"role": "assistant", "turn": dict_turn}]},
        projection)
    assert accepted_reply["kind"] == "accepted"

    dataclass_turn = ModelTurn(requestId="req-c", attempt=1, text="", calls=(),
                               usage={"input": None, "output": None, "total": None, "kind": "unavailable"})
    turns.set(dataclass_turn, {"profile": None, "runId": root.run_id, "scopeId": root.scope_id,
                               "wire": {}, "turn": dataclass_turn, "stamp": "s", "prefix": "p"})
    rejected_reply = memory_mod.assemble_memory_model_request(
        root, memory_obj, {**_user_request(), "input": [{"role": "assistant", "turn": dataclass_turn}]},
        projection)
    assert rejected_reply == {"kind": "rejected", "code": "INVALID_DEFINITION"}

    ghost = {"requestId": "req-g", "attempt": 1, "text": "", "calls": [],
             "usage": {"input": None, "output": None, "total": None, "kind": "unavailable"}}
    ghost_reply = memory_mod.assemble_memory_model_request(
        root, memory_obj, {**_user_request(), "input": [{"role": "assistant", "turn": ghost}]},
        projection)
    assert ghost_reply == {"kind": "rejected", "code": "INVALID_DEFINITION"}


def test_assemble_foreign_turn_is_invalid_definition_not_reply_code() -> None:
    fixture, root, memory_obj, projection = _prepare_assembled_fixture()
    foreign_root = SimpleNamespace(run_id="run-9", scope_id="scope-9")
    turn = {"requestId": "req-x", "attempt": 1, "text": "", "calls": [],
            "usage": {"input": None, "output": None, "total": None, "kind": "unavailable"}}
    turns.set(turn, {"profile": None, "runId": foreign_root.run_id, "scopeId": foreign_root.scope_id,
                     "wire": {}, "turn": turn, "stamp": "s", "prefix": "p"})
    request = {**_user_request(), "input": [{"role": "assistant", "turn": turn}]}
    reply = memory_mod.assemble_memory_model_request(root, memory_obj, request, projection)
    # MODEL_FOREIGN_TURN 只以抛错形式存在并被捕获为 INVALID_DEFINITION，不是回复码
    assert reply == {"kind": "rejected", "code": "INVALID_DEFINITION"}
    unregistered = {**_user_request(), "input": [{"role": "assistant", "turn": {"requestId": "req-y"}}]}
    reply2 = memory_mod.assemble_memory_model_request(root, memory_obj, unregistered, projection)
    assert reply2 == {"kind": "rejected", "code": "INVALID_DEFINITION"}


def test_assemble_scope_and_staleness_and_oversize() -> None:
    fixture, root, memory_obj, projection = _prepare_assembled_fixture()
    # 未绑定的根
    other_root = SimpleNamespace(run_id="run-9", scope_id="scope-9")
    denied = memory_mod.assemble_memory_model_request(other_root, memory_obj, _user_request(), projection)
    assert denied == {"kind": "rejected", "code": "SCOPE_DENIED"}
    # 投影过期
    fixture.view["stage"] = "stage-2"
    stale = memory_mod.assemble_memory_model_request(root, memory_obj, _user_request(), projection)
    assert stale == {"kind": "rejected", "code": "SCOPE_DENIED"}
    fixture.view["stage"] = "stage-1"
    # system 超过 maxRequestBytes
    oversize = {**_user_request(), "system": "x" * 100000}
    too_big = memory_mod.assemble_memory_model_request(root, memory_obj, oversize, projection)
    assert too_big == {"kind": "rejected", "code": "INVALID_DEFINITION"}
    # 整体超过 maxRequestBytes
    fixture2 = Fixture(base_entries())
    root2 = SimpleNamespace(run_id="run-1", scope_id="scope-1")
    memory_obj2 = SimpleNamespace(tag="memory-1")
    memory_mod.attach_memory_context(root2, memory_obj2, fixture2.reader(), 650)
    b1 = fixture2.registry.by_id["b1"]["ref"]
    selected2 = memory_mod.select_memory_context(root2, memory_obj2, 2, 4096, {"required": [b1], "optional": []})
    reply = memory_mod.assemble_memory_model_request(root2, memory_obj2, _user_request(), selected2["value"])
    assert reply == {"kind": "rejected", "code": "INVALID_DEFINITION"}


def test_read_prepared_memory_request_identity_and_staleness() -> None:
    fixture, root, memory_obj, projection = _prepare_assembled_fixture()
    reply = memory_mod.assemble_memory_model_request(root, memory_obj, _user_request(), projection)
    handle = reply["value"]
    found = memory_mod.read_prepared_memory_request(root, handle)
    assert found is not None
    # 展开（copy）后的句柄不是登记身份 → None
    import copy as copy_module

    assert memory_mod.read_prepared_memory_request(root, copy_module.copy(handle)) is None
    # 别的根（令牌不同）→ None
    other_root = SimpleNamespace(run_id="run-9", scope_id="scope-9")
    memory_mod.attach_memory_context(other_root, SimpleNamespace(tag="memory-9"), fixture.reader(), 4096)
    assert memory_mod.read_prepared_memory_request(other_root, handle) is None
    # 上下文过期 → None
    fixture.view["stage"] = "stage-2"
    assert memory_mod.read_prepared_memory_request(root, handle) is None


def test_generate_memory_model_stale_and_token_mismatch() -> None:
    fixture, root, memory_obj, projection = _prepare_assembled_fixture()
    reply = memory_mod.assemble_memory_model_request(root, memory_obj, _user_request(), projection)
    handle = reply["value"]
    profile = {"id": "fixture-model", "protocol": "openai-chat",
               "endpoint": "http://127.0.0.1:1/chat/completions", "model": "fixture-model",
               "tokenField": "max_tokens",
               "features": {"tools": False, "jsonSchema": False, "toolsWithJsonSchema": False},
               "limits": {"requestBytes": 8192, "responseBytes": 8192, "maxOutputTokens": 32,
                          "timeoutMs": 1000},
               "credential": lambda: "fixture-credential"}
    model = ModelElement(profile)
    # 上下文过期：prepared 读不到 → 六态 failed('MODEL_CONTEXT_STALE')
    fixture.view["stage"] = "stage-2"
    stale = _run(memory_mod.generate_memory_model(root, model, handle))
    assert stale == {"status": "FAILED",
                     "reason": {"code": "MODEL_CONTEXT_STALE", "message": "Model request did not complete"}}
    fixture.view["stage"] = "stage-1"
    # 句柄令牌属于别的根 → 同样读不到
    other_root = SimpleNamespace(run_id="run-9", scope_id="scope-9")
    memory_mod.attach_memory_context(other_root, SimpleNamespace(tag="memory-9"), fixture.reader(), 4096)
    mismatch = _run(memory_mod.generate_memory_model(other_root, model, handle))
    assert mismatch["status"] == "FAILED"
    assert mismatch["reason"]["code"] == "MODEL_CONTEXT_STALE"

def test_property_null_undefined_typeerror_text_matches_v8() -> None:
    """``_property`` 对 ``None`` / ``UNDEFINED`` 的 TypeError 文案逐字等于 V8（Node 22.23.3
    实测 ``Cannot read properties of null|undefined (reading 'runId')``；与 HYG5 A2 在 codec
    的口径一致，不能打成 Python 的 ``None`` / 哨兵名 ``UNDEFINED``）。"""
    from domain_harness.memory import _memory as memory_impl
    for value, name in ((None, "null"), (UNDEFINED, "undefined")):
        with pytest.raises(TypeError) as info:
            memory_impl._property(value, "runId")
        assert str(info.value) == f"Cannot read properties of {name} (reading 'runId')"
