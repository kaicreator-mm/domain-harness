"""``durable-codec.ts`` 的 Python 移植：规范化 JSON、编解码、确定性摘要、重绑定清单与定义绑定。

逐行对照 TS 基线 ``7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`` 的
``packages/domain-harness/src/durable-codec.ts``（行号引用见各 docstring）。
``durable-contract.ts`` 的运行值从 ``_contract`` 导入；W03 的 ``slot_declarations`` /
``capability_data`` 按「依赖指向已完成前置」从 ``domain_harness.region`` 导入。
"""
from __future__ import annotations

import inspect
import json
import weakref
from typing import Any, Callable

from domain_harness.base import UNDEFINED, is_finite, is_safe_integer
from domain_harness.base._pytypes import is_type_instance
from domain_harness.base._sentinel import is_undefined
from domain_harness.base._utf import json_quote
from domain_harness.region._capabilities import capability_data
from domain_harness.region._slots import slot_declarations

from ._contract import (
    accepted,
    default_durable_store_limits,
    definition_pin_digest,
    invalid_manifest_error,
    rejected,
    resolve_durable_limits,
    snapshot_definition_pin,
)
from ._contract import bound_exceeded as _bound_exceeded
from ._contract import invalid_definition as _invalid_definition
from ._js import (
    MAX_LENGTH,
    MAX_STRING_LENGTH,
    _MEMBER_ABSENT,
    freeze,
    is_js_number,
    is_plain_array,
    is_plain_mapping,
    js_number_is_neg_zero,
    js_number_text,
    js_trim,
    safe_integer,
    same_value,
    sha256_hex_text,
    stringify,
    utf16_sort_key,
    utf8_len,
)
from ._js import _member_of as _js_member_of

#: ``durable-codec.ts:15`` ``forbidden``。
_FORBIDDEN = frozenset({"__proto__", "prototype", "constructor"})

#: ``durable-codec.ts:119`` ``declarationBounds``。
_DECLARATION_BOUNDS = freeze({"maxDepth": 0x7FFFFFFF, "maxJsonItems": 0x7FFFFFFF, "maxKeyBytes": 0x7FFFFFFF})

#: ``durable-codec.ts:209`` memory scopes 合法集合。
_MEMORY_SCOPES = frozenset({"step", "workflow", "task", "session", "user", "app"})

_DECLARATION_KINDS = ("child", "actor", "region", "slot", "wait", "memory", "operation")


# ---------------------------------------------------------------- canonical JSON (durable-codec.ts:18-79)

def _read_bound(bounds: Any, name: str) -> Any:
    """``bounds[name]``（A2 / RV-D01-8）：属性或普通映射键（r4b ``_js._member_of``）；
    缺席 → ``UNDEFINED``（随后 ``safe_integer`` 判 BOUND_EXCEEDED，与 TS 属性 undefined
    一致）。原始值（str / int / float / bool / 函数）无该属性 → 同样 UNDEFINED。"""
    member = _js_member_of(bounds, name)
    return UNDEFINED if member is _MEMBER_ABSENT else member


def canonical_durable_json(value: Any, bounds: Any, max_bytes: Any) -> dict[str, Any]:
    """``durable-codec.ts:18-79`` ``canonicalDurableJson``。

    显式工作栈；拒绝隐式类型转换、访问器、循环以及无界展开。对象键按默认 ``.sort()``
    （UTF-16 码元序）升序输出，数组按下标；输出无空白。``max_bytes`` 的上界是
    ``buffer.constants.MAX_LENGTH``（本 Node 构建为 2^53-1，冻结合同常量）。
    """
    # TS ``durable-codec.ts:19`` 先判 ``maxBytes > MAX_LENGTH``，再读 ``bounds.maxDepth``。
    if not safe_integer(max_bytes) or max_bytes > MAX_LENGTH:
        return _bound_exceeded()
    if bounds is None or is_undefined(bounds):
        # TS 属性读取对 null / undefined 直接抛 TypeError（V8 文案按 Node 22.23.3 实测）。
        kind = "null" if bounds is None else "undefined"
        raise TypeError(f"Cannot read properties of {kind} (reading 'maxDepth')")
    max_depth = _read_bound(bounds, "maxDepth")
    max_json_items = _read_bound(bounds, "maxJsonItems")
    max_key_bytes = _read_bound(bounds, "maxKeyBytes")
    for bound in (max_depth, max_json_items, max_key_bytes):
        if not safe_integer(bound) or bound <= 0:
            return _bound_exceeded()

    parts: list[str] = []
    bytes_used = 0

    def append(text: str) -> bool:
        nonlocal bytes_used
        n = utf8_len(text)
        if n > max_bytes - bytes_used:
            return False
        bytes_used += n
        if bytes_used > MAX_STRING_LENGTH:
            return False
        parts.append(text)
        return True

    pending: list[tuple[str, Any, int]] = [("value", value, 0)]  # (kind, payload, depth)
    ancestors: set[int] = set()
    visited = 0
    scheduled = 1
    while pending:
        kind, payload, depth = pending.pop()
        if kind == "exit":
            ancestors.discard(payload)
            continue
        if kind == "text":
            if not append(payload):
                return _bound_exceeded()
            continue
        visited += 1
        if visited > max_json_items or depth > max_depth:
            return _bound_exceeded()
        v = payload
        # 标量分支（null / boolean / number / string）；bool 先于 int 判断。
        if v is None or is_type_instance(v, bool) or is_js_number(v) or is_type_instance(v, str):
            if is_js_number(v) and (not is_finite(v) or js_number_is_neg_zero(v)):
                return rejected("CODEC_INVALID")
            if is_type_instance(v, str) and utf8_len(v) > max_bytes - bytes_used:
                return _bound_exceeded()
            if not append(_scalar_text(v)):
                return _bound_exceeded()
            continue
        if id(v) in ancestors:
            return rejected("CODEC_INVALID")
        if is_plain_array(v):
            array = True
            length = len(v)
            all_keys: list[Any] = [str(i) for i in range(length)] + ["length"]
            names = [str(i) for i in range(length)]
        elif is_plain_mapping(v):
            array = False
            all_keys = list(v.keys())
            names = sorted(all_keys, key=utf16_sort_key) if all(
                is_type_instance(k, str) for k in all_keys) else all_keys
        else:
            # Proxy、访问器对象、类实例、Map/Set、bigint、undefined 等价物：
            # Python 里一律不是普通 dict/list。
            return rejected("CODEC_INVALID")
        if len(all_keys) > max_json_items - visited + (1 if array else 0):
            return _bound_exceeded()
        if any(not is_type_instance(k, str) for k in all_keys):
            return rejected("CODEC_INVALID")
        if array and length > max_json_items - visited:
            return _bound_exceeded()
        if array and (len(all_keys) != len(names) + 1 or len(names) > max_json_items - visited):
            return rejected("CODEC_INVALID")
        if len(names) > max_json_items - scheduled:
            return _bound_exceeded()
        scheduled += len(names)
        if not append("[" if array else "{"):
            return _bound_exceeded()
        oid = id(v)
        ancestors.add(oid)
        pending.append(("exit", oid, depth))
        pending.append(("text", "]" if array else "}", depth))
        for i in range(len(names) - 1, -1, -1):
            key = names[i]
            if is_undefined(key) or key in _FORBIDDEN:
                return rejected("CODEC_INVALID")
            if utf8_len(key) > max_key_bytes:
                return _bound_exceeded()
            if array:
                pending.append(("value", v[int(key)], depth + 1))
            else:
                pending.append(("value", v[key], depth + 1))
                pending.append(("text", json_quote(key) + ":", depth))
            if i > 0:
                pending.append(("text", ",", depth))
    return accepted("".join(parts))


