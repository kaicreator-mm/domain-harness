"""交互协议移植（逐行对齐 TS ``packages/domain-harness/src/interaction-protocol.ts`` @ ``7775242a``）。

非根导出的内部接缝：``make_prompt`` / ``read_response`` / ``response_data`` 语义属于 I02
（任务补充说明 §9），类型 ``InteractionPromptSpec`` / ``InteractionPrompt`` / ``InteractionRecord`` /
``InteractionResponse`` / ``InteractionSubmitResult`` 为 API.tsv 的 I02 声明。
字段名保持原样（``intentId``、``decisionKey``、``values``、``minLength`` 等）。
"""
from types import MappingProxyType
from typing import Any, Literal, NotRequired, TypedDict, TypeAlias

from domain_harness.base._numbers import is_finite, is_safe_integer, is_js_number, js_number_to_string
from domain_harness.base import UNDEFINED
from domain_harness.base._sentinel import is_hole, is_undefined
from domain_harness.base._utf import json_quote, utf16_length, utf8_byte_length
from domain_harness.decision import opaque_id
from domain_harness.decision._protocol import InteractionAction, InteractionField, InteractionValue

#: 交互协议上限（``interaction-protocol.ts:88-89``）。
MAX_BYTES = 65536
MAX_ITEMS = 256
_ACTIONS = ("submit", "revise", "text", "no-fit", "reject", "cancel")

_ALLOWED_RESPONSE_KEYS = ("intentId", "revision", "decisionKey", "action", "values", "text")
_ALLOWED_SPEC_KEYS = ("decisionKey", "title", "description", "fields", "actions")
_ALLOWED_FIELD_KEYS = (
    "id", "label", "kind", "required", "prefill",
    "minLength", "maxLength", "min", "max", "options", "completeness", "comparison",
)
_ALLOWED_FIELD_COMMON = ("id", "label", "kind", "required", "prefill")
_ALLOWED_OPTION_KEYS = ("id", "label", "reason", "scope", "recommended")
_ALLOWED_COMPARISON_KEYS = ("label", "cells")
_ALLOWED_PREFILL_KEYS = ("value", "source")

#: 澄清最终校验的预览身份与安全整数 revision（``standard-clarification.ts:37,104``）。
PREVIEW_INTENT_ID = "00000000-0000-0000-0000-000000000000"
MAX_SAFE_INTEGER = 9007199254740991

#: ECMAScript ``String.prototype.trim`` 的空白集合（JS WhiteSpace + LineTerminator；各模块私有，
#: 不跨模块导入——先例见 database/_util.py 与 decision/_js.py）。与 Python ``str.strip()`` 的
#: 集合不同：不含 U+0085 与 U+001C–U+001F，但含 U+FEFF。
JS_TRIM_CHARS = (
    chr(0x0009), chr(0x000A), chr(0x000B), chr(0x000C), chr(0x000D), chr(0x0020),
    chr(0x00A0), chr(0x1680),
    chr(0x2000), chr(0x2001), chr(0x2002), chr(0x2003), chr(0x2004), chr(0x2005),
    chr(0x2006), chr(0x2007), chr(0x2008), chr(0x2009), chr(0x200A), chr(0x2028),
    chr(0x2029), chr(0x202F), chr(0x205F), chr(0x3000), chr(0xFEFF),
)

#: ``str.strip`` 的参数形态（``strip`` 只接受 str）。
_JS_TRIM_SET = "".join(JS_TRIM_CHARS)


class InteractionError(Exception):
    """TS ``new Error(...)`` 等价物；TS 可见名固定为 ``Error``（oracle err 编码读 ``name`` 属性）。"""

    name = "Error"


# ---------------------------------------------------------------- 类型（API.tsv I02 声明）

class InteractionPromptSpec(TypedDict):
    """由领域组织的待发布表单内容（``interaction-protocol.ts:38``）。"""

    decisionKey: str
    title: str
    description: NotRequired[str]
    fields: list[InteractionField]
    actions: list[InteractionAction]


