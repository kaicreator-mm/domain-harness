"""移植 ``standard-files.ts:21-77`` 的 ``snapshot`` 预算、深度、循环与键安全捕获。"""
from __future__ import annotations

import math

from domain_harness.base._json import js_object_keys
from domain_harness.base._numbers import is_js_number
from domain_harness.base._pytypes import is_type_instance
from domain_harness.base._sentinel import is_hole
from domain_harness.base._utf import utf8_byte_length

LIMIT = 1_048_576
MAX_NODES = 32_768
MAX_DEPTH = 64
DISALLOWED = frozenset({"__proto__", "constructor", "prototype"})


class LimitExceeded(Exception):
    """对应 ``standard-files.ts:26`` 的 ``LimitExceeded``；只有它会被映射为 ``DH_STD_FILE_SIZE``。"""


def _charge(budget: list[int], byte_count: int) -> None:
    # TS ``charge``: budget.bytes += bytes + 16; if (budget.bytes > LIMIT) throw new LimitExceeded('Too large')
    budget[0] += byte_count + 16
    if budget[0] > LIMIT:
        raise LimitExceeded("Too large")


def snapshot(value: object) -> object:
    """一次性捕获并深拷贝为纯 JSON 值树（``None``/``bool``/``float``/``str``/``list``/``dict``）。

    - 所有 ``snapshot`` 调用都会递增 ``budget.nodes``（累计节点数，不随递归返回递减），``> MAX_NODES`` 或 ``depth > 64`` 抛 ``LimitExceeded``。
    - ``seen`` 仅记录当前递归路径上的对象（JS ``WeakSet`` 在 ``finally`` 中删除对应元素），因此非环共享 DAG 允许、环引用拒绝。
    - 非有限浮点、``undefined`` 哨兵、空洞（HOLE 之外的非数组值）、``JsBigInt``、非 ``dict``/``list`` 容器或对象均抛普通异常（``INVALID``）。
    """
    return _snapshot(value, set(), 0, [0, 0])


def _snapshot(value: object, seen: set[int], depth: int, budget: list[int]) -> object:
    budget[1] += 1
    if budget[1] > MAX_NODES or depth > MAX_DEPTH:
        raise LimitExceeded("Too complex")
    if value is None:
        _charge(budget, 5)
        return None
    if type(value) is bool:
        _charge(budget, 5)
        return value
    if is_js_number(value):
        try:
            as_float = float(value)
        except OverflowError:
            as_float = math.inf if value > 0 else -math.inf  # type: ignore[operator]
        if math.isfinite(as_float):
            _charge(budget, 32)
            # JS number 本质是 binary64：非精确 int（如 2**53+1）经 float 舍入后与 JS number 一致
            return value if type(value) is float else as_float
        raise ValueError("Not a JsonValue")
    if is_type_instance(value, str):
        _charge(budget, utf8_byte_length(value))
        return value if type(value) is str else str(value)

    is_list = is_type_instance(value, list)
    is_dict = is_type_instance(value, dict)
    oid = id(value)
    if oid in seen:
        raise ValueError("Not a JsonValue")
    if not is_list and not is_dict:
        # TS: typeof value !== 'object' -> Not a JsonValue；或原型/toString 非普通对象 -> Not a plain object。
        # 两者均非 LimitExceeded，外部结果均为 FAILED / DH_STD_FILE_INVALID。
        raise ValueError("Not a JsonValue")

    seen.add(oid)
    try:
        if is_list:
            length = list.__len__(value)  # type: ignore[arg-type]
            if length > MAX_NODES:
                raise LimitExceeded("Too many items")
            keys: list[str] = []
            present_items: list[object] = []
            for i in range(length):
                item = list.__getitem__(value, i)  # type: ignore[arg-type]
                # oracle ``arr`` 线码的空洞还原为 HOLE 占位；对应 JS 稀疏数组缺失的下标（for...in 与 Object.entries 均跳过）
                if not is_hole(item):
                    keys.append(str(i))
                    present_items.append(item)
        else:
            raw_keys = list(dict.keys(value))  # type: ignore[arg-type]
            for k in raw_keys:
                if not is_type_instance(k, str):
                    raise ValueError("Non-string key")
            keys = js_object_keys([k for k in raw_keys])  # type: ignore[misc]

        # 容器自有键预览计费（不写入 budget.bytes，与 TS 局部 preview 一致）
        preview = budget[0]
        count = 0
        for key in keys:
            if key in DISALLOWED:
                raise ValueError("Reserved property")
            preview += utf8_byte_length(key) + 16
            count += 1
            if count > MAX_NODES - budget[1] or preview > LIMIT:
                raise LimitExceeded("Too big")

        entries_len = len(keys)
        if entries_len > MAX_NODES - budget[1]:
            raise LimitExceeded("Too many nodes")

        if is_list:
            if entries_len != list.__len__(value):  # type: ignore[arg-type]
                raise ValueError("Sparse array")
            values: list[object] = []
            for key, item in zip(keys, present_items):
                if key in DISALLOWED:
                    raise ValueError("Reserved property")
                _charge(budget, utf8_byte_length(key))
                if key != str(len(values)):
                    raise ValueError("Noncanonical array")
                values.append(_snapshot(item, seen, depth + 1, budget))
            return values

        result: dict[str, object] = {}
        for key in keys:
            if key in DISALLOWED:
                raise ValueError("Reserved property")
            _charge(budget, utf8_byte_length(key))
            item = dict.__getitem__(value, key)  # type: ignore[arg-type]
            result[key] = _snapshot(item, seen, depth + 1, budget)
        return result
    finally:
        seen.discard(oid)
