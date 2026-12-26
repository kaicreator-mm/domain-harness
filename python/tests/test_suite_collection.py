"""Static and collection guards: packaged test dirs, helpers in ``testkit`` / ``oracle_helpers``, no bare ``conftest``."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import testkit

TESTS_DIR = Path(__file__).resolve().parent
VALIDATION_DIR = TESTS_DIR.parent / "validation"

# 拼接构造模式，避免守卫自身源码被正则命中。
BARE_CONFTEST_IMPORT = re.compile(rf"^\s*(?:from|import)\s+{'conftest'}\b")
# ``testkit`` 只能以裸名导入一次：``from tests.testkit`` / ``from ..testkit`` 会得到第二个模块对象。
DOTTED_TESTS_IMPORT = re.compile(rf"^\s*(?:from\s+{'tests'}(?:\.|\s|$)|import\s+{'tests'}(?:\.|\s|$))")
PARENT_RELATIVE_IMPORT = re.compile(r"^\s*from\s+\.\.")


def _python_files(*roots):
    self_path = Path(__file__).resolve()
    for root in roots:
        for path in sorted(root.rglob("*.py")):
            if path.resolve() != self_path:
                yield path


def test_no_bare_conftest_import_anywhere():
    offenders = []
    for path in _python_files(TESTS_DIR, VALIDATION_DIR):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if BARE_CONFTEST_IMPORT.match(line):
                offenders.append(f"{path}:{lineno}: {line.strip()}")
    assert not offenders, "bare conftest imports found:\n" + "\n".join(offenders)


def test_shared_helpers_imported_by_bare_name_only():
    offenders = []
    for path in _python_files(TESTS_DIR):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if DOTTED_TESTS_IMPORT.match(line) or PARENT_RELATIVE_IMPORT.match(line):
                offenders.append(f"{path}:{lineno}: {line.strip()}")
    assert not offenders, (
        "test modules must import shared helpers by bare name (``from testkit import ...``); "
        "dotted ``tests.*`` / parent-relative imports create a second module object:\n" + "\n".join(offenders)
    )


def test_test_directories_are_packages():
    missing = []
    for root in (TESTS_DIR, VALIDATION_DIR):
        for directory in (root, *root.rglob("*")):
            if not directory.is_dir() or "__pycache__" in directory.parts:
                continue
            has_py_file = any(child.is_file() and child.suffix == ".py" for child in directory.iterdir())
            if has_py_file and not (directory / "__init__.py").is_file():
                missing.append(str(directory))
    assert not missing, "directories with .py files missing __init__.py:\n" + "\n".join(missing)


def test_testkit_exports():
    assert testkit is not None
    for name in ("TESTS_DIR", "PYTHON_DIR", "REFERENCE_PATH", "DOUBLES_PATH", "run_reference"):
        assert hasattr(testkit, name), f"testkit missing export {name}"


@pytest.mark.parametrize(
    "paths",
    [
        ("python",),
        ("python/validation/oracle/", "python/tests/"),
        ("python/tests/", "python/validation/oracle/"),
    ],
    ids=["whole_tree", "oracle_first", "tests_first"],
)
def test_whole_python_suite_collects_in_one_run(paths):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "--collect-only",
            *paths,
        ],
        cwd=str(testkit.PYTHON_DIR.parent),
        capture_output=True,
        text=True,
        env=env,
        timeout=300,
    )
    assert result.returncode == 0, f"returncode={result.returncode}\n{result.stdout}\n{result.stderr}"
    non_empty_lines = [line for line in result.stdout.splitlines() if line.strip()]
    last_line = non_empty_lines[-1] if non_empty_lines else ""
    assert re.search(r"^\d+ tests? collected\b", last_line), f"unexpected last line: {last_line!r}"