def _scalar_text(v: Any) -> str:
    """``JSON.stringify`` 标量文本。"""
    if v is None:
        return "null"
    if is_type_instance(v, bool):
        return "true" if v else "false"
    if is_type_instance(v, str):
        return json_quote(v)
    return js_number_text(v)


def encode_durable_value(codec: Any, value: Any, bounds: Any, max_bytes: Any) -> dict[str, Any]:
    """``durable-codec.ts:81-84``：``canonicalDurableJson(codec.encode(value), …)``，
    codec 异常 → CODEC_INVALID。"""
    try:
        return canonical_durable_json(_codec_member(codec, "encode")(value), bounds, max_bytes)
    except Exception:
        return rejected("CODEC_INVALID")


def decode_durable_value(codec: Any, text: Any, bounds: Any, max_bytes: Any) -> dict[str, Any]:
    """``durable-codec.ts:86-97`` ``decodeDurableValue``。

    ``text`` 不是字符串或字节超限 → BOUND_EXCEEDED；原生 ``JSON.parse`` 后再规范化必须与
    原文逐字节相同（非规范编码一律 CODEC_INVALID）；``codec.decode(parsed)`` 必须 accepted；
    再次编码必须仍等于原文（编解码往返稳定性）。
    """
    if not is_type_instance(text, str) or utf8_len(text) > max_bytes:
        return _bound_exceeded()
    try:
        parsed = json.loads(text)
        canonical = canonical_durable_json(parsed, bounds, max_bytes)
        if canonical["kind"] != "accepted" or canonical["value"] != text:
            return rejected("CODEC_INVALID")
        result = _codec_member(codec, "decode")(parsed)
        if not isinstance(result, dict) or result.get("kind") != "accepted":
            return rejected("CODEC_INVALID")
        encoded = encode_durable_value(codec, result.get("value"), bounds, max_bytes)
        if encoded["kind"] == "accepted" and encoded["value"] == text:
            return result
        return rejected("CODEC_INVALID")
    except Exception:
        return rejected("CODEC_INVALID")


def durable_digest(text: Any) -> str:
    """``durable-codec.ts:99-101``：文本 UTF-8 的 sha256 十六进制。"""
    return sha256_hex_text(text)


def _codec_member(codec: Any, name: str) -> Callable[[Any], Any]:
    """读 codec 的 ``id``/``version``/``encode``/``decode``（dict 与 Protocol 对象都接受）。"""
    if isinstance(codec, dict):
        member = codec.get(name, UNDEFINED)
    else:
        member = getattr(codec, name, UNDEFINED)
    return member


# ---------------------------------------------------------------- manifest (durable-codec.ts:103-359)

class _ManifestEntry:
    """一条声明条目：kind、key、original（对象身份）、可选 childDefinition、descriptor 与
    ``unchanged`` 检查。"""

    __slots__ = ("kind", "key", "original", "child_definition", "descriptor", "unchanged")

    def __init__(self, kind: str, key: str, original: Any, descriptor: Any,
                 unchanged: Callable[[], bool], child_definition: Any = None) -> None:
        self.kind = kind
        self.key = key
        self.original = original
        self.child_definition = child_definition
        self.descriptor = descriptor
        self.unchanged = unchanged


_ISSUED_MANIFESTS: "weakref.WeakKeyDictionary[Any, Any]" = weakref.WeakKeyDictionary()
_ISSUE_MANIFEST_TOKEN = object()


class DurableRebindManifest:
    """``durable-codec.ts:305-359``：只由同步受信声明工厂产生清单；注册器在声明回调退出后
    立即失效。构造函数私有（token 守卫），只能经 :meth:`declare` 签发。"""

    def __init__(self, token: Any) -> None:
        if token is not _ISSUE_MANIFEST_TOKEN:
            raise invalid_manifest_error()

    @staticmethod
    def definition_digest(definition: Any, limits: Any = None) -> dict[str, Any]:
        """``durable-codec.ts:310-313``：生成期计算定义摘要；只描述当前声明，不签发运行权限。"""
        if limits is None or is_undefined(limits):
            limits = default_durable_store_limits()
        return definition_manifest_digest(definition, limits)

    @staticmethod
    def declare(build: Any) -> "DurableRebindManifest":
        return _declare(build)


