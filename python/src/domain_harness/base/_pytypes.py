"""不触发实例 ``__getattribute__`` 的类型判定工具。

Python 的 ``isinstance(x, C)`` 在直接类型不匹配时会回退读取 ``x.__class__``（触发恶意
``__getattribute__`` 或伪造 ``__class__``），而 ``type(x)`` 由 C 层直接取 ``Py_TYPE(x)``，
``issubclass(type(x), C)`` 只对类对象 MRO 求值，完全不触碰实例属性。
"""
from __future__ import annotations


def is_type_instance(value: object, cls: type | tuple[type, ...]) -> bool:
    """等价于类型域上的 ``isinstance``，但绝不读取实例的 ``__class__`` 或其他属性。"""
    return issubclass(type(value), cls)
