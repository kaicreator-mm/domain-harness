"""B03 公开表面核对：API.tsv 全部 15 项声明、inventory 成员/可选性/签名、typing 注解与声明位置。

导入 ``domain_harness.query`` 放在测试体内（模块收集期不绑定父包 ``query`` 属性，
使 A02 ``test_skeleton`` 在整目录收集时仍可独立判定）。
"""
from __future__ import annotations

import inspect
import typing
from pathlib import Path
from typing import Literal, get_args, get_origin, get_type_hints

import pytest
from dh_oracle import inventory as oracle_inventory

WORKTREE_ROOT = Path(__file__).resolve().parents[3]
API_TSV_ARG = "docs/implementation/python/0.1.0/API.tsv"
INVENTORY_PATH = WORKTREE_ROOT / "python" / "validation" / "oracle" / "reference" / "inventory.json"
TS_SRC_DIR = WORKTREE_ROOT / "packages" / "domain-harness" / "src"

EXPECTED_PYTHON_NAMES = {
    "BoundedQueryElement", "BoundedQueryLimits", "BoundedQueryResult", "BoundedQueryTruncationReason",
    "GraphPath", "GraphQueryElement", "GraphQueryLimits", "GraphQueryOptions", "GraphQueryResult",
    "TypedGraphEdge", "VectorCandidate", "VectorMatch", "VectorQueryElement", "VectorQueryOptions",
    "VectorQueryResult",
}
EXPECTED_CLASS_METHOD_PARAMS = {
    "BoundedQueryElement": {"select": ["self", "source", "predicate", "limits"]},
    "VectorQueryElement": {"search": ["self", "source", "query", "in_scope", "options"]},
    "GraphQueryElement": {"search": ["self", "edges", "options"]},
}


def _api_rows() -> list[dict[str, str]]:
    api_tsv = Path(API_TSV_ARG)
    if not api_tsv.is_file():
        api_tsv = WORKTREE_ROOT / API_TSV_ARG
    return [r for r in oracle_inventory.load_api_tsv(str(api_tsv)) if r["task"] == "B03"]


ROWS = _api_rows()


def _query_module():
    import domain_harness.query as query_mod

    return query_mod


def test_api_tsv_b03_row_shape_and_all_15_names_exported() -> None:
    assert len(ROWS) == 15
    assert sum(1 for r in ROWS if r["kind"] == "class") == 3
    assert sum(1 for r in ROWS if r["kind"] == "type") == 12
    assert {r["python"] for r in ROWS} == EXPECTED_PYTHON_NAMES
    assert {r["ts"] for r in ROWS} == EXPECTED_PYTHON_NAMES

    query_mod = _query_module()
    assert set(query_mod.__all__) == EXPECTED_PYTHON_NAMES
    for row in ROWS:
        assert hasattr(query_mod, row["python"]), f"domain_harness.query missing {row['python']}"
        assert row["python"] in query_mod.__all__

    # 根包导出入口属于 G01，本任务不在根包重导出 15 个名字。
    import domain_harness

    for name in EXPECTED_PYTHON_NAMES:
        assert not hasattr(domain_harness, name), f"{name} must not be re-exported from domain_harness root before G01"