def _sync_callback(value: Any) -> None:
    """``durable-codec.ts:144-146``：必须是同步函数（async 函数、非函数都非法）。"""
    if not callable(value) or inspect.iscoroutinefunction(value) or inspect.isgeneratorfunction(value):
        raise invalid_manifest_error()


def _callback(value: Any) -> None:
    """``durable-codec.ts:147-149``：函数即可（async 允许）。"""
    if not callable(value):
        raise invalid_manifest_error()


def _nonempty(value: Any) -> str:
    """``durable-codec.ts:136-139``：字符串、JS trim 后非空、不含 NUL。"""
    if not is_type_instance(value, str) or not js_trim(value) or "\0" in value:
        raise invalid_manifest_error()
    return value


def _positive(value: Any) -> int:
    """``durable-codec.ts:140-143``：正的安全整数 ≤ 2^31-1。"""
    if not safe_integer(value) or value <= 0 or value > 0x7FFFFFFF:
        raise invalid_manifest_error()
    return value


def _own_record(value: Any) -> dict[str, Any]:
    """``durable-codec.ts:123-135`` ``ownRecord``：读取受信声明自身的普通数据属性。"""
    if not is_plain_mapping(value):
        raise invalid_manifest_error()
    out: dict[str, Any] = {}
    for key in list(value.keys()):
        if not is_type_instance(key, str) or key in _FORBIDDEN:
            raise invalid_manifest_error()
        out[key] = value[key]
    return out


def _snapshot_own(value: Any, checks: list[Callable[[], bool]]) -> dict[str, Any]:
    """``durable-codec.ts:150-158`` ``snapshotOwn``：快照自有数据属性并登记「未变更」检查。"""
    before = _own_record(value)
    keys = sorted(before, key=utf16_sort_key)

    def unchanged() -> bool:
        after = _own_record(value)
        return len(after) == len(keys) and all(k in after and same_value(before[k], after[k]) for k in keys)

    checks.append(unchanged)
    return before


def _snapshot_array(value: Any, checks: list[Callable[[], bool]]) -> list[Any]:
    """``durable-codec.ts:159-176`` ``snapshotArray``：稠密真数组的逐元素快照与未变更检查。"""
    if not is_plain_array(value):
        raise invalid_manifest_error()
    out = list(value)

    def unchanged() -> bool:
        if not is_plain_array(value) or len(value) != len(out):
            return False
        return all(same_value(out[i], value[i]) for i in range(len(out)))

    checks.append(unchanged)
    return out


def _codec_descriptor(value: Any, checks: list[Callable[[], bool]]) -> dict[str, Any]:
    """``durable-codec.ts:177-182`` ``codecDescriptor``：``{id, version}`` 纯数据投影。"""
    if not is_plain_mapping(value):
        raise invalid_manifest_error()
    own = _snapshot_own(value, checks)
    _sync_callback(_member_of(own, "encode"))
    _sync_callback(_member_of(own, "decode"))
    return {"id": _nonempty(_member_of(own, "id")), "version": _positive(_member_of(own, "version"))}


def _member_of(record: Any, name: str) -> Any:
    if isinstance(record, dict):
        return record.get(name, UNDEFINED)
    return getattr(record, name, UNDEFINED)


def _pin_descriptor(value: Any, checks: list[Callable[[], bool]]) -> dict[str, Any]:
    """``durable-codec.ts:183-189`` ``pinDescriptor``。"""
    if not is_plain_mapping(value):
        raise invalid_manifest_error()
    _snapshot_own(value, checks)
    pinned = snapshot_definition_pin(value, 0x7FFFFFFF)
    if pinned["kind"] != "accepted":
        raise invalid_manifest_error()
    return dict(pinned["value"])


def _declaration_json(value: Any, checks: list[Callable[[], bool]]) -> Any:
    """``durable-codec.ts:190-198`` ``declarationJson``：规范化编码后取纯数据并登记未变更检查。"""
    encoded = canonical_durable_json(value, _DECLARATION_BOUNDS, MAX_STRING_LENGTH)
    if encoded["kind"] != "accepted":
        raise invalid_manifest_error()
    encoded_text = encoded["value"]

    def unchanged() -> bool:
        current = canonical_durable_json(value, _DECLARATION_BOUNDS, MAX_STRING_LENGTH)
        return current["kind"] == "accepted" and current["value"] == encoded_text

    checks.append(unchanged)
    return json.loads(encoded_text)


def _record_descriptor(value: Any, checks: list[Callable[[], bool]]) -> list[Any]:
    """``durable-codec.ts:199-213`` ``recordDescriptor``：memory 记录字段描述（按键名升序）。"""
    if not is_plain_mapping(value):
        raise invalid_manifest_error()
    fields = _snapshot_own(value, checks)
    out = []
    for key in sorted(fields, key=utf16_sort_key):
        field = fields[key]
        if not is_plain_mapping(field):
            raise invalid_manifest_error()
        own = _snapshot_own(field, checks)
        _sync_callback(_member_of(own, "confirm"))
        raw_scopes = _snapshot_array(_member_of(own, "scopes"), checks)
        scopes = [_nonempty(s) for s in raw_scopes]
        if len(scopes) == 0 or len(set(scopes)) != len(scopes) or any(s not in _MEMORY_SCOPES for s in scopes):
            raise invalid_manifest_error()
        out.append({
            "key": _nonempty(key),
            "codec": _codec_descriptor(_member_of(own, "codec"), checks),
            "scopes": sorted(scopes, key=utf16_sort_key),
            "maxEntries": _positive(_member_of(own, "maxEntries")),
            "retentionMs": _positive(_member_of(own, "retentionMs")),
        })
    return out


