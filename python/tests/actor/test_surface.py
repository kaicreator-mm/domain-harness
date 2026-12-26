"""W01 public surface verification against API.tsv and inventory.json (3 declarations)."""
from __future__ import annotations

import inspect
import re
from pathlib import Path
from typing import Any, Literal, Union, get_args, get_origin, get_type_hints

import pytest

import domain_harness
import domain_harness.actor as actor_mod
import dh_oracle
import dh_oracle.inventory
from dh_oracle import inventory as oracle_inventory

REPO_ROOT = Path(__file__).resolve().parents[3]
API_TSV_PATH = REPO_ROOT / "docs" / "implementation" / "python" / "0.1.0" / "API.tsv"
INVENTORY_PATH = REPO_ROOT / "python" / "validation" / "oracle" / "reference" / "inventory.json"
TS_SRC_DIR = REPO_ROOT / "packages" / "domain-harness" / "src"


def _to_snake(name: str) -> str:
    s1 = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1).lower()


def _member_py_name(scope: str | None, name: str) -> str:
    if name == "[Symbol.asyncDispose]":
        return "aclose"
    return _to_snake(name)


def _w01_rows() -> list[dict[str, str]]:
    rows = [r for r in dh_oracle.inventory.load_api_tsv(str(API_TSV_PATH)) if r["task"] == "W01"]
    return rows


def test_w01_api_tsv_has_exact_three_declarations() -> None:
    rows = _w01_rows()
    assert len(rows) == 3
    by_ts = {r["ts"]: r for r in rows}
    assert set(by_ts) == {"StandardWorkflowOutcome", "WorkflowElement", "XStateWorkflowElement"}
    assert by_ts["StandardWorkflowOutcome"]["kind"] == "type"
    assert by_ts["StandardWorkflowOutcome"]["python"] == "StandardWorkflowOutcome"
    assert by_ts["StandardWorkflowOutcome"]["source"] == "standard-workflow.ts:13"
    assert by_ts["WorkflowElement"]["kind"] == "class"
    assert by_ts["WorkflowElement"]["source"] == "standard-workflow.ts:24"
    assert by_ts["XStateWorkflowElement"]["kind"] == "class"
    assert by_ts["XStateWorkflowElement"]["source"] == "standard-workflow.ts:35"


@pytest.mark.parametrize("row", _w01_rows(), ids=lambda r: r["ts"])
def test_w01_declared_surface_importable_callable_and_members(row: dict[str, str]) -> None:
    inv = oracle_inventory.load_inventory(str(INVENTORY_PATH))
    export = inv.by_name()[row["ts"]]

    # kind / form / source 对齐 TS 声明
    assert export["form"] == row["kind"]
    assert oracle_inventory.verify_source_line(TS_SRC_DIR, row, export) is True

    # Python 名可从 domain_harness.actor 导入
    obj = getattr(actor_mod, row["python"], None)
    assert obj is not None, f"{row['python']} missing from domain_harness.actor"
    namespace: dict[str, Any] = {}
    exec(f"from domain_harness.actor import {row['python']} as imported", namespace)
    assert namespace["imported"] is obj
    assert row["python"] in actor_mod.__all__

    if row["kind"] in ("class", "function"):
        assert callable(obj), f"{row['python']} must be callable"
    if row["kind"] == "class":
        assert isinstance(obj, type)
        assert not isinstance(obj, type(inspect))  # 普通类而非模块

    # API.tsv members 逐项核对（成员列 '-' 表示无直接成员）
    declared_members = dh_oracle.inventory.api_members(row)
    inv_members = oracle_inventory.member_index(export)
    if row["ts"] == "StandardWorkflowOutcome":
        assert declared_members == []
        assert row["members"] == "-"
    else:
        assert declared_members, "class rows must declare members"

    for scope, member_name in declared_members:
        py_name = _member_py_name(scope, member_name)
        assert hasattr(obj, py_name), f"{row['python']} missing Python member {py_name} (from {member_name})"
        member_obj = getattr(obj, py_name)
        assert callable(member_obj), f"{row['python']}.{py_name} must be callable"

        # inventory.json 中存在对应 TS 成员，且 scope 与 optional 一致
        matching = [
            m for (m_scope, m_name), m in inv_members.items()
            if m_name == member_name and (scope is None or m_scope == scope)
        ]
        assert matching, f"TS inventory missing member {member_name} scope {scope}"
        for m in matching:
            assert m["optional"] is False
            assert m["signature"]

    # inventory.json 中声明的所有实例/静态方法成员都必须有 Python 对应（方法名转蛇形）
    for (m_scope, m_name), m in inv_members.items():
        if m["kind"] != "method":
            continue
        py_name = _member_py_name(m_scope, m_name)
        assert hasattr(obj, py_name), f"inventory method {m_scope}.{m_name} unmapped"
        assert callable(getattr(obj, py_name))


