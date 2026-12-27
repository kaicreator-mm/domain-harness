"""``domain_harness.cli`` 的错误类型：对应 TS ``new Error(code)``。"""


class CliError(Exception):
    """普通 ``Error`` 语义的异常：``name == 'Error'``、``str(exc) == code``，无自有可枚举额外字段。

    ``code`` 存于 ``__slots__``，``name`` 为类属性，因此实例 ``__dict__`` 为空，与 TS 普通
    ``Error`` 的 ``Object.keys(err) == []`` 对齐（TV ``err`` 的 ``fields`` 为 ``[]``）。
    """

    __slots__ = ("code",)
    name = "Error"

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code
