"""M02 公开表面核对：API.tsv 全部 5 项声明、inventory 成员/可选性、非根导出与内部接缝。

导入 ``domain_harness.typed`` 放在测试体内（模块收集期不绑定父包属性）；
根公开面前后快照用子解释器独立判定。
"""
from __future__ import annotations

import inspect
import subprocess
import sys
import typing
from pathlib import Path
from typing import get_args, get_origin, get_type_hints

import pytest
from dh_oracle import inventory as oracle_inventory

WORKTREE_ROOT = Path(__file__).resolve().parents[3]
API_TSV_ARG = "docs/implementation/python/0.1.0/API.tsv"
INVENTORY_PATH = WORKTREE_ROOT / "python" / "validation" / "oracle" / "reference" / "inventory.json"
TS_SRC_DIR = WORKTREE_ROOT / "packages" / "domain-harness" / "src"

EXPECTED_CLASS = {"TypedDecisionElement"}
EXPECTED_TYPES = {
    "TypedDecisionAdapter",
    "TypedDecisionProjection",
    "TypedDecisionRequest",
    "TypedDecisionResult",
}
EXPECTED_ALL = EXPECTED_CLASS | EXPECTED_TYPES


def _api_rows() -> list[dict[str, str]]:
    api_tsv = Path(API_TSV_ARG)
    if not api_tsv.is_file():
        api_tsv = WORKTREE_ROOT / API_TSV_ARG
    return [row for row in oracle_inventory.load_api_tsv(str(api_tsv)) if row["task"] == "M02"]


ROWS = _api_rows()


def _typed_module():
    import domain_harness.typed as typed_mod

    return typed_mod


def test_api_tsv_m02_rows_shape_and_all_5_names_importable() -> None:
    assert len(ROWS) == 5
    assert sum(1 for row in ROWS if row["kind"] == "class") == 1
    assert sum(1 for row in ROWS if row["kind"] == "type") == 4
    assert {row["python"] for row in ROWS} == EXPECTED_ALL
    assert {row["python"] for row in ROWS if row["kind"] == "class"} == EXPECTED_CLASS
    assert {row["python"] for row in ROWS if row["kind"] == "type"} == EXPECTED_TYPES

    typed_mod = _typed_module()
    assert set(typed_mod.__all__) == EXPECTED_ALL
    for row in ROWS:
        obj = getattr(typed_mod, row["python"])
        assert obj is not None, f"domain_harness.typed missing {row['python']}"
        assert row["python"] in typed_mod.__all__


def test_root_package_does_not_reexport_m02_names() -> None:
    import domain_harness

    for name in EXPECTED_ALL:
        assert not hasattr(domain_harness, name), f"{name} must not be re-exported from domain_harness root before G01"


def test_importing_submodule_only_binds_same_name_attribute() -> None:
    """子解释器前后快照：``import domain_harness.typed`` 新增的父包绑定只能是
    同名子模块与其传递前置子包（不写死兄弟模块清单，不泄漏任何公开 API 名）。"""
    src_dir = str(WORKTREE_ROOT / "python" / "src")
    script = (
        "import sys\n"
        f"sys.path.insert(0, {src_dir!r})\n"
        "import domain_harness\n"
        "before = set(dir(domain_harness))\n"
        "import domain_harness.typed\n"
        "after = set(dir(domain_harness))\n"
        "bound = after - before\n"
        "first_party = {name.split('.')[1] for name in sys.modules\n"
        "               if name.startswith('domain_harness.') and name != 'domain_harness'}\n"
        "leftover = bound - first_party\n"
        "print('typed_in=' + str('typed' in bound))\n"
        "print('leftover=' + ','.join(sorted(leftover)))\n"
    )
    result = subprocess.run([sys.executable, "-B", "-c", script], capture_output=True, text=True, check=True)
    lines = dict(line.split("=", 1) for line in result.stdout.strip().splitlines())
    assert lines["typed_in"] == "True"
    assert lines["leftover"] == ""


def test_internal_seam_helpers_available_but_not_in_all() -> None:
    """失败码常量、适配器无效异常与伴生类型是测试与后续模块的依赖接缝（非根导出）。"""
    typed_mod = _typed_module()
    seam_names = (
        "TYPED_DECISION_ADAPTER_INVALID", "TYPED_DECISION_CANCELLED", "TYPED_DECISION_CONTROL_REQUIRED",
        "TYPED_DECISION_INFERENCE_FAILED", "TYPED_DECISION_INVALID_RESULT", "TYPED_DECISION_REQUEST_INVALID",
        "TYPED_DECISION_STALE", "TYPED_DECISION_TIMEOUT",
        "TypedDecisionAdapterInvalidError",
        "DecisionHost", "TypedDecisionSignal", "TypedDecisionCandidate", "TypedDecisionLimits",
        "TypedDecisionChoice", "TypedDecisionAbstain", "TypedDecisionRecord",
    )
    for name in seam_names:
        assert hasattr(typed_mod, name), f"internal seam {name} importable"
        assert name not in typed_mod.__all__


