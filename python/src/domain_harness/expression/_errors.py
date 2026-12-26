"""受限表达式错误类型与错误码（对齐 TS ``new TypeError(code)``）。"""
from typing import NoReturn

EXPRESSION_INVALID = "EXPRESSION_INVALID"
EXPRESSION_LIMIT = "EXPRESSION_LIMIT"
EXPRESSION_INPUT = "EXPRESSION_INPUT"
EXPRESSION_EVALUATION = "EXPRESSION_EVALUATION"


class ExpressionError(TypeError):
    """对应 ``standard-expression.ts:23`` 的 ``new TypeError(code)``。

    - ``name`` 为类属性 ``"TypeError"``，``str(exc)`` 为错误码（``args[0]``）。
    - 实例不写入任何自定义属性（``vars(exc)`` 为空字典），因此 oracle 编码的
      ``fields == []``，与 TS ``Error`` 的非可枚举 ``name``/``message`` 规则一致。
    - 与 TS 一样不设置 ``.code`` 属性；调用方读取 ``str(exc)`` 获得错误码。
    """

    __slots__ = ()
    name = "TypeError"

    def __init__(self, message: str) -> None:
        super().__init__(message)


def fail(code: str) -> NoReturn:
    """抛出 ``ExpressionError(code)``（TS ``fail(code)``）。"""
    raise ExpressionError(code)