class InteractionPrompt(InteractionPromptSpec):
    """实际发布且带意图身份与修订的表单（``interaction-protocol.ts:49``）。"""

    intentId: str
    revision: int


class InteractionRecord(TypedDict):
    """响应与其当前有效性（``interaction-protocol.ts:67``）。"""

    response: "InteractionResponse"
    valid: bool


class InteractionResponse(TypedDict):
    """客户端响应动作与显式数据（``interaction-protocol.ts:57`` 判别联合收敛为单一 TypedDict）。"""

    intentId: str
    revision: int
    decisionKey: str
    action: InteractionAction
    values: NotRequired[dict[str, InteractionValue]]
    text: NotRequired[str]


class InteractionSubmitResult(TypedDict):
    """响应捕获确认；不是业务成功（``interaction-protocol.ts:83`` 判别联合收敛）。"""

    accepted: bool
    code: NotRequired[Literal["NO_PENDING", "STALE_RESPONSE", "WRONG_INTENT", "INVALID_RESPONSE", "ALREADY_SETTLED"]]


# ---------------------------------------------------------------- 内部帮助（TS 1-137）

def _invalid() -> Any:
    """TS ``invalid()``：抛 ``Error('INTERACTION_INVALID_DATA')``（``interaction-protocol.ts:91``）。"""
    raise InteractionError("INTERACTION_INVALID_DATA")


def _keys(value: Any, allowed: tuple[str, ...]) -> Any:
    """TS ``keys``：必须是普通对象且全部键在白名单内（``interaction-protocol.ts:95-98``）。

    ``MappingProxyType``（本模块的冻结对象表达）与精确 ``dict`` 同为普通对象。
    """
    if not isinstance(value, (dict, MappingProxyType)):
        return _invalid()
    for key in value.keys():
        if key not in allowed:
            return _invalid()
    return value


def _get(obj: Any, key: str) -> Any:
    """外部 JSON 对象的可选字段取值：键缺失 -> ``UNDEFINED``；显式 ``null`` 原样返回。

    TS ``obj.key`` 的可选字段读取（``!== undefined`` 判「有没有」）的 Python 等价：
    判断「有没有」只用 ``not is_undefined(v)``，JSON ``null`` 是显式提供的值，
    必须走进校验并被拒（或抛进对应的 ``catch``）。
    """
    if isinstance(obj, MappingProxyType):
        obj = dict(obj)
    if isinstance(obj, dict) and key in obj:
        return obj[key]
    return UNDEFINED


def _nullish(value: Any, default: Any) -> Any:
    """TS ``value ?? default``：undefined 与 null 都取默认（``interaction-protocol.ts:143``）。"""
    if is_undefined(value) or value is None:
        return default
    return value


def _js_falsy(value: Any) -> bool:
    """TS ``!value``：undefined、null、false、0、NaN、空串为 falsy（空数组/空对象为 truthy）。

    仅用于承接 TS 源码里显式的 falsy 判断（如 ``standard-clarification.ts:71`` 的
    ``!binding.candidates``）；可选字段的存在性判断用 ``_get`` + ``is_undefined``。
    """
    if is_undefined(value) or value is None:
        return True
    if value is False:
        return True
    if is_js_number(value) and value == 0:
        return True
    if isinstance(value, str) and value == "":
        return True
    return False


def _str(value: Any) -> bool:
    """TS ``str``：非空字符串（``interaction-protocol.ts:99``：``value.trim().length > 0``）。

    trim 用 ECMAScript 空白集合（``JS_TRIM_CHARS``），不是 Python ``str.strip()``：
    U+FEFF-only 判空，U+0085 / U+001C–001F-only 不去（非空）。
    """
    return isinstance(value, str) and len(value.strip(_JS_TRIM_SET)) > 0


def _finite(value: Any) -> bool:
    """TS ``finite``：JS number 且有限（布尔不是 number，``interaction-protocol.ts:100``）。"""
    return is_js_number(value) and is_finite(value)


def _size(value: Any) -> bool:
    """TS ``size``：0..65536 的安全整数（``interaction-protocol.ts:101``）。"""
    return is_safe_integer(value) and 0 <= value <= MAX_BYTES


