"""证据解析与失效传播（逐行移植 TS ``standard-evidence.ts``）。

``resolve_evidence`` 只组织已取得的证据，不读取数据源；``invalidate_evidence`` 只在显式有限依赖
图上传播失效。两个函数都是同步纯计算：域级非法输入不抛异常，而是返回独立失败通道的冻结失败
对象（``{complete: false, reason}``，不属于工作流六态）；成功结构中的可选键（``validity``、
``value``、``reason``）缺失时不带键。TS ``Object.freeze`` 的不可变性在 Python 以全新 ``dict``
副本近似（A02 先例，见包 ``README.md``），业务 ``value`` 按引用保留、绝不复制。
"""
from collections.abc import Callable, Sequence
from typing import Any, Generic, Literal, NotRequired, TypedDict, TypeAlias, TypeVar, Union

from domain_harness.base._numbers import is_finite
from domain_harness.base._pytypes import is_type_instance
from domain_harness.base._sentinel import is_undefined

from domain_harness.decision._decision import EvaluationLimits
from domain_harness.decision._js import (
    distinct,
    has_own,
    is_async_function,
    js_length,
    js_nonempty,
    js_number_gt,
    length_gt,
    map_get,
    map_size,
    policy_failure,
    read_prop,
    set_has,
    strict_eq,
    synchronous,
)
from domain_harness.decision._semantic import dense, dependency_order, valid_limit

K = TypeVar("K", bound=str)
V = TypeVar("V")

#: ``standard-evidence.ts:61`` 两个固定上限。
MAX_ITEMS = 4096
MAX_DEPENDENCIES = 16384

#: 局部意图证据的来源类别；推荐只作为提案，默认需显式许可（``standard-evidence.ts:7``）。
EvidenceOrigin: TypeAlias = Literal["authority", "user", "derived", "default", "recommendation"]

#: 需求可接受的来源：排他 ``recommendation``（不能被接受）。
EvidenceAcceptedOrigin: TypeAlias = Literal["authority", "user", "derived", "default"]

#: 观察状态三态。
EvidenceState: TypeAlias = Literal["known", "unknown", "not-applicable"]

#: 来源有效时间窗（``from`` 是 Python 关键字，用函数式 TypedDict 保持字段名）。
EvidenceValidity = TypedDict("EvidenceValidity", {"from": float, "until": float})


class EvidenceSource(TypedDict):
    """观察来源：``id``/``scope``/``revision`` 必填，``validity`` 缺失时不带键。"""

    id: str
    scope: str
    revision: str
    validity: NotRequired[EvidenceValidity]


class EvidenceObservation(TypedDict, Generic[K, V]):
    """带来源、范围、修订和状态的观察（TS 交联合并收敛；``known`` 必须带 ``value``）。"""

    key: K
    origin: EvidenceOrigin
    source: EvidenceSource
    state: EvidenceState
    value: NotRequired[V]


class EvidenceRequirement(TypedDict, Generic[K]):
    """领域声明的证据键及接受来源（``accepts`` 为空、超 4 项、含重复或含 ``recommendation`` 均非法）。"""

    key: K
    accepts: list[EvidenceAcceptedOrigin]


class EvidenceContext(TypedDict):
    """本轮范围、修订及可选时间（``revisions`` 在线码两端都是普通对象；``asOf`` 缺失时不带键）。"""

    scope: str
    revisions: dict[str, str]
    asOf: NotRequired[float]


class EvidenceDependency(TypedDict, Generic[K]):
    """显式有限依赖声明；缺少声明时有变更即保守失效，空 ``dependsOn`` 表示无依赖。"""

    key: K
    dependsOn: list[K]


#: 可信同步策略：``equal`` 必填；``rank`` 可选（缺失按 0 排名）。
class EvidencePolicy(TypedDict, Generic[V]):
    equal: Callable[[str, V, V], bool]
    rank: NotRequired[Callable[[EvidenceObservation[str, V]], float]]


#: 独立失败通道的四个原因（跨本任务四个函数的并集）。
EvidenceFailureReason: TypeAlias = Literal["LIMIT", "INVALID_EVIDENCE", "INVALID_DEPENDENCY", "POLICY_FAILED"]


class EvidenceFailure(TypedDict):
    """冻结失败对象：完整遍历未发生，不提供可复用的部分结果。"""

    complete: Literal[False]
    reason: EvidenceFailureReason


EvidenceItemStatus: TypeAlias = Literal["resolved", "missing", "unknown", "conflict", "not-applicable"]

EvidenceItemReason: TypeAlias = Literal[
    "NO_OBSERVATION",
    "NO_APPLICABLE_EVIDENCE",
    "NO_ACCEPTED_ORIGIN",
    "EXPLICIT_UNKNOWN",
    "CONFLICTING_EVIDENCE",
    "EXPLICIT_NOT_APPLICABLE",
]


