"""DomainHarness Python 证据与决策模块（I01）。

移植固定 TS 基线 ``7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`` 的：

- ``packages/domain-harness/src/standard-evidence.ts``（``resolve_evidence``、``invalidate_evidence`` 及 8 个相关类型）
- ``packages/domain-harness/src/standard-decision.ts``（``select_next_decision`` 及 3 个相关类型）
- ``packages/domain-harness/src/standard-candidates.ts``（``prepare_candidates`` 及 5 个相关类型）
- ``packages/domain-harness/src/semantic-data.ts``（私有语义数据基础，Python 等价物供后续模块导入）
- ``packages/domain-harness/src/interaction-protocol.ts`` 的类型声明子集（``InteractionCandidate``、``InteractionField``）

共 21 项 API.tsv（``task == "I01"``）声明：运行值 4（函数）/ 类型 17。
根包 ``domain_harness`` 的公共汇总导出属于 G01，本包只通过 ``domain_harness.decision`` 导出，
不修改根 ``__init__.py`` 与 ``pyproject.toml``。

四个函数都是同步纯计算：对域级非法输入不抛异常，而是返回独立失败通道的失败对象
（``{complete: false, reason}`` 或 ``{status: "failed", complete: false, reason}``，不属于工作流
六态）；返回结构中的可选字段（``key``、``reason``、``value``、``scope``、``recommended``、
``validity``）缺失时不带键。仅 TS 引擎的结构性误用（读取 ``undefined``/``null`` 属性、调用非
函数等）会按 V8 文案抛 ``TypeError``，与 TS 参照的 throw 观察逐字段一致。

非根导出的内部接缝（供 I02/W02 等后续模块按「依赖指向已完成前置」的方向导入）：

- ``dense`` / ``valid_limit`` / ``opaque_id`` / ``dependency_order``（``_semantic``，TS ``semantic-data.ts`` 等价物）
- ``InteractionCandidate`` / ``InteractionField`` 类型与比较行/预填等伴生类型（``_protocol``）

以上名字以包属性形式可导入但不进入 ``__all__``。``make_prompt`` / ``read_response`` /
``response_data`` 属于 I02 的语义，本任务不提供实现。
"""
from domain_harness.decision._candidates import (
    CandidateAssessment,
    CandidateEntry,
    CandidateFailureCode,
    CandidateIssue,
    CandidatePreparation,
    CandidateProjection,
    CandidateSource,
    CandidatesPolicy,
    IncompleteReason,
    prepare_candidates,
)
from domain_harness.decision._decision import (
    DecisionCondition,
    DecisionDescription,
    DecisionDisposition,
    DecisionRow,
    DecisionRowReason,
    DecisionSelection,
    EvaluationLimits,
    select_next_decision,
)
from domain_harness.decision._evidence import (
    EvidenceAcceptedOrigin,
    EvidenceContext,
    EvidenceDependency,
    EvidenceFailure,
    EvidenceFailureReason,
    EvidenceInvalidation,
    EvidenceItem,
    EvidenceItemReason,
    EvidenceItemStatus,
    EvidenceObservation,
    EvidenceOrigin,
    EvidencePolicy,
    EvidenceRequirement,
    EvidenceResolution,
    EvidenceSource,
    EvidenceState,
    EvidenceValidity,
    invalidate_evidence,
    resolve_evidence,
)
from domain_harness.decision._protocol import (
    InteractionAction,
    InteractionCandidate,
    InteractionComparisonRow,
    InteractionField,
    InteractionFieldKind,
    InteractionPrefill,
    InteractionValue,
)
from domain_harness.decision._semantic import dependency_order, dense, opaque_id, valid_limit

__all__ = [
    "CandidateAssessment",
    "CandidateEntry",
    "CandidatePreparation",
    "CandidateProjection",
    "CandidateSource",
    "DecisionCondition",
    "DecisionDescription",
    "DecisionSelection",
    "EvidenceContext",
    "EvidenceDependency",
    "EvidenceInvalidation",
    "EvidenceObservation",
    "EvidenceOrigin",
    "EvidenceRequirement",
    "EvidenceResolution",
    "InteractionCandidate",
    "InteractionField",
    "invalidate_evidence",
    "prepare_candidates",
    "resolve_evidence",
    "select_next_decision",
]
