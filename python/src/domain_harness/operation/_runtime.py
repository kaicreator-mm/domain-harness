"""``durable-operation.ts`` 的 Python 移植：操作意图、权威分类与原始操作路由（D02 · Issue #1974）。

逐行对照 TS 基线 ``7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`` 的
``packages/domain-harness/src/durable-operation.ts``（行号引用见各 docstring；该文件恰好 56 行）。
本模块只使用 D01（``domain_harness.codec``）的固定合同与 W02（``domain_harness.session``）的
``snapshot_outcome``，不定义、不改写它们的语义（L2 §5 依赖方向：只依赖已完成前置）。

结果通道三态齐备，互不混淆：

- ``operation_intent`` 的全部失败都是 ``rejected(code)``（整个函数体在 try 内，任何异常 →
  ``rejected("CODEC_INVALID")``，durable-operation.ts:30）；encode/decode/canonical 返回的
  rejected 原样透传（:18-19,24-26）。
- ``classify_operation`` 的守卫失败与异常返回 DurableReply 第三变体 ``{kind: "unknown", code}``
  （:38,42）——不是 rejected、也不是六态 Outcome。
- ``execute_durable_operation`` 只路由，不产生六态以外的结果；runner 的六态透传（REJECT/ASK/
  WAIT/FAILED/UNKNOWN/COMPLETE），runner 异常原样传播（:54-56）。

与 D03 的对接：runner 由 D03 提供（durable-store.ts:2830/2906/2956）——「先持久化意图并权威
读回」发生在 runner 里：``operation_intent`` → 持久化 → ``adapter.dispatch`` →
``adapter.readback``（快照）→ ``classify_operation``（original 实参是
``{original: intent.ref, descriptor: intent.value.descriptor}``，即 ``make_readback`` 产出的
readback）→ 结算。本模块只做意图身份、分类守卫与按根作用域的路由；dispatch 返回值不等于
权威证据——无权威读回保持 UNKNOWN，dispatch 成功不能单独产生完成（六态纪律）。

操作身份（durable-operation.ts:22）绑定 ``["dh-operation-v1", rootId, occurrenceId, slot]``
三元组字符串的确定性摘要——只绑逻辑 Run/Occurrence/Slot，不随执行 incarnation（根对象）或
调用者变化：同一 ``(root, occurrence, slot)`` 重复执行得到相同 ``operationId``（幂等身份，
崩溃恢复沿用原身份）。

本模块定义 ``TypedDict``（``OperationIntent``），按仓库规则不使用
``from __future__ import annotations``（注解在类创建期求值，``__required_keys__`` 才可靠）。
"""
import inspect
import weakref
from re import compile as _re_compile
from typing import Any, Callable, TypedDict

from domain_harness.base import UNDEFINED
from domain_harness.base._pytypes import is_type_instance
from domain_harness.base._sentinel import is_undefined
from domain_harness.base._utf import json_quote, utf8_byte_length
from domain_harness.codec import (
    DurableRebindManifest,
    DurableStoreLimits,
    OperationAdapter,
    OperationReadback,
    OperationRef,
    accepted,
    canonical_durable_json,
    decode_durable_value,
    durable_digest,
    encode_durable_value,
    registered_operation_adapter,
    rejected,
)
from domain_harness.session._runtime import snapshot_outcome


class OperationIntent(TypedDict):
    """``durable-operation.ts:7-9`` ``OperationIntent<I,D>``：意图记录合同（键名保持 TS 原样，
    全部必填）。``ref`` 是冻结的身份引用、``input`` 解码后输入、``descriptor`` 解码后
    readback、``descriptorJson``/``descriptorDigest``/``descriptorCodec`` 是描述符的
    规范文本、摘要与 codec 身份文本。"""

    ref: OperationRef
    input: Any
    descriptor: Any
    descriptorJson: str
    descriptorDigest: str
    descriptorCodec: str


class _ScopeError(Exception):
    """``durable-operation.ts:48`` ``Error('DH_OPERATION_SCOPE')``（``name='Error'``，无自有字段）。"""

    name = "Error"


#: ECMAScript ``String.prototype.trim`` 的空白集合（≠ Python ``str.strip()``：含 U+FEFF、
#: U+00A0、U+1680、U+2000–U+200A、U+2028、U+2029、U+202F、U+205F、U+3000，**不含** U+0085
#: 与 U+001C–U+001F）。模块私有，不跨模块导入。
_JS_TRIM_CHARS = (
    "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000\ufeff"
)

