"""B02 API.tsv 全部 8 项声明的表面核对（含 inventory 成员、签名、类型注解、来源行号与工厂/构造规则）。"""
from __future__ import annotations

import inspect
import typing
from pathlib import Path

import dh_oracle
from dh_oracle import inventory as oracle_inventory

import domain_harness
import domain_harness.files as files_pkg

from . import helpers


def _load_b02_rows() -> list[dict[str, str]]:
    rel = "docs/implementation/python/0.1.0/API.tsv"
    path = rel if Path(rel).is_file() else str(helpers.API_TSV_PATH)
    rows = [r for r in dh_oracle.inventory.load_api_tsv(path) if r["task"] == "B02"]
    assert len(rows) == 8
    return rows


B02_ROWS = _load_b02_rows()
INVENTORY = oracle_inventory.load_inventory(helpers.INVENTORY_JSON_PATH)


def test_api_tsv_b02_exact_table_and_root_cleanliness() -> None:
    expected = {
        ("JsonReader", "JsonReader", "class", "standard-files.ts:148", "read,write"),
        ("StandardFileOutcome", "StandardFileOutcome", "type", "standard-files.ts:16", "-"),
        ("StandardJsonValue", "StandardJsonValue", "type", "standard-files.ts:7", "-"),
        ("YamlReader", "YamlReader", "class", "standard-files.ts:156", "read,write"),
        ("readJson", "read_json", "function", "standard-files.ts:127", "-"),
        ("readYaml", "read_yaml", "function", "standard-files.ts:132", "-"),
        ("writeJson", "write_json", "function", "standard-files.ts:137", "-"),
        ("writeYaml", "write_yaml", "function", "standard-files.ts:142", "-"),
    }
    got = {(r["ts"], r["python"], r["kind"], r["source"], r["members"]) for r in B02_ROWS}
    assert got == expected
    assert len(got) == 8
    for r in B02_ROWS:
        assert r["family"] == "structured-data"
        # G01 统一汇合根包导出；B02 不污染根包公共属性
        assert not hasattr(domain_harness, r["python"])
    # 非私有导出名恰好为 8 个合同名（无意外公共泄漏）
    public_names = sorted(n for n in dir(files_pkg) if not n.startswith("_"))
    assert public_names == sorted(r["python"] for r in B02_ROWS)
    assert set(files_pkg.__all__) == {r["python"] for r in B02_ROWS}


def test_surface_declarations_members_signatures_and_sources() -> None:
    inv_by_name = INVENTORY.by_name()
    for row in B02_ROWS:
        assert hasattr(files_pkg, row["python"]), f"missing export {row['python']}"
        obj = getattr(files_pkg, row["python"])
        export = inv_by_name[row["ts"]]
        assert export["form"] == row["kind"], f"{row['ts']} form mismatch"
        assert oracle_inventory.verify_source_line(helpers.TS_SRC_DIR, row, export), (
            f"source line mismatch for {row['ts']} at {row['source']}"
        )
        members = oracle_inventory.api_members(row)

        if row["kind"] == "class":
            assert inspect.isclass(obj) and callable(obj)
            # 构造规则：inventory access == 'public' 且签名为无参公开构造 -> 可直接构造；
            # 若 access 非公开（工厂/借出受信对象）则要求不能随意公开构造且存在工厂签名。
            if export.get("access") == "public":
                assert export.get("signatures") == [f"(): {row['ts']}"]
                params = list(inspect.signature(obj).parameters.values())
                assert params == []
                inst = obj()
            else:  # pragma: no cover - B02 两个类均为 public
                assert export.get("signatures")
                inst = None

            # API.tsv members 列 + inventory 全量直接成员核对
            api_member_names = {name for _scope, name in members}
            assert api_member_names == {"read", "write"}
            for scope, mname in members:
                if scope is not None:
                    assert scope == "instance"
                assert hasattr(obj, mname), f"{row['python']} missing member {mname}"
                raw_attr = inspect.getattr_static(obj, mname)
                assert not isinstance(raw_attr, (staticmethod, classmethod, property)), (
                    f"{mname} must be a plain instance method"
                )
                assert inspect.isfunction(getattr(obj, mname))

            inv_members = {m["name"]: m for m in export["members"]}
            assert set(inv_members) == {"read", "write"}
            for mname, sig_param, expected_param_type, ret_hint in [
                ("read", "source", str, files_pkg.StandardFileOutcome[files_pkg.StandardJsonValue]),
                ("write", "value", files_pkg.StandardJsonValue, files_pkg.StandardFileOutcome[str]),
            ]:
                m = inv_members[mname]
                assert m["scope"] == "instance" and m["kind"] == "method"
                assert m["readonly"] is False and m["optional"] is False
                assert m["calls"]
                method = getattr(obj, mname)
                sig = inspect.signature(method)
                param_names = [p.name for p in sig.parameters.values()]
                assert param_names == ["self", sig_param]
                hints = typing.get_type_hints(method)
                assert hints[sig_param] is expected_param_type
                assert hints["return"] == ret_hint

            if inst is not None:
                # 行为核对：方法确实走对应函数实现，且实例可复用
                if row["ts"] == "JsonReader":
                    assert inst.read('{"k":1}') == files_pkg.read_json('{"k":1}')
                    assert inst.write({"k": 1}) == files_pkg.write_json({"k": 1})
                    assert inst.read('{"k":2}')["value"] == {"k": 2.0}
                else:
                    assert inst.read("k: 3\n") == files_pkg.read_yaml("k: 3\n")
                    assert inst.write({"k": 3}) == files_pkg.write_yaml({"k": 3})
                    assert inst.read("k: 4\n")["value"] == {"k": 4.0}

        elif row["kind"] == "function":
            assert callable(obj) and inspect.isfunction(obj) and not inspect.isclass(obj)
            assert export["signatures"] and export["members"] == []
            assert members == []
            expected_arg = "source" if row["python"].startswith("read_") else "value"
            sig = inspect.signature(obj)
            params = list(sig.parameters.values())
            assert len(params) == 1 and params[0].name == expected_arg
            assert params[0].default is inspect.Parameter.empty
            hints = typing.get_type_hints(obj)
            assert set(hints) == {expected_arg, "return"}
            assert hints[expected_arg] is (str if expected_arg == "source" else files_pkg.StandardJsonValue)
            expected_ret = (
                files_pkg.StandardFileOutcome[files_pkg.StandardJsonValue]
                if expected_arg == "source"
                else files_pkg.StandardFileOutcome[str]
            )
            assert hints["return"] == expected_ret

        else:  # kind == 'type'
            assert not inspect.isfunction(obj) and not inspect.isclass(obj)
            assert members == [] and oracle_inventory.api_members(row) == []
            assert export["form"] == "type" and export["signatures"] == []
            definition = export["definition"]
            if row["ts"] == "StandardJsonValue":
                assert "null" in definition and "boolean" in definition and "readonly StandardJsonValue[]" in definition
                assert export["members"] == []
            else:
                assert "'SUCCEEDED'" in definition and "'UNKNOWN'" in definition and "'FAILED'" in definition
                assert [m["name"] for m in export["members"]] == ["kind"]


