"""W03 公开面核对：API.tsv 16 项声明精确、成员与签名、根公开面不受子模块导入影响。"""
from __future__ import annotations

import inspect
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import domain_harness
import domain_harness.region as region_mod
import dh_oracle
import dh_oracle.inventory
from dh_oracle import inventory as oracle_inventory

REPO_ROOT = Path(__file__).resolve().parents[3]
API_TSV_PATH = REPO_ROOT / "docs" / "implementation" / "python" / "0.1.0" / "API.tsv"
INVENTORY_PATH = REPO_ROOT / "python" / "validation" / "oracle" / "reference" / "inventory.json"
TS_SRC_DIR = REPO_ROOT / "packages" / "domain-harness" / "src"
PYTHON_EXE = sys.executable

EXPECTED_TS_NAMES = {
    "WorkflowCapability", "WorkflowEdit", "WorkflowFunctionBinding", "WorkflowNodeProposal",
    "WorkflowRegionDefinition", "WorkflowRegionLimits", "WorkflowRegionProposal",
    "WorkflowRegionView", "WorkflowSlot", "WorkflowSlotBinding", "WorkflowSlotReader",
    "WorkflowSlotWriter", "bindWorkflowFunction", "bindWorkflowRegion", "createWorkflowSlot",
    "runWorkflowRegion",
}
#: TS 属性成员 → Python 只读 property（TypedDict 声明本身即字段，不做 property 断言）。
EXPECTED_PROTOCOL_MEMBERS = {
    "WorkflowSlot": {"id", "accepts"},
    "WorkflowSlotReader": {"read"},
    "WorkflowSlotWriter": {"put"},
}


def _to_snake(name: str) -> str:
    s1 = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1).lower()


def _w03_rows() -> list[dict[str, str]]:
    return [r for r in dh_oracle.inventory.load_api_tsv(str(API_TSV_PATH)) if r["task"] == "W03"]


def test_w03_api_tsv_has_exact_16_declarations() -> None:
    rows = _w03_rows()
    assert len(rows) == 16
    assert {r["ts"] for r in rows} == EXPECTED_TS_NAMES
    values = [r for r in rows if r["kind"] != "type"]
    assert {r["python"] for r in values} == {
        "bind_workflow_function", "bind_workflow_region", "create_workflow_slot", "run_workflow_region",
    }
    for row in rows:
        assert row["python"] == (_to_snake(row["ts"]) if row["kind"] == "function" else row["ts"])


def test_w03_module_all_is_exactly_the_declarations() -> None:
    rows = _w03_rows()
    assert set(region_mod.__all__) == {r["python"] for r in rows}
    assert len(region_mod.__all__) == 16


@pytest.mark.parametrize("row", _w03_rows(), ids=lambda r: r["ts"])
def test_w03_declared_surface_importable_and_declared(row: dict[str, str]) -> None:
    inv = oracle_inventory.load_inventory(str(INVENTORY_PATH))
    export = inv.by_name()[row["ts"]]
    assert export["form"] == row["kind"]
    assert oracle_inventory.verify_source_line(TS_SRC_DIR, row, export) is True

    obj = getattr(region_mod, row["python"], None)
    assert obj is not None, f"{row['python']} missing from domain_harness.region"
    namespace: dict[str, Any] = {}
    exec(f"from domain_harness.region import {row['python']} as imported", namespace)
    assert namespace["imported"] is obj
    assert row["python"] in region_mod.__all__

    if row["kind"] == "function":
        assert callable(obj), f"{row['python']} must be callable"
        # TS 只有 runWorkflowRegion 返回 Promise（workflow-region.ts:663）；其余三个是同步工厂。
        if row["ts"] == "runWorkflowRegion":
            assert inspect.iscoroutinefunction(obj), "run_workflow_region must be async (TS Promise)"
        else:
            assert not inspect.iscoroutinefunction(obj), f"{row['python']} must stay synchronous"