class EvidenceItem(TypedDict, Generic[K, V]):
    """逐键结论：``resolved`` 带 ``value``，其余状态带 ``reason``；每项都带 ``evidence`` 与 ``proposals``。"""

    key: K
    evidence: list[EvidenceObservation[K, V]]
    proposals: list[EvidenceObservation[K, V]]
    status: EvidenceItemStatus
    reason: NotRequired[EvidenceItemReason]
    value: NotRequired[V]


class EvidenceResolution(TypedDict, Generic[K, V]):
    """证据遍历完整性及逐键结论；``complete`` 表示遍历完整，不表示全部已确定。"""

    complete: bool
    reason: NotRequired[EvidenceFailureReason]
    items: NotRequired[list[EvidenceItem[K, V]]]


class EvidenceInvalidation(TypedDict, Generic[K]):
    """变更导致的失效和保留键集合；``stale``/``retained`` 按 ``keys`` 原顺序输出。"""

    complete: bool
    reason: NotRequired[Literal["LIMIT", "INVALID_DEPENDENCY"]]
    stale: NotRequired[list[K]]
    retained: NotRequired[list[K]]


_ORIGINS = ("authority", "user", "derived", "default", "recommendation")
_ACCEPTABLE_ORIGINS = _ORIGINS[:4]
_STATES = ("known", "unknown", "not-applicable")


def _failure(reason: EvidenceFailureReason) -> EvidenceFailure:
    """对应 TS ``failure``：``Object.freeze({ complete: false, reason })``。"""
    return {"complete": False, "reason": reason}


def _snapshot(item: Any) -> dict[str, Any]:
    """对应 TS ``snapshot``（standard-evidence.ts:76）：复制并冻结元数据，不复制业务值。

    只保留 ``source`` 的 ``id``/``scope``/``revision``/``validity``（``validity`` 也只留
    ``from``/``until``），丢弃任何额外凭据字段；``value`` 按引用原样保留。
    """
    source = read_prop(item, "source")
    validity = read_prop(source, "validity")
    source_out: dict[str, Any] = {
        "id": read_prop(source, "id"),
        "scope": read_prop(source, "scope"),
        "revision": read_prop(source, "revision"),
    }
    if not is_undefined(validity):
        source_out["validity"] = {"from": read_prop(validity, "from"), "until": read_prop(validity, "until")}
    out: dict[str, Any] = {
        "key": read_prop(item, "key"),
        "origin": read_prop(item, "origin"),
        "source": source_out,
        "state": read_prop(item, "state"),
    }
    if read_prop(item, "state") == "known":
        out["value"] = read_prop(item, "value")
    return out


def _is_applicable(item: dict[str, Any], scope: Any, revisions: Any, as_of: Any) -> bool:
    """适用性过滤（``standard-evidence.ts:116``）：scope 相同、修订匹配、时间窗覆盖 ``asOf``。

    有 ``validity`` 但没有 ``asOf`` 的观察不适用；``from <= asOf < until`` 为左闭右开。
    """
    source = item["source"]
    if not strict_eq(source["scope"], scope):
        return False
    if not strict_eq(map_get(revisions, source["id"]), source["revision"]):
        return False
    validity = source.get("validity")
    if validity is None:
        return True
    if is_undefined(as_of):
        return False
    return validity["from"] <= as_of < validity["until"]


