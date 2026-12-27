"""HYG2（CTRL-OBS-10）http 字段级语义测试——参照之外的序列化层直测。

``headers: null`` / 显式 ``undefined`` 的端到端形态已由参照记录锁定
（``http/headers/null-headers-transport-failed`` 与
``http/headers/undefined-headers-no-headers``）；此处直测
``_serialize_caller_headers`` 的取值口径（standard-http.ts:48，Node v22.23.3 回环实测
H1/H2/H6/H7）。
"""
from __future__ import annotations

from typing import Any

import pytest

from domain_harness.base import UNDEFINED
from domain_harness.http._client import _ProtocolFailure, _serialize_caller_headers


def test_serialize_headers_absent_or_undefined_means_no_headers() -> None:
    # 键缺失对照组：`input.headers === undefined` → 不带 headers（request_http 以
    # `input.get("headers", UNDEFINED)` 读取，缺失与显式 undefined 同为 UNDEFINED）。
    assert _serialize_caller_headers(UNDEFINED) == ([], set())


def test_serialize_headers_null_is_a_provided_init_that_fails() -> None:
    # HYG2：TS `...(input.headers === undefined ? {} : {headers: input.headers})` 把显式 null
    # 传给 fetch → undici HeadersInit 转换抛错 → HTTP_TRANSPORT_FAILED；Python 对应
    # _ProtocolFailure → fetch 相位 except → HTTP_TRANSPORT_FAILED（同码）。
    with pytest.raises(_ProtocolFailure):
        _serialize_caller_headers(None)


def test_serialize_headers_string_is_also_rejected() -> None:
    # 对照（Node 实测 H6）：headers: 'x' 同样进 fetch 转换错误 → TRANSPORT_FAILED。
    with pytest.raises(_ProtocolFailure):
        _serialize_caller_headers("x")


def test_serialize_headers_object_still_works() -> None:
    lines, names = _serialize_caller_headers({"X-Custom": "alpha"})
    assert names == {"x-custom"}
    assert lines == [b"x-custom: alpha\r\n"]


# ---------------------------------------------------------------------------
# HYG2-A4：HeadersInit 的 record 值 ToString 与 sequence 形式（standard-http.ts:48 的
# undici HeadersInit 语义；Node 回环实测 batch 5 H2-H22）

def test_serialize_headers_record_values_convert_via_js_tostring() -> None:
    # Node H1/H2/H3/H4/H5/H7：null→"null"、true→"true"、false→"false"、{}→"[object Object]"、
    # [1,2]→"1,2"、1.5→"1.5"；键同样经 ToString（Node H11：{1:"x"} → 头名 "1"）。
    lines, names = _serialize_caller_headers({"w": None, "t": True, "f": False, "o": {}, "l": [1, 2], "d": 1.5, "1": "x"})
    assert dict(zip([l.decode().split(":")[0] for l in lines], [l.decode().split(": ")[1].rstrip("\r\n") for l in lines])) == {
        "w": "null", "t": "true", "f": "false", "o": "[object Object]", "l": "1,2", "d": "1.5", "1": "x",
    }
    assert names == {"w", "t", "f", "o", "l", "d", "1"}


def test_serialize_headers_array_join_skips_null_elements() -> None:
    # Node H6：[null, "x"] → ",x"（ES Array.prototype.toString 对 null/undefined 元素取空串）。
    lines, _ = _serialize_caller_headers({"w": [None, "x"]})
    assert lines[0] == b"w: ,x\r\n"


def test_serialize_headers_sequence_form_pairs() -> None:
    # Node H12-H16：sequence<sequence<ByteString>> 合法；键值同样 ToString（[["w",1]]→"w: 1"、
    # [["w",null]]→"w: null"、[[1,2]]→"1: 2"）；空序列 = 无头（H13，与 record {} 同）。
    lines, names = _serialize_caller_headers([["a", "b"], ["w", 1], ["w2", None], [1, 2]])
    assert lines == [b"a: b\r\n", b"w: 1\r\n", b"w2: null\r\n", b"1: 2\r\n"]
    assert names == {"a", "w", "w2", "1"}
    assert _serialize_caller_headers([]) == ([], set())


def test_serialize_headers_sequence_malformed_rejected() -> None:
    # Node H17-H19：内项非二元组（1 项 / 3 项 / 空项）→ fetch 抛错 → HTTP_TRANSPORT_FAILED。
    for bad in (["w"], ["w", "b", "c"], []):
        with pytest.raises(_ProtocolFailure):
            _serialize_caller_headers([bad])


def test_serialize_headers_sequence_invalid_name_and_non_latin1_rejected() -> None:
    # Node H20/H21：非法名与 >255 码点值仍按 TS 失败形态收敛为 HTTP_TRANSPORT_FAILED。
    with pytest.raises(_ProtocolFailure):
        _serialize_caller_headers([["bad name", "x"]])
    with pytest.raises(_ProtocolFailure):
        _serialize_caller_headers({"w": "中文"})


def test_serialize_headers_exotic_object_value_rejected() -> None:
    # 非 JSON 值域（自定义对象）不对应任何 JS 头部初始化形态 → 失败处理。
    class _Odd:
        pass

    with pytest.raises(_ProtocolFailure):
        _serialize_caller_headers({"w": _Odd()})


def test_serialize_headers_large_number_uses_js_number_tostring() -> None:
    # Node H8：1e21 → "1e+21"（Number::toString(10)，经 base js_number_to_string）。
    lines, _ = _serialize_caller_headers({"w": 10**21})
    assert lines[0] == b"w: 1e+21\r\n"


def test_serialize_headers_undefined_value_tostring() -> None:
    """RV-HYG2-4：undici 对 record/sequence 值 undefined 经 ToString → 字符串 ``"undefined"``
    照常发出（Node 回环实测：{w: undefined} 与 [["u", undefined]] 服务器均收到
    w="undefined"；{w: [undefined, "x"]} 数组值按 join → ",x"）。UNDEFINED 哨兵走
    ``_js_tostring`` 的 undefined 分支；JSON ``null`` → ``"null"``（round-2 口径不变）。"""
    lines, names = _serialize_caller_headers({"w": UNDEFINED})
    assert lines == [b"w: undefined\r\n"] and names == {"w"}
    lines, names = _serialize_caller_headers([["u", UNDEFINED]])
    assert lines == [b"u: undefined\r\n"] and names == {"u"}
    lines, _ = _serialize_caller_headers({"w": [UNDEFINED, "x"]})
    assert lines == [b"w: ,x\r\n"]
