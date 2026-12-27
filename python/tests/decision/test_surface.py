"""I01 公开表面核对：API.tsv 全部 21 项声明、inventory 成员/可选性、非根导出与内部接缝。

导入 ``domain_harness.decision`` 放在测试体内（模块收集期不绑定父包属性，
使既有测试在整目录收集时仍可独立判定）。
"""
from __future__ import annotations

import typing
from pathlib import Path
from typing import get_args, get_origin, get_type_hints

import pytest
from dh_oracle import inventory as oracle_inventory

WORKTREE_ROOT = Path(__file__).resolve().parents[3]
API_TSV_ARG = "docs/implementation/python/0.1.0/API.tsv"
INVENTORY_PATH = WORKTREE_ROOT / "python" / "validation" / "oracle" / "reference" / "inventory.json"
TS_SRC_DIR = WORKTREE_ROOT / "packages" / "domain-harness" / "src"

EXPECTED_FUNCTIONS = {"invalidate_evidence", "prepare_candidates", "resolve_evidence", "select_next_decision"}
EXPECTED_TYPES = {
    "CandidateAssessment", "CandidateEntry", "CandidatePreparation", "CandidateProjection", "CandidateSource",
    "DecisionCondition", "DecisionDescription", "DecisionSelection",
    "EvidenceContext", "EvidenceDependency", "EvidenceInvalidation", "EvidenceObservation", "EvidenceOrigin",
    "EvidenceRequirement", "EvidenceResolution",
    "InteractionCandidate", "InteractionField",
}
EXPECTED_ALL = EXPECTED_FUNCTIONS | EXPECTED_TYPES

# TS 判别联合收敛为单一 TypedDict 后，Python 侧多出来的 NotRequired 字段（inventory 只列 TS 合同字段）。
EXPECTED_EXTRA_TYPEDDICT_FIELDS = {
    "EvidenceObservation": {"value"},      # TS 交联合并收敛（known 必带 value）
    "EvidenceResolution": {"reason", "items"},   # TS 失败/成功联合的成员收敛为可选键
    "EvidenceInvalidation": {"reason", "stale", "retained"},
    "DecisionSelection": {"reason", "rows", "status", "key"},
    "CandidatePreparation": {"reason", "visited", "scope", "revision", "entries", "options", "comparison", "issues", "incompleteReasons"},
    "CandidateAssessment": {"reason"},
    "CandidateProjection": {"reason", "scope", "recommended"},
    "CandidateSource": {"entries"},
    "EvidenceContext": {"asOf"},
    "EvidenceSource": set(),
    "InteractionField": {"minLength", "maxLength", "min", "max", "options", "completeness", "comparison"},
}


def _api_rows() -> list[dict[str, str]]:
    api_tsv = Path(API_TSV_ARG)
    if not api_tsv.is_file():
        api_tsv = WORKTREE_ROOT / API_TSV_ARG
    return [r for r in oracle_inventory.load_api_tsv(str(api_tsv)) if r["task"] == "I01"]


ROWS = _api_rows()


def _decision_module():
    import domain_harness.decision as decision_mod

    return decision_mod


def test_api_tsv_i01_rows_shape_and_all_21_names_importable() -> None:
    assert len(ROWS) == 21
    assert sum(1 for r in ROWS if r["kind"] == "function") == 4
    assert sum(1 for r in ROWS if r["kind"] == "type") == 17
    assert {r["python"] for r in ROWS} == EXPECTED_ALL
    assert {r["python"] for r in ROWS if r["kind"] == "function"} == EXPECTED_FUNCTIONS
    assert {r["python"] for r in ROWS if r["kind"] == "type"} == EXPECTED_TYPES

    decision_mod = _decision_module()
    assert set(decision_mod.__all__) == EXPECTED_ALL
    for row in ROWS:
        obj = getattr(decision_mod, row["python"])
        assert obj is not None, f"domain_harness.decision missing {row['python']}"
        assert row["python"] in decision_mod.__all__
        if row["kind"] == "function":
            assert callable(obj)

    # 根包导出入口属于 G01，本任务不在根包重导出 21 个名字。
    import domain_harness

    for name in EXPECTED_ALL:
        assert not hasattr(domain_harness, name), f"{name} must not be re-exported from domain_harness root before G01"


