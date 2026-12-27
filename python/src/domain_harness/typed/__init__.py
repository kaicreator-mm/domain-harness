"""M02 类型化决策：单次有界非对话推理元素（移植 ``standard-typed-decision.ts``）。

公开面恰为 API.tsv 的 5 项声明（``TypedDecisionElement`` 运行值 + 4 个类型）；
其余名字是后续模块与测试依赖的内部接缝，不属于根导出。
"""
from ._element import (
    TYPED_DECISION_ADAPTER_INVALID,
    TYPED_DECISION_CANCELLED,
    TYPED_DECISION_CONTROL_REQUIRED,
    TYPED_DECISION_INFERENCE_FAILED,
    TYPED_DECISION_INVALID_RESULT,
    TYPED_DECISION_REQUEST_INVALID,
    TYPED_DECISION_STALE,
    TYPED_DECISION_TIMEOUT,
    TypedDecisionAdapterInvalidError,
    TypedDecisionElement,
)
from ._types import (
    DecisionHost,
    TypedDecisionAbstain,
    TypedDecisionAdapter,
    TypedDecisionCandidate,
    TypedDecisionChoice,
    TypedDecisionLimits,
    TypedDecisionProjection,
    TypedDecisionRecord,
    TypedDecisionRequest,
    TypedDecisionResult,
    TypedDecisionSignal,
)

__all__ = [
    "TypedDecisionAdapter",
    "TypedDecisionElement",
    "TypedDecisionProjection",
    "TypedDecisionRequest",
    "TypedDecisionResult",
]