def _list(value: Any) -> list[Any]:
    """TS ``list``：数组否则 invalid（``interaction-protocol.ts:102``）。"""
    if not isinstance(value, list):
        return _invalid()
    return value


def _unique(values: Any) -> bool:
    """TS ``unique``：``new Set(values).size === values.length``（``interaction-protocol.ts:103``）。"""
    try:
        return len(set(values)) == len(values)
    except TypeError:
        return False


def _js_json_text(value: Any) -> str:
    """JS ``JSON.stringify`` 的等价紧凑文本（本模块值域：普通对象/数组/字符串/有限数/布尔/null）。

    键全部带引号、数字用 JS ``String(number)`` 文本、字符串用 ES2019 well-formed 转义；
    ``MappingProxyType`` 视为普通对象读取。
    """
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if is_js_number(value):
        return js_number_to_string(value)
    if isinstance(value, str):
        return json_quote(value)
    if isinstance(value, MappingProxyType):
        return _js_json_text(dict(value))
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(_js_json_text(item) for item in value) + "]"
    if isinstance(value, dict):
        return "{" + ",".join(json_quote(key) + ":" + _js_json_text(item) for key, item in value.items()) + "}"
    raise InteractionError("INTERACTION_INVALID_DATA")


def _is_plain_container(value: Any) -> bool:
    """普通对象/数组判定（原型为 ``Object.prototype``/``Array.prototype``）。

    本模块以 ``MappingProxyType``/``tuple`` 表达 TS 冻结对象/数组，它们同样是
    原型为 ``Object.prototype``/``Array.prototype`` 的普通数据，快照必须接受。
    """
    return type(value) in (dict, list, tuple) or isinstance(value, MappingProxyType)


def _snapshot(input_value: Any) -> Any:
    """TS ``snapshot``（``interaction-protocol.ts:105-137``）：只复制普通 JSON 数据。

    拒绝访问器、循环、特殊对象、非 JSON 值及过大/过深数据；从不调用 ``toJSON``。
    Python 等价物：仅接受精确 ``dict``/``list``（类实例/自定义映射等特殊对象在原型检查处拒绝）；
    JS 稀疏数组以 oracle ``HOLE`` 哨兵还原，逐位判洞等价 ``own.length !== value.length + 1``；
    JS 数组额外命名属性与符号键在 Python 无对应构造，等价负例为非字符串键（README 差异说明）。
    TS 逐层 ``Object.freeze``；Python 以 ``MappingProxyType``（对象）/``tuple``（数组）表达，
    深层可变性差异不影响观察等价（README）。
    """
    nodes = 0
    bytes_used = 0
    active: set[int] = set()

    def copy(value: Any, depth: int) -> Any:
        nonlocal nodes, bytes_used
        nodes += 1
        if nodes > 4096 or depth > 16:
            return _invalid()
        if isinstance(value, str):
            bytes_used += utf8_byte_length(value)
            if bytes_used > MAX_BYTES:
                return _invalid()
            return value
        if value is None or isinstance(value, bool) or _finite(value):
            return value
        if not _is_plain_container(value) or id(value) in active:
            return _invalid()
        active.add(id(value))
        try:
            if type(value) in (list, tuple):
                length = len(value)
                if length > 4096:
                    return _invalid()
                for item in value:
                    if is_hole(item):
                        return _invalid()
                result_list: list[Any] = []
                for item in value:
                    result_list.append(copy(item, depth + 1))
                return result_list
            own = list(value.keys())
            if len(own) > 4096:
                return _invalid()
            for key in own:
                if not isinstance(key, str):
                    return _invalid()
            result_obj: dict[str, Any] = {}
            for key in own:
                bytes_used += utf8_byte_length(key)
                if bytes_used > MAX_BYTES:
                    return _invalid()
                result_obj[key] = copy(value[key], depth + 1)
            return result_obj
        finally:
            active.discard(id(value))

    result = copy(input_value, 0)
    if utf8_byte_length(_js_json_text(result)) > MAX_BYTES:
        return _invalid()
    return result