#: ECMAScript ``StringNumericLiteral`` 的十进制文法（**只认 ASCII 数字**——Python ``re`` 的
#: ``\d`` 会接受任意 Unicode 十进制数字而 ``Number()`` 不接受）。模块私有。
_DECIMAL_LITERAL = _re_compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


class _Frozen(dict):
    """TS ``Object.freeze`` 的浅冻结表达（region/codec 先例）：拒绝写入，按对象身份散列。"""

    @staticmethod
    def _immutable(*_args: Any, **_kwargs: Any) -> Any:
        raise TypeError("frozen operation record")

    __setitem__ = _immutable
    __delitem__ = _immutable
    clear = _immutable
    pop = _immutable
    popitem = _immutable
    setdefault = _immutable
    update = _immutable

    def __ior__(self, _other: Any) -> Any:
        raise TypeError("frozen operation record")

    def __hash__(self) -> int:
        return id(self)


def _freeze(data: Any) -> Any:
    """TS ``Object.freeze``：对象 → ``_Frozen``（浅），数组 → 元组。"""
    if isinstance(data, list):
        return tuple(data)
    if isinstance(data, dict) and not isinstance(data, _Frozen):
        return _Frozen(data)
    return data


def _member(value: Any, name: str) -> Any:
    """TS 属性访问镜像：``null``/``undefined`` 抛 ``TypeError``（JS ``x.name`` 的抛错路径）；
    普通映射读同名**键**、其余对象读属性；缺席返回 ``UNDEFINED`` 哨兵（JS 缺席属性）。"""
    if value is None or is_undefined(value):
        raise TypeError(f"Cannot read properties of {value!r} (reading '{name}')")
    if isinstance(value, dict):
        return value.get(name, UNDEFINED)
    return getattr(value, name, UNDEFINED)


def _js_trim(value: str) -> str:
    """ECMAScript ``trim()``：按 JS 空白集合裁剪两端。"""
    return value.strip(_JS_TRIM_CHARS)


def _is_js_number(value: Any) -> bool:
    """``typeof v === 'number'``：float 或非 bool 的 int。"""
    return is_type_instance(value, float) or type(value) is int


def _le_bytes(count: int, bound: Any) -> bool:
    """JS ``count <= bound``（``count`` 是 ``Buffer.byteLength`` 的数字）。

    bound 按 ECMAScript ToNumber：数字原样、布尔 0/1、字符串按 ASCII 十进制文法
    （``Number()`` 口径：非文法串 → NaN → 比较为 false）；undefined / null / 其它对象 →
    NaN → false（``n <= undefined`` 与 ``n <= null`` 对 ``count >= 1`` 恒 false，与 TS 一致——
    ``key`` 的调用点都已先保证 trim 非空，故 ``count >= 1``）。
    """
    if is_type_instance(bound, bool):
        return count <= (1 if bound else 0)
    if _is_js_number(bound):
        return count <= bound
    if is_type_instance(bound, str):
        if not _DECIMAL_LITERAL.fullmatch(bound):
            return False
        return count <= float(bound)
    return False


def _key(value: Any, p: Any) -> bool:
    """``durable-operation.ts:12`` ``key(v,p)``：字符串、trim 非空、不含 NUL、
    UTF-8 字节数 ≤ ``p.maxKeyBytes``（量的是 UTF-8 字节，不是码元数）。"""
    if not is_type_instance(value, str):
        return False
    if _js_trim(value) == "":
        return False
    if "\0" in value:
        return False
    return _le_bytes(utf8_byte_length(value), _member(p, "maxKeyBytes"))


def _call(fn: Any, *args: Any) -> Any:
    """TS 方法调用：成员缺席/不可调用 → ``TypeError``（调用点在 try 内时按 TS 落同一失败通道）。"""
    if not callable(fn):
        raise TypeError("not a function")
    return fn(*args)


def _js_json_array_text(items: list[str]) -> str:
    """``JSON.stringify(['dh-operation-v1', rootId, occurrenceId, slot])`` 的逐字节文本：
    紧凑分隔符、非 ASCII 不转义（A02 ``base`` 的 ``json_quote``）。调用点的四个元素都已过
    ``_key`` 校验，必为字符串。"""
    return "[" + ",".join(json_quote(item) for item in items) + "]"


