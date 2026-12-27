"""移植 ``standard-vector-graph.ts`` 的向量部分：有限内存 Top-K ``VectorQueryElement`` 及其类型。"""
import math
from collections.abc import Callable
from functools import cmp_to_key
from typing import Any, Generic, Literal, NotRequired, TypedDict, TypeVar

from ._js import (
    array_at,
    dispose_unawaited,
    get_prop,
    invalid,
    is_async_function,
    is_budget,
    is_finite,
    is_object_like,
    is_safe_integer,
    is_type_instance,
    utf16_units,
)

T = TypeVar("T")


class VectorCandidate(TypedDict, Generic[T]):
    """对应 TS ``VectorCandidate<T>``。"""

    id: str
    vector: list[float]
    item: T


class VectorQueryOptions(TypedDict):
    """对应 TS ``VectorQueryOptions``。"""

    topK: int
    maxVisited: int
    dimension: int
    metric: Literal["COSINE", "L2"]


class VectorMatch(TypedDict, Generic[T]):
    """对应 TS ``VectorMatch<T>``（distance 越小越近）。"""

    id: str
    item: T
    distance: float


class VectorQueryResult(TypedDict, Generic[T]):
    """对应 TS ``VectorQueryResult<T>``；``topK`` 弹出多余命中不产生 ``truncationReason``。"""

    matches: list[VectorMatch[T]]
    visited: int
    complete: bool
    truncated: bool
    truncationReason: NotRequired[Literal["VISIT_LIMIT", "RESULT_LIMIT"]]


def _hypot2(x: float, y: float) -> float:
    """V8 两参 ``Math.hypot(x, y)`` 的精确 binary64 算法（已用 Node 22 逾千万位串样本校准零差异）。

    与 ``math.hypot`` 的实现算法不同：先取绝对值，Infinity 优先于 NaN，再按最大值缩放计算
    ``hi * Math.sqrt(1 + (lo/hi)^2)``。切勿替换为 ``math.hypot``（末位可能不同）。
    """
    ax = abs(x)
    ay = abs(y)
    if math.isinf(ax) or math.isinf(ay):
        return math.inf
    if math.isnan(ax) or math.isnan(ay):
        return math.nan
    hi, lo = (ax, ay) if ax >= ay else (ay, ax)
    if hi == 0.0:
        return 0.0
    ratio = lo / hi
    return hi * math.sqrt(1.0 + ratio * ratio)


def _snapshot(vector: Any, dimension: int, metric: str) -> list[float]:
    """对应 TS ``snapshot``：维度校验 → 分量有限校验并复制 → L2 原样返回；COSINE 缩放求范数归一化。"""
    if not is_type_instance(vector, list) or len(vector) != dimension:
        invalid("VECTOR_DIMENSION")
    result: list[float] = []
    scale = 0.0
    for i in range(int(dimension)):
        value = array_at(vector, i)
        if not is_finite(value):
            invalid("VECTOR_VALUE")
        num = float(value)
        result.append(num)
        av = abs(num)
        if av > scale:
            scale = av
    if metric == "L2":
        return result
    if scale == 0.0:
        invalid("VECTOR_ZERO_NORM")
    # 先按最大分量缩放，避免次正规数范数下溢与大数平方溢出。
    scaled = [value / scale for value in result]
    norm = 0.0
    for value in scaled:
        norm = _hypot2(norm, value)
    return [value / norm for value in scaled]


def _distance(a: list[float], b: list[float], metric: str) -> float:
    """对应 TS ``distance``：L2 迭代两参 hypot；COSINE 顺序点积后 ``1 - clamp(similarity, -1, 1)``。"""
    if metric == "L2":
        result = 0.0
        for i in range(len(a)):
            result = _hypot2(result, a[i] - b[i])
        if not math.isfinite(result):
            invalid("VECTOR_OVERFLOW")
        return result
    similarity = 0.0
    for i in range(len(a)):
        similarity += a[i] * b[i]
    if not math.isfinite(similarity):
        invalid("VECTOR_OVERFLOW")
    return 1.0 - max(-1.0, min(1.0, similarity))