def _value_matches(field: Any, value: Any) -> bool:
    """TS ``valueMatches``（``interaction-protocol.ts:139-150``）：按字段类别校验取值。"""
    kind = field["kind"]
    if kind in ("string", "text", "file"):
        if not isinstance(value, str):
            return False
        if kind == "file" and not _str(value):
            return False
        # TS ``value.length`` 是 UTF-16 码元数（interaction-protocol.ts:142-143）；
        # ``field.minLength ?? 0`` / ``field.maxLength ?? MAX_BYTES``（undefined 与 null 都取默认）。
        units = utf16_length(value)
        return units >= _nullish(_get(field, "minLength"), 0) and units <= _nullish(_get(field, "maxLength"), MAX_BYTES)
    if kind == "number":
        if not _finite(value):
            return False
        minimum = _get(field, "min")
        if not is_undefined(minimum) and value < (0 if minimum is None else minimum):
            # TS ``value >= field.min``：null 经 JS ToNumber 归零（IP:144）。
            return False
        maximum = _get(field, "max")
        if not is_undefined(maximum) and value > (0 if maximum is None else maximum):
            return False
        return True
    if kind == "boolean":
        return isinstance(value, bool)
    if kind == "choice":
        return isinstance(value, str) and any(option["id"] == value for option in field["options"])
    if kind == "multi-choice":
        if not isinstance(value, list) or not _unique(value):
            return False
        if field.get("required") is True and len(value) == 0:
            return False
        option_ids = [option["id"] for option in field["options"]]
        return all(isinstance(item, str) and item in option_ids for item in value)
    return False


# ---------------------------------------------------------------- make_prompt（TS 153-203）

def make_prompt(spec: Any, intent_id: Any, revision: Any) -> Any:
    """TS ``makePrompt``：校验并快照待发布表单（``interaction-protocol.ts:153-203``）。

    失败抛 ``Error('INTERACTION_INVALID_DATA')``；成功返回 ``MappingProxyType``（TS 冻结快照）。
    """
    raw = dict(_keys(_snapshot(spec), _ALLOWED_SPEC_KEYS))
    if not opaque_id(_get(raw, "decisionKey")) or not _str(_get(raw, "title")) or (
        not is_undefined(_get(raw, "description")) and not isinstance(_get(raw, "description"), str)
    ):
        return _invalid()
    fields = _list(_get(raw, "fields"))
    actions = _list(_get(raw, "actions"))
    if len(actions) == 0 or not _unique(actions) or any(
        not isinstance(action, str) or action not in _ACTIONS for action in actions
    ):
        return _invalid()
    submit_only = len(actions) == 1 and actions[0] == "submit"
    ids: set[str] = set()
    items = len(fields)
    for field in fields:
        f = dict(_keys(field, _ALLOWED_FIELD_KEYS))
        if (
            not opaque_id(_get(f, "id"))
            or f["id"] in ids
            or not _str(_get(f, "label"))
            or not is_undefined(_get(f, "required")) and not isinstance(_get(f, "required"), bool)
        ):
            return _invalid()
        ids.add(f["id"])
        kind = _get(f, "kind")
        if kind in ("string", "text", "file"):
            _keys(f, _ALLOWED_FIELD_COMMON + ("minLength", "maxLength"))
            min_length = _get(f, "minLength")
            max_length = _get(f, "maxLength")
            if (not is_undefined(min_length) and not _size(min_length)) or (not is_undefined(max_length) and not _size(max_length)):
                return _invalid()
            if _size(min_length) and _size(max_length) and min_length > max_length:
                return _invalid()
        elif kind == "number":
            _keys(f, _ALLOWED_FIELD_COMMON + ("min", "max"))
            minimum = _get(f, "min")
            maximum = _get(f, "max")
            if (not is_undefined(minimum) and not _finite(minimum)) or (not is_undefined(maximum) and not _finite(maximum)):
                return _invalid()
            if _finite(minimum) and _finite(maximum) and minimum > maximum:
                return _invalid()
        elif kind == "boolean":
            _keys(f, _ALLOWED_FIELD_COMMON)
        elif kind in ("choice", "multi-choice"):
            _keys(f, _ALLOWED_FIELD_COMMON + ("options", "completeness", "comparison"))
            options = _list(f.get("options"))
            option_ids: set[str] = set()
            items += len(options)
            if f.get("completeness") not in ("complete", "incomplete"):
                return _invalid()
            for option in options:
                o = dict(_keys(option, _ALLOWED_OPTION_KEYS))
                if (
                    not opaque_id(o.get("id"))
                    or o["id"] in option_ids
                    or not _str(o.get("label"))
                    or ("reason" in o and not isinstance(o["reason"], str))
                    or ("scope" in o and not isinstance(o["scope"], str))
                    or ("recommended" in o and not isinstance(o["recommended"], bool))
                ):
                    return _invalid()
                option_ids.add(o["id"])
            comparison = _get(f, "comparison")
            if not is_undefined(comparison):
                for row in _list(comparison):
                    r = dict(_keys(row, _ALLOWED_COMPARISON_KEYS))
                    if not _str(r.get("label")) or not isinstance(r.get("cells"), dict):
                        return _invalid()
                    for cell_key, cell_value in r["cells"].items():
                        if cell_key not in option_ids or not isinstance(cell_value, str):
                            return _invalid()
        else:
            return _invalid()
        if submit_only and f.get("required") is True and (
            (kind in ("choice", "multi-choice") and len(f["options"]) == 0)
            or (kind == "file" and f.get("maxLength") == 0)
        ):
            return _invalid()
        prefill = _get(f, "prefill")
        if not is_undefined(prefill):
            p = dict(_keys(prefill, _ALLOWED_PREFILL_KEYS))
            if not _str(p.get("source")) or not _value_matches(f, p.get("value")):
                return _invalid()
    if items > MAX_ITEMS:
        return _invalid()
    merged = dict(raw)
    merged["intentId"] = intent_id
    merged["revision"] = revision
    return MappingProxyType(_snapshot(merged))


