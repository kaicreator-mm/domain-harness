"""``model-json.ts`` 错误类型，保证 TV ``err`` 编码与 TS 参照逐字段一致。"""
from __future__ import annotations

from typing import NoReturn

DEFAULT_INVALID_CODE = "MODEL_INVALID_JSON"


class ModelJsonError(ValueError):
    """对应 TS ``Error(code)``：``name == "Error"``、``message == code``、``code`` 为 ``MODEL_*``。

    ``code`` 存于 ``__slots__`` 而非实例 ``__dict__``：TS 普通 ``Error`` 没有自有可枚举属性，
    oracle 编码器用 ``vars(exc)``（去掉 ``name``）生成 ``fields``，因此槽位存放使 ``fields == []``。
    """

    __slots__ = ("code",)
    name = "Error"

    def __init__(self, code: str = DEFAULT_INVALID_CODE) -> None:
        super().__init__(code)
        self.code = code


class JsonSyntaxError(SyntaxError):
    """对应原生 ``JSON.parse`` 抛出的 ``SyntaxError``（V8 消息文本），自有可枚举属性为空。"""

    __slots__ = ()
    name = "SyntaxError"

    def __init__(self, message: str) -> None:
        super().__init__(message)


class Utf8DecodeError(TypeError):
    """Node ``TextDecoder('utf-8', {fatal: true})`` 抛出的 TypeError。

    Node 该错误的自有可枚举属性含 ``code: 'ERR_ENCODING_INVALID_ENCODED_DATA'``（须出现在 ``fields``），
    故 ``code`` 放入实例 ``__dict__``，``name`` 为类属性（编码器会跳过 ``name``）。
    """

    __slots__ = ()
    name = "TypeError"

    def __init__(self) -> None:
        super().__init__("The encoded data was not valid for encoding utf-8")
        self.code = "ERR_ENCODING_INVALID_ENCODED_DATA"


def invalid(code: str = DEFAULT_INVALID_CODE) -> NoReturn:
    """对应 TS ``export const invalid = (code = 'MODEL_INVALID_JSON'): never => { throw Error(code); }``。"""
    raise ModelJsonError(code)