def _manifest_entry(kind: str, original: Any, child_definition: Any = None) -> _ManifestEntry:
    """``durable-codec.ts:215-299`` ``manifestEntry``：按 kind 提炼纯数据 descriptor。"""
    checks: list[Callable[[], bool]] = []
    v = _snapshot_own(original, checks)
    if kind == "memory":
        key = _nonempty(_member_of(v, "id"))
        descriptor: Any = {"id": key, "pin": _nonempty(_member_of(v, "pin")),
                           "fields": _record_descriptor(_member_of(v, "fields"), checks)}
    elif kind == "wait":
        key = _nonempty(_member_of(v, "id"))
        _callback(_member_of(v, "verify"))  # verify 允许 async
        descriptor = {"id": key, "pin": _nonempty(_member_of(v, "pin")),
                      "codec": _codec_descriptor(_member_of(v, "codec"), checks)}
    elif kind == "operation":
        provider = _nonempty(_member_of(v, "providerId"))
        adapter = _nonempty(_member_of(v, "adapterId"))
        key = _js_json_text([provider, adapter])
        for name in ("resourceNamespace", "makeReadback", "resourceKey", "classify"):
            _sync_callback(_member_of(v, name))
        _callback(_member_of(v, "dispatch"))
        _callback(_member_of(v, "readback"))
        replay = _member_of(v, "replay")
        if replay != "never" and replay != "verified-not-committed-same-id":
            raise invalid_manifest_error()
        descriptor = {"providerId": provider, "adapterId": adapter,
                      "adapterPin": _nonempty(_member_of(v, "adapterPin")),
                      "input": _codec_descriptor(_member_of(v, "input"), checks),
                      "descriptor": _codec_descriptor(_member_of(v, "descriptor"), checks),
                      "output": _codec_descriptor(_member_of(v, "output"), checks),
                      "replay": replay}
    else:
        key = _nonempty(_member_of(v, "key"))
        if kind == "slot":
            slot = _member_of(v, "slot")
            if not is_plain_mapping(slot):
                raise invalid_manifest_error()
            own = _snapshot_own(slot, checks)
            slot_id = _nonempty(_member_of(own, "id"))
            _sync_callback(_member_of(own, "accepts"))
            # 复用现有私有签发身份；不能用结构相同的普通对象替代原生 Slot。
            slot_declarations({"value": slot}, 1)
            descriptor = {"key": key, "slotId": slot_id,
                          "codec": _codec_descriptor(_member_of(v, "codec"), checks)}
        else:
            common: dict[str, Any] = {"key": key, "pin": _pin_descriptor(_member_of(v, "pin"), checks),
                                      "input": _codec_descriptor(_member_of(v, "input"), checks),
                                      "output": _codec_descriptor(_member_of(v, "output"), checks)}
            if kind == "child":
                if child_definition is None or is_undefined(child_definition):
                    raise invalid_manifest_error()
                child = _snapshot_own(child_definition, checks)
                pin = _pin_descriptor(_member_of(child, "pin"), checks)
                if _js_json_text(pin) != _js_json_text(common["pin"]) \
                        or _member_of(child, "input") is not _member_of(v, "input") \
                        or _member_of(child, "output") is not _member_of(v, "output"):
                    raise invalid_manifest_error()
                descriptor = {**common,
                              "childManifest": _nonempty(_member_of(_member_of(child, "pin"),
                                                                    "codecManifestDigest"))}
            elif kind == "actor":
                stages = [_nonempty(s) for s in _snapshot_array(_member_of(v, "stages"), checks)]
                if not stages or len(set(stages)) != len(stages):
                    raise invalid_manifest_error()
                _sync_callback(_member_of(v, "validateStage"))
                _callback(_member_of(v, "runStage"))
                descriptor = {**common, "stages": sorted(stages, key=utf16_sort_key)}
            elif kind == "region":
                descriptor = _region_descriptor(v, common, checks)
            else:
                raise invalid_manifest_error()
    return _ManifestEntry(kind, key, original, freeze(descriptor),
                          lambda: all(check() for check in checks),
                          child_definition if kind == "child" else None)


def _region_descriptor(v: Any, common: dict[str, Any], checks: list[Callable[[], bool]]) -> dict[str, Any]:
    """``durable-codec.ts:261-295`` region 分支。"""
    definition = _member_of(v, "definition")
    if not is_plain_mapping(definition):
        raise invalid_manifest_error()
    region = _snapshot_own(definition, checks)
    replay = _member_of(region, "replay")
    if replay != "never" and replay != "pure-read-only":
        raise invalid_manifest_error()
    for name in ("refresh", "plan", "admit", "canSkip", "canRebind", "complete"):
        _callback(_member_of(region, name))
    _sync_callback(_member_of(region, "current"))
    clarify = _member_of(region, "clarify")
    if not is_undefined(clarify):
        _callback(clarify)
    knowledge = _member_of(region, "knowledge")
    if not is_plain_mapping(knowledge):
        raise invalid_manifest_error()
    knowledge_own = _snapshot_own(knowledge, checks)
    _sync_callback(_member_of(knowledge_own, "current"))
    _sync_callback(_member_of(knowledge_own, "equal"))
    rank = _member_of(knowledge_own, "rank")
    if not is_undefined(rank):
        _sync_callback(rank)
    max_items = _member_of(knowledge_own, "maxItems")
    if not safe_integer(max_items) or max_items < 0 or max_items > 4096:
        raise invalid_manifest_error()
    caps = []
    for cap in _snapshot_array(_member_of(region, "capabilities"), checks):
        if not is_plain_mapping(cap):
            raise invalid_manifest_error()
        if not capability_data(cap):
            raise invalid_manifest_error()
        own = _snapshot_own(cap, checks)
        cap_kind = _member_of(own, "kind")
        if cap_kind != "function" and cap_kind != "region":
            raise invalid_manifest_error()
        caps.append({"id": _nonempty(_member_of(own, "id")), "kind": cap_kind})
    if len({c["id"] for c in caps}) != len(caps):
        raise invalid_manifest_error()
    context_slots = _member_of(region, "contextSlots")
    if not is_plain_mapping(context_slots):
        raise invalid_manifest_error()
    slots = _snapshot_own(context_slots, checks)
    slot_ids = []
    for name in sorted(slots, key=utf16_sort_key):
        slot = slots[name]
        if not is_plain_mapping(slot):
            raise invalid_manifest_error()
        slot_declarations({"value": slot}, 1)
        slot_ids.append({"name": name, "id": _nonempty(_member_of(_snapshot_own(slot, checks), "id"))})
    return {**common,
            "regionId": _nonempty(_member_of(region, "id")),
            "goal": _nonempty(_member_of(region, "goal")),
            "replay": replay,
            "knowledgeMaxItems": max_items,
            "hasClarify": not is_undefined(clarify),
            "constraints": _declaration_json(_member_of(region, "constraints"), checks),
            "limits": _declaration_json(_member_of(region, "limits"), checks),
            "layout": _declaration_json(_member_of(region, "layout"), checks),
            "required": _declaration_json(_member_of(region, "requiredKnowledge"), checks),
            "optional": _declaration_json(_member_of(region, "optionalKnowledge"), checks),
            "capabilities": sorted(caps, key=lambda c: utf16_sort_key(c["id"])),
            "slots": slot_ids}


