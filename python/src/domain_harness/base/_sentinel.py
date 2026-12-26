"""JS ``undefined`` 缺失哨兵。"""
from __future__ import annotations

from typing import Any

from ._pytypes import is_type_instance


class Undefined:
    """JS ``undefined`` 的单例类型：``repr`` 为 ``UNDEFINED``，与 ``None``/``False``/``0``/``""`` 区分。"""

    __slots__ = ()
    _instance: Undefined | None = None

    def __new__(cls) -> Undefined:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self) -> str:
        return "UNDEFINED"

    def __bool__(self) -> bool:
        return False

    def __reduce__(self) -> tuple[Any, tuple[()]]:
        return (_get_undefined, ())


def _get_undefined() -> Undefined:
    return UNDEFINED


#: JS ``undefined`` 单例。
UNDEFINED: Undefined = Undefined()


def _is_oracle_singleton(value: Any, tag_name: str) -> bool:
    """不导入 ``dh_oracle``，仅按模块与类名识别其只读单例（不调用实例 ``__getattr__``）。"""
    cls = type(value)
    if cls.__name__ != "_Singleton" or cls.__module__ != "dh_oracle.tagged":
        return False
    return object.__getattribute__(value, "_name") == tag_name


def is_undefined(value: object) -> bool:
    """识别本包 ``UNDEFINED`` 或 oracle 线码还原的 ``dh_oracle.tagged.UNDEFINED``。"""
    return is_type_instance(value, Undefined) or _is_oracle_singleton(value, "UNDEFINED")


def is_hole(value: object) -> bool:
    """识别 oracle 线码还原的数组空洞 ``HOLE``（缺失下标，不等同于 ``undefined``）。"""
    return _is_oracle_singleton(value, "HOLE")
