"""UTF-8/UTF-16、有限数与错误类型的单元测试（预期来自 JS/WHATWG 规范与 Node 22 核对）。"""
from __future__ import annotations

import math

import pytest

from domain_harness.base import (
    UNDEFINED,
    ModelJsonError,
    Utf8DecodeError,
    decode_utf8,
    invalid,
    is_finite,
    is_integer,
    is_safe_integer,
    to_well_formed,
    utf16_length,
    utf8_byte_length,
    valid_number,
)


def test_utf16_length_and_utf8_byte_length() -> None:
    assert utf16_length("") == 0
    assert utf16_length("abc") == 3
    assert utf16_length("中文") == 2
    assert utf16_length("\U0001d49c") == 2  # 非 BMP：UTF-16 2 码元
    assert utf8_byte_length("\U0001d49c") == 4  # UTF-8 4 字节
    assert utf16_length("\U0001f600") == 2 and utf8_byte_length("\U0001f600") == 4
    assert utf16_length("\ud800") == 1
    assert utf8_byte_length("\ud800") == 3  # Node Buffer.byteLength 按 U+FFFD 计 3 字节（非 '?' 1 字节）
    assert utf8_byte_length("\udc00\udc00") == 6
    assert utf8_byte_length("a\ud800b") == 5


def test_to_well_formed_cases() -> None:
    assert to_well_formed("plain") == "plain"
    assert to_well_formed("\U0001d49c") == "\U0001d49c"
    assert to_well_formed("\ud800") == "\ufffd"
    assert to_well_formed("\udc00") == "\ufffd"
    assert to_well_formed("\ud800\ud800") == "\ufffd\ufffd"
    assert to_well_formed("\udc00\ud800") == "\ufffd\ufffd"
    # 显式相邻代理对合并为对应非 BMP 字符
    assert to_well_formed("\ud835\udc9c") == "\U0001d49c"
    assert to_well_formed("a\ud800b\udc00c") == "a\ufffdb\ufffdc"


@pytest.mark.parametrize(
    ("hex_bytes", "expected"),
    [
        ("", ""),
        ("efbbbf31", "1"),  # BOM 剥离
        ("efbbbfefbbbf", "\ufeff"),  # 只剥离一个 BOM
        ("efbb", "\ufffd"),  # 截断 BOM
        ("eda080", "\ufffd\ufffd\ufffd"),  # 代理项 CESU 编码 -> 3 个 U+FFFD
        ("f4908080", "\ufffd\ufffd\ufffd\ufffd"),  # 超 U+10FFFF -> 4 个 U+FFFD
        ("e08080", "\ufffd\ufffd\ufffd"),  # 过长编码
        ("c080", "\ufffd\ufffd"),
        ("e4b8", "\ufffd"),  # 合法前缀截断 -> 1 个 U+FFFD
        ("e441", "\ufffdA"),  # 续字节非法 -> 报错后重新处理 0x41
        ("f09f9880", "\U0001f600"),
        ("fffe80", "\ufffd\ufffd\ufffd"),
    ],
)
def test_decode_utf8_whatwg(hex_bytes: str, expected: str) -> None:
    data = bytes.fromhex(hex_bytes)
    assert decode_utf8(data) == expected


@pytest.mark.parametrize("hex_bytes", ["ff", "eda080", "e4b8", "efbb", "c080", "f4908080"])
def test_decode_utf8_fatal_raises_typeerror_subclass(hex_bytes: str) -> None:
    with pytest.raises(Utf8DecodeError) as exc_info:
        decode_utf8(bytes.fromhex(hex_bytes), fatal=True)
    err = exc_info.value
    assert isinstance(err, TypeError)
    assert err.name == "TypeError"
    assert str(err) == "The encoded data was not valid for encoding utf-8"
    assert err.code == "ERR_ENCODING_INVALID_ENCODED_DATA"
    assert vars(err) == {"code": "ERR_ENCODING_INVALID_ENCODED_DATA"}

    # 合法 UTF-8 含 BOM 在 fatal 下同样剥离 BOM
    assert decode_utf8(b"\xef\xbb\xbfok", fatal=True) == "ok"


def test_number_predicates() -> None:
    assert is_finite(0.0) and is_finite(-0.0) and is_finite(1.5)
    assert not is_finite(math.nan) and not is_finite(math.inf) and not is_finite(-math.inf)
    assert not is_finite("1") and not is_finite(True) and not is_finite(None) and not is_finite(UNDEFINED)

    assert is_integer(-0.0) and is_integer(3.0) and is_integer(5)
    assert not is_integer(0.5) and not is_integer(math.inf) and not is_integer("3") and not is_integer(True)

    assert is_safe_integer(9007199254740991) and is_safe_integer(-9007199254740991)
    assert not is_safe_integer(9007199254740992) and not is_safe_integer(2**53)
    assert not is_safe_integer(1.5) and not is_safe_integer(True) and not is_safe_integer(False)

    # validNumber：有限、非 -0、整数须安全
    assert valid_number(0.0) and valid_number(1.5) and valid_number(9007199254740991)
    assert not valid_number(-0.0) and not valid_number(9007199254740992) and not valid_number(2**53)
    assert not valid_number(math.nan) and not valid_number(math.inf)
    assert not valid_number("0.5") and not valid_number(True) and not valid_number(None)


def test_model_json_error_shape() -> None:
    err = ModelJsonError("MODEL_BYTE_LIMIT")
    assert isinstance(err, ValueError)
    assert err.code == "MODEL_BYTE_LIMIT"
    assert err.name == "Error"
    assert str(err) == "MODEL_BYTE_LIMIT"
    assert vars(err) == {}  # 保证 oracle fields 为 []

    with pytest.raises(ModelJsonError) as exc_info:
        invalid()
    assert exc_info.value.code == "MODEL_INVALID_JSON"
