"""B02 合同级手工期望测试：依据 ``standard-files.ts`` 与 L3 验收直接写下的期望（非由 Python 输出反推）。"""
from __future__ import annotations

import math

import pytest
from domain_harness.base import UNDEFINED

from domain_harness.files import (
    JsonReader,
    YamlReader,
    read_json,
    read_yaml,
    write_json,
    write_yaml,
)

LIMIT = 1_048_576
FAIL_INVALID = {
    "kind": "FAILED",
    "failure": {"code": "DH_STD_FILE_INVALID", "message": "Invalid or unsafe file value"},
}
FAIL_SIZE = {
    "kind": "FAILED",
    "failure": {"code": "DH_STD_FILE_SIZE", "message": "File size or complexity limit reached"},
}
UNKNOWN_INPUT = {
    "kind": "UNKNOWN",
    "unknownReason": {"code": "DH_STD_FILE_INPUT", "message": "Invalid file input"},
}


def ok(value):
    return {"kind": "SUCCEEDED", "value": value}


# ---------------------------------------------------------------- L3 验收：空列表、中文、null 往返与有效空值


@pytest.mark.parametrize("reader_cls,writer_json,writer_yaml", [(JsonReader, True, False), (YamlReader, False, True)])
def test_l3_acceptance_reader_instances(reader_cls, writer_json, writer_yaml):
    r = reader_cls()
    if writer_json:
        assert r.write([]) == ok("[]\n")
        assert r.read("[]") == ok([])
        assert r.write(None) == ok("null\n")
        assert r.read("null") == ok(None)
        assert r.read('{"a":1}') == ok({"a": 1.0})
    else:
        assert r.write([]) == ok("[]\n")
        assert r.read("[]\n") == ok([])
        assert r.write(None) == ok("null\n")
        assert r.read("null\n") == ok(None)
        assert r.read("id: c\namount: 3\n") == ok({"id": "c", "amount": 3.0})


def test_l3_json_roundtrip_empty_list_chinese_null() -> None:
    assert write_json([]) == ok("[]\n")
    assert read_json("[]") == ok([])
    assert write_json(None) == ok("null\n")
    assert read_json("null") == ok(None)

    # 非 ASCII 不转义、2 空格缩进、末尾单个 '\n'（standard-files.ts:114）
    payload = {"中文": "文本", "列表": [None, "中文"], "空": []}
    expected_json = (
        '{\n  "中文": "文本",\n  "列表": [\n    null,\n    "中文"\n  ],\n  "空": []\n}\n'
    )
    w = write_json(payload)
    assert w == ok(expected_json)
    assert read_json(w["value"]) == ok(payload)

    assert write_json("中文") == ok('"中文"\n')
    assert read_json('"中文"') == ok("中文")


def test_l3_yaml_roundtrip_empty_list_chinese_null() -> None:
    assert write_yaml([]) == ok("[]\n")
    assert read_yaml("[]\n") == ok([])
    assert write_yaml(None) == ok("null\n")
    assert read_yaml("null\n") == ok(None)
    assert write_yaml("中文") == ok("中文\n")
    assert read_yaml("中文\n") == ok("中文")
    assert write_yaml({}) == ok("{}\n")
    assert read_yaml("{}\n") == ok({})

    # 业务往返（language-native-standard-files.test.ts:19-23 场景）
    data = {"id": "hello", "nested": [1, False, None]}
    w = write_yaml(data)
    assert w == ok("id: hello\nnested:\n  - 1\n  - false\n  - null\n")
    assert read_yaml(w["value"]) == ok({"id": "hello", "nested": [1.0, False, None]})

    # 中文键与中文值、嵌套空列表
    cjk_doc = {"名字": "张三", "空": [], "值": None}
    wc = write_yaml(cjk_doc)
    assert wc == ok("名字: 张三\n空: []\n值: null\n")
    assert read_yaml(wc["value"]) == ok({"名字": "张三", "空": [], "值": None})


