"""``durable-contract.ts`` 的 Python 移植：限额与策略、定义 pin、结果通道与 25 个错误码。

逐行对照 TS 基线 ``7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`` 的
``packages/domain-harness/src/durable-contract.ts``（行号引用见各 docstring）。
类型声明见 ``_types.py``；本文件只放运行值。
"""
from __future__ import annotations

import math
import re
from typing import Any

from domain_harness.base import UNDEFINED
from domain_harness.base._pytypes import is_type_instance
from domain_harness.base._sentinel import is_undefined

from ._js import (
    freeze,
    is_frozen,
    is_js_bigint,
    is_js_number,
    is_plain_mapping,
    js_min,
    js_trim,
    safe_integer,
    sha256_hex_text,
    stringify,
    to_number,
    to_primitive,
    utf16_sort_key,
    utf8_len,
)

_HEX64 = re.compile(r"^[0-9a-f]{64}$")

#: ``DurableErrorCode`` 全集（``durable-contract.ts:18-23``，25 个，声明序）。
DURABLE_ERROR_CODES = (
    "INVALID_DEFINITION", "PIN_MISMATCH", "CODEC_INVALID", "BOUND_EXCEEDED", "SCOPE_DENIED",
    "REVISION_CONFLICT", "OWNER_UNPROVEN", "OWNER_BUSY", "STALE_EPOCH", "CONTROL_STOPPED",
    "WAIT_MISMATCH", "WAIT_EXPIRED", "CONFLICT_ACTIVE", "STORE_UNADMITTED", "STORE_CORRUPT",
    "STORE_IO", "STORE_BUSY", "COMMIT_UNKNOWN", "RESTORE_UNPROVEN", "PROVIDER_UNKNOWN",
    "MODEL_UNKNOWN", "ARTIFACT_STALE", "CLOCK_UNPROVEN", "DEADLINE_EXPIRED", "BUDGET_EXHAUSTED",
)

#: 默认限额（``durable-contract.ts:105-115``，声明序 29 键）。默认值是可覆盖的初始策略，
#: 不是部署硬上限。
_DEFAULTS = {
    "maxRecordBytes": 65536, "maxCheckpointBytes": 1048576, "maxLocalMemoryBytes": 1048576,
    "maxReturnItems": 100, "maxExaminedItems": 1000, "maxRuns": 1000, "maxMemoryRecords": 10000,
    "maxOccurrencesPerRun": 1000, "maxWaitsPerRun": 1000, "maxOperationsPerRun": 1000,
    "maxDependencyVertices": 1000, "maxDependencyEdges": 4000, "maxDepth": 64,
    "maxJsonItems": 16384, "maxKeyBytes": 256, "maxPayloadBytes": 268435456,
    "maxPhysicalBytes": 536870912,
    "busyTimeoutMs": 100, "activeSliceMs": 1000, "maxSafeRetries": 1,
    "localOperationMs": 2000, "pageOperationMs": 5000, "maintenanceMs": 60000,
    "observationMs": 10000, "maxObservationsPerOperation": 16, "maxStageSubjects": 20000,
    "maxManagedFiles": 32, "maxRetainedBackups": 2, "maxReconcileSubjectsPerCall": 100,
}

#: ``durable-contract.ts:117`` ``Object.keys(defaults).sort()``（UTF-16 码元序）。
LIMIT_KEYS = tuple(sorted(_DEFAULTS, key=utf16_sort_key))
_KEY_SET = frozenset(LIMIT_KEYS)

#: ``durable-contract.ts:119-123`` ``storeOnly``。
_STORE_ONLY = frozenset({
    "maxRuns", "maxMemoryRecords", "maxStageSubjects", "maxManagedFiles",
    "maxRetainedBackups", "maxPayloadBytes", "maxPhysicalBytes", "busyTimeoutMs",
    "maintenanceMs", "maxReconcileSubjectsPerCall",
})

