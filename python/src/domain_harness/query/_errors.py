"""B03 有限检索的错误类型（对应 TS ``new TypeError('DH_STD_QUERY_<后缀>')``）。"""
from __future__ import annotations


class QueryError(TypeError):
    """TS 原生 ``TypeError`` 的 Python 对应：``name == "TypeError"``、``str(exc) == exc.message == 错误码``。

    ``name`` 为类属性、``message`` 为只读 property（读取 ``args[0]``），因此实例 ``__dict__`` 为空，
    自有可枚举字段为空（oracle TV ``fields == []``），同时保留 Python ``isinstance(exc, TypeError)`` 语义。
    """

    __slots__ = ()

    name = "TypeError"

    def __init__(self, code: str) -> None:
        super().__init__(code)

    @property
    def message(self) -> str:
        return str(self.args[0])