# ---------------------------------------------------------------- read_response / response_data（TS 205-228）

def read_response(response: Any, prompt: Any) -> Any:
    """TS ``readResponse``：按当前已发布表单校验响应（``interaction-protocol.ts:205-224``）。

    返回输入对象本身（TS 返回 ``r``，不做复制）；失败抛 ``Error('INTERACTION_INVALID_DATA')``。
    """
    r = _keys(response, _ALLOWED_RESPONSE_KEYS)
    prompt_actions = prompt["actions"]
    if (
        _get(r, "intentId") != prompt["intentId"]
        or _get(r, "revision") != prompt["revision"]
        or _get(r, "decisionKey") != prompt["decisionKey"]
        or not isinstance(_get(r, "action"), str)
        or _get(r, "action") not in prompt_actions
    ):
        return _invalid()
    base_keys = ("intentId", "revision", "decisionKey", "action")
    action = r["action"]
    if action == "submit" or (action == "revise" and "values" in r):
        _keys(r, base_keys + ("values",))
        values = r.get("values")
        if not isinstance(values, dict):
            return _invalid()
        if action == "revise" and len(values) == 0:
            return _invalid()
        for value_key, value_item in values.items():
            field = next((item for item in prompt["fields"] if item["id"] == value_key), None)
            if field is None or not _value_matches(field, value_item):
                return _invalid()
        if action == "submit" and any(
            field.get("required") is True and field["id"] not in values for field in prompt["fields"]
        ):
            return _invalid()
    elif action == "text" or action == "revise":
        _keys(r, base_keys + ("text",))
        if not _str(r.get("text")):
            return _invalid()
    else:
        _keys(r, base_keys)
    return r


def response_data(input_value: Any) -> Any:
    """TS ``responseData``：先复制外部响应再读取关联字段（``interaction-protocol.ts:227``）。"""
    return MappingProxyType(_keys(_snapshot(input_value), _ALLOWED_RESPONSE_KEYS))
