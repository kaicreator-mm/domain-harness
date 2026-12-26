"""四态决策选择（逐行移植 TS ``standard-decision.ts``）。

``select_next_decision`` 按拓扑序求值每一行：适用性 → 必要性 → 满足性 → 依赖就绪，按优先级产生
候选与阻断原因；不将未知或冲突当成否定，不执行领域规则、工作流或外部操作。域级非法输入返回
独立失败通道的失败对象而不抛异常。
"""
from collections.abc import Sequence
from typing import Generic, Literal, NotRequired, TypedDict, TypeAlias, TypeVar

from domain_harness.base._numbers import is_finite
from domain_harness.base._pytypes import is_type_instance

from domain_harness.decision._js import (
    js_length,
    js_nonempty,
    js_number_gt,
    length_gt,
    read_prop,
    set_has,
    set_size,
)
from domain_harness.decision._semantic import dense, dependency_order, valid_limit

K = TypeVar("K", bound=str)

#: 决策行评估共用的限额对象（TS 匿名 ``Readonly<{maxItems, maxDependencies}>``；非公开类型）。
class EvaluationLimits(TypedDict):
    maxItems: int
    maxDependencies: int


#: 当前领域判断四态：未知与冲突不是否定。
DecisionCondition: TypeAlias = Literal["yes", "no", "unknown", "conflict"]


class DecisionDescription(TypedDict, Generic[K]):
    """领域提供的四态决策、依赖和优先级（``priority`` 必须是有限 JS number）。"""

    key: K
    dependsOn: list[K]
    applicable: DecisionCondition
    required: DecisionCondition
    satisfied: DecisionCondition
    priority: float


DecisionDisposition: TypeAlias = Literal["satisfied", "skipped", "eligible", "unresolved", "blocked", "conflict"]

DecisionRowReason: TypeAlias = Literal[
    "SATISFIED",
    "NOT_APPLICABLE",
    "NOT_REQUIRED",
    "NEEDS_DECISION",
    "APPLICABILITY",
    "NECESSITY",
    "SATISFACTION",
    "DEPENDENCY",
]


class DecisionRow(TypedDict, Generic[K]):
    """一行决策的处置结果；``blockedBy`` 为未就绪依赖，按 ``dependsOn`` 顺序。"""

    key: K
    disposition: DecisionDisposition
    reason: DecisionRowReason
    blockedBy: list[K]


class DecisionSelection(TypedDict, Generic[K]):
    """必要决策选择及阻塞、未知和冲突；``key`` 仅在 ``status == "next"`` 时出现。"""

    complete: bool
    reason: NotRequired[Literal["LIMIT", "INVALID_DECISION", "INVALID_DEPENDENCY"]]
    rows: NotRequired[list[DecisionRow[K]]]
    status: NotRequired[Literal["next", "ready", "unresolved", "blocked", "conflict"]]
    key: NotRequired[K]


_CONDITIONS = ("yes", "no", "unknown", "conflict")


def _failure(reason: Literal["LIMIT", "INVALID_DECISION", "INVALID_DEPENDENCY"]) -> DecisionSelection[K]:
    """对应 TS ``failure``：``Object.freeze({ complete: false, reason })``。"""
    return {"complete": False, "reason": reason}


