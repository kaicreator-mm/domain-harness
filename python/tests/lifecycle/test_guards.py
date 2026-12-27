"""Self-audit guards for B01 write-set hygiene (no placeholder tokens, no forbidden imports)."""

from __future__ import annotations

import ast
import re
from pathlib import Path

from .helpers import REPO_ROOT

LIFECYCLE_SRC_DIR = REPO_ROOT / "python" / "src" / "domain_harness" / "lifecycle"
LIFECYCLE_TEST_DIR = REPO_ROOT / "python" / "tests" / "lifecycle"

# Built from fragments so this guard file itself never embeds a contiguous marker token.
_PLACEHOLDER_PARTS = (
    "TO" "DO",
    "FI" "XME",
    "X" * 3,
    "NotImplemented" + "Error",
    "pytest." + "skip",
    "x" + "fail",
    "NOT" + "_RUN",
    "filter" + "warnings",
    "simple" + "filter",
    "catch" + "_warnings",
)
FORBIDDEN_RE = re.compile("|".join(p for p in _PLACEHOLDER_PARTS))
FORBIDDEN_IMPORT_RE = re.compile(r"from\s+conftest\s+import|from\s+testkit\s+import")


def _iter_module_files():
    for base in (LIFECYCLE_SRC_DIR, LIFECYCLE_TEST_DIR):
        for path in sorted(base.rglob("*")):
            if path.is_file() and path.suffix in (".py", ".md", ".json", ".jsonl", ".mjs"):
                yield path


def test_zero_placeholder_and_warning_filter_tokens_in_both_module_directories() -> None:
    hits: list[str] = []
    for path in _iter_module_files():
        text = path.read_bytes().decode("utf-8")
        for m in FORBIDDEN_RE.finditer(text):
            hits.append(f"{path}: {m.group(0)}")
    assert hits == [], f"forbidden tokens found: {hits}"


def test_no_conftest_or_testkit_imports_and_only_relative_sibling_imports() -> None:
    for path in sorted(LIFECYCLE_TEST_DIR.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert not FORBIDDEN_IMPORT_RE.search(text), f"forbidden import in {path}"
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module in ("helpers", "scenario_scripts"):
                raise AssertionError(f"bare sibling import {node.module} in {path}")
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name not in ("helpers", "scenario_scripts"), f"bare import in {path}"


def test_test_package_init_and_reference_gitattributes_present() -> None:
    init_file = LIFECYCLE_TEST_DIR / "__init__.py"
    assert init_file.is_file()
    lines = init_file.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1 and lines[0].startswith('"""') and lines[0].endswith('"""')

    ga = (LIFECYCLE_TEST_DIR / ".gitattributes").read_text(encoding="utf-8")
    assert "reference/*.jsonl -text" in ga
    assert "reference/*.json -text" in ga


def test_src_lifecycle_imports_no_oracle_and_no_third_party() -> None:
    allowed_roots = {
        "asyncio", "collections", "contextlib", "inspect", "re", "sys", "typing", "weakref",
        "__future__", "domain_harness", "_kernel", "_types",
    }
    for path in sorted(LIFECYCLE_SRC_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    assert root in allowed_roots, f"unexpected import {alias.name} in {path}"
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                root = node.module.split(".")[0]
                assert root in allowed_roots, f"unexpected import from {node.module} in {path}"