def resolve_evidence(
    requirements: Sequence[EvidenceRequirement[K]],
    observations: Sequence[EvidenceObservation[K, V]],
    context: EvidenceContext,
    policy: EvidencePolicy[V],
    max_items: Any,
) -> EvidenceResolution[K, V] | EvidenceFailure:
    """组织已取得的证据：按依赖与来源解析，逐键给出四态结论与提案（``standard-evidence.ts:87``）。

    失败原因：``LIMIT``（``max_items`` 不是 ``[0, 4096]`` 的安全整数或条数超限）、
    ``INVALID_EVIDENCE``（需求/观察/来源/时间窗非法）、``POLICY_FAILED``（策略异步、返回值
    不合约或循环内任何异常）。未知不能视为否：``unknown``/``conflict``/``missing`` 都不折叠成「否」。
    """
    if not valid_limit(max_items, MAX_ITEMS):
        return _failure("LIMIT")
    if length_gt(requirements, max_items):
        return _failure("LIMIT")
    if length_gt(observations, max_items):
        return _failure("LIMIT")
    revisions = read_prop(context, "revisions")
    if js_number_gt(map_size(revisions), max_items):
        return _failure("LIMIT")
    if not dense(requirements) or not dense(observations):
        return _failure("INVALID_EVIDENCE")
    scope = read_prop(context, "scope")
    as_of = read_prop(context, "asOf")
    if not js_nonempty(scope) or (not is_undefined(as_of) and not is_finite(as_of)):
        return _failure("INVALID_EVIDENCE")
    equal_fn = read_prop(policy, "equal")
    rank_fn = read_prop(policy, "rank")
    if is_async_function(equal_fn) or (not is_undefined(rank_fn) and is_async_function(rank_fn)):
        return _failure("POLICY_FAILED")

    grouped: dict[Any, list[dict[str, Any]]] = {}
    for requirement in requirements:
        key = read_prop(requirement, "key")
        if not js_nonempty(key) or set_has(grouped, key):
            return _failure("INVALID_EVIDENCE")
        accepts = read_prop(requirement, "accepts")
        accepts_length = js_length(accepts)
        if (
            not accepts_length
            or length_gt(accepts, 4)
            or not dense(accepts)
            or not distinct(accepts)
            or any(not set_has(_ACCEPTABLE_ORIGINS, accept_origin) for accept_origin in accepts)
        ):
            return _failure("INVALID_EVIDENCE")
        grouped[key] = []

    for item in observations:
        bucket = map_get(grouped, read_prop(item, "key"))
        source = read_prop(item, "source")
        validity = read_prop(source, "validity")
        state = read_prop(item, "state")
        if (
            is_undefined(bucket)
            or not set_has(_ORIGINS, read_prop(item, "origin"))
            or not js_nonempty(read_prop(source, "id"))
            or not js_nonempty(read_prop(source, "scope"))
            or not js_nonempty(read_prop(source, "revision"))
            or not set_has(_STATES, state)
            or (state == "known" and (not has_own(item, "value") or is_undefined(read_prop(item, "value"))))
            or (
                not is_undefined(validity)
                and (
                    not is_finite(read_prop(validity, "from"))
                    or not is_finite(read_prop(validity, "until"))
                    or read_prop(validity, "from") >= read_prop(validity, "until")
                )
            )
        ):
            return _failure("INVALID_EVIDENCE")
        bucket.append(_snapshot(item))

    items: list[dict[str, Any]] = []
    try:
        for requirement in requirements:
            req_key = read_prop(requirement, "key")
            all_bucket = grouped[req_key]
            accepts = read_prop(requirement, "accepts")
            applicable = [entry for entry in all_bucket if _is_applicable(entry, scope, revisions, as_of)]
            proposals = [
                entry
                for entry in applicable
                if entry["state"] == "known" and set_has(("recommendation", "default"), entry["origin"])
            ]
            highest = float("-inf")
            selected: list[dict[str, Any]] = []
            for entry in applicable:
                origin = entry["origin"]
                if origin == "recommendation" or not set_has(accepts, origin):
                    continue
                rank: Any = 0 if is_undefined(rank_fn) else rank_fn(entry)
                if not synchronous(rank) or not is_finite(rank):
                    return _failure("POLICY_FAILED")
                if rank > highest:
                    highest = rank
                    selected = [entry]
                elif rank == highest:
                    selected.append(entry)
            base = {"key": req_key, "evidence": selected, "proposals": proposals}
            known = [entry for entry in selected if entry["state"] == "known"]
            first = known[0] if len(known) > 0 else None
            mismatch = False
            if first is not None:
                for other in known[1:]:
                    equal = equal_fn(req_key, first["value"], other["value"])
                    if not synchronous(equal) or not is_type_instance(equal, bool):
                        policy_failure("EVIDENCE_POLICY_RESULT")
                    if not equal:
                        mismatch = True
                        break
            if mismatch or (first is not None and any(entry["state"] == "not-applicable" for entry in selected)):
                items.append({**base, "status": "conflict", "reason": "CONFLICTING_EVIDENCE"})
            elif any(entry["state"] == "unknown" for entry in selected):
                items.append({**base, "status": "unknown", "reason": "EXPLICIT_UNKNOWN"})
            elif first is not None:
                items.append({**base, "status": "resolved", "value": first["value"]})
            elif len(selected) > 0:
                items.append({**base, "status": "not-applicable", "reason": "EXPLICIT_NOT_APPLICABLE"})
            elif len(all_bucket) == 0:
                items.append({**base, "status": "missing", "reason": "NO_OBSERVATION"})
            else:
                reason = "NO_APPLICABLE_EVIDENCE" if len(applicable) == 0 else "NO_ACCEPTED_ORIGIN"
                items.append({**base, "status": "unknown", "reason": reason})
    except Exception:
        return _failure("POLICY_FAILED")
    return {"complete": True, "items": items}