def test_effective_empty_values_distinct_from_failure_and_unknown() -> None:
    # 分开读写失败与有效空值：空 YAML 是合法的 null 成功结果，空 JSON 是语法失败，非字符串输入是 UNKNOWN
    assert read_yaml("") == ok(None)
    assert read_yaml("   \n") == ok(None)
    assert read_yaml("# comment only\n") == ok(None)
    assert read_json("") == FAIL_INVALID
    assert read_yaml(None) == UNKNOWN_INPUT
    assert read_json(None) == UNKNOWN_INPUT
    assert write_json(None) == ok("null\n")
    assert write_yaml(None) == ok("null\n")
    assert write_json(UNDEFINED) == UNKNOWN_INPUT
    assert write_yaml(UNDEFINED) == UNKNOWN_INPUT
    # 文件三态独立于工作流六态
    for out in (ok(1), FAIL_INVALID, FAIL_SIZE, UNKNOWN_INPUT):
        assert out["kind"] in {"SUCCEEDED", "UNKNOWN", "FAILED"}
        assert out["kind"] not in {"COMPLETE", "REJECT", "ASK", "WAIT"}


# ---------------------------------------------------------------- 精确结果封装与三态分类（standard-files.ts:79-121）


def test_outcome_exact_keys_and_message_constants() -> None:
    cases = [
        (read_json("null"), ok(None)),
        (write_json(None), ok("null\n")),
        (read_yaml("x: 1"), ok({"x": 1.0})),
        (write_yaml("x"), ok("x\n")),
        (read_json("bad"), FAIL_INVALID),
        (read_yaml("a: 1\na: 2\n"), FAIL_INVALID),
        (write_json(float("nan")), FAIL_INVALID),
        (read_json(" " * LIMIT + "1"), FAIL_SIZE),
        (read_yaml("#" + "a" * LIMIT + "\n"), FAIL_SIZE),
        (read_json(None), UNKNOWN_INPUT),
        (write_json(UNDEFINED), UNKNOWN_INPUT),
    ]
    for got, expected in cases:
        assert got == expected
        if got["kind"] == "SUCCEEDED":
            assert set(got) == {"kind", "value"}
        elif got["kind"] == "FAILED":
            assert set(got) == {"kind", "failure"}
            assert set(got["failure"]) == {"code", "message"}
        else:
            assert set(got) == {"kind", "unknownReason"}
            assert set(got["unknownReason"]) == {"code", "message"}


def test_undefined_vs_null_and_nested_undefined() -> None:
    # 顶层 undefined -> UNKNOWN；嵌套 undefined -> snapshot Not a JsonValue -> INVALID；None -> JSON null
    assert write_json(UNDEFINED) == UNKNOWN_INPUT
    assert write_yaml(UNDEFINED) == UNKNOWN_INPUT
    assert write_json({"a": UNDEFINED}) == FAIL_INVALID
    assert write_yaml({"a": UNDEFINED}) == FAIL_INVALID
    assert write_json([UNDEFINED]) == FAIL_INVALID
    assert write_yaml([UNDEFINED]) == FAIL_INVALID

    from dh_oracle.tagged import UNDEFINED as ORACLE_UNDEFINED
    assert write_json(ORACLE_UNDEFINED) == UNKNOWN_INPUT
    assert write_yaml(ORACLE_UNDEFINED) == UNKNOWN_INPUT
    assert write_json({"u": ORACLE_UNDEFINED}) == FAIL_INVALID


@pytest.mark.parametrize("bad_source", [None, True, False, 0, 1.5, b"1", bytearray(b"1"), [], ["a"], {}, {"a": 1}, b'"x"'])
def test_read_non_string_source_is_unknown(bad_source) -> None:
    assert read_json(bad_source) == UNKNOWN_INPUT
    assert read_yaml(bad_source) == UNKNOWN_INPUT
    assert JsonReader().read(bad_source) == UNKNOWN_INPUT
    assert YamlReader().read(bad_source) == UNKNOWN_INPUT


