"""共享校验原语（standard-external-workflow.ts:32-42 的逐行移植）。

- ``id``（:32）：字符串且 UTF-16 长度 1..1024。
- ``validIdentity``（:33）：contract/revision 过 ``id`` 且 packagePin 匹配 ``/^[a-f0-9]{64}$/u``。
- ``object``（:34）：普通对象（TS 排除数组与 null；Python 对应 dict）。
- ``stop``（:35）：``{status, reason: {code, message: code}}``。
- ``matches``（:37）：contract/revision/packagePin 三字段严格相等。
- ``validOutcome``（:38-42）：COMPLETE 必须自有 ``value``；其余五态必须带合法 ``reason``。
"""
import re
from typing import Any

from domain_harness.base._numbers import js_number_to_string
from domain_harness.base._sentinel import is_undefined
from domain_harness.base._utf import utf16_length

NON_COMPLETE_STATUSES = ("REJECT", "UNKNOWN", "FAILED", "ASK", "WAIT")
_ID_MAX = 1024
_PACKAGE_PIN_RE = re.compile(r"^[a-f0-9]{64}$")


def is_id(value: Any) -> bool:
    """TS ``id``（:32）：字符串且 UTF-16 码元长度 1..1024。"""
    return isinstance(value, str) and 0 < utf16_length(value) <= _ID_MAX


def valid_identity(value: Any) -> bool:
    """TS ``validIdentity``（:33）。仅在 ``null``/``undefined`` 上读属性会抛 V8 TypeError。"""
    if value is None or is_undefined(value):
        raise property_read_type_error(value, "contract")
    if not isinstance(value, dict):
        # TS 里数字/字符串/布尔/数组读取 ``.contract`` 得到 undefined（包装对象语义），返回 False。
        return False
    return (
        is_id(value.get("contract"))
        and is_id(value.get("revision"))
        and isinstance(value.get("packagePin"), str)
        and _PACKAGE_PIN_RE.fullmatch(value["packagePin"]) is not None
    )


def plain_object(value: Any) -> bool:
    """TS ``object``（:34）：真值、对象类型、非数组；Python 对应 dict。"""
    return isinstance(value, dict)


def stop(status: str, code: str) -> dict:
    """TS ``stop``（:35）：message 与 code 相同。"""
    return {"status": status, "reason": {"code": code, "message": code}}


def matches(value: Any, expected: Any) -> bool:
    """TS ``matches``（:37）：三字段严格相等（=== 对字符串即 ==）。

    缺键经 ``dict.get`` 读出 ``None``，等价于 JS 读出 ``undefined``——``undefined !==
    任何预期值``，因此任一字段缺失即整体不等（拒绝），与 TS 的严格不等号语义一致。
    """
    return (
        value.get("contract") == expected.get("contract")
        and value.get("revision") == expected.get("revision")
        and value.get("packagePin") == expected.get("packagePin")
    )


def valid_outcome(value: Any) -> bool:
    """TS ``validOutcome``（:38-42）。COMPLETE 只要求自有 ``value`` 键。"""
    if not plain_object(value):
        return False
    if value.get("status") == "COMPLETE":
        return "value" in value
    status = value.get("status")
    reason = value.get("reason")
    return (
        isinstance(status, str)
        and status in NON_COMPLETE_STATUSES
        and isinstance(reason, dict)
        and is_id(reason.get("code"))
        and isinstance(reason.get("message"), str)
    )


def property_read_type_error(container: Any, prop: str) -> TypeError:
    """V8 ``Cannot read properties of <x> (reading '<prop>')`` 口径（null/undefined 精确）。"""
    if container is None:
        display = "null"
    elif is_undefined(container):
        display = "undefined"
    elif isinstance(container, bool):
        display = "true" if container else "false"
    elif isinstance(container, (int, float)):
        display = js_number_to_string(container)
    elif isinstance(container, str):
        display = "'" + container + "'"
    else:
        display = str(container)
    return TypeError(f"Cannot read properties of {display} (reading '{prop}')")
