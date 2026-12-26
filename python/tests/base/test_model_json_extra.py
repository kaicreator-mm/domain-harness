"""`model-json.ts` 源码逐行推导的补充边界用例（参照未直接列出的组合边界）。"""
from __future__ import annotations

import pytest

from domain_harness.base import ModelJsonError, parse_json, snapshot_json


def _err_code(fn, *args) -> str:
    with pytest.raises(ModelJsonError) as exc_info:
        fn(*args)
    return exc_info.value.code


def test_parse_duplicate_and_unsafe_keys_after_unicode_unescape() -> None:
    # string() 先 JSON.parse 还原转义，再做 unsafe / hasOwn 判定（model-json.ts:43）
    assert _err_code(parse_json, '{"a":1,"\\u0061":2}', 1000) == "MODEL_INVALID_JSON"
    assert _err_code(parse_json, '{"\\u005f\\u005fproto__":1}', 1000) == "MODEL_INVALID_JSON"
    assert _err_code(parse_json, '{"\\u0063onstructor":1}', 1000) == "MODEL_INVALID_JSON"
    # 普通形似键不受 unsafe 影响（unescape 后为 'proto__' 而非 '__proto__'）
    assert parse_json('{"\\u0070roto__":1}', 1000) == {"proto__": 1.0}


def test_parse_item_and_depth_exact_boundaries() -> None:
    # read(0) 外层数组本身计入 items=1，故 8191 个元素到 items=8192 通过，8192 个元素越界
    ok_arr = parse_json("[" + ",".join(["0"] * 8191) + "]", 10_000_000)
    assert len(ok_arr) == 8191
    assert _err_code(parse_json, "[" + ",".join(["0"] * 8192) + "]", 10_000_000) == "MODEL_STRUCTURE_LIMIT"

    nest32 = "[" * 32 + "0" + "]" * 32
    nest33 = "[" * 33 + "0" + "]" * 33
    assert parse_json(nest32, 1000) is not None
    assert _err_code(parse_json, nest33, 1000) == "MODEL_STRUCTURE_LIMIT"


def test_snapshot_item_pre_check_and_key_length_error_codes() -> None:
    # snapshotJson 数组预检 length > 8192-items 抛 MODEL_INVALID_JSON（model-json.ts:85），
    # 而单元素递归 ++items > 8192 抛 MODEL_STRUCTURE_LIMIT（:75）。
    arr8191 = list(range(8191))
    arr8192 = list(range(8192))
    assert len(snapshot_json(arr8191, 1_000_000)) == 8191
    assert _err_code(snapshot_json, arr8192, 1_000_000) == "MODEL_INVALID_JSON"

    # k.length > max 在 key 的 debit 之前检查 -> MODEL_INVALID_JSON（:94）；未超 k.length 但字节超 max -> MODEL_BYTE_LIMIT（:96）
    assert _err_code(snapshot_json, {"abc": 1}, 2) == "MODEL_INVALID_JSON"
    assert _err_code(snapshot_json, {"ab": 1}, 3) == "MODEL_BYTE_LIMIT"
    # 非 BMP 键 + 1 个 ASCII 字符：UTF-16 长度 = 3 > max=2，容器 debit(2) 恰好等于 max=2 后触发键长拒绝
    non_bmp_key = "\U0001d49ca"
    from domain_harness.base import utf16_length
    assert utf16_length(non_bmp_key) == 3
    assert _err_code(snapshot_json, {non_bmp_key: 1}, 2) == "MODEL_INVALID_JSON"

    # 嵌套深度：根 depth=0，第 33 层子节点 depth=33 > 32 拒绝
    deep32: object = 1
    deep33: object = 1
    for _ in range(32):
        deep32 = [deep32]
    for _ in range(33):
        deep33 = [deep33]
    assert snapshot_json(deep32, 10000) is not None
    assert _err_code(snapshot_json, deep33, 10000) == "MODEL_STRUCTURE_LIMIT"


def test_snapshot_rejects_hostile_getattribute_and_iter_without_calling_hooks() -> None:
    class HostileProxyLike:
        def __getattribute__(self, name):
            raise RuntimeError(f"hook touched: {name}")

        def __getattr__(self, name):
            raise RuntimeError(f"getattr hook touched: {name}")

        def __iter__(self):
            raise RuntimeError("iter hook touched")

        def keys(self):
            raise RuntimeError("keys hook touched")

    assert _err_code(snapshot_json, HostileProxyLike(), 1000) == "MODEL_INVALID_JSON"
    assert _err_code(snapshot_json, [HostileProxyLike()], 1000) == "MODEL_INVALID_JSON"
    assert _err_code(snapshot_json, {"x": HostileProxyLike()}, 1000) == "MODEL_INVALID_JSON"

    # dict 子类即便覆写 __getitem__/keys 抛错，描述符 .value 等价读取仍走底层 dict 存储而不触发覆写
    class OverriddenDict(dict):
        def __getitem__(self, key):
            raise RuntimeError("overridden __getitem__ called")

        def keys(self):
            raise RuntimeError("overridden keys called")

    source = OverriddenDict({"a": 1, "b": [2]})
    result = snapshot_json(source, 1000)
    assert result == {"a": 1, "b": [2]}
    result["b"].append(99)
    assert dict.__getitem__(source, "b") == [2]


def test_snapshot_rejects_non_finite_bigint_bytes_undefined_and_functions() -> None:
    from dh_oracle.tagged import JsBigInt, UNDEFINED as ORACLE_UNDEF

    for bad in (
        float("nan"), float("inf"), float("-inf"),
        JsBigInt(1),  # bigint 与 number 区分
        b"\x01", bytearray(b"\x01"),
        ORACLE_UNDEF,
        lambda: 1,
        {1, 2},
    ):
        assert _err_code(snapshot_json, bad, 1000) == "MODEL_INVALID_JSON"