#: ``durable-contract.ts:124-127`` ``byteKeys``（不受 2^31-1 约束的字节键）。
_BYTE_KEYS = frozenset({
    "maxRecordBytes", "maxCheckpointBytes", "maxLocalMemoryBytes", "maxKeyBytes",
    "maxPayloadBytes", "maxPhysicalBytes",
})

#: ``durable-contract.ts:224-227`` ``pinKeys``（快照输出键序）。
PIN_KEYS = (
    "codecId", "codecManifestDigest", "codecVersion", "definitionId", "packageDigest",
    "packageId", "schemaVersion", "version",
)


def default_durable_store_limits() -> Any:
    """``durable-contract.ts:133-135``：冻结的 29 字段默认限额副本。"""
    return freeze(dict(_DEFAULTS))


def accepted(value: Any) -> dict[str, Any]:
    """``durable-contract.ts:137-139``。"""
    return {"kind": "accepted", "value": value}


def rejected(code: str) -> dict[str, Any]:
    """``durable-contract.ts:141-143``（``unknown`` 是 union 里的另一形态；本函数只发 ``rejected``）。"""
    return {"kind": "rejected", "code": code}


def invalid_definition() -> dict[str, Any]:
    """``rejected('INVALID_DEFINITION')`` 的本地缩写。"""
    return {"kind": "rejected", "code": "INVALID_DEFINITION"}


def bound_exceeded() -> dict[str, Any]:
    """``rejected('BOUND_EXCEEDED')`` 的本地缩写。"""
    return {"kind": "rejected", "code": "BOUND_EXCEEDED"}


def _in_base_gt(v: Any, base_value: Any) -> bool:
    """``v > base[key]``（``durable-contract.ts:163``）：JS 抽象关系比较的忠实移植
    （左操作数 ``v`` 已是 number）。

    右操作数先 ``ToPrimitive``（hint number）：结果为 ``JsBigInt`` → 按 ``int`` 数值比较
    （关系运算符允许 BigInt 与 Number 混比，**不抛** TypeError——这是它与 ``Math.min``
    的差别）；否则 ``ToNumber``：undefined/缺失 → NaN → false、null → 0、bool → 0/1、
    字符串 → StringNumericLiteral 文法、数组 → join、对象 → valueOf/toString（映射键形态
    也认）；用户回调抛出的异常原样穿出（TS 无 try/catch）。任一侧 NaN → false。
    """
    rhs = to_primitive(base_value)
    if is_js_bigint(rhs):
        return bool(v > int(rhs))
    num = to_number(rhs)
    if isinstance(num, float) and math.isnan(num):
        return False
    return bool(v > num)


