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
import math
import weakref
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
from domain_harness.codec._js import is_js_bigint, same_value, to_number, to_primitive
from domain_harness.session._runtime import snapshot_outcome


class OperationIntent(TypedDict):
    """``durable-operation.ts:9-11`` ``OperationIntent<I,D>``：意图记录合同（键名保持 TS 原样，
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


class _Frozen(dict):
    """TS ``Object.freeze`` 的浅冻结表达（region/codec 先例）：拒绝写入，按对象身份散列。"""

    __dh_frozen_mapping__ = True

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


class _FrozenOutcome(_Frozen):
    """``snapshotOutcome`` 的冻结外壳/``reason``（workflow-managed-runtime.ts:50-51）。

    严格模式写入、``Object.assign`` 与 ``delete`` 的 Python 对应物都抛 ``TypeError``；
    ``Reflect.deleteProperty`` 对冻结属性返回 ``false``、不抛错也不改动，映射为 ``pop`` 的
    无操作 ``False`` 返回。业务 ``value`` 不在此递归冻结。
    """

    # HYG5 的 is_plain_mapping 只认自有类标记；本类与 _Frozen 分别对应 TS 普通冻结对象。
    __dh_frozen_mapping__ = True

    def pop(self, _key: Any, _default: Any = None) -> Any:
        return False


def _freeze_observed_outcome(snapshot: dict[str, Any]) -> _FrozenOutcome:
    """按 TS ``snapshotOutcome`` 冻结快照外壳与 ``reason``；保持 ``value`` 的对象身份。"""
    reason = snapshot.get("reason")
    if isinstance(reason, dict) and not isinstance(reason, _FrozenOutcome):
        snapshot["reason"] = _FrozenOutcome(reason)
    return _FrozenOutcome(snapshot)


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
    """JS ``count <= bound``（``count`` 是 ``Buffer.byteLength`` 的数字）：ECMAScript 抽象
    关系比较的忠实移植（左操作数已是 number；D01 ``codec._contract._in_base_gt`` 同款）。

    右操作数先 ``ToPrimitive``（hint number）：结果为 ``JsBigInt`` → 按 ``int`` 数值比较
    （关系运算符允许 BigInt 与 Number 混比，**不抛** TypeError）；否则 ``ToNumber``：
    undefined/缺失 → NaN → false、null → 0、bool → 0/1、字符串 → StringNumericLiteral 全
    文法（trim、``0x``/``0o``/``0b``、``Infinity``、十进制）、数组 → join、对象 →
    valueOf/toString（映射键形态也认）；用户回调抛出的异常原样穿出（TS 同样抛，落在调用点
    的 catch 通道：intent → CODEC_INVALID、classify → PROVIDER_UNKNOWN）。任一侧 NaN →
    false。
    """
    rhs = to_primitive(bound)
    if is_js_bigint(rhs):
        return count <= int(rhs)
    num = to_number(rhs)
    if isinstance(num, float) and math.isnan(num):
        return False
    return count <= num


def _strict_not_equal(left: Any, right: Any) -> bool:
    """JS ``!==``（严格相等取反；durable-operation.ts:38 的 operationId 比较）。

    两个 JS number → 数值相等判定（NaN 不等、``+0`` 与 ``-0`` 相等）；其余类型对按
    ``SameValue`` 形状判等（bool/str/BigInt 按值、BigInt 与 number 跨类型恒不等、对象按
    身份、None/UNDEFINED 单例）——不能用 Python ``!=``（dict/list 按值相等、``True != 1``
    为 False、``JsBigInt(256) != 256`` 为 False）。
    """
    if _is_js_number(left) and _is_js_number(right):
        return float(left) != float(right)
    return not same_value(left, right)


def _js_truthy(value: Any) -> bool:
    """JS ``ToBoolean``（durable-operation.ts:55 ``runner ?`` 的真值判断）。

    None/UNDEFINED → false；bool 自身；number 非 0 且非 NaN；str 非空；``JsBigInt`` 非 0；
    其余（含空数组/空对象——Python 假值但 JS 真值）恒真。
    """
    if value is None or is_undefined(value):
        return False
    if is_type_instance(value, bool):
        return value
    if _is_js_number(value):
        number = float(value)
        return number == number and number != 0.0
    if is_type_instance(value, str):
        return value != ""
    if is_js_bigint(value):
        return int(value) != 0
    return True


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

    先 ``snapshot_outcome`` 并冻结其外壳与 ``reason``（适配器看到的是快照，不是原 outcome；
    篡改不能提升 UNKNOWN/FAILED 为权威结论），再问适配器分类；非 accepted
    的分类原样返回；守卫：分类 ``operationId`` 与 ``original.original.operationId`` 严格相等
    （JS ``!==``，按 `_strict_not_equal`——对象按身份、bool/BigInt/number 跨类型恒不等）、
    ``kind`` 不得是 ``unknown``、``receiptRef`` 是合法键（``key`` 的关系比较见 `_le_bytes`）、
    且快照 ``status == "COMPLETE"``——否则 ``{kind: "unknown", code: "PROVIDER_UNKNOWN"}``。
    守卫之后输出编码 → 解码复核（失败是 rejected，不是 unknown）；任何异常 → unknown 变体。
    TS-OBS-4：运行时只拒绝 ``kind === 'unknown'``，适配器返回其它非法 kind 原样透传——TS 侧
    类型联合在运行时未强制，Python 不做 TS 没有的运行时拒绝。
    """
    try:
        observed = _freeze_observed_outcome(snapshot_outcome(outcome))
        classification = _call(_member(adapter, "classify"), original, observed)
        if _member(classification, "kind") != "accepted":
            return classification
        c = _member(classification, "value")
        if (_strict_not_equal(_member(c, "operationId"),
                              _member(_member(original, "original"), "operationId"))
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


#: ``durable-operation.ts:46`` ``liveRunners``：以根对象**身份**为键的弱表（TS ``WeakMap``
#: 不用哈希/相等——键按引用身份）。Python 表达为 ``id(root) → (weakref.ref, runner)``：根被
#: 回收时由 ``weakref`` 回调删条目（防 id 复用串号），查找时再校验 ``entry[0]() is root``。
#: 值相等的两个不同根是两个独立键；不可哈希但可弱引用的根可正常登记。
_RUNNERS: "dict[int, tuple[Any, Any]]" = {}


def attach_durable_operations(root: Any, runner: Callable[..., Any]) -> Callable[[], None]:
    """``durable-operation.ts:47-49`` ``attachDurableOperations``：同一根（对象身份）重复登记
    抛 ``Error('DH_OPERATION_SCOPE')``；返回的取消挂钩删除登记（幂等）。优先使用可弱引用根对象
    （TS ``WeakMap`` 键必须是对象——普通对象即可，``NativeWorkflowContext`` 只是类型约束）；
    普通 dict/list 以强引用保留至显式 detach。原始值按 TS ``WeakMap.set`` 的 ``TypeError`` 抛出，文案取 Node v22.23.3 实测
    （``Invalid value used as weak map key``））。
    """
    entry = _RUNNERS.get(id(root))
    if entry is not None and entry[0]() is root:
        raise _ScopeError("DH_OPERATION_SCOPE")
    try:
        ref = weakref.ref(root, lambda _ref, key=id(root): _RUNNERS.pop(key, None))
    except TypeError:
        if type(root) not in (dict, list):
            raise TypeError("Invalid value used as weak map key") from None
        # Python 内置容器不支持弱引用。与记忆绑定一样，宿主须在 finally 中释放。
        def hold() -> Any:
            return root
        registration = (hold, runner)
    else:
        registration = (ref, runner)
    _RUNNERS[id(root)] = registration

    def detach() -> None:
        """``durable-operation.ts:49`` 取消挂钩：``liveRunners.delete(root)``（幂等）。"""
        entry = _RUNNERS.get(id(root))
        if entry is not None and entry[0]() is root:
            del _RUNNERS[id(root)]

    return detach


def _lookup_runner(root: Any) -> Any:
    """``liveRunners.get(root)``：身份键查找；非对象键在 TS 里得 ``undefined``
    （``WeakMap.get`` 对非对象键不抛错）——这里 ``id()`` 恒可用，缺席/残条目 → ``None``。"""
    entry = _RUNNERS.get(id(root))
    if entry is not None and entry[0]() is root:
        return entry[1]
    return None


async def execute_durable_operation(root: Any, operation_slot: str, input: Any,
                                    adapter: OperationAdapter) -> dict[str, Any]:
    """``durable-operation.ts:54-56`` ``executeDurableOperation``：仅实际已接纳持久根作用域可
    调度原始外部操作。``runner ?`` 是 **JS 真值判断**（不是 ``!== undefined``）：登记为假值
    （``0`` / ``''`` / ``false`` / ``null`` / ``undefined`` / ``NaN`` / ``0n``）与未登记
    一样返回已解决的 ``operation_unknown()``；真值但不可调用按 TS 抛 ``TypeError``。否则
    返回 ``runner(operation_slot, input, adapter)`` 的 awaitable（runner 由 D03 提供，六态
    透传、异常原样传播，不包装不吞错）。必须先持久化意图并权威读回。"""
    runner = _lookup_runner(root)
    if not _js_truthy(runner):
        return operation_unknown()
    if not callable(runner):
        raise TypeError("runner is not a function")
    result = runner(operation_slot, input, adapter)
    if inspect.isawaitable(result):
        result = await result
    return result