def _js_json_text(value: Any) -> str:
    """``JSON.stringify`` 的紧凑文本（键按插入序）——仅用于比较与身份键。"""
    return stringify(value)


class _Registry:
    """``durable-codec.ts:330-338`` 的受信声明注册器（回调退出后 ``active=False``）。"""

    def __init__(self, add: Callable[..., None]) -> None:
        self._add = add

    def child(self, slot: Any, definition: Any) -> None:
        self._add("child", slot, definition)

    def actor(self, actor: Any) -> None:
        self._add("actor", actor)

    def region(self, region: Any) -> None:
        self._add("region", region)

    def slot(self, slot: Any) -> None:
        self._add("slot", slot)

    def wait(self, source: Any) -> None:
        self._add("wait", source)

    def memory(self, domain: Any) -> None:
        self._add("memory", domain)

    def operation(self, adapter: Any) -> None:
        self._add("operation", adapter)


def _consume_quietly(awaitable: Any) -> None:
    """把被拒绝的 awaitable 安静消费掉（TS ``void Promise.prototype.then.call(result, …)`` 的
    Python 等价，避免 runtime warning）。"""
    if inspect.iscoroutine(awaitable):
        awaitable.close()
        return
    add_done = getattr(awaitable, "add_done_callback", None)
    if callable(add_done_callback := add_done):
        def _swallow(future: Any) -> None:
            try:
                if not future.cancelled():
                    future.exception()
            except Exception:
                pass

        add_done_callback(_swallow)


def _declare(build: Any) -> DurableRebindManifest:
    """``durable-codec.ts:315-358`` ``DurableRebindManifest.declare``。"""
    _sync_callback(build)
    entries: list[_ManifestEntry] = []
    seen: set[str] = set()
    state = {"active": True, "failed": False}

    def add(kind: str, original: Any, definition: Any = None) -> None:
        if not state["active"]:
            raise invalid_manifest_error()
        try:
            entry = _manifest_entry(kind, original, definition)
            identity_key = _js_json_text([kind, entry.key])
            if identity_key in seen:
                raise invalid_manifest_error()
            seen.add(identity_key)
            entries.append(entry)
        except Exception:
            state["failed"] = True
            raise invalid_manifest_error() from None

    registry = _Registry(add)
    try:
        result = build(registry)
        if inspect.isawaitable(result) or inspect.iscoroutine(result):
            _consume_quietly(result)
            raise invalid_manifest_error()
        if (result is not None and not is_undefined(result)) or state["failed"]:
            raise invalid_manifest_error()
    finally:
        state["active"] = False
    entries.sort(key=lambda e: utf16_sort_key(_js_json_text([e.kind, e.key])))
    data = [{"kind": e.kind, "key": e.key, "descriptor": e.descriptor} for e in entries]
    encoded = canonical_durable_json(data, _DECLARATION_BOUNDS, MAX_STRING_LENGTH)
    if encoded["kind"] != "accepted":
        raise invalid_manifest_error()
    digest = sha256_hex_text("dh-rebind-manifest-v1\0" + encoded["value"])
    manifest = DurableRebindManifest(_ISSUE_MANIFEST_TOKEN)
    _ISSUED_MANIFESTS[manifest] = {"entries": tuple(entries), "digest": digest}
    return manifest


def _snapshot_of(manifest: Any) -> Any:
    try:
        return _ISSUED_MANIFESTS.get(manifest)
    except TypeError:
        return None


def inspect_rebind_manifest(manifest: Any, limits: Any) -> dict[str, Any]:
    """``durable-codec.ts:362-373`` ``inspectRebindManifest``：内部绑定必须重验清单身份、
    声明未变和配置界限；返回的摘要不构成运行权限。"""
    try:
        snapshot = _snapshot_of(manifest)
        if snapshot is None or len(snapshot["entries"]) > limits["maxStageSubjects"]:
            return _invalid_definition()
        for entry in snapshot["entries"]:
            if not entry.unchanged() or utf8_len(entry.key) > limits["maxKeyBytes"]:
                return {"kind": "rejected", "code": "PIN_MISMATCH"}
        encoded = canonical_durable_json(
            [{"kind": e.kind, "key": e.key, "descriptor": e.descriptor} for e in snapshot["entries"]],
            limits, limits["maxCheckpointBytes"])
        if encoded["kind"] != "accepted":
            return _bound_exceeded()
        actual = sha256_hex_text("dh-rebind-manifest-v1\0" + encoded["value"])
        if actual == snapshot["digest"]:
            return accepted(snapshot["digest"])
        return {"kind": "rejected", "code": "PIN_MISMATCH"}
    except Exception:
        return _invalid_definition()


