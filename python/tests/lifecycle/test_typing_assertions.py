"""类型样例执行与 AST 覆盖检查（覆盖 API.tsv 全部 8 个公开名及成员）。"""

from __future__ import annotations

import ast
from pathlib import Path

import domain_harness.lifecycle as lifecycle_pkg

from . import typing_assertions
from .helpers import API_TSV_PATH
from dh_oracle.inventory import load_api_tsv

REQUIRED_NAMES = {r["python"] for r in load_api_tsv(API_TSV_PATH) if r["task"] == "B01"}
TYPING_SAMPLE_PATH = Path(typing_assertions.__file__).resolve()


def test_typing_sample_runs_clean_and_covers_all_eight_exports(recwarn) -> None:
    typing_assertions.check_surface_types()
    assert list(recwarn) == []

    tree = ast.parse(TYPING_SAMPLE_PATH.read_text(encoding="utf-8"), filename=str(TYPING_SAMPLE_PATH))
    assert_type_calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "assert_type"
    ]
    assert len(assert_type_calls) >= 15, f"expected >=15 assert_type calls, got {len(assert_type_calls)}"

    referenced = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert REQUIRED_NAMES == {
        "CorePackageMetadata", "DomainAppContext", "KernelLifecycle", "LifecycleInitContext",
        "LifecycleLogRecord", "LifecycleLogger", "PackageInitElement", "StaticCorePackage",
    }
    missing = REQUIRED_NAMES - referenced
    assert not missing, f"type sample missing names: {sorted(missing)}"
    for name in REQUIRED_NAMES:
        assert hasattr(lifecycle_pkg, name)
