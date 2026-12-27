"""API.tsv 中 B04 全部 3 项声明与成员的表面核对（结合 inventory.json 的完整签名/归属）。"""
from __future__ import annotations

import importlib
import inspect
import tomllib
import types
import typing
from pathlib import Path

import dh_oracle.inventory as oracle_inventory
import pytest
from domain_harness import base

from .helpers import API_TSV_PATH, INVENTORY_PATH, PYTHON_DIR, REPO_ROOT, TS_SRC_DIR


def _b04_rows() -> list[dict[str, str]]:
    rel = Path("docs/implementation/python/0.1.0/API.tsv")
    path = rel if rel.is_file() else API_TSV_PATH
    rows = [r for r in oracle_inventory.load_api_tsv(str(path)) if r["task"] == "B04"]
    return rows


ROWS = _b04_rows()
INVENTORY = oracle_inventory.load_inventory(str(INVENTORY_PATH))
EXPORTS_BY_NAME = INVENTORY.by_name()


def _py_member_name(member: str) -> str:
    return "aclose" if member == "[Symbol.asyncDispose]" else member


def test_api_tsv_b04_declares_exactly_the_three_contract_items() -> None:
    assert len(ROWS) == 3
    by_ts = {r["ts"]: r for r in ROWS}
    assert set(by_ts) == {"BoundedExpressionElement", "ExpressionLimits", "ExpressionScalar"}
    assert by_ts["BoundedExpressionElement"]["kind"] == "class"
    assert by_ts["ExpressionLimits"]["kind"] == "type"
    assert by_ts["ExpressionScalar"]["kind"] == "type"
    for r in ROWS:
        assert r["python"] == r["ts"]
        assert r["family"] == "expression"
        assert {"ts", "python", "kind", "source", "members"} <= set(r.keys())


def test_source_lines_match_inventory_and_ts_source() -> None:
    for row in ROWS:
        export = EXPORTS_BY_NAME[row["ts"]]
        assert oracle_inventory.verify_source_line(TS_SRC_DIR, row, export) is True, row["source"]


def test_every_b04_python_name_importable_and_exported() -> None:
    mod = importlib.import_module("domain_harness.expression")
    assert mod.__package__ == "domain_harness.expression"
    for row in ROWS:
        name = row["python"]
        assert hasattr(mod, name), f"domain_harness.expression missing {name}"
        assert name in mod.__all__, f"{name} missing from __all__"
        obj = getattr(mod, name)
        assert obj is not None


def test_class_and_function_callability_members_and_constructibility() -> None:
    mod = importlib.import_module("domain_harness.expression")
    for row in ROWS:
        kind = row["kind"]
        obj = getattr(mod, row["python"])
        export = EXPORTS_BY_NAME[row["ts"]]
        assert export["form"] == kind, (row["ts"], export["form"], kind)

        # API.tsv members 列逐项核对（含 static / [Symbol.asyncDispose] 映射规则）。
        for scope, member in oracle_inventory.api_members(row):
            py_name = _py_member_name(member)
            assert hasattr(obj, py_name), f"{row['python']} missing member {py_name}"
            m_obj = inspect.getattr_static(obj, py_name)
            if scope == "static":
                assert isinstance(m_obj, (staticmethod, classmethod)), f"{py_name} should be static"
                assert callable(getattr(obj, py_name))
            else:
                assert callable(getattr(obj, py_name)) or not isinstance(m_obj, type)

        # inventory.json 的完整直接成员与 scope 核对（不只看 API.tsv 摘要或导出个数）。
        inv_members = oracle_inventory.member_index(export)
        for (scope, m_name), m_meta in inv_members.items():
            py_name = _py_member_name(m_name)
            if kind == "class":
                assert hasattr(obj, py_name), f"{row['python']} missing inventory member {py_name}"
                if m_meta["kind"] == "method":
                    target = getattr(obj, py_name)
                    assert callable(target)
                    if scope == "instance":
                        assert not isinstance(inspect.getattr_static(obj, py_name), staticmethod)
                    elif scope == "static":
                        assert isinstance(inspect.getattr_static(obj, py_name), staticmethod)
            elif kind == "type" and scope == "contract" and m_meta["kind"] == "property":
                hints = typing.get_type_hints(obj)
                assert py_name in hints, f"{row['python']} missing typed property {py_name}"
                if not m_meta["optional"]:
                    assert py_name in obj.__required_keys__
                else:
                    assert py_name in obj.__optional_keys__

        if kind == "class":
            assert isinstance(obj, type) and callable(obj)
            # 受信对象若不可直接构造则只能经工厂签发；本任务 BoundedExpressionElement 在
            # inventory.json 中 access == 'public' 且有公开无参构造签名 '(): BoundedExpressionElement'，
            # 因此契约允许且要求可直接构造。
            access = export.get("access")
            constructible = access in ("public", "borrowed") and any(
                s.replace(" ", "").startswith("():") for s in export["signatures"]
            )
            if constructible:
                inst = obj()
                assert isinstance(inst, obj)
            else:
                with pytest.raises(TypeError):
                    obj()
                assert any(
                    isinstance(inspect.getattr_static(obj, m["name"], None), (staticmethod, classmethod))
                    for m in export["members"]
                )