def invalidate_evidence(
    keys: Sequence[K],
    changed: Sequence[K],
    declarations: Sequence[EvidenceDependency[K]],
    limits: EvaluationLimits,
) -> EvidenceInvalidation[K] | EvidenceFailure:
    """显式有限依赖上的失效传播（``standard-evidence.ts:151``）。

    失效集合 = ``changed`` ∪（``changed`` 非空时所有没有声明的键）∪ 沿依赖向下游传播的全部后代；
    有环、重复、未知键返回 ``INVALID_DEPENDENCY``，限额非法或累计边数超限返回 ``LIMIT``。
    """
    if limits is None or is_undefined(limits):
        label = "null" if limits is None else "undefined"
        raise TypeError(f"Cannot destructure property 'maxItems' of 'limits' as it is {label}.")
    max_items = read_prop(limits, "maxItems")
    max_dependencies = read_prop(limits, "maxDependencies")
    if not valid_limit(max_items, MAX_ITEMS) or not valid_limit(max_dependencies, MAX_DEPENDENCIES):
        return _failure("LIMIT")
    # 对类数组普通对象，先按 JS length 判限与空洞，再由 Set 构造器拒绝。
    object_length = 0.0
    if isinstance(keys, dict):
        try:
            object_length = float(keys.get("length", 0))
        except (TypeError, ValueError):
            pass  # undefined / NaN 不参与长度循环
        except OverflowError:
            return _failure("LIMIT")
    if object_length > max_items or length_gt(keys, max_items):
        return _failure("LIMIT")
    if length_gt(changed, max_items):
        return _failure("LIMIT")
    if length_gt(declarations, max_items):
        return _failure("LIMIT")
    index = 0
    while index < object_length:
        if not has_own(keys, str(index)):
            return _failure("INVALID_DEPENDENCY")
        index += 1
    if not dense(keys) or not dense(changed) or not dense(declarations):
        return _failure("INVALID_DEPENDENCY")

    # TS new Set(keys) 在限额、密度检查之后才要求可迭代。
    if isinstance(keys, dict) or not hasattr(keys, "__iter__"):
        label = "object"
        if isinstance(keys, bool):
            label = "boolean " + str(keys).lower()
        elif isinstance(keys, (int, float)):
            from domain_harness.base._numbers import js_number_to_string
            label = "number " + js_number_to_string(keys)
        raise TypeError(f"{label} is not iterable (cannot read property Symbol(Symbol.iterator))")
    key_set: set[Any] = set()
    size_ok = True
    try:
        key_set = set(keys)
        size_ok = len(key_set) == len(keys)
    except TypeError:
        size_ok = False
    if not size_ok:
        return _failure("INVALID_DEPENDENCY")
    if any(not js_nonempty(key) for key in keys):
        return _failure("INVALID_DEPENDENCY")
    if not distinct(changed):
        return _failure("INVALID_DEPENDENCY")
    if any(not set_has(key_set, key) for key in changed):
        return _failure("INVALID_DEPENDENCY")

    children: dict[Any, list[Any]] = {key: [] for key in keys}
    indegree: dict[Any, int] = {key: 0 for key in keys}
    declared: set[Any] = set()
    edges = 0
    for declaration in declarations:
        key = read_prop(declaration, "key")
        depends_on = read_prop(declaration, "dependsOn")
        edge_count = js_length(depends_on)
        edges = (edges + edge_count) if is_finite(edge_count) else float("nan")
        if js_number_gt(edges, max_dependencies):
            return _failure("LIMIT")
        if (
            not set_has(key_set, key)
            or set_has(declared, key)
            or not dense(depends_on)
            or not distinct(depends_on)
            or any(not set_has(key_set, parent) for parent in depends_on)
        ):
            return _failure("INVALID_DEPENDENCY")
        declared.add(key)
        indegree[key] = js_length(depends_on)
        for parent in depends_on:
            children[parent].append(key)

    changed_count = js_length(changed)
    stale: set[Any] = set(changed)
    if js_number_gt(changed_count, 0):
        for key in keys:
            if not set_has(declared, key):
                stale.add(key)
    order = dependency_order(keys, children, indegree)
    if order is None:
        return _failure("INVALID_DEPENDENCY")
    for key in order:
        if set_has(stale, key):
            stale.update(children[key])
    return {
        "complete": True,
        "stale": [key for key in keys if set_has(stale, key)],
        "retained": [key for key in keys if not set_has(stale, key)],
    }


__all__ = [
    "MAX_DEPENDENCIES",
    "MAX_ITEMS",
    "EvidenceContext",
    "EvidenceDependency",
    "EvidenceFailure",
    "EvidenceFailureReason",
    "EvidenceInvalidation",
    "EvidenceItem",
    "EvidenceItemReason",
    "EvidenceItemStatus",
    "EvidenceObservation",
    "EvidenceOrigin",
    "EvidencePolicy",
    "EvidenceRequirement",
    "EvidenceResolution",
    "EvidenceSource",
    "EvidenceState",
    "EvidenceValidity",
    "EvidenceAcceptedOrigin",
    "invalidate_evidence",
    "resolve_evidence",
]