def select_next_decision(
    decisions: Sequence[DecisionDescription[K]],
    limits: EvaluationLimits,
) -> DecisionSelection[K]:
    """根据当前证据的领域判断选择必要决策（``standard-decision.ts:40``）。

    校验顺序按源码：先 ``LIMIT``（限额与条数），再 ``INVALID_DECISION``（键、有限优先级、四态
    合法性），再 ``INVALID_DEPENDENCY``（依赖重复/未知/有环/累计边数）。``rows`` 按输入顺序；
    ``best`` 为输入顺序中第一个达到最高优先级的 ``eligible`` 行 → ``status: "next"`` + ``key``；
    否则依次 ``conflict`` > ``unresolved`` > ``blocked`` > ``ready``。
    """
    max_items = read_prop(limits, "maxItems")
    max_dependencies = read_prop(limits, "maxDependencies")
    if not valid_limit(max_items, 4096) or not valid_limit(max_dependencies, 16384) or length_gt(decisions, max_items):
        return _failure("LIMIT")
    if not dense(decisions):
        return _failure("INVALID_DECISION")

    by_key: dict[Any, Any] = {}
    children: dict[Any, list[Any]] = {}
    for decision in decisions:
        key = read_prop(decision, "key")
        if (
            not is_type_instance(key, str)
            or not js_nonempty(key)
            or set_has(by_key, key)
            or not is_finite(read_prop(decision, "priority"))
            or not set_has(_CONDITIONS, read_prop(decision, "applicable"))
            or not set_has(_CONDITIONS, read_prop(decision, "required"))
            or not set_has(_CONDITIONS, read_prop(decision, "satisfied"))
        ):
            return _failure("INVALID_DECISION")
        by_key[key] = decision
        children[key] = []

    indegree: dict[Any, int] = {}
    edges = 0
    for decision in decisions:
        key = read_prop(decision, "key")
        depends_on = read_prop(decision, "dependsOn")
        edge_count = js_length(depends_on)
        edges = (edges + edge_count) if is_finite(edge_count) else float("nan")
        if js_number_gt(edges, max_dependencies):
            return _failure("LIMIT")
        # TS：!dense(dependsOn) || new Set(dependsOn).size !== dependsOn.length || some(!byKey.has)
        if (
            not dense(depends_on)
            or set_size(depends_on) != edge_count
            or any(not set_has(by_key, parent) for parent in depends_on)
        ):
            return _failure("INVALID_DEPENDENCY")
        indegree[key] = edge_count
        for parent in depends_on:
            children[parent].append(key)
    order = dependency_order([read_prop(decision, "key") for decision in decisions], children, indegree)
    if order is None:
        return _failure("INVALID_DEPENDENCY")

    available: set[Any] = set()
    evaluated: dict[Any, DecisionRow[K]] = {}
    for key in order:
        decision = by_key[key]
        depends_on = read_prop(decision, "dependsOn")
        blocked_by = [parent for parent in depends_on if not set_has(available, parent)]
        applicable = read_prop(decision, "applicable")
        required = read_prop(decision, "required")
        satisfied = read_prop(decision, "satisfied")

        def row(disposition: DecisionDisposition, reason: DecisionRowReason) -> DecisionRow[K]:
            return {"key": key, "disposition": disposition, "reason": reason, "blockedBy": blocked_by}

        current: DecisionRow[K]
        if applicable == "no":
            current = row("skipped", "NOT_APPLICABLE")
        elif applicable != "yes":
            current = row("conflict" if applicable == "conflict" else "unresolved", "APPLICABILITY")
        elif required == "no":
            current = row("skipped", "NOT_REQUIRED")
            if satisfied == "yes" and len(blocked_by) == 0:
                available.add(key)
        elif required != "yes":
            current = row("conflict" if required == "conflict" else "unresolved", "NECESSITY")
        elif satisfied == "unknown" or satisfied == "conflict":
            current = row("conflict" if satisfied == "conflict" else "unresolved", "SATISFACTION")
        elif len(blocked_by) > 0:
            current = row("blocked", "DEPENDENCY")
        elif satisfied == "yes":
            current = row("satisfied", "SATISFIED")
            available.add(key)
        else:
            current = row("eligible", "NEEDS_DECISION")
        evaluated[key] = current

    rows = [evaluated[read_prop(decision, "key")] for decision in decisions]
    best_key: Any = None
    best_priority: Any = None
    for decision in decisions:
        decision_key = read_prop(decision, "key")
        priority = read_prop(decision, "priority")
        if (
            evaluated[decision_key]["disposition"] == "eligible"
            and (best_key is None or priority > best_priority)
        ):
            best_key, best_priority = decision_key, priority
    base = {"complete": True, "rows": rows}
    if best_key is not None:
        return {**base, "status": "next", "key": best_key}
    if any(row_item["disposition"] == "conflict" for row_item in rows):
        return {**base, "status": "conflict"}
    if any(row_item["disposition"] == "unresolved" for row_item in rows):
        return {**base, "status": "unresolved"}
    if any(row_item["disposition"] == "blocked" for row_item in rows):
        return {**base, "status": "blocked"}
    return {**base, "status": "ready"}


__all__ = [
    "DecisionCondition",
    "DecisionDescription",
    "DecisionDisposition",
    "DecisionRow",
    "DecisionRowReason",
    "DecisionSelection",
    "EvaluationLimits",
    "select_next_decision",
]