def operation_unknown() -> dict[str, Any]:
    """``durable-operation.ts:13`` ``operationUnknown``：无权威结算的固定 UNKNOWN 结果。"""
    return {"status": "UNKNOWN",
            "reason": {"code": "WORKFLOW_OPERATION_UNKNOWN",
                       "message": "Original operation not authoritatively settled"}}


def operation_intent(manifest: DurableRebindManifest, root_id: str, occurrence_id: str, slot: str,
                     input: Any, adapter: OperationAdapter, p: DurableStoreLimits) -> dict[str, Any]:
    """``durable-operation.ts:15-31`` ``operationIntent``：记录意图与回读描述，产出持久身份。

    顺序（每步失败原样返回其 rejected）：适配器已登记（对象身份）+ 六个键全部合法
    （→ ``PIN_MISMATCH``）→ 输入编码 → 解码复核（→ 透传其 rejected）→
    ``resourceNamespace``/``resourceKey``（适配器从解码后输入计算，非法 →
    ``INVALID_DEFINITION``，抛异常 → 外层 catch → ``CODEC_INVALID``）→ ``make_readback`` →
    描述符编码/解码 → ``descriptorCodec`` → 输入**再次**编码必须逐字节相同且适配器仍已登记
    （→ ``PIN_MISMATCH``）。任何异常 → ``rejected("CODEC_INVALID")``。
    """
    try:
        if not registered_operation_adapter(manifest, adapter, p) or not all(
                _key(v, p) for v in (root_id, occurrence_id, slot,
                                     _member(adapter, "providerId"), _member(adapter, "adapterId"),
                                     _member(adapter, "adapterPin"))):
            return rejected("PIN_MISMATCH")
        input_codec = _member(adapter, "input")
        max_record = _member(p, "maxRecordBytes")
        encoded = encode_durable_value(input_codec, input, p, max_record)
        if encoded["kind"] != "accepted":
            return encoded
        decoded = decode_durable_value(input_codec, encoded["value"], p, max_record)
        if decoded["kind"] != "accepted":
            return decoded
        resource_namespace = _call(_member(adapter, "resourceNamespace"), decoded["value"])
        resource_key = _call(_member(adapter, "resourceKey"), decoded["value"])
        if not _key(resource_namespace, p) or not _key(resource_key, p):
            return rejected("INVALID_DEFINITION")
        ref = _freeze({
            "operationId": durable_digest(_js_json_array_text(
                ["dh-operation-v1", root_id, occurrence_id, slot])),
            "providerId": _member(adapter, "providerId"),
            "resourceNamespace": resource_namespace,
            "inputDigest": durable_digest(encoded["value"]),
            "resourceKey": resource_key,
            "operationSlot": slot,
        })
        original = _call(_member(adapter, "makeReadback"), ref, decoded["value"])
        descriptor = encode_durable_value(_member(adapter, "descriptor"), original, p, max_record)
        if descriptor["kind"] != "accepted":
            return descriptor
        safe = decode_durable_value(_member(adapter, "descriptor"), descriptor["value"], p, max_record)
        if safe["kind"] != "accepted":
            return safe
        descriptor_codec = _member(adapter, "descriptor")
        codec = canonical_durable_json(
            [_member(descriptor_codec, "id"), _member(descriptor_codec, "version")], p, max_record)
        if codec["kind"] != "accepted":
            return codec
        input_again = encode_durable_value(input_codec, decoded["value"], p, max_record)
        if (input_again["kind"] != "accepted" or input_again["value"] != encoded["value"]
                or not registered_operation_adapter(manifest, adapter, p)):
            return rejected("PIN_MISMATCH")
        return accepted({"ref": ref, "input": decoded["value"], "descriptor": safe["value"],
                         "descriptorJson": descriptor["value"],
                         "descriptorDigest": durable_digest(descriptor["value"]),
                         "descriptorCodec": codec["value"]})
    except Exception:
        return rejected("CODEC_INVALID")


