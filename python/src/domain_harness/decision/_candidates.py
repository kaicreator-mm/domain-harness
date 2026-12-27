"""有限候选组织（逐行移植 TS ``standard-candidates.ts``）。

``prepare_candidates`` 复用前置 B03 的 ``BoundedQueryElement.select`` 做有界谓词过滤（不重写），
对选中的候选项做显示投影并按优先级降序稳定排序；只把显示投影传给交互协议，业务值留在领域内部。
域级非法输入返回 ``{status: "failed", complete: false, reason}`` 失败对象而不抛异常。
"""
from collections.abc import Callable, Sequence
from typing import Any, Generic, Literal, NotRequired, TypedDict, TypeAlias, TypeVar

from domain_harness.base._numbers import is_finite, is_js_number
from domain_harness.base._pytypes import is_type_instance
from domain_harness.base._sentinel import is_undefined
from domain_harness.base._utf import json_quote, utf16_length, utf8_byte_length

from domain_harness.query import BoundedQueryElement

from domain_harness.decision._decision import EvaluationLimits
from domain_harness.decision._js import (
    UNDEFINED,
    distinct,
    has_own,
    has_own_index,
    is_async_function,
    js_length,
    js_nonempty,
    js_truthy,
    length_gt,
    read_prop,
    set_has,
    strict_eq,
    synchronous,
)
from domain_harness.decision._protocol import InteractionCandidate, InteractionComparisonRow
from domain_harness.decision._semantic import dense, opaque_id, valid_limit

T = TypeVar("T")


class CandidateEntry(TypedDict, Generic[T]):
    """领域候选及其来源范围和版本（``value`` 必须是自有属性，可为任意业务值）。"""

    id: str
    scope: str
    revision: str
    value: T


class CandidateSource(TypedDict, Generic[T]):
    """实际候选集的来源状态；``failed`` 无 ``entries``，其余必带。"""

    scope: str
    revision: str
    status: Literal["complete", "incomplete", "failed"]
    entries: NotRequired[list[CandidateEntry[T]]]


class CandidateAssessment(TypedDict):
    """领域对候选合法性的判断：``eligible`` 无原因，其余必须带非空 ``reason``。"""

    status: Literal["eligible", "excluded", "unknown", "failed"]
    reason: NotRequired[str]


class CandidateProjection(TypedDict):
    """候选显示投影；不授予权限（``recommended === true`` 必须带 ``reason``）。"""

    label: str
    reason: NotRequired[str]
    scope: NotRequired[str]
    priority: float
    recommended: NotRequired[bool]
    cells: list[str]


class CandidateIssue(TypedDict):
    """被排除或未知候选的访问顺序记录。"""

    id: str
    status: Literal["excluded", "unknown"]
    reason: str


class CandidatesPolicy(TypedDict, Generic[T]):
    """可信同步策略：评估、投影与比较标签（``comparisonLabels`` 至多 32 个非空且互异字符串）。"""

    assess: Callable[[CandidateEntry[T]], CandidateAssessment]
    project: Callable[[CandidateEntry[T]], CandidateProjection]
    comparisonLabels: list[str]


#: 失败码全集（``status: "failed"`` 时的 ``reason``）。
CandidateFailureCode: TypeAlias = Literal[
    "LIMIT",
    "INVALID_CANDIDATE",
    "STALE_SOURCE",
    "STALE_CANDIDATE",
    "SOURCE_FAILED",
    "ASSESSMENT_FAILED",
    "PROJECTION_FAILED",
]

#: 不完整原因的入列顺序固定：来源不完整 → 访问截断 → 结果截断 → 存在未知评估。
IncompleteReason: TypeAlias = Literal["SOURCE_INCOMPLETE", "QUERY_VISIT_LIMIT", "QUERY_RESULT_LIMIT", "ASSESSMENT_UNKNOWN"]


class CandidatePreparation(TypedDict, Generic[T]):
    """有限候选组织结果；失败时只有 ``status``/``complete``/``reason``，可选键缺失时不带键。"""

    status: Literal["failed", "available", "empty", "unknown"]
    complete: bool
    reason: NotRequired[CandidateFailureCode]
    visited: NotRequired[int]
    scope: NotRequired[str]
    revision: NotRequired[str]
    entries: NotRequired[list[CandidateEntry[T]]]
    options: NotRequired[list[InteractionCandidate]]
    comparison: NotRequired[list[InteractionComparisonRow]]
    issues: NotRequired[list[CandidateIssue]]
    incompleteReasons: NotRequired[list[IncompleteReason]]


#: ``{options, comparison}`` 序列化字节数上限（``standard-candidates.ts:132``）。
MAX_WIRE_BYTES = 65536


def _failure(reason: CandidateFailureCode) -> CandidatePreparation[T]:
    """对应 TS ``failure``：``Object.freeze({ status: 'failed', complete: false, reason })``。"""
    return {"status": "failed", "complete": False, "reason": reason}


