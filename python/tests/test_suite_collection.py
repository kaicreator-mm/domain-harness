"""Static and collection guards: packaged test dirs, helpers in ``testkit`` / ``oracle_helpers``, no bare ``conftest``."""
from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import testkit

TESTS_DIR = Path(__file__).resolve().parent
VALIDATION_DIR = TESTS_DIR.parent / "validation"

_SHARED_HELPER_NAMES = ("testkit", "oracle_helpers")
_PACKAGE_ROOTS = ("tests", "validation")
_SUBPROCESS_CALLEES = frozenset({
    "subprocess.run",
    "subprocess.Popen",
    "subprocess.check_output",
    "subprocess.check_call",
    "subprocess.call",
    "asyncio.create_subprocess_exec",
    "asyncio.create_subprocess_shell",
})


def _python_files(*roots):
    self_path = Path(__file__).resolve()
    for root in roots:
        for path in sorted(root.rglob("*.py")):
            if path.resolve() != self_path:
                yield path


def _parse_or_offender(path: Path):
    try:
        source = path.read_text(encoding="utf-8")
        return source, ast.parse(source, filename=str(path)), None
    except (SyntaxError, UnicodeDecodeError, ValueError) as exc:
        return None, None, f"{path}: unparseable Python source: {exc}"


def _bare_conftest_offenders(tree: ast.AST, path: Path) -> list[str]:
    offenders = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "conftest" or alias.name.startswith("conftest."):
                    offenders.append(f"{path}:{node.lineno}: import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level == 0 and (module == "conftest" or module.startswith("conftest.")):
                names = ", ".join(alias.name for alias in node.names)
                offenders.append(f"{path}:{node.lineno}: from {module} import {names}")
    return offenders


def _dotted_helper_offenders(tree: ast.AST, path: Path) -> list[str]:
    offenders = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                if parts[0] in _PACKAGE_ROOTS or (len(parts) > 1 and any(p in _SHARED_HELPER_NAMES for p in parts)):
                    offenders.append(f"{path}:{node.lineno}: import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            parts = module.split(".") if module else []
            names = ", ".join(alias.name for alias in node.names)
            if node.level == 0:
                if (parts and parts[0] in _PACKAGE_ROOTS) or (
                    len(parts) > 1 and any(p in _SHARED_HELPER_NAMES for p in parts)
                ):
                    offenders.append(f"{path}:{node.lineno}: from {module} import {names}")
            elif any(p in _SHARED_HELPER_NAMES for p in parts) or any(
                alias.name in _SHARED_HELPER_NAMES for alias in node.names
            ):
                offenders.append(f"{path}:{node.lineno}: from {'.' * node.level}{module} import {names}")
    return offenders


def test_no_bare_conftest_import_anywhere():
    """No absolute ``import conftest`` / ``from conftest import ...`` in ``python/tests`` or ``python/validation``.

    Package-relative ``from .conftest import ...`` (``level > 0``) is allowed. AST-based so nested or
    multi-import statements cannot evade line regexes; files that fail to parse are violations.
    """
    offenders = []
    for path in _python_files(TESTS_DIR, VALIDATION_DIR):
        source, tree, error = _parse_or_offender(path)
        if error is not None:
            offenders.append(error)
            continue
        offenders.extend(_bare_conftest_offenders(tree, path))
    assert not offenders, "bare conftest imports found:\n" + "\n".join(offenders)


def test_shared_helpers_imported_by_bare_name_only():
    """``testkit`` / ``oracle_helpers`` must only be imported by bare name, never via ``tests.*`` / ``validation.*`` or relative paths."""
    offenders = []
    for path in _python_files(TESTS_DIR, VALIDATION_DIR):
        source, tree, error = _parse_or_offender(path)
        if error is not None:
            offenders.append(error)
            continue
        offenders.extend(_dotted_helper_offenders(tree, path))
    assert not offenders, (
        "test modules must import shared helpers by bare name (``from testkit import ...`` / "
        "``from oracle_helpers import ...``); dotted ``tests.*`` / ``validation.*`` / relative imports "
        "or imports of ``testkit`` / ``oracle_helpers`` create a second module object:\n" + "\n".join(offenders)
    )


def _is_sys_executable(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "sys"
        and node.attr == "executable"
    )


def _bytecode_offenders(*roots) -> list[str]:
    """Scan for subprocess calls launching ``sys.executable`` without a bytecode off-switch.

    AST-constant based (RV-FIX2-r3-1): a call counts as covered when its argument/keyword
    subtree contains either a string constant with value ``"-B"`` (any quoting) or a string
    constant with value ``"PYTHONDONTWRITEBYTECODE"`` (an env dict key or a plain constant).
    The old implementation matched the call's source text (``'"-B"' not in segment``), so a
    call written with single quotes (``'-B'``) was falsely flagged.
    """
    offenders = []
    for path in _python_files(*roots):
        source, tree, error = _parse_or_offender(path)
        if error is not None:
            offenders.append(error)
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if ast.unparse(node.func) not in _SUBPROCESS_CALLEES:
                continue
            subtrees = [*node.args, *(kw.value for kw in node.keywords)]
            uses_executable = any(
                any(_is_sys_executable(n) for n in ast.walk(subtree)) for subtree in subtrees
            )
            if not uses_executable:
                continue
            guarded = any(
                isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value in ("-B", "PYTHONDONTWRITEBYTECODE")
                for subtree in subtrees
                for n in ast.walk(subtree)
            )
            if not guarded:
                offenders.append(f"{path}:{node.lineno}: {ast.get_source_segment(source, node) or ''}")
    return offenders


def test_python_subprocesses_do_not_write_bytecode():
    """Subprocess calls launching ``sys.executable`` must pass ``"-B"`` or ``PYTHONDONTWRITEBYTECODE``.

    Scans ``python/tests/**`` and ``python/validation/**`` (skipping this guard file via ``_python_files``).
    The check compares AST string constants (quoting-style independent), not the call text.
    Known limitation: argv assembled indirectly via variables (e.g. ``subprocess.run(cmd, ...)`` where ``cmd``
    is built outside the call) does not contain ``sys.executable`` in the call subtree and is invisible
    to this static check; runtime cache hygiene (``sys.dont_write_bytecode`` / env / ``-B``) covers those paths.
    """
    offenders = _bytecode_offenders(TESTS_DIR, VALIDATION_DIR)
    assert not offenders, (
        "subprocess calls using sys.executable must include \"-B\" or PYTHONDONTWRITEBYTECODE:\n"
        + "\n".join(offenders)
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
    """Whole suite collects in one pytest invocation (``returncode == 0`` and ``N tests collected in ...s``).

    ``--collect-only`` cannot detect "module imports fine but receives a same-named attribute from a
    different conftest" (a colliding ``conftest`` module object that happens to export that name);
    that case is the responsibility of the static AST guards above, not this collection check.
    Requiring ``collected in`` rejects partial summaries such as ``886 tests collected, 1 error in ...``.
    """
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
    assert re.search(r"^\d+ tests? collected in\b", last_line), f"unexpected last line: {last_line!r}"