def resolve_durable_limits(override: Any = UNDEFINED, base: Any = None, level: str = "store") -> dict[str, Any]:
    """``durable-contract.ts:146-186`` ``resolveDurableLimits``。

    ``override`` 不是普通对象（含 null/数组/代理等价物）→ INVALID_DEFINITION；未知键 →
    INVALID_DEFINITION；值不是安全整数（布尔、bigint、非有限数、小数）→ BOUND_EXCEEDED；
    ``level != 'store'`` 时 storeOnly 键不可覆盖、任何值不得高于 base → BOUND_EXCEEDED。
    之后逐键校验（最小 1；``maxSafeRetries``/``maxRetainedBackups`` 可为 0；非字节键
    ≤ 2^31-1）与全部交叉约束。
    """
    if base is None or is_undefined(base):
        base = _DEFAULTS
    result = dict(base)
    if not is_undefined(override):
        if override is None or not is_plain_mapping(override):
            return invalid_definition()
        for key in list(override.keys()):
            if not is_type_instance(key, str) or key not in _KEY_SET:
                return invalid_definition()
            value = override[key]
            if not safe_integer(value):
                return bound_exceeded()
            if level != "store" and (_in_store_only(key) or _in_base_gt(value, base.get(key, UNDEFINED))):
                return bound_exceeded()
            result[key] = value
    for key in LIMIT_KEYS:
        n = result.get(key, UNDEFINED)
        minimum = 0 if key in ("maxSafeRetries", "maxRetainedBackups") else 1
        if not safe_integer(n) or n < minimum or (key not in _BYTE_KEYS and n > 0x7FFFFFFF):
            return bound_exceeded()
    p = result
    if (
        p["maxDepth"] > min(p["maxJsonItems"], p["maxDependencyVertices"], p["maxOccurrencesPerRun"])
        or p["maxReturnItems"] > p["maxExaminedItems"]
        or (level == "store" and p["maxReconcileSubjectsPerCall"] > p["maxReturnItems"])
        or p["maxRecordBytes"] > min(p["maxLocalMemoryBytes"], p["maxPayloadBytes"])
        or p["maxCheckpointBytes"] > p["maxPayloadBytes"]
        or p["maxLocalMemoryBytes"] > p["maxPayloadBytes"]
        or p["maxPayloadBytes"] > p["maxPhysicalBytes"]
        or p["maxKeyBytes"] > p["maxRecordBytes"]
        or max(p["maxRuns"], p["maxMemoryRecords"], p["maxOccurrencesPerRun"], p["maxWaitsPerRun"],
               p["maxOperationsPerRun"]) > p["maxStageSubjects"]
        or p["maxRetainedBackups"] > p["maxManagedFiles"]
        or p["activeSliceMs"] > p["localOperationMs"]
        or p["busyTimeoutMs"] > p["localOperationMs"]
    ):
        return bound_exceeded()
    return accepted(freeze(p))


def _in_store_only(key: str) -> bool:
    return key in _STORE_ONLY


def intersect_durable_limits(original: Any, current: Any) -> dict[str, Any]:
    """``durable-contract.ts:192-197``：逐键取较小值后以 ``level='run'`` 复核。

    旧 Run 不获得新配置带来的额外额度；不创建新预算或修改持久快照。
    """
    result = dict(original)
    for key in LIMIT_KEYS:
        result[key] = js_min(original.get(key, UNDEFINED), current.get(key, UNDEFINED))
    return resolve_durable_limits(UNDEFINED, result, "run")


def canonical_policy(limits: Any) -> str:
    """``durable-contract.ts:200-202``：``JSON.stringify(Object.fromEntries(keys…))``。

    29 个整数键按 UTF-16 码元序输出、紧凑分隔符；undefined 成员整键省略（JSON.stringify 语义）。
    """
    ordered = {}
    for key in LIMIT_KEYS:
        value = limits.get(key, UNDEFINED) if hasattr(limits, "get") else limits[key]
        if is_undefined(value):
            continue
        ordered[key] = value
    return stringify(ordered)


def policy_digest(limits: Any) -> str:
    """``durable-contract.ts:204-206``：``sha256('dh-store-policy-v1\\0' + canonical_policy)``。"""
    return sha256_hex_text("dh-store-policy-v1\0" + canonical_policy(limits))


def decode_policy(json: Any, digest: Any, level: str = "store") -> dict[str, Any]:
    """``durable-contract.ts:209-221`` ``decodePolicy``：读取已持久化策略时拒绝缺项、
    非规范编码与摘要不符——一切失败都归 ``STORE_CORRUPT``（含解析异常）。"""
    import json as _json

    if not is_type_instance(json, str) or utf8_len(json) > 8192:
        return {"kind": "rejected", "code": "STORE_CORRUPT"}
    try:
        raw = _json.loads(json)
        if (
            raw is None or not is_plain_mapping(raw) or len(raw) != len(LIMIT_KEYS)
            or any(key not in raw for key in LIMIT_KEYS)
        ):
            return {"kind": "rejected", "code": "STORE_CORRUPT"}
        resolved = (
            resolve_durable_limits(raw)
            if level == "store"
            else resolve_durable_limits(UNDEFINED, raw, "run")
        )
        if (
            resolved["kind"] != "accepted"
            or canonical_policy(resolved["value"]) != json
            or policy_digest(resolved["value"]) != digest
        ):
            return {"kind": "rejected", "code": "STORE_CORRUPT"}
        return resolved
    except Exception:
        return {"kind": "rejected", "code": "STORE_CORRUPT"}