# ---------------------------------------------------------------- JSON.parse 原生口径（standard-files.ts:94）


def test_read_json_native_parse_semantics() -> None:
    assert read_json('{"a":1,"a":2}') == ok({"a": 2.0})
    assert read_json('{"b":1,"a":2,"b":3}') == ok({"b": 3.0, "a": 2.0})
    assert read_json("NaN") == FAIL_INVALID
    assert read_json("Infinity") == FAIL_INVALID
    assert read_json("-Infinity") == FAIL_INVALID
    assert read_json("1e400") == FAIL_INVALID
    assert read_json("-1e400") == FAIL_INVALID
    assert read_json("1e-400") == ok(0.0)
    nz = read_json("-0")
    assert nz["kind"] == "SUCCEEDED" and nz["value"] == 0.0
    assert math.copysign(1.0, nz["value"]) == -1.0
    assert read_json("9007199254740993") == ok(float(2**53))

    for ws_src in ("\v1", "\f1", "\u00a01", "\u20281", "\ufeff1"):
        assert read_json(ws_src) == FAIL_INVALID
    assert read_json("\t{\r\n\"a\"\t:\r1}\n") == ok({"a": 1.0})

    # JSON.parse 的 __proto__ 是自有属性，进入 snapshot DISALLOWED -> INVALID，且不发生原型污染
    assert read_json('{"__proto__":{"polluted":true}}') == FAIL_INVALID
    assert read_json('{"constructor":1}') == FAIL_INVALID
    assert read_json('{"prototype":1}') == FAIL_INVALID
    assert "polluted" not in {} and {}.get("polluted") is None
    # toString 不是禁用键，正常对象也可有该自有键
    assert read_json('{"toString":1}') == ok({"toString": 1.0})


def test_write_json_format_numbers_surrogates_key_order() -> None:
    assert write_json(-0.0) == ok("0\n")
    assert write_json(1.0) == ok("1\n")
    assert write_json(1e21) == ok("1e+21\n")
    assert write_json(1e-6) == ok("0.000001\n")
    assert write_json(1e-7) == ok("1e-7\n")
    assert write_json({"10": 1, "2": 2, "a": 3, "1": 4}) == ok('{\n  "1": 4,\n  "2": 2,\n  "10": 1,\n  "a": 3\n}\n')
    assert write_json("\ud800") == ok('"\\ud800"\n')
    assert write_json("\U0001d49c") == ok('"\U0001d49c"\n')
    assert write_json(float("inf")) == FAIL_INVALID
    assert write_json(float("-inf")) == FAIL_INVALID


# ---------------------------------------------------------------- YAML core 1.2 语义与预算（standard-files.ts:95-103）


def test_yaml_core_12_scalar_semantics_hand_expected() -> None:
    assert read_yaml("yes") == ok("yes")
    assert read_yaml("no") == ok("no")
    assert read_yaml("on") == ok("on")
    assert read_yaml("off") == ok("off")
    assert read_yaml("012") == ok(12.0)
    assert read_yaml("0o17") == ok(15.0)
    assert read_yaml("0x1F") == ok(31.0)
    assert read_yaml("1_000") == ok("1_000")
    assert read_yaml("1:20") == ok("1:20")
    assert read_yaml("2001-12-15") == ok("2001-12-15")
    assert read_yaml(".inf") == FAIL_INVALID
    assert read_yaml("-.inf") == FAIL_INVALID
    assert read_yaml(".nan") == FAIL_INVALID
    assert read_yaml("1e400") == FAIL_INVALID

    # core 1.2 不做 <<: 合并（merge 标签不在 core schema tags 中）
    s = "base: &base {x: 1}\nchild:\n  <<: *base\n  y: 2\n"
    assert read_yaml(s) == ok({"base": {"x": 1.0}, "child": {"<<": {"x": 1.0}, "y": 2.0}})


