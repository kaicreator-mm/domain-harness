"""I02 公开表面核对：API.tsv 全部 14 项声明、inventory 成员/可选性、非根导出与内部接缝。

导入 ``domain_harness.interaction`` 放在测试体内（模块收集期不绑定父包属性）。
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
SRC_DIR = WORKTREE_ROOT / "python" / "src"

EXPECTED_VALUES = {"ClarificationElement", "InteractionElement", "run_interactive_recognition_handling"}
EXPECTED_TYPES = {
    "ClarificationField", "ClarificationPreparation", "ClarificationResponse",
    "InteractionDecision", "InteractionEvent", "InteractionPrompt", "InteractionPromptSpec",
    "InteractionRecord", "InteractionResponse", "InteractionScope", "InteractionSubmitResult",
}
EXPECTED_ALL = EXPECTED_VALUES | EXPECTED_TYPES

# TS 判别联合收敛为单一 TypedDict 后，Python 侧多出来的 NotRequired 字段。
EXPECTED_EXTRA_TYPEDDICT_FIELDS = {
    "ClarificationPreparation": {"reason", "clarification"},
    "ClarificationResponse": {"reason", "action", "values"},
    "InteractionDecision": {"intent", "state", "prompt", "clarification"},
    "InteractionEvent": {"response"},
    "InteractionResponse": {"values", "text"},
    "InteractionSubmitResult": {"code"},
}

INTERACTION_METHODS = {"cancel", "current", "run", "run_in", "submit"}


def _api_rows() -> list[dict[str, str]]:
    api_tsv = Path(API_TSV_ARG)
    if not api_tsv.is_file():
        api_tsv = WORKTREE_ROOT / API_TSV_ARG
    return [r for r in oracle_inventory.load_api_tsv(str(api_tsv)) if r["task"] == "I02"]


ROWS = _api_rows()


def _interaction_module():
    import domain_harness.interaction as interaction_mod

    return interaction_mod


def test_api_tsv_i02_rows_shape_and_all_14_names_importable() -> None:
    assert len(ROWS) == 14
    assert sum(1 for r in ROWS if r["kind"] == "function") == 1
    assert sum(1 for r in ROWS if r["kind"] == "class") == 2
    assert sum(1 for r in ROWS if r["kind"] == "type") == 11
    assert {r["python"] for r in ROWS} == EXPECTED_ALL
    assert {r["python"] for r in ROWS if r["kind"] == "function"} == {"run_interactive_recognition_handling"}
    assert {r["python"] for r in ROWS if r["kind"] == "class"} == EXPECTED_VALUES - {"run_interactive_recognition_handling"}
    assert {r["python"] for r in ROWS if r["kind"] == "type"} == EXPECTED_TYPES

    interaction_mod = _interaction_module()
    assert set(interaction_mod.__all__) == EXPECTED_ALL
    for row in ROWS:
        obj = getattr(interaction_mod, row["python"])
        assert obj is not None, f"domain_harness.interaction missing {row['python']}"
        assert row["python"] in interaction_mod.__all__
        if row["kind"] == "function":
            assert callable(obj) and not isinstance(obj, type)

    # 根包导出入口属于 G01，本任务不在根包重导出 14 个名字。
    import domain_harness

    for name in EXPECTED_ALL:
        assert not hasattr(domain_harness, name), f"{name} must not be re-exported from domain_harness root before G01"


def test_internal_seam_helpers_available_but_not_in_all() -> None:
    """任务补充说明：协议三函数与澄清内部接缝是 I02 的非根导出语义（供参照重放驱动）。"""
    interaction_mod = _interaction_module()
    seam_names = (
        "make_prompt", "read_response", "response_data",
        "build_clarification", "map_clarification_response",
    )
    for name in seam_names:
        assert callable(getattr(interaction_mod, name)), f"internal seam {name} importable"
        assert name not in interaction_mod.__all__


@pytest.mark.parametrize("row", ROWS, ids=lambda r: r["python"])
def test_every_api_tsv_row_form_source_line_and_members(row: dict[str, str]) -> None:
    interaction_mod = _interaction_module()
    inv = oracle_inventory.load_inventory(INVENTORY_PATH)
    export = inv.by_name()[row["ts"]]
    assert export["form"] == row["kind"], f"{row['ts']} kind mismatch"
    assert oracle_inventory.verify_source_line(TS_SRC_DIR, row, export)

    obj = getattr(interaction_mod, row["python"])
    if row["kind"] == "function":
        assert callable(obj) and not isinstance(obj, type)
        assert inspect.iscoroutinefunction(obj), "runInteractiveRecognitionHandling is async like the TS Promise"
        assert export["signatures"], f"{row['ts']} must declare a signature"
        sig = inspect.signature(obj)
        assert "return" in get_type_hints(obj), f"{row['python']} needs a return annotation"
        for parameter in sig.parameters.values():
            assert parameter.kind in (
                inspect.Parameter.POSITIONAL_ONLY,
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
            ), f"{row['python']} must be positional-callable like the TS function"
    elif row["kind"] == "class":
        assert isinstance(obj, type)
        if row["ts"] == "InteractionElement":
            methods = {name for name in INTERACTION_METHODS if callable(getattr(obj, name, None))}
            assert methods == INTERACTION_METHODS, f"InteractionElement members {methods}"
            for name in INTERACTION_METHODS:
                ts_name = {"run_in": "runIn"}.get(name, name)
                member = [m for m in export["members"] if m["name"] == ts_name]
                assert member, f"inventory must declare {ts_name}"
        else:
            prepare = getattr(obj, "prepare", None)
            assert callable(prepare), "ClarificationElement.prepare is the static factory"
            prepare_member = [m for m in export["members"] if m["name"] == "prepare"]
            assert prepare_member and prepare_member[0]["scope"] == "static"
    elif getattr(obj, "_is_protocol", False):
        # InteractionScope：TS interface，Python 用 Protocol 表达。
        hints = get_type_hints(obj, include_extras=True)
        contract_names = {m["name"] for m in export["members"] if m["scope"] == "contract"}
        assert contract_names == {"root", "signal", "resolve", "step"}
        assert {"root", "signal"} <= set(hints)
        for name in ("resolve", "step"):
            assert callable(getattr(obj, name, None))
    else:
        assert typing.is_typeddict(obj), f"{row['python']} should be a TypedDict"
        hints = get_type_hints(obj, include_extras=True)
        assert obj.__annotations__
        contract_members = [m for m in export["members"] if m["scope"] == "contract"]
        ts_optional = {m["name"] for m in contract_members if m["optional"]}
        extra_fields = EXPECTED_EXTRA_TYPEDDICT_FIELDS.get(row["python"], set())
        expected_fields = {m["name"] for m in contract_members} | extra_fields
        assert set(hints) == expected_fields, f"{row['python']} fields {set(hints)} != {expected_fields}"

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


def test_frozen_result_convention_is_mappingproxy_or_tuple() -> None:
    """TS ``Object.freeze`` 的 Python 表达：结果对象为 ``MappingProxyType``、结果数组为 ``tuple``。"""
    from types import MappingProxyType

    import domain_harness.interaction as interaction_mod

    prompt = interaction_mod.make_prompt(
        {"decisionKey": "goal", "title": "T", "actions": ["submit"],
         "fields": [{"id": "n", "kind": "string", "label": "N", "required": True}]},
        "intent-1", 3,
    )
    assert isinstance(prompt, MappingProxyType)
    prepared = interaction_mod.build_clarification(
        {"complete": True, "items": [{"key": "x", "status": "missing", "reason": "NO_OBSERVATION", "evidence": [], "proposals": []}]},
        {"complete": True, "rows": [{"key": "choose", "disposition": "eligible", "reason": "NEEDS_DECISION", "blockedBy": []}], "status": "next", "key": "choose"},
        {"decisionKey": "choose", "title": "Choose", "actions": ["submit"]},
        [{"field": {"kind": "string", "id": "x", "label": "x", "required": True}, "evidenceKey": "x", "applicable": "yes", "confirmation": "accepted"}],
    )
    assert isinstance(prepared, MappingProxyType)
    assert isinstance(prepared["prompt"], MappingProxyType)
    assert isinstance(prepared["bindings"], tuple)


def test_importing_interaction_binds_only_the_subpackage_attribute() -> None:
    """子解释器前后快照：导入 ``domain_harness.interaction`` 只在根包绑定同名属性。"""
    snippet = (
        "import sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import domain_harness\n"
        "import domain_harness.decision\n"
        "import domain_harness.session\n"
        "before = set(vars(domain_harness))\n"
        "import domain_harness.interaction\n"
        "after = set(vars(domain_harness))\n"
        "added = sorted(after - before)\n"
        "assert added == ['interaction'], added\n"
        "assert domain_harness.interaction.__all__, 'module exports must be intact'\n"
        "print('I02_IMPORT_BINDS_ONLY_INTERACTION')\n"
    )
    proc = subprocess.run(
        [sys.executable, "-I", "-B", "-c", snippet, str(SRC_DIR)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    assert proc.stdout.strip() == "I02_IMPORT_BINDS_ONLY_INTERACTION"
