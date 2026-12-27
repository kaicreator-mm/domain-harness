"""运行时执行类型样例并用 AST / get_type_hints 核对公开类型签名齐全。"""
from __future__ import annotations

import ast
import typing
from pathlib import Path

from domain_harness.files import (
    JsonReader,
    StandardFileOutcome,
    StandardJsonValue,
    YamlReader,
    read_json,
    read_yaml,
    write_json,
    write_yaml,
)

from . import typing_assertions

TYPING_SAMPLE_PATH = Path(typing_assertions.__file__).resolve()


def test_run_typing_samples_runtime() -> None:
    result = typing_assertions.check_callable_types()
    assert result["rj"] == {"kind": "SUCCEEDED", "value": {"a": [1.0, None]}}
    assert result["ry"] == {"kind": "SUCCEEDED", "value": {"a": [1.0, None]}}
    assert result["wj"] == {"kind": "SUCCEEDED", "value": '{\n  "名称": "样例",\n  "items": [\n    1,\n    1.5,\n    true,\n    null,\n    [\n      "嵌套"\n    ]\n  ],\n  "空": []\n}\n'}
    assert result["wy"] == {"kind": "SUCCEEDED", "value": "null\n"}
    assert result["jrr"] == {"kind": "SUCCEEDED", "value": []}
    assert result["jrw"] == {"kind": "SUCCEEDED", "value": "[]\n"}
    assert result["yrr"] == {"kind": "SUCCEEDED", "value": []}
    assert result["yrw"] == {"kind": "SUCCEEDED", "value": "中文\n"}
    # unknown 分支 narrowing 运行
    unknown_narrowed = typing_assertions.narrow_outcome_sample(read_json(None))  # type: ignore[arg-type]
    assert unknown_narrowed == "DH_STD_FILE_INPUT:Invalid file input"
    failed_narrowed = typing_assertions.narrow_outcome_sample(read_json("bad"))
    assert failed_narrowed == "DH_STD_FILE_INVALID"


def test_ast_covers_assert_type_and_all_public_names() -> None:
    tree = ast.parse(TYPING_SAMPLE_PATH.read_text(encoding="utf-8"))
    assert_type_calls = [
        n for n in ast.walk(tree)
        if isinstance(n, ast.Call) and (
            (isinstance(n.func, ast.Name) and n.func.id == "assert_type")
            or (isinstance(n.func, ast.Attribute) and n.func.attr == "assert_type")
        )
    ]
    assert len(assert_type_calls) >= 12
    dump = ast.dump(tree)
    for name in (
        "read_json", "read_yaml", "write_json", "write_yaml",
        "JsonReader", "YamlReader", "StandardJsonValue", "StandardFileOutcome", "assert_type",
    ):
        assert name in dump


def test_public_annotations_resolvable_via_get_type_hints() -> None:
    for fn, param, param_type, ret_type in [
        (read_json, "source", str, StandardFileOutcome[StandardJsonValue]),
        (read_yaml, "source", str, StandardFileOutcome[StandardJsonValue]),
        (write_json, "value", StandardJsonValue, StandardFileOutcome[str]),
        (write_yaml, "value", StandardJsonValue, StandardFileOutcome[str]),
        (JsonReader.read, "source", str, StandardFileOutcome[StandardJsonValue]),
        (YamlReader.read, "source", str, StandardFileOutcome[StandardJsonValue]),
        (JsonReader.write, "value", StandardJsonValue, StandardFileOutcome[str]),
        (YamlReader.write, "value", StandardJsonValue, StandardFileOutcome[str]),
    ]:
        hints = typing.get_type_hints(fn)
        assert hints[param] is param_type
        assert hints["return"] == ret_type
        assert not isinstance(hints["return"], str)
