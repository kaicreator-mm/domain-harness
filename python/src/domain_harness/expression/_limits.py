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

#: A02 oracle ``specials.py`` 中代表「带 getter 的普通 JS 对象」的两个白名单类。
#: 仅按类模块与类名识别（与 ``base._sentinel`` 识别 oracle 单例同一模式），绝不 import ``dh_oracle``，
#: 也不读取实例属性。其他普通对象在 Python 侧以 ``dict`` 表达（原型对应 Object.prototype 或 null）。
_GETTER_STANDIN_NAMES = frozenset({"_GetterObject", "_GetterLimits"})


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


def _is_getter_standin(value: object) -> bool:
    cls = type(value)
    return cls.__module__ == "dh_oracle.specials" and cls.__name__ in _GETTER_STANDIN_NAMES


def _read_dict_own(options: dict, key: str, hard_value: int) -> int:
    """读取普通映射的自有数据项；``dict.__contains__``/``__getitem__`` 绕过子类覆写钩子。"""
    if not dict.__contains__(options, key):
        return hard_value
    value = dict.__getitem__(options, key)
    return _check_limit_value(value, hard_value)


def _read_standin_own(options: object, key: str, hard_value: int) -> int:
    """对 oracle 的两个 getter 白名单替身做纯静态描述符检查（绝不调用 ``__get__``）。"""
    cls = type(options)
    for klass in cls.__mro__:
        ns = vars(klass)
        if key in ns:
            attr = ns[key]
            # 类上带 ``__get__`` 的属性（如 property）对应 JS 访问器描述符：无 'value' 字段。
            if hasattr(type(attr), "__get__"):
                fail(EXPRESSION_INPUT)
            return _check_limit_value(attr, hard_value)
    try:
        inst_dict = object.__getattribute__(options, "__dict__")
    except AttributeError:
        inst_dict = None
    if isinstance(inst_dict, dict) and key in inst_dict:
        return _check_limit_value(dict.__getitem__(inst_dict, key), hard_value)
    return hard_value


def limits_of(options: object) -> Limits:
    """移植 ``limitsOf``（``standard-expression.ts:24-39``）。

    - ``UNDEFINED``（含 ``base.UNDEFINED`` 与 oracle ``UNDEFINED``）对应 JS ``undefined``：
      触发 ``evaluate`` 默认参数 ``options = {}``，返回全部硬默认限额。
    - ``dict``（含普通 ``dict`` 子类映射）对应原型为 ``Object.prototype``/``null`` 的普通对象：
      键的枚举性不影响 ``getOwnPropertyDescriptor``，因此非枚举自有数据属性等价于普通字典项。
    - 非普通对象（``None``、数值、布尔、字符串、数组/list、函数、协程 promise、类实例、Map/Set/Date、
      Proxy 替身等）一律在读取任何实例属性前以 ``EXPRESSION_INPUT`` 拒绝。
    """
    if is_undefined(options):
        return Limits(*[HARD_LIMITS[k] for k in KEY_READ_ORDER])

    if _is_dict_obj(options):
        vals = [_read_dict_own(options, k, HARD_LIMITS[k]) for k in KEY_READ_ORDER]  # type: ignore[arg-type]
        return Limits(*vals)

    if _is_getter_standin(options):
        vals = [_read_standin_own(options, k, HARD_LIMITS[k]) for k in KEY_READ_ORDER]
        return Limits(*vals)

    fail(EXPRESSION_INPUT)