def test_bounded_expression_element_members_and_signature_details() -> None:
    from domain_harness.expression import BoundedExpressionElement, ExpressionError

    export = EXPORTS_BY_NAME["BoundedExpressionElement"]
    assert export["signatures"] == ["(): BoundedExpressionElement"]
    assert export["access"] == "public"
    assert len(export["members"]) == 1
    m = export["members"][0]
    assert m["name"] == "evaluate" and m["scope"] == "instance" and m["kind"] == "method"
    assert m["optional"] is False and m["readonly"] is False
    assert "options?: Partial<ExpressionLimits>" in m["signature"]
    assert m["calls"] == [
        "(astJson: string, inputJson: string, options?: Partial<ExpressionLimits>): ExpressionScalar"
    ]

    # Python evaluate 的签名与注解核对。
    sig = inspect.signature(BoundedExpressionElement.evaluate)
    params = list(sig.parameters.values())
    assert [p.name for p in params] == ["self", "ast_json", "input_json", "options"]
    assert params[0].kind == inspect.Parameter.POSITIONAL_OR_KEYWORD
    assert params[1].kind == inspect.Parameter.POSITIONAL_OR_KEYWORD and params[1].default is inspect.Parameter.empty
    assert params[2].default is inspect.Parameter.empty
    assert params[3].default is base.UNDEFINED  # 可选参数使用 base.UNDEFINED 哨兵

    hints = typing.get_type_hints(BoundedExpressionElement.evaluate)
    assert hints["ast_json"] is str
    assert hints["input_json"] is str
    assert "return" in hints and "options" in hints
    options_args = typing.get_args(hints["options"])
    assert base.Undefined in options_args
    from collections.abc import Mapping as AbcMapping

    assert AbcMapping[str, object] in options_args
    # 返回类型注解与 ExpressionScalar 一致。
    from domain_harness.expression import ExpressionScalar

    assert hints["return"] == ExpressionScalar

    # 无参直接实例化可用且实例无实例状态槽。
    el = BoundedExpressionElement()
    assert el.evaluate('{"op":"literal","value":true}', "{}") is True
    assert isinstance(ExpressionError("EXPRESSION_LIMIT"), TypeError)


def test_expression_limits_and_expression_scalar_type_proofs() -> None:
    from domain_harness.expression import ExpressionLimits, ExpressionScalar

    limits_row = next(r for r in ROWS if r["python"] == "ExpressionLimits")
    scalar_row = next(r for r in ROWS if r["python"] == "ExpressionScalar")
    assert limits_row["kind"] == "type" and scalar_row["kind"] == "type"
    assert oracle_inventory.api_members(limits_row) == []
    assert oracle_inventory.api_members(scalar_row) == []

    # ExpressionLimits：TypedDict，6 个非可选 number 字段，运行时注解不是字符串。
    limits_hints = typing.get_type_hints(ExpressionLimits)
    inv_limits_members = {
        m["name"] for m in EXPORTS_BY_NAME["ExpressionLimits"]["members"]
    }
    expected_keys = {
        "maxAstNodes", "maxAstDepth", "maxInputBytes",
        "maxOperations", "maxPathSegments", "maxStringBytes",
    }
    assert inv_limits_members == expected_keys
    assert set(limits_hints) == expected_keys
    assert set(ExpressionLimits.__annotations__) == expected_keys
    assert ExpressionLimits.__required_keys__ == frozenset(expected_keys)
    assert ExpressionLimits.__optional_keys__ == frozenset()
    for k, tp in limits_hints.items():
        assert tp is int, (k, tp)
        assert ExpressionLimits.__annotations__[k] is int

    # ExpressionScalar：字符串/数值/布尔/空值类型别名，运行时可解析且可判型。
    assert typing.get_origin(ExpressionScalar) is types.UnionType
    args = typing.get_args(ExpressionScalar)
    assert args, "ExpressionScalar must be a non-empty union type alias"
    assert all(not isinstance(a, str) for a in args)
    assert str in args and float in args and bool in args and type(None) in args
    for good in ["s", 1, 1.5, True, False, None]:
        assert isinstance(good, ExpressionScalar)
    for bad in [[1], {"a": 1}, object()]:
        assert not isinstance(bad, ExpressionScalar)


def test_wheel_packaging_configuration_includes_expression_subpackage() -> None:
    pyproject = tomllib.loads((PYTHON_DIR / "pyproject.toml").read_text(encoding="utf-8"))
    wheel_pkgs = pyproject["tool"]["hatch"]["build"]["targets"]["wheel"]["packages"]
    assert "src/domain_harness" in wheel_pkgs
    pkg_init = PYTHON_DIR / "src" / "domain_harness" / "expression" / "__init__.py"
    assert pkg_init.is_file()
    assert (PYTHON_DIR / "src" / "domain_harness" / "py.typed").is_file()
    # 根包 __init__.py 位于同一 src/domain_harness 下，因此子包随包发布；仓库写集未越界到根 __init__。
    assert pkg_init.resolve().parents[1] == (REPO_ROOT / "python" / "src" / "domain_harness").resolve()