def memory_only_manifest(manifest: Any) -> bool:
    """``durable-codec.ts:376-378``：普通确定性根没有登记外部效果、等待或可重入子实例。"""
    snapshot = _snapshot_of(manifest)
    return snapshot is not None and all(e.kind == "memory" for e in snapshot["entries"])


def _find(manifest: Any, predicate: Callable[[Any], bool]) -> Any:
    snapshot = _snapshot_of(manifest)
    if snapshot is None:
        return None
    for entry in snapshot["entries"]:
        if predicate(entry):
            return entry
    return None


def registered_memory_domain(manifest: Any, domain: Any, limits: Any) -> dict[str, Any]:
    """``durable-codec.ts:381-388``：T02 共享 Memory 只能绑定真实注册对象。"""
    checked = inspect_rebind_manifest(manifest, limits)
    if checked["kind"] != "accepted":
        return checked
    entry = _find(manifest, lambda e: e.kind == "memory" and e.original is domain)
    return accepted(domain) if entry is not None else {"kind": "rejected", "code": "PIN_MISMATCH"}


def lookup_registered_memory_domain(manifest: Any, domain_id: Any, pin: Any, limits: Any) -> dict[str, Any]:
    """``durable-codec.ts:391-399``：依赖解析只从当前真实签发的清单获取源领域。"""
    checked = inspect_rebind_manifest(manifest, limits)
    if checked["kind"] != "accepted":
        return checked
    entry = _find(manifest, lambda e: e.kind == "memory" and e.key == domain_id)
    if entry is None:
        return {"kind": "rejected", "code": "PIN_MISMATCH"}
    domain = entry.original
    return accepted(domain) if _member_of(domain, "pin") == pin \
        else {"kind": "rejected", "code": "PIN_MISMATCH"}


def lookup_operation_adapter(manifest: Any, provider: Any, adapter_id: Any, pin: Any,
                             limits: Any) -> dict[str, Any]:
    """``durable-codec.ts:402-407``：观察专用入口只从当前受信清单解析原始 Provider/Adapter/pin。"""
    checked = inspect_rebind_manifest(manifest, limits)
    if checked["kind"] != "accepted":
        return checked
    entry = _find(manifest, lambda e: e.kind == "operation"
                  and e.key == _js_json_text([provider, adapter_id]))
    adapter = entry.original if entry is not None else None
    if adapter is not None and _member_of(adapter, "adapterPin") == pin:
        return accepted(adapter)
    return {"kind": "rejected", "code": "PIN_MISMATCH"}


def registered_operation_adapter(manifest: Any, adapter: Any, limits: Any) -> bool:
    """``durable-codec.ts:409-412``：只解析真实注册的原始 Adapter。"""
    checked = inspect_rebind_manifest(manifest, limits)
    return checked["kind"] == "accepted" and _find(
        manifest, lambda e: e.kind == "operation" and e.original is adapter) is not None


def registered_wait_source(manifest: Any, source: Any, limits: Any) -> bool:
    """``durable-codec.ts:415-418``：等待源只能绑定真实注册对象。"""
    checked = inspect_rebind_manifest(manifest, limits)
    return checked["kind"] == "accepted" and _find(
        manifest, lambda e: e.kind == "wait" and e.original is source) is not None


def lookup_wait_source(manifest: Any, source_id: Any, limits: Any) -> dict[str, Any]:
    """``durable-codec.ts:421-426``：持久等待行只携带来源 id；解析验证权限必须回到清单。"""
    checked = inspect_rebind_manifest(manifest, limits)
    if checked["kind"] != "accepted":
        return checked
    entry = _find(manifest, lambda e: e.kind == "wait" and e.key == source_id)
    return accepted(entry.original) if entry is not None else {"kind": "rejected", "code": "PIN_MISMATCH"}


def lookup_persistent_slot(manifest: Any, key: Any, limits: Any) -> dict[str, Any]:
    """``durable-codec.ts:429-434``：同名 Slot 不等于真实签发的类型能力。"""
    checked = inspect_rebind_manifest(manifest, limits)
    if checked["kind"] != "accepted":
        return checked
    entry = _find(manifest, lambda e: e.kind == "slot" and e.key == key)
    return accepted(entry.original) if entry is not None else {"kind": "rejected", "code": "PIN_MISMATCH"}


def lookup_slot_by_token(manifest: Any, slot: Any, limits: Any) -> dict[str, Any]:
    """``durable-codec.ts:437-441``：按真实 token 选择唯一持久 Slot 声明。"""
    checked = inspect_rebind_manifest(manifest, limits)
    if checked["kind"] != "accepted":
        return checked
    matches = []
    snapshot = _snapshot_of(manifest)
    if snapshot is not None:
        matches = [e for e in snapshot["entries"]
                   if e.kind == "slot" and _member_of(e.original, "slot") is slot]
    return accepted(matches[0].original) if len(matches) == 1 \
        else {"kind": "rejected", "code": "PIN_MISMATCH"}


def lookup_occurrence_declaration(manifest: Any, kind: Any, key: Any,
                                  limits: Any) -> dict[str, Any]:
    """``durable-codec.ts:456-467``：内部恢复只能解析已签发清单中的实际声明。"""
    checked = inspect_rebind_manifest(manifest, limits)
    if checked["kind"] != "accepted":
        return checked
    entry = _find(manifest, lambda e: e.kind == kind and e.key == key)
    if entry is None:
        return {"kind": "rejected", "code": "PIN_MISMATCH"}
    original = entry.original
    child = entry.child_definition
    out: dict[str, Any] = {
        "original": original,
        "pin": _member_of(original, "pin"),
        "input": _member_of(original, "input"),
        "output": _member_of(original, "output"),
    }
    if child is not None:
        out["childManifest"] = _member_of(child, "manifest")
        out["childDefinition"] = child
    if kind == "region" and not is_undefined(_member_of(original, "definition")) \
            and _member_of(original, "definition") is not None:
        out["regionDefinition"] = _member_of(original, "definition")
    stages = _member_of(original, "stages")
    validate_stage = _member_of(original, "validateStage")
    if kind == "actor" and not is_undefined(stages) and not is_undefined(validate_stage):
        out["stages"] = stages
        out["validateStage"] = validate_stage
    return accepted(freeze(out))