def test_protocol_types_expose_declared_members() -> None:
    """WorkflowSlot / Reader / Writer 的 Protocol 成员与 inventory 成员一致。"""
    from domain_harness.region import WorkflowSlotReader, WorkflowSlotWriter, WorkflowSlot

    inv = oracle_inventory.load_inventory(str(INVENTORY_PATH))
    by_name = inv.by_name()
    for cls, ts_name in ((WorkflowSlot, "WorkflowSlot"), (WorkflowSlotReader, "WorkflowSlotReader"),
                         (WorkflowSlotWriter, "WorkflowSlotWriter")):
        members = {m["name"] for m in by_name[ts_name]["members"]}
        assert members == EXPECTED_PROTOCOL_MEMBERS[ts_name]
        for member in members:
            assert hasattr(cls, member), f"{ts_name}.{member} missing"


def test_importing_submodule_does_not_touch_root_public_surface() -> None:
    """根公开面只断言：本模块的公开名字没有被根包重导出，且导入子模块不改变根命名空间。"""
    for name in region_mod.__all__:
        assert not hasattr(domain_harness, name), (
            f"domain_harness.{name} must not be re-exported by the root package (W03 不是根导出)"
        )


def test_import_region_in_fresh_interpreter_binds_only_expected_attributes() -> None:
    """子解释器前后快照：导入 domain_harness.region 在根包上只绑定**子模块对象**属性
    （不依赖「当前有哪些兄弟模块」的写死名单），且 W03 的 16 个公开名字绝不出现。"""
    public_list = json.dumps(sorted(region_mod.__all__))
    probe = (
        "import json, sys\n"
        "import domain_harness\n"
        "before = set(dir(domain_harness))\n"
        "import domain_harness.region\n"
        "after = set(dir(domain_harness))\n"
        "new = sorted(after - before)\n"
        "module_bound = {n: type(getattr(domain_harness, n)).__name__ for n in new}\n"
        f"public = {public_list}\n"
        "print(json.dumps({'new': new, 'module_bound': module_bound,"
        " 'public_on_root': sorted(set(after) & set(public))}, sort_keys=True))\n"
    )
    import os

    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT / "python" / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run(
        [PYTHON_EXE, "-B", "-c", probe],
        capture_output=True, text=True, cwd=str(REPO_ROOT / "python" / "src"),
        env=env, check=True, timeout=60,
    )
    payload = json.loads(result.stdout.strip().splitlines()[-1])
    assert payload["public_on_root"] == [], "W03 public names must stay off the root package"
    assert "region" in payload["new"]
    for name, kind in payload["module_bound"].items():
        assert kind == "module", f"root attribute {name} bound a {kind}, not a submodule object"
        imported = sys.modules.get(f"domain_harness.{name}")
        assert imported is not None or name == "region"


def test_internal_seams_are_not_root_exports() -> None:
    """内部接缝（SlotLeaseScope / slot_declarations / run_declared_workflow_region /
    capability_data / invoke_capability / candidate / node_proposal / proposal）不在 16 项
    ``__all__`` 里，仅经私有子模块提供。"""
    from domain_harness.region._capabilities import capability_data, invoke_capability
    from domain_harness.region._proposal import candidate, node_proposal, proposal
    from domain_harness.region._region import run_declared_workflow_region
    from domain_harness.region._slots import SlotLeaseScope, slot_declarations

    for name in ("SlotLeaseScope", "slot_declarations", "run_declared_workflow_region",
                 "capability_data", "invoke_capability", "candidate", "node_proposal", "proposal"):
        assert name not in region_mod.__all__
        assert not hasattr(region_mod, name), f"internal seam {name} leaked into the package namespace"
    assert callable(run_declared_workflow_region)
    assert callable(capability_data)
    assert callable(invoke_capability)
    assert callable(candidate)
    assert callable(node_proposal)
    assert callable(proposal)
    assert callable(slot_declarations)
    assert SlotLeaseScope is not None