@pytest.mark.parametrize("row", ROWS, ids=lambda r: r["python"])
def test_every_api_tsv_row_form_source_line_and_members(row: dict[str, str]) -> None:
    typed_mod = _typed_module()
    inv = oracle_inventory.load_inventory(INVENTORY_PATH)
    export = inv.by_name()[row["ts"]]
    assert export["form"] == row["kind"], f"{row['ts']} kind mismatch"
    assert oracle_inventory.verify_source_line(TS_SRC_DIR, row, export)

    obj = getattr(typed_mod, row["python"])
    contract_members = [member for member in export["members"] if member["scope"] == "contract"]
    if row["python"] == "TypedDecisionElement":
        assert inspect.isclass(obj)
        assert not inspect.isabstract(obj)
        decide = getattr(obj, "decide")
        assert inspect.iscoroutinefunction(decide)
        instance_members = [member for member in export["members"] if member["scope"] == "instance"]
        assert {member["name"] for member in instance_members} == {"decide"}
        assert "TypedDecisionElement" in obj.__module__ or obj.__module__.startswith("domain_harness.typed")
        hints = get_type_hints(decide)
        assert set(hints) == {"root", "request", "current", "return"}
    elif row["python"] == "TypedDecisionAdapter":
        assert any(base is typing.Protocol for base in obj.__mro__), "适配器是结构 Protocol"
        annotations = get_type_hints(obj)
        assert {member["name"] for member in contract_members} == {
            "id", "revision", "limits", "scoreSemantics", "infer"}
        for member in contract_members:
            if member["kind"] == "property":
                assert member["name"] in annotations
        assert callable(getattr(obj, "infer"))
    elif row["python"] == "TypedDecisionResult":
        variants = get_args(obj)
        assert all(inspect.isclass(variant) for variant in variants)
        names = {variant.__name__ for variant in variants}
        assert names == {"TypedDecisionChoice", "TypedDecisionAbstain"}
        assert [member["name"] for member in contract_members] == ["kind"]
    else:
        assert typing.is_typeddict(obj)
        hints = get_type_hints(obj, include_extras=True)
        expected_fields = {member["name"] for member in contract_members}
        assert set(hints) == expected_fields, f"{row['python']} fields {set(hints)} != {expected_fields}"
        ts_optional = {member["name"] for member in contract_members if member["optional"]}
        assert set(obj.__optional_keys__) == ts_optional
        assert set(obj.__required_keys__) == expected_fields - ts_optional
        for field_type in hints.values():
            assert field_type is not None and field_type is not type(None)


def test_request_type_extends_projection_with_wire_reference_fields() -> None:
    typed_mod = _typed_module()
    hints = get_type_hints(typed_mod.TypedDecisionRequest, include_extras=True)
    assert set(hints) == {"decisionId", "goal", "context", "candidates",
                          "revision", "factsRef", "planRef", "assetRefs"}
    projection_hints = get_type_hints(typed_mod.TypedDecisionProjection, include_extras=True)
    assert set(hints) - set(projection_hints) == {"revision", "factsRef", "planRef", "assetRefs"}
    candidate_hints = get_type_hints(typed_mod.TypedDecisionCandidate)
    assert set(candidate_hints) == {"id", "definition"}
    limits_hints = get_type_hints(typed_mod.TypedDecisionLimits)
    assert set(limits_hints) == {"requestBytes", "responseBytes", "timeoutMs"}
    choice_hints = get_type_hints(typed_mod.TypedDecisionChoice, include_extras=True)
    assert set(choice_hints) == {"kind", "candidateId", "score"}
    assert get_origin(choice_hints["score"]) is typing.NotRequired
    assert set(get_type_hints(typed_mod.TypedDecisionAbstain)) == {"kind"}


def test_result_union_variants_key_shapes() -> None:
    typed_mod = _typed_module()
    variants = {variant.__name__: variant for variant in get_args(typed_mod.TypedDecisionResult)}
    assert variants["TypedDecisionChoice"].__required_keys__ == frozenset({"kind", "candidateId"})
    assert variants["TypedDecisionChoice"].__optional_keys__ == frozenset({"score"})
    assert variants["TypedDecisionAbstain"].__required_keys__ == frozenset({"kind"})
    assert variants["TypedDecisionAbstain"].__optional_keys__ == frozenset(set())
    assert not hasattr(typed_mod.TypedDecisionElement, "apply_action"), \
        "本元素不执行动作：动作映射属于宿主"


def test_decide_method_signature_matches_inventory_shape() -> None:
    typed_mod = _typed_module()
    signature = inspect.signature(typed_mod.TypedDecisionElement.decide)
    parameters = list(signature.parameters.values())
    assert [parameter.name for parameter in parameters] == ["self", "root", "request", "current"]
    for parameter in parameters[1:]:
        assert parameter.kind in (
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        ), "decide 保持 TS 的位置调用形状"