def test_yaml_duplicate_keys_alias_limits_and_reserved_keys() -> None:
    assert read_yaml("a: 1\na: 2\n") == FAIL_INVALID
    assert read_yaml("{a: 1, a: 2}") == FAIL_INVALID
    assert read_yaml('"a": 1\na: 2\n') == FAIL_INVALID
    assert read_yaml("true: a\nTrue: b\n") == FAIL_INVALID
    # 数值键 1 与字符串键 "1" 在 mapIncludes 中不相等，toJS 键字符串化后后者覆盖前者
    assert read_yaml('1: a\n"1": b\n') == ok({"1": "b"})

    assert read_yaml("__proto__: hacked\n") == FAIL_INVALID
    assert read_yaml("constructor: 1\n") == FAIL_INVALID
    assert read_yaml("prototype: 1\n") == FAIL_INVALID

    # maxAliasCount: 32：简单锚点 count 从 1 起算，第 31 个引用 count=32 通过，第 32 个引用 count=33 超限 -> toJS 抛错 INVALID
    ok31 = "x: &x [1]\nlist: [" + ", ".join(["*x"] * 31) + "]\n"
    bad32 = "x: &x [1]\nlist: [" + ", ".join(["*x"] * 32) + "]\n"
    r31 = read_yaml(ok31)
    assert r31["kind"] == "SUCCEEDED" and len(r31["value"]["list"]) == 31
    assert read_yaml(bad32) == FAIL_INVALID
    # 80 个密集别名（TS 测试行 94-95）
    aliases80 = "a: &shared [1]\nb: [" + ", ".join(["*shared"] * 80) + "]\n"
    assert read_yaml(aliases80) == FAIL_INVALID

    # 环与未定义别名
    assert read_yaml("a: &self\n  b: *self\n") == FAIL_INVALID
    assert read_yaml("a: *missing\n") == FAIL_INVALID
    assert read_yaml("a: *x\nb: &x 1\n") == FAIL_INVALID
    # 共享非环 DAG 允许且深拷贝后互不别名
    dag = read_yaml("base: &b {k: 1}\nx: *b\ny: *b\n")
    assert dag["kind"] == "SUCCEEDED"
    assert dag["value"] == {"base": {"k": 1.0}, "x": {"k": 1.0}, "y": {"k": 1.0}}
    assert dag["value"]["x"] is not dag["value"]["y"]


def test_no_object_construction_side_effects_from_tags(tmp_path) -> None:
    marker = tmp_path / "b02_side_effect_marker"
    marker_str = str(marker).replace("\\", "/")
    payloads = [
        f'!!python/object/apply:os.system ["touch {marker_str}"]',
        f'!!python/object/apply:builtins.open ["{marker_str}", "w"]',
        '!!python/object/new:builtins.dict {"a": 1}',
        'value: !!js/function hacked\n',
        '!<tag:yaml.org,2002:python/object/apply:os.system> ["touch ' + marker_str + '"]',
        '!!perl/Encode: 1\n',
    ]
    for src in payloads:
        assert read_yaml(src) == FAIL_INVALID, src
        assert read_json(src) == FAIL_INVALID
    assert not marker.exists(), "YAML 标签绝不能触发文件写入等对象构造副作用"

    # 验证不会调用任意 callable：内置 list 保持空
    victim_list: list = []
    assert read_yaml(f'!!python/object/apply:builtins.list.append ["x"]') == FAIL_INVALID
    assert victim_list == []


# ---------------------------------------------------------------- 尺寸、深度与快照预算边界


def _nest_arr(depth: int):
    v = None
    for _ in range(depth):
        v = [v]
    return v