def test_internal_seam_helpers_available_but_not_in_all() -> None:
    """任务补充说明：dense/valid_limit/opaque_id/dependency_order 与伴生类型是后续模块的依赖接缝（非根导出）。"""
    decision_mod = _decision_module()
    seam_names = (
        "dense", "valid_limit", "opaque_id", "dependency_order",
        "EvidenceValidity", "EvidenceSource", "EvidencePolicy", "EvidenceFailure", "EvidenceItem",
        "EvidenceAcceptedOrigin", "EvidenceState", "EvidenceFailureReason", "EvidenceItemStatus", "EvidenceItemReason",
        "EvaluationLimits", "DecisionDisposition", "DecisionRowReason", "DecisionRow",
        "CandidateFailureCode", "CandidateIssue", "IncompleteReason", "CandidatesPolicy",
        "InteractionValue", "InteractionPrefill", "InteractionComparisonRow", "InteractionAction", "InteractionFieldKind",
    )
    for name in seam_names:
        assert hasattr(decision_mod, name), f"internal seam {name} importable"
        assert name not in decision_mod.__all__


@pytest.mark.parametrize("row", ROWS, ids=lambda r: r["python"])
def test_every_api_tsv_row_form_source_line_and_members(row: dict[str, str]) -> None:
    decision_mod = _decision_module()
    inv = oracle_inventory.load_inventory(INVENTORY_PATH)
    export = inv.by_name()[row["ts"]]
    assert export["form"] == row["kind"], f"{row['ts']} kind mismatch"
    assert oracle_inventory.verify_source_line(TS_SRC_DIR, row, export)

    obj = getattr(decision_mod, row["python"])
    if row["kind"] == "function":
        import inspect

        assert callable(obj) and not isinstance(obj, type)
        assert export["signatures"], f"{row['ts']} must declare a signature"
        sig = inspect.signature(obj)
        assert "return" in get_type_hints(obj), f"{row['python']} needs a return annotation"
        for parameter in sig.parameters.values():
            assert parameter.kind in (
                inspect.Parameter.POSITIONAL_ONLY,
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
            ), f"{row['python']} must be positional-callable like the TS function"
    elif typing.is_typeddict(obj):
        hints = get_type_hints(obj, include_extras=True)
        assert obj.__annotations__
        contract_members = [m for m in export["members"] if m["scope"] == "contract"]
        ts_optional = {m["name"] for m in contract_members if m["optional"]}
        extra_fields = EXPECTED_EXTRA_TYPEDDICT_FIELDS.get(row["python"], set())
        expected_fields = {m["name"] for m in contract_members} | extra_fields
        assert set(hints) == expected_fields, f"{row['python']} fields {set(hints)} != {expected_fields}"

        # 收敛联合后的可选键：TS 合同可选键 ∪ 联合收敛补入的可选键。
        expected_optional = ts_optional | extra_fields
        expected_required = expected_fields - expected_optional
        assert set(obj.__required_keys__) == expected_required, (
            f"{row['python']} required keys {obj.__required_keys__} != {expected_required}"
        )
        assert set(obj.__optional_keys__) == expected_optional
        for opt_key in expected_optional:
            assert get_origin(obj.__annotations__[opt_key]) is typing.NotRequired
        for req_key in expected_required:
            assert get_origin(obj.__annotations__[req_key]) is not typing.NotRequired
        for field_type in hints.values():
            assert field_type is not None and field_type is not type(None)
    else:
        # Literal 类型别名：EvidenceOrigin / DecisionCondition 等
        assert get_origin(obj) is typing.Literal, f"{row['python']} should be a Literal alias"
        assert all(isinstance(arg, str) for arg in get_args(obj))


def test_literal_aliases_cover_ts_unions() -> None:
    decision_mod = _decision_module()
    assert set(get_args(decision_mod.EvidenceOrigin)) == {"authority", "user", "derived", "default", "recommendation"}
    assert set(get_args(decision_mod.DecisionCondition)) == {"yes", "no", "unknown", "conflict"}
    assert set(get_args(decision_mod.EvidenceAcceptedOrigin)) == {"authority", "user", "derived", "default"}
    hints = get_type_hints(decision_mod.EvidenceValidity)
    assert set(hints) == {"from", "until"}
    field_hints = get_type_hints(decision_mod.InteractionField, include_extras=True)
    assert "kind" in field_hints and "completeness" in field_hints and "comparison" in field_hints
    candidate_hints = get_type_hints(decision_mod.InteractionCandidate, include_extras=True)
    assert set(candidate_hints) == {"id", "label", "reason", "scope", "recommended"}