def _text(value: Any, allow_empty: bool = False) -> bool:
    """TS ``text``（standard-candidates.ts:57）：字符串且 UTF-16 长度与 UTF-8 字节数都不超过 1024。"""
    return (
        is_type_instance(value, str)
        and utf16_length(value) <= 1024
        and utf8_byte_length(value) <= 1024
        and (allow_empty or js_nonempty(value))
    )


def _is_record(value: Any) -> bool:
    """TS ``record``：真实 Promise（协程对象）判非对象；其余要求普通对象（非 null、非数组）。"""
    if synchronous(value):
        return isinstance(value, dict) or (
            not is_type_instance(value, (bool, int, float, str, list))
            and value is not None
            and not is_undefined(value)
            and not callable(value)
        )
    return False


class _StageError(Exception):
    """谓词/投影阶段的内部失败信号，总被主流程捕获并映射为当前失败码。"""


def _stringify(value: Any) -> str:
    """JS ``JSON.stringify`` 对线码值域（dict/list/str/bool/null）的精确文本（无空格、ES2019 转义）。"""
    if is_type_instance(value, str):
        return json_quote(value)
    if value is True:
        return "true"
    if value is False:
        return "false"
    if value is None:
        return "null"
    if is_type_instance(value, list):
        return "[" + ",".join(_stringify(item) for item in value) + "]"
    if isinstance(value, dict):
        return "{" + ",".join(json_quote(key) + ":" + _stringify(item) for key, item in value.items()) + "}"
    raise _StageError("UNSERIALIZABLE")  # pragma: no cover - 选中值全部经过 text/布尔校验