@pytest.mark.parametrize("row", ROWS, ids=lambda r: r["python"])
def test_every_api_tsv_row_members_kinds_and_types(row: dict[str, str]) -> None:
    query_mod = _query_module()
    inv = oracle_inventory.load_inventory(INVENTORY_PATH)
    export = inv.by_name()[row["ts"]]
    assert export["form"] == row["kind"], f"{row['ts']} kind mismatch"
    assert row["kind"] == export["form"]

    # API.tsv source 列指向固定 TS 源文件的具体声明行。
    assert oracle_inventory.verify_source_line(TS_SRC_DIR, row, export)

    obj = getattr(query_mod, row["python"])
    declared_members = oracle_inventory.api_members(row)

    if row["kind"] == "class":
        # class 本身必须可调用，且 B03 三个类的 inventory access 均为 public、可零参直接构造。
        assert isinstance(obj, type)
        assert callable(obj)
        assert export["access"] == "public"
        assert export["signatures"] == [f"(): {row['ts']}"]
        instance = obj()
        assert isinstance(instance, obj)

        # inventory 中的 instance/static 成员逐项在 Python 类上验证归属、可调用性与注解。
        for member in export["members"]:
            raw_name = member["name"]
            py_name = "aclose" if raw_name == "[Symbol.asyncDispose]" else raw_name
            if member["scope"] == "static":
                raw_attr = inspect.getattr_static(obj, py_name, None)
                assert isinstance(raw_attr, (staticmethod, classmethod)), f"{row['python']}.{py_name} must be static"
                attr = getattr(obj, py_name)
            else:
                raw_attr = inspect.getattr_static(obj, py_name, None)
                assert inspect.isfunction(raw_attr), f"{row['python']}.{py_name} must be instance method"
                attr = getattr(instance, py_name)
                assert callable(attr)
            assert member["kind"] == "method"
            hints = get_type_hints(getattr(obj, py_name))
            assert "return" in hints and hints["return"] is not None

        # API.tsv 直接成员摘要中的每一个名字都在实例上存在且可调用
        for scope, member_name in declared_members:
            py_name = "aclose" if member_name == "[Symbol.asyncDispose]" else member_name
            if scope == "static":
                assert hasattr(obj, py_name) and callable(getattr(obj, py_name))
            else:
                assert hasattr(instance, py_name) and callable(getattr(instance, py_name))
            assert member_name in {m["name"] for m in export["members"]}

        expected_params = EXPECTED_CLASS_METHOD_PARAMS[row["python"]]
        for method_name, params in expected_params.items():
            method = getattr(obj, method_name)
            sig = inspect.signature(method)
            assert list(sig.parameters) == params, f"{row['python']}.{method_name} params {list(sig.parameters)}"
            for p in sig.parameters.values():
                assert p.kind in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)
            hints = get_type_hints(method)
            assert set(params[1:]) <= set(hints), f"{method_name} missing parameter type hints"
            assert "return" in hints
        if row["python"] == "VectorQueryElement":
            # 方法名与回调参数转蛇形：inScope -> in_scope，且不残留 camelCase 形参。
            assert "inScope" not in inspect.signature(obj.search).parameters

    elif row["kind"] == "type":
        assert export["form"] == "type"
        if typing.is_typeddict(obj):
            hints = get_type_hints(obj, include_extras=True)
            assert obj.__annotations__  # __annotations__ 直接证明字段存在
            contract_members = [m for m in export["members"] if m["scope"] == "contract"]
            expected_fields = {m["name"] for m in contract_members}
            assert set(hints) == expected_fields, f"{row['python']} fields {set(hints)} != {expected_fields}"

            expected_required = {m["name"] for m in contract_members if not m["optional"]}
            expected_optional = {m["name"] for m in contract_members if m["optional"]}
            assert set(obj.__required_keys__) == expected_required, (
                f"{row['python']} required keys {obj.__required_keys__} != {expected_required}"
            )
            assert set(obj.__optional_keys__) == expected_optional
            for field_type in hints.values():
                assert field_type is not None and field_type is not type(None)

            for opt_key in expected_optional:
                assert get_origin(obj.__annotations__[opt_key]) is typing.NotRequired
            for req_key in expected_required:
                assert get_origin(obj.__annotations__[req_key]) is not typing.NotRequired

            if row["python"] == "TypedGraphEdge":
                assert hints == {"from": str, "to": str, "type": str}
            if row["python"] == "VectorQueryOptions":
                assert set(get_args(hints["metric"])) == {"COSINE", "L2"}
            if row["python"] == "GraphQueryOptions":
                assert set(get_args(hints["direction"])) == {"OUT", "IN", "BOTH"}

        else:
            # BoundedQueryTruncationReason 是 Literal 类型别名
            assert obj is not None
            assert get_origin(obj) is Literal
            assert set(get_args(obj)) == {"VISIT_LIMIT", "RESULT_LIMIT"}
            assert export["definition"].endswith("'VISIT_LIMIT' | 'RESULT_LIMIT'")