# ---------------------------------------------------------------- definition digest & bind (durable-codec.ts:469-618)

class _DefinitionDescription:
    """``durable-codec.ts:469-475`` ``DefinitionDescription``。"""

    __slots__ = ("pin", "digest", "manifest", "effective", "unchanged")

    def __init__(self, pin: Any, digest: str, manifest: Any, effective: Any,
                 unchanged: Callable[[], bool]) -> None:
        self.pin = pin
        self.digest = digest
        self.manifest = manifest
        self.effective = effective
        self.unchanged = unchanged


def _valid_native(value: Any) -> bool:
    """``durable-codec.ts:509`` ``validNative``。"""
    return is_js_number(value) and not is_type_instance(value, bool) and is_safe_integer(value) \
        and 0 <= value <= 0x7FFFFFFF


def describe_definition(value: Any, limits: Any) -> dict[str, Any]:
    """``durable-codec.ts:478-546`` ``describeDefinition``：生成期可复现的定义摘要不包含自身
    摘要字段，也不包含应用部署的可变配置。"""
    try:
        checks: list[Callable[[], bool]] = []
        d = _snapshot_own(value, checks)
        pin = _pin_descriptor(_member_of(d, "pin"), checks)
        if _member_of(pin, "schemaVersion") != 1:
            return {"kind": "rejected", "code": "PIN_MISMATCH"}
        exact_pin = snapshot_definition_pin(pin, limits["maxKeyBytes"])
        if exact_pin["kind"] != "accepted":
            return exact_pin
        input_desc = _codec_descriptor(_member_of(d, "input"), checks)
        state_desc = _codec_descriptor(_member_of(d, "state"), checks)
        output_desc = _codec_descriptor(_member_of(d, "output"), checks)
        state_codec = _member_of(d, "state")
        if _member_of(state_codec, "id") != _member_of(pin, "codecId") \
                or _member_of(state_codec, "version") != _member_of(pin, "codecVersion"):
            return {"kind": "rejected", "code": "PIN_MISMATCH"}
        manifest = _member_of(d, "manifest")
        declared = inspect_rebind_manifest(manifest, limits)
        if declared["kind"] != "accepted":
            return declared
        memory = _record_descriptor(_member_of(d, "memory"), checks)
        continuations = _member_of(d, "continuations")
        if not is_plain_mapping(continuations):
            return _invalid_definition()
        steps = _snapshot_own(continuations, checks)
        names = sorted(steps, key=utf16_sort_key)
        if not names or len(names) > limits["maxOccurrencesPerRun"]:
            return _bound_exceeded()
        for name in names:
            if not js_trim(name) or "\0" in name or utf8_len(name) > limits["maxKeyBytes"]:
                return _invalid_definition()
            _callback(steps[name])
        _sync_callback(_member_of(d, "initialize"))
        _sync_callback(_member_of(d, "control"))
        completion = _member_of(d, "completion")
        native_limits = _member_of(d, "limits")
        if not is_plain_mapping(completion) or not is_plain_mapping(native_limits):
            return _invalid_definition()
        completion_own = _snapshot_own(completion, checks)
        _callback(_member_of(completion_own, "validate"))
        observe = _member_of(completion_own, "observe")
        if not is_undefined(observe):
            _callback(observe)
        native = _snapshot_own(native_limits, checks)
        if len(native) != 3 or not _valid_native(_member_of(native, "maxCalls")) \
                or not _valid_native(_member_of(native, "maxSteps")) \
                or not _valid_native(_member_of(native, "maxDepth")):
            return _bound_exceeded()
        overrides = _member_of(d, "durableLimits")
        effective = resolve_durable_limits(
            UNDEFINED if is_undefined(overrides) else overrides, limits, "workflow")
        if effective["kind"] != "accepted":
            return effective
        if _member_of(native, "maxDepth") > _member_of(effective["value"], "maxDepth"):
            return _bound_exceeded()
        if not is_undefined(overrides):
            _snapshot_own(overrides, checks)
        terminal_reads = _member_of(completion_own, "terminalReads")
        if not _valid_native(terminal_reads):
            return _invalid_definition()
        operation_recovery: dict[str, Any] | None = None
        raw_recovery = _member_of(d, "operationRecovery")
        if not is_undefined(raw_recovery):
            if raw_recovery is None or not is_plain_mapping(raw_recovery):
                return _invalid_definition()
            recovery_entries = _snapshot_own(raw_recovery, checks)
            operation_recovery = {}
            for name in recovery_entries:
                entry = recovery_entries[name]
                if name not in names or not is_plain_mapping(entry):
                    return _invalid_definition()
                item = _snapshot_own(entry, checks)
                slot_name = _member_of(item, "slot")
                resume = _member_of(item, "resume")
                if (
                    len(item) != 2 or not is_type_instance(slot_name, str) or not js_trim(slot_name)
                    or "\0" in slot_name or utf8_len(slot_name) > limits["maxKeyBytes"]
                    or not is_type_instance(resume, str) or resume not in names
                    or resume == name or resume in recovery_entries
                ):
                    return _invalid_definition()
                operation_recovery[name] = {"slot": slot_name, "resume": resume}
            if not operation_recovery:
                return _invalid_definition()
        descriptor: dict[str, Any] = {
            "definitionId": _member_of(pin, "definitionId"),
            "version": _member_of(pin, "version"),
            "packageId": _member_of(pin, "packageId"),
            "packageDigest": _member_of(pin, "packageDigest"),
            "schemaVersion": _member_of(pin, "schemaVersion"),
            "codecId": _member_of(pin, "codecId"),
            "codecVersion": _member_of(pin, "codecVersion"),
            "manifest": declared["value"],
            "input": input_desc,
            "state": state_desc,
            "output": output_desc,
            "memory": memory,
            "continuations": names,
            "limits": native,
            "durableLimits": {} if (is_undefined(overrides) or overrides is None) else overrides,
            "completion": {
                "goal": _nonempty(_member_of(completion_own, "goal")),
                "required": _declaration_json(_member_of(completion_own, "requiredKnowledge"), checks),
                "terminalReads": terminal_reads,
                "hasObserver": not is_undefined(_member_of(completion_own, "observe")),
            },
        }
        if operation_recovery is not None:
            descriptor["operationRecovery"] = operation_recovery
        encoded = canonical_durable_json(descriptor, effective["value"],
                                         _member_of(effective["value"], "maxCheckpointBytes"))
        if encoded["kind"] != "accepted":
            return encoded
        digest = sha256_hex_text("dh-definition-codec-manifest-v1\0" + encoded["value"])
        return accepted(_DefinitionDescription(exact_pin["value"], digest, manifest,
                                               effective["value"],
                                               lambda: all(check() for check in checks)))
    except Exception:
        return _invalid_definition()


