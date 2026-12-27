"""``standard-expression.ts:20-39`` 限额硬上限与 ``limitsOf(options)`` 的 Python 原生实现。"""
from __future__ import annotations

from typing import NamedTuple

from domain_harness.base import is_safe_integer
from domain_harness.base._sentinel import is_undefined

from ._errors import EXPRESSION_INPUT, EXPRESSION_LIMIT, fail

#: TS ``hard`` 常量（``standard-expression.ts:20-21``）。
HARD_LIMITS: dict[str, int] = {
    "maxAstNodes": 128,
    "maxAstDepth": 16,
    "maxInputBytes": 32768,
    "maxOperations": 256,
    "maxPathSegments": 8,
    "maxStringBytes": 4096,
}

#: TS ``limitsOf`` 返回对象字面量中 ``read(...)`` 的求值顺序（``standard-expression.ts:36-38``）。
KEY_READ_ORDER = (
    "maxAstNodes",
    "maxAstDepth",
    "maxInputBytes",
    "maxOperations",
    "maxPathSegments",
    "maxStringBytes",
)


class Limits(NamedTuple):
    """内部解析后的六个限额（原生 ``int``，顺序与 ``KEY_READ_ORDER`` 一致）。"""

    max_ast_nodes: int
    max_ast_depth: int
    max_input_bytes: int
    max_operations: int
    max_path_segments: int
    max_string_bytes: int


_LIMIT_ATTRS = (
    "max_ast_nodes",
    "max_ast_depth",
    "max_input_bytes",
    "max_operations",
    "max_path_segments",
    "max_string_bytes",
)


def _is_js_number(value: object) -> bool:
    """JS ``typeof value === 'number'``：只认精确 ``float``/``int``，排除 ``bool`` 与 ``JsBigInt``。"""
    return type(value) is float or type(value) is int


def _check_limit_value(value: object, hard_value: int) -> int:
    """``standard-expression.ts:33``：非 number、非安全整数、负数或超硬上限均 ``EXPRESSION_LIMIT``。"""
    if not _is_js_number(value) or not is_safe_integer(value) or value < 0 or value > hard_value:
        fail(EXPRESSION_LIMIT)
    return int(value)


def _is_dict_obj(value: object) -> bool:
    return issubclass(type(value), dict)


def _read_dict_own(options: dict, key: str, hard_value: int) -> int:
    """读取普通映射的自有数据项；``dict.__contains__``/``__getitem__`` 绕过子类覆写钩子。"""
    if not dict.__contains__(options, key):
        return hard_value
    value = dict.__getitem__(options, key)
    return _check_limit_value(value, hard_value)


def limits_of(options: object) -> Limits:
    """移植 ``limitsOf``（``standard-expression.ts:24-39``），只有三条规则。

    - ``UNDEFINED``（含 ``base.UNDEFINED`` 与经线码解码还原的同名哨兵单例，由 ``base.is_undefined``
      只读识别）对应 JS ``undefined``：触发 ``evaluate`` 默认参数 ``options = {}``，返回全部硬默认限额。
    - ``dict``（含普通 ``dict`` 子类映射）对应原型为 ``Object.prototype``/``null`` 的普通对象：
      键的枚举性不影响 ``getOwnPropertyDescriptor``，因此非枚举自有数据属性等价于普通字典项。
    - 其它任何对象（``None``、数值、布尔、字符串、数组/list、函数、协程 promise、类实例、
      Map/Set/Date、代理替身等）一律在读取任何实例属性之前以 ``EXPRESSION_INPUT`` 拒绝。

    为什么"非映射对象"对应 TS 的"访问器限额键"：JS 普通对象上的访问器属性在 Python
    "普通对象 = 映射"的约定下没有原生对应物（映射的值只能是数据），所以 TS 中"限额键是
    访问器 → ``EXPRESSION_INPUT``"（``standard-expression.ts:31``，自有描述符无 ``value`` 字段）
    在 Python 侧的对应是"传了非映射对象 → ``EXPRESSION_INPUT``"，两者都在调用任何 getter
    之前拒绝。而 ``limitsOf`` 只读六个限额键（``standard-expression.ts:36-38``），其余键上是
    数据还是访问器不可观察，因此该对应不改变任何可观察结果。
    """
    if is_undefined(options):
        return Limits(*[HARD_LIMITS[k] for k in KEY_READ_ORDER])

    if _is_dict_obj(options):
        vals = [_read_dict_own(options, k, HARD_LIMITS[k]) for k in KEY_READ_ORDER]  # type: ignore[arg-type]
        return Limits(*vals)

    fail(EXPRESSION_INPUT)
