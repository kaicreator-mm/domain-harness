"""私有语义数据基础（逐行移植 TS ``semantic-data.ts``；不是公开 SDK 根导出）。

调用者先保证集合长度有限；本模块只做无副作用的形状/限额检查与局部图排序。
按任务补充说明，这四个名字同时是 I02/W02 等后续模块的依赖接缝：从
``domain_harness.decision`` 以包属性形式可导入，但不进入 ``__all__`` 根导出。
"""
import re
from collections.abc import Mapping, Sequence
from typing import Any

from domain_harness.base._numbers import is_safe_integer
from domain_harness.base._pytypes import is_type_instance
from domain_harness.base._sentinel import is_hole
from domain_harness.decision._js import js_length

__all__ = [
    "dependency_order",
    "dense",
    "opaque_id",
    "valid_limit",
]

#: TS ``opaqueId``（semantic-data.ts:10）：首字符字母或数字，其后至多 127 个 ``[A-Za-z0-9_.:-]``。
_OPAQUE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")


def dense(xs: Sequence[Any] | Any) -> bool:
    """TS ``dense``：逐下标检查 ``Object.hasOwn(xs, i)``，即数组无空洞。

    Python list 本无空洞；oracle 线码把 JS 稀疏数组还原为含 ``HOLE`` 哨兵的 list，因此仍逐位检查。
    对无 ``length`` 属性的值，JS 的循环条件 ``i < xs.length`` 直接为假，TS 返回 True，这里同样返回 True；
    仅 ``undefined``/``null`` 会在读取 ``.length`` 时抛 V8 文案 ``TypeError``（与 TS 一致）。
    """
    length = js_length(xs)
    if not is_type_instance(length, int):
        return True
    for index in range(length):
        if is_hole(xs[index]):
            return False
    return True


def valid_limit(n: Any, max: int) -> bool:  # noqa: A002 - TS 形参名保持原样
    """TS ``validLimit``：``Number.isSafeInteger(n) && n >= 0 && n <= max``（布尔不是 JS number）。"""
    return is_safe_integer(n) and n >= 0 and n <= max


def opaque_id(value: Any) -> bool:
    """TS ``opaqueId``：``^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$`` 且不为 ``constructor``/``prototype``。

    Python ``$`` 与 JS 一样允许匹配到串尾换行符之前，两侧正则语义一致。
    """
    return (
        is_type_instance(value, str)
        and value != "constructor"
        and value != "prototype"
        and _OPAQUE_ID_RE.match(value) is not None
    )


def dependency_order(
    keys: Sequence[str],
    children: Mapping[Any, Sequence[Any]],
    indegree: Mapping[Any, int],
) -> list[str] | None:
    """TS ``dependencyOrder``：Kahn 拓扑序。

    初始集合为 ``keys`` 中入度为 0 者按 ``keys`` 顺序；处理时沿 ``children`` 递减入度并按触发顺序追加；
    结果覆盖不了全部键说明存在环，返回 ``None``。仅排序已验证、有界、由调用者创建的局部图。
    """
    remaining = dict(indegree)
    order = [key for key in keys if remaining.get(key) == 0]
    position = 0
    while position < len(order):
        for child in children[order[position]]:
            count = remaining[child] - 1
            remaining[child] = count
            if count == 0:
                order.append(child)
        position += 1
    return order if len(order) == len(keys) else None