def test_depth_budget_64_and_65_exact() -> None:
    v64 = _nest_arr(64)
    w64 = write_json(v64)
    assert w64["kind"] == "SUCCEEDED"
    assert read_json(w64["value"])["kind"] == "SUCCEEDED"
    assert write_json(_nest_arr(65)) == FAIL_SIZE
    assert write_yaml(_nest_arr(65)) == FAIL_SIZE

    assert read_json("[" * 64 + "0" + "]" * 64)["kind"] == "SUCCEEDED"
    assert read_json("[" * 65 + "0" + "]" * 65) == FAIL_SIZE
    assert read_yaml("[" * 64 + "0" + "]" * 64)["kind"] == "SUCCEEDED"
    assert read_yaml("[" * 65 + "0" + "]" * 65) == FAIL_SIZE
    # 语法错误的超深输入是 INVALID 而非 SIZE（JSON.parse 先于 snapshot）
    assert read_json("[" * 5000) == FAIL_INVALID


def test_source_utf8_byte_prelimit_and_snapshot_budget_exactness() -> None:
    # 源 UTF-8 字节数恰好 LIMIT：通过预检；LIMIT+1：直接 SIZE
    src_exact = " " * (LIMIT - 1) + "1"
    assert len(src_exact.encode("utf-8")) == LIMIT
    assert read_json(src_exact) == ok(1.0)
    yaml_exact = "#" + "a" * (LIMIT - 4) + "\n1\n"
    assert len(yaml_exact.encode("utf-8")) == LIMIT
    assert read_yaml(yaml_exact) == ok(1.0)  # 1 + (LIMIT-4) + 3 = LIMIT 字节
    src_over = " " * LIMIT + "1"
    assert read_json(src_over) == FAIL_SIZE
    yaml_over = "#" + "a" * (LIMIT - 3) + "\n1\n"
    assert len(yaml_over.encode("utf-8")) == LIMIT + 1
    assert read_yaml(yaml_over) == FAIL_SIZE

    # 恰好 LIMIT 字节但不是合法 JSON -> 预检通过、JSON.parse 失败 -> INVALID（区分预检 SIZE 与解析 INVALID）
    assert read_json("a" * LIMIT) == FAIL_INVALID
    assert read_json("a" * (LIMIT + 1)) == FAIL_SIZE

    # snapshot 计费：keyLen 字节键 + (16 开销) + null(5+16=21) => budget.bytes = keyLen + 37
    key_len_exact = LIMIT - 37
    s_exact = '{"' + "k" * key_len_exact + '":null}'
    assert len(s_exact.encode("utf-8")) <= LIMIT
    assert read_json(s_exact)["kind"] == "SUCCEEDED"
    s_over = '{"' + "k" * (key_len_exact + 1) + '":null}'
    assert read_json(s_over) == FAIL_SIZE


def test_serialized_output_byte_limit_expansion_boundaries() -> None:
    # 孤立代理项：snapshot 按 UTF-8 U+FFFD 计 3 字节，well-formed JSON.stringify 转义为 6 个 ASCII 字节 '\ud800'
    # 输出为 '"'(1) + n*6 + '"\n'(2) = 6n + 3 字节
    n_ok = 174762   # 6*174762 + 3 = 1048575 <= LIMIT
    n_bad = 174763  # 6*174763 + 3 = 1048581 > LIMIT
    w_ok = write_json("\ud800" * n_ok)
    assert w_ok == ok('"' + "\\ud800" * n_ok + '"\n')
    assert write_json("\ud800" * n_bad) == FAIL_SIZE

    # YAML 双引号内 NUL 以 '\0'（2 个 ASCII 字节）写出：'"'(1) + n*2 + '"\n'(2) = 2n + 3 字节
    y_ok = write_yaml("\u0000" * 524286)
    assert y_ok == ok('"' + "\\0" * 524286 + '"\n')
    assert write_yaml("\u0000" * 524287) == FAIL_SIZE