def snapshot_definition_pin(pin: Any, max_key_bytes: Any) -> dict[str, Any]:
    """``durable-contract.ts:229-253`` ``snapshotDefinitionPin``。

    必须恰好 8 个 pinKeys 键；``schemaVersion``/``codecVersion`` ∈ [1, 2^31-1] 的整数；
    其余字段是非空（JS trim 口径）、不含 NUL、不超过 ``maxKeyBytes`` 字节的字符串；
    ``packageDigest``/``codecManifestDigest`` 必须匹配 ``^[0-9a-f]{64}$``（否则 PIN_MISMATCH）。
    返回按 pinKeys 序构造的冻结对象。
    """
    if (
        pin is None or not is_plain_mapping(pin)
        or not safe_integer(max_key_bytes) or max_key_bytes <= 0
    ):
        return invalid_definition()
    keys = list(pin.keys())
    if len(keys) != len(PIN_KEYS) or any(not is_type_instance(k, str) or k not in PIN_KEYS for k in keys):
        return invalid_definition()
    fields: dict[str, Any] = {}
    for k in PIN_KEYS:
        value = pin[k]
        if k in ("schemaVersion", "codecVersion"):
            if not safe_integer(value) or value < 1 or value > 0x7FFFFFFF:
                return invalid_definition()
        else:
            if (
                not is_type_instance(value, str) or not js_trim(value) or "\0" in value
                or utf8_len(value) > max_key_bytes
            ):
                return invalid_definition()
            if k in ("packageDigest", "codecManifestDigest") and _HEX64.fullmatch(value) is None:
                return {"kind": "rejected", "code": "PIN_MISMATCH"}
        fields[k] = value
    return accepted(freeze(fields))


def definition_pin_digest(pin: Any, max_key_bytes: Any) -> dict[str, Any]:
    """``durable-contract.ts:256-261``：``sha256('dh-definition-pin-v1\\0' + JSON.stringify(pin 快照))``。

    快照按 pinKeys 序构造（插入序即 stringify 键序）；同名不同包或版本不能替代。
    """
    snapshot = snapshot_definition_pin(pin, max_key_bytes)
    if snapshot["kind"] != "accepted":
        return snapshot
    return accepted(sha256_hex_text("dh-definition-pin-v1\0" + stringify(snapshot["value"])))


class _InvalidDefinitionError(Exception):
    """TS ``Error('DH_DURABLE_INVALID_DEFINITION')``（``name='Error'``，无自有字段）。"""

    name = "Error"


def invalid_manifest_error() -> Exception:
    """``durable-codec.ts:120`` ``invalidManifest`` 抛出的错误对象。"""
    return _InvalidDefinitionError("DH_DURABLE_INVALID_DEFINITION")


def durable_error_codes() -> tuple[str, ...]:
    """25 个错误码的声明序元组（合同数据）。"""
    return DURABLE_ERROR_CODES


__all__ = [
    "DURABLE_ERROR_CODES",
    "LIMIT_KEYS",
    "PIN_KEYS",
    "accepted",
    "canonical_policy",
    "decode_policy",
    "default_durable_store_limits",
    "definition_pin_digest",
    "durable_error_codes",
    "freeze",
    "intersect_durable_limits",
    "invalid_definition",
    "invalid_manifest_error",
    "is_frozen",
    "is_js_number",
    "is_plain_mapping",
    "policy_digest",
    "rejected",
    "resolve_durable_limits",
    "snapshot_definition_pin",
]
