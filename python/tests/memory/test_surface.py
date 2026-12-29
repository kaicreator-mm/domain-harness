"""D04 公开面核对：API.tsv 8 项声明精确（5 函数 + 3 类型）、模块内非根导出、根公开面不受子模块导入影响。"""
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

import domain_harness.memory as memory_mod
from testkit import assert_task_exports, task_export_probe

REPO_ROOT = Path(__file__).resolve().parents[3]
API_TSV_PATH = REPO_ROOT / "docs" / "implementation" / "python" / "0.1.0" / "API.tsv"
INVENTORY_PATH = REPO_ROOT / "python" / "validation" / "oracle" / "reference" / "inventory.json"
TS_SRC_DIR = REPO_ROOT / "packages" / "domain-harness" / "src"
PYTHON_EXE = sys.executable
MEMORY_DIR = REPO_ROOT / "python" / "src" / "domain_harness" / "memory"

EXPECTED_VALUES = {
    "assembleMemoryModelRequest", "compactMemoryContext", "generateMemoryModel",
    "selectMemoryContext", "validateMemoryArtifact",
}
ASYNCHRONOUS_FUNCTIONS = {"generateMemoryModel", "validateMemoryArtifact"}
INTERNAL_SEAMS = (
    "MemoryFacts", "project_memory_facts", "project_memory_records",
    "attach_memory_context", "current_memory_context", "read_prepared_memory_request",
)


def _to_snake(name: str) -> str:
    s1 = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1).lower()


def _d04_rows() -> list[dict[str, str]]:
    return [r for r in oracle_inventory.load_api_tsv(str(API_TSV_PATH)) if r["task"] == "D04"]


def test_d04_api_tsv_has_exact_8_declarations() -> None:
    rows = _d04_rows()
    assert len(rows) == 8
    values = [r for r in rows if r["kind"] != "type"]
    assert {r["ts"] for r in values} == EXPECTED_VALUES
    assert {r["python"] for r in values} == {
        "assemble_memory_model_request", "compact_memory_context", "generate_memory_model",
        "select_memory_context", "validate_memory_artifact",
    }
    for row in rows:
        assert row["python"] == (_to_snake(row["ts"])
                                 if row["kind"] == "function" else row["ts"]), row


def test_d04_module_all_is_exactly_the_declarations() -> None:
    rows = _d04_rows()
    assert set(memory_mod.__all__) == {r["python"] for r in rows}
    assert len(memory_mod.__all__) == 8


@pytest.mark.parametrize("row", _d04_rows(), ids=lambda r: r["ts"])
def test_d04_declared_surface_importable_and_declared(row: dict[str, str]) -> None:
    inv = oracle_inventory.load_inventory(str(INVENTORY_PATH))
    export = inv.by_name()[row["ts"]]
    assert export["form"] == row["kind"]
    assert oracle_inventory.verify_source_line(TS_SRC_DIR, row, export) is True

    obj = getattr(memory_mod, row["python"], None)
    assert obj is not None, f"{row['python']} missing from domain_harness.memory"
    namespace: dict[str, Any] = {}
    exec(f"from domain_harness.memory import {row['python']} as imported", namespace)
    assert namespace["imported"] is obj
    assert row["python"] in memory_mod.__all__

    if row["kind"] == "function":
        assert callable(obj), f"{row['python']} must be callable"
        # generateMemoryModel / validateMemoryArtifact 返回 awaitable（model.ts:86, memory-context.ts:184）；
        # 其余三个函数同步（memory-context.ts:140,153,214）。
        if row["ts"] in ASYNCHRONOUS_FUNCTIONS:
            assert inspect.iscoroutinefunction(obj), f"{row['python']} must be async (TS Promise)"
        else:
            assert not inspect.iscoroutinefunction(obj), f"{row['python']} must stay synchronous"


def test_internal_seams_are_importable_but_not_exported() -> None:
    """模块内非根导出以包属性可导入，但不进 ``__all__``。"""
    for seam in INTERNAL_SEAMS:
        obj = getattr(memory_mod, seam, None)
        assert obj is not None, f"internal seam {seam} missing"
        assert seam not in memory_mod.__all__
    public = set(memory_mod.__all__)
    assert public.isdisjoint(INTERNAL_SEAMS)