def classify_operation(adapter: OperationAdapter, original: OperationReadback,
                       outcome: dict[str, Any], p: DurableStoreLimits) -> dict[str, Any]:
    """``durable-operation.ts:33-43`` ``classifyOperation``：仅真实权威读回可形成类型化结果。

    先 ``snapshot_outcome``（适配器看到的是快照，不是原 outcome），再问适配器分类；非 accepted
    的分类原样返回；守卫：分类 ``operationId`` 必须等于 ``original.original.operationId``、
    ``kind`` 不得是 ``unknown``、``receiptRef`` 是合法键、且快照 ``status == "COMPLETE"``——
    否则 ``{kind: "unknown", code: "PROVIDER_UNKNOWN"}``。守卫之后输出编码 → 解码复核（失败
    是 rejected，不是 unknown）；任何异常 → unknown 变体。TS-OBS-4：运行时只拒绝
    ``kind === 'unknown'``，适配器返回其它非法 kind 原样透传——TS 侧类型联合在运行时未强制，
    Python 不做 TS 没有的运行时拒绝。
    """
    try:
        observed = snapshot_outcome(outcome)
        classification = _call(_member(adapter, "classify"), original, observed)
        if _member(classification, "kind") != "accepted":
            return classification
        c = _member(classification, "value")
        if (_member(c, "operationId") != _member(_member(original, "original"), "operationId")
                or _member(c, "kind") == "unknown"
                or not _key(_member(c, "receiptRef"), p)
                or _member(observed, "status") != "COMPLETE"):
            return {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}
        output = encode_durable_value(_member(adapter, "output"), _member(observed, "value"),
                                      p, _member(p, "maxRecordBytes"))
        if output["kind"] != "accepted":
            return output
        decoded = decode_durable_value(_member(adapter, "output"), output["value"],
                                       p, _member(p, "maxRecordBytes"))
        if decoded["kind"] != "accepted":
            return decoded
        return accepted({"kind": _member(c, "kind"), "receipt": _member(c, "receiptRef"),
                         "output": output["value"], "value": decoded["value"]})
    except Exception:
        return {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}


#: ``durable-operation.ts:46`` ``liveRunners``：以根作用域为键的弱表。
_RUNNERS: "weakref.WeakKeyDictionary[Any, Any]" = weakref.WeakKeyDictionary()


def attach_durable_operations(root: Any, runner: Callable[..., Any]) -> Callable[[], None]:
    """``durable-operation.ts:47-49`` ``attachDurableOperations``：同一根重复登记抛
    ``Error('DH_OPERATION_SCOPE')``；返回的取消挂钩删除登记（幂等）。根对象必须可弱引用
    （TS ``WeakMap`` 键必须是对象——普通对象即可，``NativeWorkflowContext`` 只是类型约束；
    不可弱引用的键按 TS ``WeakMap.set`` 的 ``TypeError`` 抛出，文案取 Node v22.23.3 实测
    （``Invalid value used as weak map key``））。
    """
    try:
        present = root in _RUNNERS
    except TypeError:
        raise TypeError("Invalid value used as weak map key") from None
    if present:
        raise _ScopeError("DH_OPERATION_SCOPE")
    try:
        _RUNNERS[root] = runner
    except TypeError:
        raise TypeError("Invalid value used as weak map key") from None

    def detach() -> None:
        """``durable-operation.ts:49`` 取消挂钩：``liveRunners.delete(root)``（幂等）。"""
        try:
            del _RUNNERS[root]
        except KeyError:
            pass

    return detach


def _lookup_runner(root: Any) -> Any:
    """``liveRunners.get(root)``：非对象键在 TS 里得 ``undefined``（``WeakMap.get`` 不抛错）。"""
    try:
        return _RUNNERS.get(root)
    except TypeError:
        return None


async def execute_durable_operation(root: Any, operation_slot: str, input: Any,
                                    adapter: OperationAdapter) -> dict[str, Any]:
    """``durable-operation.ts:54-56`` ``executeDurableOperation``：仅实际已接纳持久根作用域可
    调度原始外部操作。登记表里没有该根的 runner 时返回已解决的 ``operation_unknown()``；
    否则返回 ``runner(operation_slot, input, adapter)`` 的 awaitable（runner 由 D03 提供，
    六态透传、异常原样传播，不包装不吞错）。必须先持久化意图并权威读回。"""
    runner = _lookup_runner(root)
    if runner is None:
        return operation_unknown()
    result = _call(runner, operation_slot, input, adapter)
    if inspect.isawaitable(result):
        result = await result
    return result
