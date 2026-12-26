"""类型样例 ``typing_samples.py`` 的执行、AST 覆盖检查与类型域负例核对。"""
from __future__ import annotations

import ast
import typing
from pathlib import Path

import pytest

from domain_harness.cli import CliAbortSignal, CliElement, CliError, CliRunOptions

from . import typing_samples
from .helpers import py_argv, python_exe, run_async

TYPING_SAMPLE_PATH = Path(typing_samples.__file__).resolve()

REQUIRED_TYPE_NAMES = {"CliElement", "CliRunOptions", "CliAbortSignal", "UNDEFINED"}


def test_typing_samples_execute_and_cover_required_names() -> None:
    typing_samples.check_sync_types()
    result = run_async(typing_samples.check_async_types(executable=python_exe(), args=py_argv("echo")))
    assert result == "typed-input"

    tree = ast.parse(TYPING_SAMPLE_PATH.read_text(encoding="utf-8"), filename=str(TYPING_SAMPLE_PATH))
    assert_type_calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "assert_type"
    ]
    assert len(assert_type_calls) >= 12, f"expected at least 12 assert_type calls, got {len(assert_type_calls)}"

    referenced = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert not (REQUIRED_TYPE_NAMES - referenced), f"missing referenced names: {REQUIRED_TYPE_NAMES - referenced}"


def test_typing_negative_shapes_not_advertised_in_hints() -> None:
    hints = typing.get_type_hints(CliRunOptions)
    # Wrong static shapes must not be advertised as valid option field types.
    assert hints["stdin"] is not bytes and hints["stdin"] is not int
    assert hints["maxInputBytes"] is not str and hints["maxInputBytes"] is not bool
    assert CliRunOptions.__optional_keys__ != frozenset()

    run_hints = typing.get_type_hints(CliElement.run)
    assert run_hints["return"] is str and run_hints["return"] is not dict
    assert run_hints["file"] is str

    # Runtime validation rejects shapes the static type hints forbid.
    cli = CliElement()
    with pytest.raises(CliError, match="^CLI_INVALID_INPUT$"):
        run_async(cli.run(python_exe(), ["-B", "-c", "pass"], {"stdin": 123}))  # type: ignore[typeddict-item]

    with pytest.raises(CliError, match="^CLI_SPAWN$"):
        run_async(cli.run(python_exe(), ["-B", "-c", "pass", 99]))  # type: ignore[list-item]

    sig_hints = typing.get_type_hints(CliAbortSignal)
    assert sig_hints["aborted"] is bool