def test_prepared_handle_rejects_external_construction() -> None:
    """受信句柄只经组装函数签发：外部直接构造必须抛普通 ``Error``（L2 §1）。"""
    import weakref

    from domain_harness.memory._memory import _issue_prepared

    with pytest.raises(Exception) as info:
        memory_mod.PreparedMemoryModelRequest(object())
    assert getattr(info.value, "name", None) == "Error"
    assert vars(info.value) == {}  # TS 普通 Error 无自有可枚举字段
    handle = _issue_prepared()
    assert weakref.ref(handle)() is handle  # preparedRequests 登记表要求可弱引用


def test_projection_is_weakref_able_frozen_dataclass() -> None:
    """ContextProjection 是冻结 dataclass（weakref_slot）：issuedProjections 以对象身份登记。"""
    import dataclasses
    import weakref

    projection = memory_mod.ContextProjection(
        memory=[], required=[], text="[]", complete=True, current={},
        projectionRevision=0, sharedRevision=1,
    )
    assert dataclasses.is_dataclass(projection)
    with pytest.raises(dataclasses.FrozenInstanceError):
        projection.text = "x"  # type: ignore[misc]
    ref = weakref.ref(projection)
    assert ref() is projection


def test_root_public_surface_is_not_touched_by_this_module() -> None:
    """子解释器导入前后根属性快照不新增本模块的 API 名。"""
    import subprocess

    expected = assert_task_exports("D04", "memory")
    if not expected:
        root_source = (REPO_ROOT / "python" / "src" / "domain_harness" / "__init__.py").read_text(encoding="utf-8")
        for name in ("ContextProjection", "MemorySelection", "PreparedMemoryModelRequest"):
            assert re.search(rf"\b{name}\b", root_source) is None, f"root package re-exports {name}"
        for name in memory_mod.__all__:
            if name[0].islower():
                assert re.search(rf"\b{name}\b", root_source) is None, f"root package re-exports {name}"

    script = (
        "import json\n"
        "import domain_harness\n"
        "before = set(dir(domain_harness))\n"
        "import domain_harness.memory\n"
        "after = set(dir(domain_harness))\n"
        "names = ('ContextProjection', 'MemorySelection', 'PreparedMemoryModelRequest',"
        " 'assemble_memory_model_request', 'compact_memory_context', 'generate_memory_model',"
        " 'select_memory_context', 'validate_memory_artifact')\n"
        "print(json.dumps({'added': sorted(after - before),"
        " 'leaked': sorted(n for n in names if hasattr(domain_harness, n))}))\n"
    )
    completed = subprocess.run(
        [PYTHON_EXE, "-B", "-c", script + task_export_probe("D04", "memory")],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "python" / "src")},
        timeout=60,
    )
    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout.strip().splitlines()[-1])
    assert set(payload["leaked"]) == expected
    assert not (set(payload["added"]) & set(memory_mod.__all__)), payload["added"]


def test_module_docstring_documents_scope_and_channels() -> None:
    doc = memory_mod.__doc__ or ""
    for needle in ("DurableReply", "generate_memory_model", "MODEL_FOREIGN_TURN", "DH_CONTEXT_SCOPE"):
        assert needle in doc, f"module docstring must document {needle}"


def test_dependency_direction_imports_only_finished_modules() -> None:
    """L2 §5：D04 只依赖 D01/M01/W02/base；不导入 durable（D03 未集成）——按 AST 的真实
    import 语句核对，docstring 提及不计。"""
    import ast

    allowed_prefixes = ("domain_harness.base", "domain_harness.codec", "domain_harness.model",
                        "domain_harness.session")
    for file_name in ("_memory.py", "_model.py"):
        tree = ast.parse((MEMORY_DIR / file_name).read_text(encoding="utf-8"))
        modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                modules.add(node.module)
        external = {name for name in modules
                    if name.startswith("domain_harness") and not name.startswith("domain_harness.memory")}
        assert all(name.startswith(allowed_prefixes) for name in external), (file_name, external)
        assert not any(name.startswith("domain_harness.durable") for name in modules)