def _compare_match(left: tuple[str, Any, float, int], right: tuple[str, Any, float, int]) -> int:
    """对应 ``left.distance - right.distance || (id 按 JS UTF-16 比较) || (sourceIndex 差)``。

    前提（RV-B03-1）：JS 比较器在距离差为 NaN 时 ``NaN || …`` 会落到 id 比较，而 Python 的
    ``diff != 0.0`` 对 NaN 会走 ±1 分支——该分歧不可达：进入 matches 的 distance 都已保证有限
    （L2 在 ``:111-112``、COSINE 的 similarity 在 ``:117-118`` 经 ``VECTOR_OVERFLOW`` 拒绝非有限值，
    clamp 后结果仍有限）。
    """
    diff = left[2] - right[2]
    if diff != 0.0:
        return -1 if diff < 0.0 else 1
    units_left = utf16_units(left[0])
    units_right = utf16_units(right[0])
    if units_left < units_right:
        return -1
    if units_left > units_right:
        return 1
    if left[3] < right[3]:
        return -1
    if left[3] > right[3]:
        return 1
    return 0


class VectorQueryElement:
    """有限内存 Top-K 向量检索；可信同步 Scope 过滤，预算一次性快照并检查源长度未变。"""

    def search(
        self,
        source: list[VectorCandidate[T]],
        query: list[float],
        in_scope: Callable[[T], bool],
        options: VectorQueryOptions,
    ) -> VectorQueryResult[T]:
        if (
            not is_type_instance(source, list)
            or not callable(in_scope)
            or is_async_function(in_scope)
            or not is_object_like(options)
        ):
            invalid("VECTOR_INPUT")

        # 配额在任何业务 Scope 调用之前一次性快照并校验。
        top_k = get_prop(options, "topK")
        max_visited = get_prop(options, "maxVisited")
        dimension = get_prop(options, "dimension")
        metric = get_prop(options, "metric")
        if (
            not is_budget(top_k)
            or not is_budget(max_visited)
            or not is_safe_integer(dimension)
            or dimension <= 0
            or (metric != "COSINE" and metric != "L2")
        ):
            invalid("VECTOR_INPUT")

        typed_source: list[Any] = source
        input_length = len(typed_source)

        def check_source() -> None:
            if len(typed_source) != input_length:
                invalid("VECTOR_SOURCE_CHANGED")

        query_snapshot = _snapshot(query, dimension, metric)
        check_source()

        # 内部携带 sourceIndex 用于同距离同 id 次序 tie-break，返回前投影为纯 VectorMatch dict。
        matches: list[tuple[str, Any, float, int]] = []
        visited = 0

        def finish(complete: bool, reason: Literal["VISIT_LIMIT", "RESULT_LIMIT"] | None = None) -> VectorQueryResult[T]:
            selected: list[VectorMatch[T]] = [
                {"id": m_id, "item": m_item, "distance": d} for m_id, m_item, d, _idx in matches
            ]
            if reason is None:
                return {"matches": selected, "visited": visited, "complete": complete, "truncated": False}
            return {
                "matches": selected, "visited": visited, "complete": complete,
                "truncated": True, "truncationReason": reason,
            }

        if input_length == 0:
            return finish(True)
        if top_k == 0:
            return finish(False, "RESULT_LIMIT")

        for i in range(input_length):
            if visited >= max_visited:
                return finish(False, "VISIT_LIMIT")
            candidate = array_at(typed_source, i)
            if not is_object_like(candidate):
                invalid("VECTOR_CANDIDATE")
            visited += 1
            item = get_prop(candidate, "item")
            decision: Any = in_scope(item)
            if not is_type_instance(decision, bool):
                dispose_unawaited(decision)
                invalid("SCOPE_RESULT")
            check_source()
            if not decision:
                continue
            cand_id = get_prop(candidate, "id")
            if not is_type_instance(cand_id, str) or len(cand_id) == 0:
                invalid("VECTOR_ID")
            candidate_snapshot = _snapshot(get_prop(candidate, "vector"), dimension, metric)
            check_source()
            metric_distance = _distance(query_snapshot, candidate_snapshot, metric)
            matches.append((cand_id, item, metric_distance, i))
            matches.sort(key=cmp_to_key(_compare_match))
            if len(matches) > top_k:
                matches.pop()
        return finish(True)
