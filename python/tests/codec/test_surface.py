"""D01 公开面核对：API.tsv 49 项声明精确（1 类 + 2 函数 + 46 类型）、静态成员、根公开面不受子模块导入影响。"""
from __future__ import annotations

import inspect
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from dh_oracle import inventory as oracle_inventory

import domain_harness
import domain_harness.codec as codec_mod

REPO_ROOT = Path(__file__).resolve().parents[3]
API_TSV_PATH = REPO_ROOT / "docs" / "implementation" / "python" / "0.1.0" / "API.tsv"
INVENTORY_PATH = REPO_ROOT / "python" / "validation" / "oracle" / "reference" / "inventory.json"
TS_SRC_DIR = REPO_ROOT / "packages" / "domain-harness" / "src"
PYTHON_EXE = sys.executable

EXPECTED_VALUES = {"DurableRebindManifest", "defaultDurableStoreLimits", "validateArtifactReference"}
EXPECTED_STATIC_MEMBERS = {"DurableRebindManifest": {"definitionDigest", "declare"}}
SYNCHRONOUS_FUNCTIONS = {"default_durable_store_limits"}
#: TS 判别联合收敛为单一 TypedDict 后，Python 侧多出来的 NotRequired 字段
#: （inventory 只列 TS 合同字段；本模块合同字段集合与 inventory 一致，无额外收敛键）。
EXPECTED_EXTRA_TYPEDDICT_FIELDS: dict[str, set[str]] = {}


def _to_snake(name: str) -> str:
    s1 = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1).lower()


def _d01_rows() -> list[dict[str, str]]:
    return [r for r in oracle_inventory.load_api_tsv(str(API_TSV_PATH)) if r["task"] == "D01"]


def test_d01_api_tsv_has_exact_49_declarations() -> None:
    rows = _d01_rows()
    assert len(rows) == 49
    values = [r for r in rows if r["kind"] != "type"]
    assert {r["ts"] for r in values} == EXPECTED_VALUES
    assert {r["python"] for r in values} == {
        "DurableRebindManifest", "default_durable_store_limits", "validate_artifact_reference"}
    for row in rows:
        assert row["python"] == (_to_snake(row["ts"])
                                 if row["kind"] == "function" else row["ts"]), row


def _ts_member_name(class_name: str, member: str) -> str:
    """静态成员的 Python 名：类名保持，方法名蛇形（TS ``definitionDigest`` → ``definition_digest``）。"""
    return _to_snake(member)


def test_d01_module_all_is_exactly_the_declarations() -> None:
    rows = _d01_rows()
    assert set(codec_mod.__all__) == {r["python"] for r in rows}
    assert len(codec_mod.__all__) == 49


@pytest.mark.parametrize("row", _d01_rows(), ids=lambda r: r["ts"])
def test_d01_declared_surface_importable_and_declared(row: dict[str, str]) -> None:
    inv = oracle_inventory.load_inventory(str(INVENTORY_PATH))
    export = inv.by_name()[row["ts"]]
    assert export["form"] == row["kind"]
    assert oracle_inventory.verify_source_line(TS_SRC_DIR, row, export) is True

    obj = getattr(codec_mod, row["python"], None)
    assert obj is not None, f"{row['python']} missing from domain_harness.codec"
    namespace: dict[str, Any] = {}
    exec(f"from domain_harness.codec import {row['python']} as imported", namespace)
    assert namespace["imported"] is obj
    assert row["python"] in codec_mod.__all__

    if row["kind"] == "function":
        assert callable(obj), f"{row['python']} must be callable"
        # TS validateArtifactReference 返回 Promise（durable-artifact.ts:27-29）；defaultDurableStoreLimits 同步。
        if row["ts"] == "validateArtifactReference":
            assert inspect.iscoroutinefunction(obj), "validate_artifact_reference must be async (TS Promise)"
        else:
            assert not inspect.iscoroutinefunction(obj), f"{row['python']} must stay synchronous"
    elif row["kind"] == "class":
        assert inspect.isclass(obj)
        members = {m["name"] for m in export["members"] if m["scope"] == "static"}
        assert members == EXPECTED_STATIC_MEMBERS[row["ts"]]
        for member in members:
            python_member = _ts_member_name(row["ts"], member)
            assert callable(getattr(obj, python_member, None)), f"{row['ts']}.{member} missing"
        # 构造函数私有：外部 token 直接构造必须抛错（durable-codec.ts:306-308）。
        with pytest.raises(Exception):
            obj(object())


