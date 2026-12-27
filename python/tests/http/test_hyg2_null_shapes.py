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
