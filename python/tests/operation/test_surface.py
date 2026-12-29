"""D02 公开表面核对：API.tsv 全部 1 项声明、inventory 成员/签名、非根导出与内部接缝。

导入 ``domain_harness.operation`` 放在测试体内（模块收集期不绑定父包属性，
使既有测试在整目录收集时仍可独立判定）。
"""
from __future__ import annotations

import inspect
import subprocess
import sys
from pathlib import Path
from typing import get_type_hints

from dh_oracle import inventory as oracle_inventory

WORKTREE_ROOT = Path(__file__).resolve().parents[3]
API_TSV_ARG = "docs/implementation/python/0.1.0/API.tsv"
INVENTORY_PATH = WORKTREE_ROOT / "python" / "validation" / "oracle" / "reference" / "inventory.json"
TS_SRC_DIR = WORKTREE_ROOT / "packages" / "domain-harness" / "src"

EXPECTED_FUNCTIONS = {"execute_durable_operation"}
EXPECTED_TYPES: set[str] = set()
EXPECTED_ALL = EXPECTED_FUNCTIONS | EXPECTED_TYPES

# 模块内非根导出的内部接缝（durable-operation.ts 的模块级导出，不在 API.tsv、不进 __all__）。
SEAM_NAMES = (
    "operation_intent",
    "classify_operation",
    "attach_durable_operations",
    "operation_unknown",
    "OperationIntent",
)


def _api_rows() -> list[dict[str, str]]:
    api_tsv = Path(API_TSV_ARG)
    if not api_tsv.is_file():
        api_tsv = WORKTREE_ROOT / API_TSV_ARG
    return [r for r in oracle_inventory.load_api_tsv(str(api_tsv)) if r["task"] == "D02"]


ROWS = _api_rows()


def _operation_module():
    import domain_harness.operation as operation_mod

    return operation_mod


def test_api_tsv_d02_rows_shape_and_all_1_name_importable() -> None:
    assert len(ROWS) == 1
    assert [r["kind"] for r in ROWS] == ["function"]
    assert {r["python"] for r in ROWS} == EXPECTED_ALL

    operation_mod = _operation_module()
    assert set(operation_mod.__all__) == EXPECTED_ALL
    for row in ROWS:
        obj = getattr(operation_mod, row["python"])
        assert obj is not None, f"domain_harness.operation missing {row['python']}"
        assert row["python"] in operation_mod.__all__
        assert callable(obj) and not isinstance(obj, type)

    # 根包导出入口属于 G01，本任务不在根包重导出。
    import domain_harness

    for name in EXPECTED_ALL | set(SEAM_NAMES):
        assert not hasattr(domain_harness, name), (
            f"{name} must not be re-exported from domain_harness root before G01"
        )


def test_internal_seam_helpers_available_but_not_in_all() -> None:
    """任务补充说明：operation_intent/classify_operation/attach_durable_operations/
    operation_unknown 与类型 OperationIntent 是 D03 的依赖接缝（非根导出）。"""
    operation_mod = _operation_module()
    for name in SEAM_NAMES:
        assert hasattr(operation_mod, name), f"internal seam {name} importable"
        assert name not in operation_mod.__all__


def test_every_api_tsv_row_form_source_line_signature_and_members() -> None:
    operation_mod = _operation_module()
    inv = oracle_inventory.load_inventory(INVENTORY_PATH)
    for row in ROWS:
        export = inv.by_name()[row["ts"]]
        assert export["form"] == row["kind"], f"{row['ts']} kind mismatch"
        assert oracle_inventory.verify_source_line(TS_SRC_DIR, row, export)
        obj = getattr(operation_mod, row["python"])
        assert callable(obj) and not isinstance(obj, type)
        assert export["signatures"], f"{row['ts']} must declare a signature"
        assert export["members"] == [], "executeDurableOperation declares no contract members"
        sig = inspect.signature(obj)
        assert list(sig.parameters) == ["root", "operation_slot", "input", "adapter"], (
            f"{row['python']} parameter names must mirror the TS signature positional order"
        )
        for parameter in sig.parameters.values():
            assert parameter.kind in (
                inspect.Parameter.POSITIONAL_ONLY,
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
            ), f"{row['python']} must be positional-callable like the TS function"
        hints = get_type_hints(obj)
        assert "return" in hints, f"{row['python']} needs a return annotation"


def test_async_function_returns_awaitable_and_route_type_members() -> None:
    """execute_durable_operation 是 async 函数（TS ``Promise<StandardWorkflowOutcome<O>>``）；
    接缝类型 OperationIntent 的合同成员与 TS interface 一致。"""
    import typing

    from domain_harness.codec import OperationRef

    operation_mod = _operation_module()
    assert inspect.iscoroutinefunction(operation_mod.execute_durable_operation)
    assert not inspect.iscoroutinefunction(operation_mod.attach_durable_operations)
    intent = typing.get_type_hints(operation_mod.OperationIntent, include_extras=True)
    assert set(intent) == {"ref", "input", "descriptor", "descriptorJson", "descriptorDigest",
                           "descriptorCodec"}
    assert set(operation_mod.OperationIntent.__required_keys__) == set(intent)
    assert set(operation_mod.OperationIntent.__optional_keys__) == set()
    assert intent["ref"] is OperationRef


def test_importing_submodule_only_binds_same_name_attribute() -> None:
    """子解释器前后快照：``import domain_harness.operation`` 新增的父包绑定只能是
    同名子模块与其传递前置子包（不写死兄弟模块清单，不泄漏任何公开 API 名）。"""
    src_dir = str(WORKTREE_ROOT / "python" / "src")
    script = (
        "import sys\n"
        f"sys.path.insert(0, {src_dir!r})\n"
        "import domain_harness\n"
        "before = set(dir(domain_harness))\n"
        "import domain_harness.operation\n"
        "after = set(dir(domain_harness))\n"
        "bound = after - before\n"
        "first_party = {name.split('.')[1] for name in sys.modules\n"
        "               if name.startswith('domain_harness.') and name != 'domain_harness'}\n"
        "leftover = bound - first_party\n"
        "print('operation_in=' + str('operation' in bound))\n"
        "print('leftover=' + ','.join(sorted(leftover)))\n"
    )
    result = subprocess.run([sys.executable, "-B", "-c", script], capture_output=True, text=True, check=True)
    lines = dict(line.split("=", 1) for line in result.stdout.strip().splitlines())
    assert lines["operation_in"] == "True"
    assert lines["leftover"] == ""