def _protocol_members(cls: Any) -> set[str]:
    """Protocol 类的成员集合（数据成员在 ``__annotations__``，方法在类属性）。"""
    return set(getattr(cls, "__annotations__", {})) | {
        name for name, value in vars(cls).items()
        if callable(value) or isinstance(value, (staticmethod, classmethod))
    }


def test_protocol_and_typeddict_shapes() -> None:
    """DurableValueCodec / TrustedHostPolicy 等 Protocol 有 TS 合同成员；DurableStoreLimits 29 键必填。"""
    from typing import get_args, get_type_hints

    from domain_harness.codec import DurableErrorCode, DurableStoreLimits

    inv = oracle_inventory.load_inventory(str(INVENTORY_PATH))
    by_name = inv.by_name()
    for ts_name in ("DurableValueCodec", "DurableDeclarationRegistry",
                    "TrustedHostPolicy", "OperationAdapter", "WaitSource", "MemoryField"):
        members = {m["name"] for m in by_name[ts_name]["members"]}
        cls = getattr(codec_mod, ts_name)
        actual = _protocol_members(cls)
        assert members <= actual, f"{ts_name} missing members {members - actual}"
    hints = get_type_hints(DurableStoreLimits)
    assert len(hints) == 29
    contract_members = {m["name"] for m in by_name["DurableStoreLimits"]["members"]}
    assert set(hints) == contract_members
    assert set(DurableStoreLimits.__required_keys__) == contract_members
    assert DurableStoreLimits.__optional_keys__ == set()
    codes = set(get_args(DurableErrorCode))
    assert len(codes) == 25
    assert codes == {
        "INVALID_DEFINITION", "PIN_MISMATCH", "CODEC_INVALID", "BOUND_EXCEEDED", "SCOPE_DENIED",
        "REVISION_CONFLICT", "OWNER_UNPROVEN", "OWNER_BUSY", "STALE_EPOCH", "CONTROL_STOPPED",
        "WAIT_MISMATCH", "WAIT_EXPIRED", "CONFLICT_ACTIVE", "STORE_UNADMITTED", "STORE_CORRUPT",
        "STORE_IO", "STORE_BUSY", "COMMIT_UNKNOWN", "RESTORE_UNPROVEN", "PROVIDER_UNKNOWN",
        "MODEL_UNKNOWN", "ARTIFACT_STALE", "CLOCK_UNPROVEN", "DEADLINE_EXPIRED", "BUDGET_EXHAUSTED",
    }


def test_typeddict_optional_fields_match_inventory() -> None:
    """带可选键的 TypedDict：TS ``?`` 成员在 Python 是 NotRequired，键集合与 inventory 一致。"""
    from typing import NotRequired, get_origin, get_type_hints

    inv = oracle_inventory.load_inventory(str(INVENTORY_PATH))
    by_name = inv.by_name()
    for row in _d01_rows():
        if row["kind"] != "type":
            continue
        obj = getattr(codec_mod, row["python"], None)
        if obj is None or not hasattr(obj, "__annotations__") or inspect.isclass(obj) \
                and not hasattr(obj, "__required_keys__"):
            continue
        hints = get_type_hints(obj, include_extras=True)
        contract = by_name[row["ts"]]["members"]
        contract_members = {m["name"] for m in contract if m["scope"] == "contract"} or {
            m["name"] for m in contract}
        extra = EXPECTED_EXTRA_TYPEDDICT_FIELDS.get(row["python"], set())
        assert set(hints) == contract_members | extra, (
            f"{row['python']} fields {set(hints)} != {contract_members | extra}")
        ts_optional = {m["name"] for m in contract if m.get("optional")} | extra
        assert set(obj.__optional_keys__) == ts_optional, (
            f"{row['python']} optional keys {obj.__optional_keys__} != {ts_optional}")
        assert set(obj.__required_keys__) == (set(hints) - ts_optional)
        for opt_key in ts_optional:
            assert get_origin(obj.__annotations__[opt_key]) is NotRequired, (
                f"{row['python']}.{opt_key} must be NotRequired")
        for req_key in set(hints) - ts_optional:
            assert get_origin(obj.__annotations__[req_key]) is not NotRequired