def prepare_candidates(
    source: CandidateSource[T],
    current: Any,
    policy: CandidatesPolicy[T],
    limits: EvaluationLimits,
) -> CandidatePreparation[T]:
    """组织已取得的领域候选（``standard-candidates.ts:72``）。

    失败码顺序按源码：``LIMIT``（``maxVisited ≤ 4096``、``maxReturned ≤ 256``、标签 ≤ 32、条目
    ≤ 4096、投影线码 ≤ 65536 字节）→ ``INVALID_CANDIDATE``（scope/revision 文本、标签、候选
    id/value）→ ``STALE_SOURCE`` → ``SOURCE_FAILED`` → ``ASSESSMENT_FAILED``/``PROJECTION_FAILED``
    （异步策略或返回值不合约）。``incompleteReasons`` 入列顺序固定。
    """
    max_visited = read_prop(limits, "maxVisited")
    max_returned = read_prop(limits, "maxReturned")
    labels = read_prop(policy, "comparisonLabels")
    if not valid_limit(max_visited, 4096) or not valid_limit(max_returned, 256) or length_gt(labels, 32):
        return _failure("LIMIT")
    if (
        not _text(read_prop(current, "scope"))
        or not _text(read_prop(current, "revision"))
        or not _text(read_prop(source, "scope"))
        or not _text(read_prop(source, "revision"))
    ):
        return _failure("INVALID_CANDIDATE")
    current_scope = read_prop(current, "scope")
    current_revision = read_prop(current, "revision")
    source_scope = read_prop(source, "scope")
    source_revision = read_prop(source, "revision")
    if not strict_eq(source_scope, current_scope) or not strict_eq(source_revision, current_revision):
        return _failure("STALE_SOURCE")
    status = read_prop(source, "status")
    if status == "failed":
        return _failure("SOURCE_FAILED")
    if status != "complete" and status != "incomplete":
        return _failure("INVALID_CANDIDATE")
    entries = read_prop(source, "entries")
    # entries 缺失/为 null 时 TS 在此抛 V8 TypeError（读取 undefined.length）；普通对象 length 为
    # undefined，与 4096 比较为假并继续，随后由 select 的 INVALID_INPUT 经捕获映射为 INVALID_CANDIDATE。
    if length_gt(entries, 4096):
        return _failure("LIMIT")
    if not dense(labels) or any(not _text(label) for label in labels) or not distinct(labels):
        return _failure("INVALID_CANDIDATE")
    assess_fn = read_prop(policy, "assess")
    project_fn = read_prop(policy, "project")
    if is_async_function(assess_fn):
        return _failure("ASSESSMENT_FAILED")
    if is_async_function(project_fn):
        return _failure("PROJECTION_FAILED")

    labels_length = js_length(labels)
    ids: set[Any] = set()
    issues: list[dict[str, Any]] = []
    incomplete_reasons: list[IncompleteReason] = []
    if status == "incomplete":
        incomplete_reasons.append("SOURCE_INCOMPLETE")
    state = {"index": 0, "code": "INVALID_CANDIDATE"}
    selected: list[dict[str, Any]] = []

    def predicate(entry: Any) -> bool:
        state["code"] = "INVALID_CANDIDATE"
        own = has_own_index(entries, state["index"])
        state["index"] += 1
        entry_id = read_prop(entry, "id") if js_truthy(entry) else UNDEFINED
        if (
            not own
            or not js_truthy(entry)
            or not opaque_id(entry_id)
            or set_has(ids, entry_id)
            or not has_own(entry, "value")
        ):
            raise _StageError(state["code"])
        ids.add(entry_id)
        state["code"] = "STALE_CANDIDATE"
        if not strict_eq(read_prop(entry, "scope"), current_scope) or not strict_eq(
            read_prop(entry, "revision"), current_revision
        ):
            raise _StageError(state["code"])
        state["code"] = "ASSESSMENT_FAILED"
        assessment = assess_fn(entry)
        if not _is_record(assessment):
            raise _StageError(state["code"])
        assessment_status = read_prop(assessment, "status")
        if assessment_status == "eligible":
            return True
        if (assessment_status != "excluded" and assessment_status != "unknown") or not _text(
            read_prop(assessment, "reason")
        ):
            raise _StageError(state["code"])
        issues.append({"id": entry_id, "status": assessment_status, "reason": read_prop(assessment, "reason")})
        return False

    try:
        query = BoundedQueryElement().select(entries, predicate, {"maxVisited": max_visited, "maxReturned": max_returned})
        truncation = query.get("truncationReason")
        if truncation == "VISIT_LIMIT":
            incomplete_reasons.append("QUERY_VISIT_LIMIT")
        if truncation == "RESULT_LIMIT":
            incomplete_reasons.append("QUERY_RESULT_LIMIT")
        if any(issue["status"] == "unknown" for issue in issues):
            incomplete_reasons.append("ASSESSMENT_UNKNOWN")
        complete = status == "complete" and query["complete"] and len(incomplete_reasons) == 0

        state["code"] = "PROJECTION_FAILED"
        for entry in query["items"]:
            raw = project_fn(entry)
            if not _is_record(raw):
                raise _StageError(state["code"])
            label = read_prop(raw, "label")
            reason = read_prop(raw, "reason")
            projection_scope = read_prop(raw, "scope")
            priority = read_prop(raw, "priority")
            recommended = read_prop(raw, "recommended")
            cells = read_prop(raw, "cells")
            if (
                not _text(label)
                or (not is_undefined(reason) and not _text(reason))
                or (not is_undefined(projection_scope) and not _text(projection_scope))
                or not is_js_number(priority)
                or not is_finite(priority)
                or (not is_undefined(recommended) and not is_type_instance(recommended, bool))
                or (recommended is True and is_undefined(reason))
                or not is_type_instance(cells, list)
                or js_length(cells) != labels_length
                or not dense(cells)
            ):
                raise _StageError(state["code"])
            if any(not _text(cell, allow_empty=True) for cell in cells):
                raise _StageError(state["code"])
            display: dict[str, Any] = {"label": label, "priority": priority, "cells": list(cells)}
            if not is_undefined(reason):
                display["reason"] = reason
            if not is_undefined(projection_scope):
                display["scope"] = projection_scope
            if not is_undefined(recommended):
                display["recommended"] = recommended
            selected.append(
                {
                    "entry": {
                        "id": read_prop(entry, "id"),
                        "scope": read_prop(entry, "scope"),
                        "revision": read_prop(entry, "revision"),
                        "value": read_prop(entry, "value"),
                    },
                    "display": display,
                }
            )

        # 按 priority 降序稳定排序（Python sort 稳定且 reverse 保持同序，等价 TS 比较器）。
        selected.sort(key=lambda pair: pair["display"]["priority"], reverse=True)
        options = []
        for pair in selected:
            display = pair["display"]
            option: dict[str, Any] = {"id": pair["entry"]["id"], "label": display["label"]}
            if "reason" in display:
                option["reason"] = display["reason"]
            if "scope" in display:
                option["scope"] = display["scope"]
            if complete and display.get("recommended") is True:
                option["recommended"] = True
            options.append(option)
        comparison = []
        for position, label in enumerate(labels):
            cells_map = {pair["entry"]["id"]: pair["display"]["cells"][position] for pair in selected}
            comparison.append({"label": label, "cells": cells_map})
        if utf8_byte_length(_stringify({"options": options, "comparison": comparison})) > MAX_WIRE_BYTES:
            return _failure("LIMIT")
        return {
            "status": "available" if len(selected) > 0 else ("empty" if complete else "unknown"),
            "complete": complete,
            "scope": current_scope,
            "revision": current_revision,
            "visited": query["visited"],
            "entries": [pair["entry"] for pair in selected],
            "options": options,
            "comparison": comparison,
            "issues": issues,
            "incompleteReasons": incomplete_reasons,
        }
    except Exception:
        return _failure(state["code"])


__all__ = [
    "CandidateAssessment",
    "CandidateEntry",
    "CandidateFailureCode",
    "CandidateIssue",
    "CandidatePreparation",
    "CandidateProjection",
    "CandidateSource",
    "CandidatesPolicy",
    "IncompleteReason",
    "MAX_WIRE_BYTES",
    "prepare_candidates",
]