def test_type_aliases_introspection_proves_structure() -> None:
    import types

    # StandardJsonValue：PEP 695 惰性递归联合包含 null/bool/int/float/str/list/dict
    sj = files_pkg.StandardJsonValue
    assert isinstance(sj, typing.TypeAliasType) and sj.__name__ == "StandardJsonValue"
    sj_body = sj.__value__
    assert typing.get_origin(sj_body) in (types.UnionType, typing.Union)
    args = typing.get_args(sj_body)
    flat_args = {typing.get_origin(a) or a for a in args}
    assert {type(None), bool, int, float, str, list, dict} <= flat_args
    list_args = [a for a in args if typing.get_origin(a) is list]
    dict_args = [a for a in args if typing.get_origin(a) is dict]
    assert len(list_args) == 1 and typing.get_args(list_args[0]) == (sj,)
    assert len(dict_args) == 1 and typing.get_args(dict_args[0]) == (str, sj)

    # StandardFileOutcome：泛型 PEP 695 类型别名，三态 TypedDict 联合，字段经 get_type_hints/__annotations__ 验证
    so = files_pkg.StandardFileOutcome
    assert isinstance(so, typing.TypeAliasType) and so.__name__ == "StandardFileOutcome"
    assert len(so.__type_params__) == 1  # 泛型参数 T 对应 TS StandardFileOutcome<T>
    so_body = so.__value__
    assert typing.get_origin(so_body) in (types.UnionType, typing.Union)
    arms = typing.get_args(so_body)
    assert len(arms) == 3
    seen_kinds = set()
    field_hints_by_kind = {}
    for arm in arms:
        origin_arm = typing.get_origin(arm) or arm
        assert typing.is_typeddict(origin_arm)
        hints = typing.get_type_hints(origin_arm)
        ann = getattr(origin_arm, "__annotations__", {})
        assert "kind" in hints and "kind" in ann
        kind_lit = typing.get_args(hints["kind"])
        assert len(kind_lit) == 1 and isinstance(kind_lit[0], str)
        seen_kinds.add(kind_lit[0])
        field_hints_by_kind[kind_lit[0]] = hints

    assert seen_kinds == {"SUCCEEDED", "UNKNOWN", "FAILED"}
    assert set(field_hints_by_kind["SUCCEEDED"]) == {"kind", "value"}
    assert set(field_hints_by_kind["UNKNOWN"]) == {"kind", "unknownReason"}
    assert set(field_hints_by_kind["FAILED"]) == {"kind", "failure"}

    for branch, key in (("UNKNOWN", "unknownReason"), ("FAILED", "failure")):
        reason_type = field_hints_by_kind[branch][key]
        rh = typing.get_type_hints(reason_type)
        assert rh == {"code": str, "message": str}
        assert "__annotations__" in reason_type.__dict__ or hasattr(reason_type, "__annotations__")


def test_inventory_full_consistency_for_b02_exports() -> None:
    # inventory.json 中 B02 的导出名称与 inventory form/access 与 API.tsv 完全对齐
    by_name = INVENTORY.by_name()
    for row in B02_ROWS:
        export = by_name[row["ts"]]
        assert export["form"] == row["kind"]
        assert export.get("family") == "structured-data"
        assert Path(export["file"]).name == "standard-files.d.ts"
