"""JS 数值判定（``Number.isFinite``/``isInteger``/``isSafeInteger``/``validNumber``）与十进制格式化。"""
from __future__ import annotations

import math
from typing import TypeAlias

from ._pytypes import is_type_instance

MAX_SAFE_INTEGER = 2**53 - 1  # 9007199254740991

#: JSON 值域类型别名（内部类型标注用）。
JsonValue: TypeAlias = (
    None | bool | int | float | str | list["JsonValue"] | dict[str, "JsonValue"]
)


def is_js_number(x: object) -> bool:
    """JS ``typeof x === 'number'`` 的 Python 对应：``float`` 或非 ``bool`` 的原生 ``int``。

    ``JsBigInt``（``int`` 子类）与 ``bool`` 均不是 JS ``number``。
    """
    return is_type_instance(x, float) or type(x) is int


def is_finite(x: object) -> bool:
    """JS ``Number.isFinite``（不做字符串/布尔强转）。"""
    if not is_js_number(x):
        return False
    if is_type_instance(x, float):
        return math.isfinite(x)  # type: ignore[arg-type]
    try:
        return math.isfinite(float(x))  # type: ignore[arg-type]
    except OverflowError:
        return False


def is_integer(x: object) -> bool:
    """JS ``Number.isInteger``（``float`` 须有限且小数部分为 0；原生 ``int`` 为整数）。"""
    if not is_js_number(x):
        return False
    if is_type_instance(x, float):
        return math.isfinite(x) and x.is_integer()  # type: ignore[operator]
    return True


def is_safe_integer(x: object) -> bool:
    """JS ``Number.isSafeInteger``：整数且绝对值不超过 ``2**53 - 1``（``-0.0`` 视为安全整数）。"""
    if not is_integer(x):
        return False
    return -MAX_SAFE_INTEGER <= x <= MAX_SAFE_INTEGER  # type: ignore[operator]


def is_neg_zero(x: object) -> bool:
    """JS ``Object.is(x, -0)``。"""
    return is_type_instance(x, float) and x == 0.0 and math.copysign(1.0, x) < 0.0  # type: ignore[arg-type]


def valid_number(x: object) -> bool:
    """TS ``standard-expression.ts:49`` ``validNumber``：有限、非 ``-0``，若为整数则须安全整数。"""
    if not is_finite(x):
        return False
    if is_neg_zero(x):
        return False
    if is_integer(x):
        return is_safe_integer(x)
    return True


def js_number_to_string(x: float | int) -> str:
    """ECMAScript ``Number.prototype.toString(10)`` 对二进制浮点数的格式化（``String(number)``）。

    - ``-0`` 输出 ``'0'``，非有限数输出 ``'NaN'``/``'Infinity'``/``'-Infinity'``。
    - 最短往返十进制有效数字取自 Python ``repr``（与 V8 shortest digits 一致），再按 ECMA 阈值排版：
      ``1e-6 <= |x| < 1e21`` 用定点小数，其余用科学计数法（指数带 ``+``/``-`` 且无前导零）。
    """
    try:
        value = float(x)
    except OverflowError:
        value = math.inf if x > 0 else -math.inf
    if math.isnan(value):
        return "NaN"
    if value == math.inf:
        return "Infinity"
    if value == -math.inf:
        return "-Infinity"
    ax = abs(value)
    if ax == 0:
        return "0"
    sign = "-" if value < 0 else ""

    s = repr(ax)
    if "e" in s or "E" in s:
        mant, exp_part = s.replace("E", "e").split("e")
        exp10 = int(exp_part)
    else:
        mant, exp10 = s, 0
    if "." in mant:
        int_part, frac_part = mant.split(".")
    else:
        int_part, frac_part = mant, ""
    raw_digits = int_part + frac_part
    # value = int(raw_digits) * 10 ** (exp10 - len(frac_part))
    first_nonzero = 0
    while first_nonzero < len(raw_digits) and raw_digits[first_nonzero] == "0":
        first_nonzero += 1
    decimal_point_pos = len(int_part) + exp10 - first_nonzero
    digits = raw_digits[first_nonzero:].rstrip("0") or "0"
    k = len(digits)
    n = decimal_point_pos

    if k <= n <= 21:
        body = digits + "0" * (n - k)
    elif 0 < n <= 21:
        body = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        body = "0." + "0" * (-n) + digits
    else:
        e = n - 1
        mantissa = digits if k == 1 else digits[0] + "." + digits[1:]
        body = f"{mantissa}e{'+' if e >= 0 else '-'}{abs(e)}"
    return sign + body


def bigint_as_uint_n(bits: int, value: int) -> int:
    """JS ``BigInt.asUintN(bits, value)`` 的整数结果（模 ``2**bits`` 非负）。"""
    return int(value) & ((1 << bits) - 1)


def bigint_as_int_n(bits: int, value: int) -> int:
    """JS ``BigInt.asIntN(bits, value)`` 的整数结果（二进制补码截断到 ``[-2**(bits-1), 2**(bits-1)-1]``）。"""
    u = int(value) & ((1 << bits) - 1)
    return u - (1 << bits) if u >= (1 << (bits - 1)) else u