def test_importing_submodule_does_not_touch_root_public_surface() -> None:
    """根公开面只断言：本模块的公开名字没有被根包重导出（G01 才做根汇总）。"""
    for name in codec_mod.__all__:
        assert not hasattr(domain_harness, name), (
            f"domain_harness.{name} must not be re-exported by the root package (D01 不是根导出)"
        )


def test_import_codec_in_fresh_interpreter_binds_only_expected_attributes() -> None:
    """子解释器前后快照：导入 domain_harness.codec 在根包上只绑定**子模块对象**属性
    （不写死「当前有哪些兄弟模块」名单），且 D01 的 49 个公开名字绝不出现。"""
    public_list = json.dumps(sorted(codec_mod.__all__))
    probe = (
        "import json, sys\n"
        "import domain_harness\n"
        "before = set(dir(domain_harness))\n"
        "import domain_harness.codec\n"
        "after = set(dir(domain_harness))\n"
        "new = sorted(after - before)\n"
        "module_bound = {n: type(getattr(domain_harness, n)).__name__ for n in new}\n"
        f"public = {public_list}\n"
        "print(json.dumps({'new': new, 'module_bound': module_bound,"
        " 'public_on_root': sorted(set(after) & set(public))}, sort_keys=True))\n"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT / "python" / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run(
        [PYTHON_EXE, "-B", "-c", probe],
        capture_output=True, text=True, cwd=str(REPO_ROOT / "python" / "src"),
        env=env, check=True, timeout=60,
    )
    payload = json.loads(result.stdout.strip().splitlines()[-1])
    assert payload["public_on_root"] == [], "D01 public names must stay off the root package"
    assert "codec" in payload["new"]
    for name, kind in payload["module_bound"].items():
        assert kind == "module", f"root attribute {name} bound a {kind}, not a submodule object"


def test_internal_seams_importable_but_not_in_all() -> None:
    """内部接缝（D02/D03/D04 的依赖）以包属性可导入、不进 ``__all__``。"""
    seams = (
        "accepted", "rejected", "canonical_durable_json", "encode_durable_value",
        "decode_durable_value", "durable_digest", "resolve_durable_limits",
        "intersect_durable_limits", "canonical_policy", "policy_digest", "decode_policy",
        "snapshot_definition_pin", "definition_pin_digest", "inspect_rebind_manifest",
        "memory_only_manifest", "registered_memory_domain", "lookup_registered_memory_domain",
        "lookup_operation_adapter", "registered_operation_adapter", "registered_wait_source",
        "lookup_wait_source", "lookup_persistent_slot", "lookup_slot_by_token",
        "lookup_occurrence_declaration", "definition_manifest_digest", "describe_definition",
        "bind_durable_definition", "artifact_identity", "attach_durable_artifacts",
        "WorkflowMemoryAccess", "DURABLE_ERROR_CODES", "LIMIT_KEYS", "PIN_KEYS",
    )
    for name in seams:
        assert hasattr(codec_mod, name), f"internal seam {name} importable"
        assert name not in codec_mod.__all__
    from domain_harness.codec._artifact import _ArtifactScopeError
    from domain_harness.codec._contract import _InvalidDefinitionError

    assert _ArtifactScopeError("DH_ARTIFACT_SCOPE").name == "Error"
    assert _InvalidDefinitionError("DH_DURABLE_INVALID_DEFINITION").name == "Error"