def test_workflow_element_is_abstract_and_xstate_element_concrete_subclass() -> None:
    inv = oracle_inventory.load_inventory(str(INVENTORY_PATH))
    by_name = inv.by_name()
    assert by_name["WorkflowElement"]["access"] == "abstract"
    assert by_name["XStateWorkflowElement"]["access"] == "public"

    wf_base = actor_mod.WorkflowElement
    wf_xstate = actor_mod.XStateWorkflowElement
    assert inspect.isabstract(wf_base) is True
    assert inspect.isabstract(wf_xstate) is False
    assert issubclass(wf_xstate, wf_base)
    assert getattr(wf_base.run, "__isabstractmethod__", False) is True
    assert inspect.iscoroutinefunction(wf_base.run)

    with pytest.raises(TypeError):
        wf_base()  # type: ignore[abstract]

    class Incomplete(wf_base):
        pass

    with pytest.raises(TypeError):
        Incomplete()  # type: ignore[abstract]

    class Custom(wf_base[str, int]):
        async def run(self, input: str) -> Any:
            return {"status": "COMPLETE", "value": len(input)}

    inst = Custom()
    assert isinstance(inst, wf_base)

    # 可构造的具体元素通过构造器直接创建，并保留 map_output 参数名
    sig = inspect.signature(wf_xstate.__init__)
    params = list(sig.parameters)
    assert params == ["self", "logic", "map_output"], params
    hints = get_type_hints(wf_xstate.__init__)
    assert "logic" in hints and "map_output" in hints
    elem = wf_xstate(lambda x: x, lambda out: {"status": "COMPLETE", "value": out})
    assert isinstance(elem, wf_base)


def test_method_signatures_type_hints_and_awaitable_contract() -> None:
    run_hints = get_type_hints(actor_mod.WorkflowElement.run)
    assert set(run_hints) >= {"input", "return"}
    run_sig = inspect.signature(actor_mod.WorkflowElement.run)
    assert list(run_sig.parameters) == ["self", "input"]
    assert run_sig.parameters["input"].default is inspect.Parameter.empty
    assert get_origin(run_hints["return"]) in (Union, getattr(__import__("types"), "UnionType", None)) or hasattr(run_hints["return"], "__origin__")

    xrun_hints = get_type_hints(actor_mod.XStateWorkflowElement.run)
    assert "input" in xrun_hints and "return" in xrun_hints
    assert inspect.iscoroutinefunction(actor_mod.XStateWorkflowElement.run)

    rin_hints = get_type_hints(actor_mod.XStateWorkflowElement.run_in)
    assert {"input", "root", "options", "return"} <= set(rin_hints)
    rin_sig = inspect.signature(actor_mod.XStateWorkflowElement.run_in)
    assert list(rin_sig.parameters) == ["self", "input", "root", "options"]
    assert inspect.iscoroutinefunction(actor_mod.XStateWorkflowElement.run_in)


def test_standard_workflow_outcome_typed_dict_union_fields() -> None:
    outcome_alias = actor_mod.StandardWorkflowOutcome
    args = get_args(outcome_alias)
    assert len(args) == 2, f"expected 2-variant union, got {args}"
    complete_variant, non_complete_variant = args

    c_hints = get_type_hints(actor_mod.WorkflowComplete)
    n_hints = get_type_hints(actor_mod.WorkflowNonComplete)
    assert get_origin(complete_variant) is actor_mod.WorkflowComplete
    assert non_complete_variant is actor_mod.WorkflowNonComplete
    assert set(c_hints) == {"status", "value"}
    assert set(n_hints) == {"status", "reason"}

    c_status = c_hints["status"]
    n_status = n_hints["status"]
    assert get_origin(c_status) is Literal and get_args(c_status) == ("COMPLETE",)
    assert get_origin(n_status) is Literal
    assert set(get_args(n_status)) == {"REJECT", "ASK", "WAIT", "UNKNOWN", "FAILED"}

    reason_hints = get_type_hints(actor_mod.WorkflowReason)
    assert set(reason_hints) == {"code", "message"}
    assert reason_hints["code"] is str and reason_hints["message"] is str
    assert n_hints["reason"] is actor_mod.WorkflowReason

    # 类型参数化与运行时实例形状
    int_outcome = outcome_alias[int]
    assert get_args(int_outcome)[0] == complete_variant[int]
    assert c_hints["value"] is not None
    from typing import TypeVar

    assert isinstance(c_hints["value"], TypeVar)
    assert actor_mod.WorkflowComplete[int].__origin__ is actor_mod.WorkflowComplete

    assert get_origin(outcome_alias) is Union


def test_trusted_protocols_not_directly_constructible_and_factories_issue_instances() -> None:
    for proto_name in (
        "Actor", "Observer", "Subscription", "ActorLogic", "ActorScope",
        "CancellationSignal", "AttachedActorScope", "RootWorkflowScope",
    ):
        proto = getattr(actor_mod, proto_name)
        with pytest.raises(TypeError):
            proto()

    # 工厂签发原生实现
    machine = actor_mod.create_machine({"initial": "only", "states": {"only": {"type": "final"}}})
    assert isinstance(machine, actor_mod.StateMachine)
    actor = actor_mod.create_actor(machine, input=None)
    assert isinstance(actor, actor_mod.NativeActor)
    assert isinstance(actor, actor_mod.Actor)
    signal = actor_mod.AbortController().signal
    assert isinstance(signal, actor_mod.CancellationSignal)


def test_root_package_does_not_export_actor_symbols_prematurely() -> None:
    for name in ("StandardWorkflowOutcome", "WorkflowElement", "XStateWorkflowElement", "create_machine", "create_actor"):
        assert not hasattr(domain_harness, name), f"root package must not pre-export {name}"