def definition_manifest_digest(definition: Any, limits: Any) -> dict[str, Any]:
    """``durable-codec.ts:548-553`` ``definitionManifestDigest``（根导出别名是
    ``DurableRebindManifest.definition_digest``）。"""
    description = describe_definition(definition, limits)
    if description["kind"] == "accepted":
        return accepted(description["value"].digest)
    return description


def bind_durable_definition(definition: Any, registry_manifest: Any, limits: Any) -> dict[str, Any]:
    """``durable-codec.ts:564-618`` ``bindDurableDefinition``：逐个校验可达定义和受信注册对象；
    相同摘要不能替代本进程中的真实声明身份。"""
    trusted = inspect_rebind_manifest(registry_manifest, limits)
    if trusted["kind"] != "accepted":
        return trusted
    registrations = _snapshot_of(registry_manifest)
    if registrations is None:
        return _invalid_definition()
    entries = {_js_json_text([e.kind, e.key]): e for e in registrations["entries"]}
    queue: list[dict[str, Any]] = [{"value": definition, "depth": 0, "ancestors": []}]
    verified: dict[int, _DefinitionDescription] = {}
    pins: dict[str, Any] = {}
    examined = 0
    while queue:
        nxt = queue.pop()
        examined += 1
        if nxt is None or examined > limits["maxStageSubjects"] or nxt["depth"] > limits["maxDepth"] \
                or any(item is nxt["value"] for item in nxt["ancestors"]):
            return _bound_exceeded()
        cached = verified.get(id(nxt["value"]))
        if cached is not None:
            description: dict[str, Any] = accepted(cached)
        else:
            description = describe_definition(nxt["value"], limits)
        if description["kind"] != "accepted":
            return description
        d = description["value"]
        if _member_of(d.pin, "codecManifestDigest") != d.digest:
            return {"kind": "rejected", "code": "PIN_MISMATCH"}
        identity = definition_pin_digest(d.pin, limits["maxKeyBytes"])
        if identity["kind"] != "accepted":
            return identity
        prior = pins.get(identity["value"])
        if prior is not None and prior is not nxt["value"]:
            return {"kind": "rejected", "code": "PIN_MISMATCH"}
        pins[identity["value"]] = nxt["value"]
        verified[id(nxt["value"])] = d
        manifest = _snapshot_of(d.manifest)
        if manifest is None:
            return _invalid_definition()
        for e in manifest["entries"]:
            registered = entries.get(_js_json_text([e.kind, e.key]))
            if (
                registered is None or registered.original is not e.original
                or registered.child_definition is not e.child_definition
                or _js_json_text(registered.descriptor) != _js_json_text(e.descriptor)
            ):
                return {"kind": "rejected", "code": "PIN_MISMATCH"}
            if e.child_definition is not None:
                if len(queue) + examined >= limits["maxStageSubjects"]:
                    return _bound_exceeded()
                queue.append({"value": e.child_definition, "depth": nxt["depth"] + 1,
                              "ancestors": [*nxt["ancestors"], nxt["value"]]})
    root = verified.get(id(definition))
    if root is None:
        return _invalid_definition()
    key = definition_pin_digest(root.pin, limits["maxKeyBytes"])
    if key["kind"] != "accepted":
        return key

    def current() -> bool:
        try:
            r = inspect_rebind_manifest(registry_manifest, limits)
            return r["kind"] == "accepted" and r["value"] == trusted["value"] and all(
                (lambda m: m["kind"] == "accepted" and v.unchanged())(
                    inspect_rebind_manifest(v.manifest, limits))
                for v in verified.values()
            )
        except Exception:
            return False

    return accepted(_BoundDefinition(definition, root.pin, key["value"], root.effective, current))


class _BoundDefinition:
    """``durable-codec.ts:555-561`` ``BoundDefinition``。"""

    __slots__ = ("definition", "pin", "key", "limits", "current")

    def __init__(self, definition: Any, pin: Any, key: str, limits: Any, current_fn: Any) -> None:
        self.definition = definition
        self.pin = pin
        self.key = key
        self.limits = limits
        self.current = current_fn


__all__ = [
    "DurableRebindManifest",
    "bind_durable_definition",
    "canonical_durable_json",
    "decode_durable_value",
    "definition_manifest_digest",
    "describe_definition",
    "durable_digest",
    "encode_durable_value",
    "inspect_rebind_manifest",
    "lookup_occurrence_declaration",
    "lookup_operation_adapter",
    "lookup_persistent_slot",
    "lookup_registered_memory_domain",
    "lookup_slot_by_token",
    "lookup_wait_source",
    "memory_only_manifest",
    "registered_memory_domain",
    "registered_operation_adapter",
    "registered_wait_source",
]
