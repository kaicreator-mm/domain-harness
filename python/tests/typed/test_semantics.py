"""M02 语义/行为测试：按族覆盖 L3 验证入口每一项，每个关键断言都能识别一个错误实现。

变异自证（文件末尾）：9 个刻意做错的子类逐个跑同场景，断言正确实现满足冻结期望、
变异实现的观察必然偏离——即对应测试族能识别该错误实现。
"""
from __future__ import annotations

import asyncio
import re
from typing import Any, Callable

import pytest
from domain_harness.base import UNDEFINED, is_finite
from domain_harness.base._sentinel import is_undefined

from domain_harness.typed import (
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

UUID_V4 = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")

REQUEST: dict[str, Any] = {
    "decisionId": "preview", "revision": "v1", "goal": "preview",
    "factsRef": "facts-v1", "planRef": "plan-v1", "assetRefs": ["asset-v1"],
    "context": {"stock": 3},
    "candidates": [{"id": "read", "definition": "read only"}, {"id": "ask", "definition": "clarify"}],
}
LIMITS = {"requestBytes": 4096, "responseBytes": 1024, "timeoutMs": 2147483647}
CTRL = "WORKFLOW_CONTROL_REQUIRED"
SCOPE_CLOSED = "WORKFLOW_SCOPE_CLOSED"


class HostSignal:
    """W02 ``SessionAbortSignal`` 的确定性最小实现（``aborted`` + 一次性监听 + ``reason``）。"""

    def __init__(self) -> None:
        self._aborted = False
        self.reason: Any = None
        self._listeners: list[tuple[Any, bool]] = []

    @property
    def listener_count(self) -> int:
        return len(self._listeners)

    @property
    def aborted(self) -> bool:
        return self._aborted

    def add_event_listener(self, event: str, listener: Any, *, once: bool = False) -> None:
        self._listeners.append((listener, bool(once)))

    def remove_event_listener(self, event: str, listener: Any) -> None:
        self._listeners = [(cb, flag) for cb, flag in self._listeners if cb is not listener]

    def _fire(self, reason: Any = None) -> None:
        if self._aborted:
            return
        self._aborted = True
        self.reason = reason
        for listener, once in list(self._listeners):
            if once:
                self.remove_event_listener("abort", listener)
            listener()


class Host:
    """确定性假宿主：三成员 + ``apply_action`` 动作映射钩子，记录与计数全部留痕。"""

    def __init__(self, *, admit_decision: bool = True, refuse_outcome: bool = False,
                 abort_before: bool = False) -> None:
        self.signal = HostSignal()
        if abort_before:
            self.signal._fire()
        self.records: list[dict[str, Any]] = []
        self.occurrence_refs: list[str] = []
        self.counts = {"infer": 0, "current": 0, "recordDecision": 0, "invokeOutcome": 0, "applyAction": 0}
        self._admit = admit_decision
        self._refuse = refuse_outcome

    def record_decision(self, record: dict[str, Any]) -> dict[str, Any]:
        self.counts["recordDecision"] += 1
        payload = dict(record)
        ref = payload.get("occurrenceRef")
        if isinstance(ref, str):
            self.occurrence_refs.append(ref)
        if isinstance(ref, str) and UUID_V4.match(ref):
            payload["occurrenceRef"] = "<uuid-v4>"
        self.records.append(payload)
        if not self._admit:
            return {"status": "FAILED", "reason": {"code": CTRL, "message": CTRL}}
        return {"status": "COMPLETE", "value": self.counts["recordDecision"]}

    async def invoke_outcome(self, action: Any) -> dict[str, Any]:
        self.counts["invokeOutcome"] += 1
        if self._refuse:
            return {"status": "FAILED", "reason": {"code": SCOPE_CLOSED, "message": SCOPE_CLOSED}}
        return await action()

    def apply_action(self, candidate_id: Any) -> dict[str, Any]:
        self.counts["applyAction"] += 1
        return {"action": "map-effect", "candidateId": candidate_id}


class Adapter:
    """属性合同适配器；``infer`` 行为由调用方给定，缺省为立即弃权。"""

    def __init__(self, infer: Callable[[Any, Any], Any] | None = None, *, id: str = "adapter-1",  # noqa: A002
                 revision: str = "r7", limits: dict[str, int] | None = None,
                 score_semantics: Any = "__absent__", omit_infer: bool = False) -> None:
        self.id = id
        self.revision = revision
        self.limits = dict(LIMITS if limits is None else limits)
        if score_semantics != "__absent__":
            self.scoreSemantics = score_semantics
        if omit_infer:
            return
        if infer is None:
            infer = lambda projection, signal: {"kind": "abstain"}  # noqa: E731
        self.infer = infer


async def _wait_aborted(signal: Any) -> None:
    if signal.aborted:
        return
    woken = asyncio.Event()
    signal.add_event_listener("abort", woken.set, once=True)
    if signal.aborted:
        woken.set()
    await woken.wait()


def resolve_choice(candidate_id: str = "read", extra: dict[str, Any] | None = None) -> Callable[[Any, Any], Any]:
    value: dict[str, Any] = {"kind": "choice", "candidateId": candidate_id}
    if extra:
        value.update(extra)
    return lambda projection, signal: value


def run_with_adapter(element_cls: Any, host: Host, adapter: Adapter,
                     request: Any = REQUEST, current: Callable[[], Any] | None = None) -> dict[str, Any]:
    inner = (lambda: True) if current is None else current  # noqa: E731

    def counting_current() -> Any:
        host.counts["current"] += 1
        return inner()

    # infer 计数须在元素构造（冻结 infer 绑定）之前包进适配器。
    raw_infer = adapter.infer

    def counting_infer(projection: Any, signal: Any) -> Any:
        host.counts["infer"] += 1
        return raw_infer(projection, signal)

    adapter.infer = counting_infer
    element = element_cls(adapter)
    try:
        outcome = asyncio.run(element.decide(host, request, counting_current))
    finally:
        adapter.infer = raw_infer
    return {"outcome": outcome, "counts": host.counts, "records": host.records}


def _stop(status: str, code: str) -> dict[str, Any]:
    return {"status": status, "reason": {"code": code, "message": code}}


# ---------------------------------------------------------------- valid 族

def test_valid_choice_without_score() -> None:
    host = Host()
    result = run_with_adapter(TypedDecisionElement, host, Adapter(resolve_choice()))
    assert result["outcome"] == {"status": "COMPLETE", "value": {"kind": "choice", "candidateId": "read"}}
    assert result["counts"] == {"infer": 1, "current": 3, "recordDecision": 2, "invokeOutcome": 1, "applyAction": 0}
    assert len(result["records"]) == 2
    assert result["records"][0]["phase"] == "selected"
    assert result["records"][1]["phase"] == "verification"
    assert result["records"][1]["selected"] == "read"


def test_valid_choice_with_score_and_semantics() -> None:
    host = Host()
    adapter = Adapter(resolve_choice("read", {"score": 2.5}), score_semantics="utility-v1")
    result = run_with_adapter(TypedDecisionElement, host, adapter)
    assert result["outcome"] == {"status": "COMPLETE",
                                 "value": {"kind": "choice", "candidateId": "read", "score": 2.5}}


def test_valid_abstain() -> None:
    host = Host()
    result = run_with_adapter(TypedDecisionElement, host, Adapter())
    assert result["outcome"] == {"status": "COMPLETE", "value": {"kind": "abstain"}}
    assert result["records"][1]["selected"] == "abstain"
    assert result["records"][1]["reason"] == "typed-result-contract-valid"
    assert result["records"][1]["outcomeStatus"] == "COMPLETE"


def test_declared_semantics_negative_finite_score_is_complete() -> None:
    host = Host()
    adapter = Adapter(resolve_choice("read", {"score": -2.5}), score_semantics="utility-v1")
    result = run_with_adapter(TypedDecisionElement, host, adapter)
    assert result["outcome"] == {"status": "COMPLETE",
                                 "value": {"kind": "choice", "candidateId": "read", "score": -2.5}}


def test_declared_semantics_zero_score_is_complete() -> None:
    host = Host()
    adapter = Adapter(resolve_choice("read", {"score": 0}), score_semantics="utility-v1")
    result = run_with_adapter(TypedDecisionElement, host, adapter)
    assert result["outcome"]["status"] == "COMPLETE"


def test_id_boundary_and_whitespace_are_validated_not_rewritten() -> None:
    host = Host()
    adapter = Adapter()
    request = {**REQUEST, "decisionId": "x" * 1024}
    result = run_with_adapter(TypedDecisionElement, host, adapter, request)
    assert result["outcome"]["status"] == "COMPLETE"

    seen: list[Any] = []
    host2 = Host()
    adapter2 = Adapter()

    raw_infer = adapter2.infer

    def capture(projection: Any, signal: Any) -> Any:
        seen.append(projection)
        return raw_infer(projection, signal)

    adapter2.infer = capture
    request2 = {**REQUEST, "decisionId": "  preview  "}
    result2 = run_with_adapter(TypedDecisionElement, host2, adapter2, request2)
    assert result2["outcome"]["status"] == "COMPLETE"
    assert seen[0]["decisionId"] == "  preview  "  # id() 只校验不回写
    assert host2.records[0]["rule"] == "  preview  "


def test_context_null_is_accepted() -> None:
    host = Host()
    adapter = Adapter()
    result = run_with_adapter(TypedDecisionElement, host, adapter, {**REQUEST, "context": None})
    assert result["outcome"]["status"] == "COMPLETE"


def test_constructor_accepts_safe_integer_limit_boundary() -> None:
    host = Host()
    adapter = Adapter(limits={"requestBytes": 2**53 - 1, "responseBytes": 2**53 - 1, "timeoutMs": 2147483647})
    result = run_with_adapter(TypedDecisionElement, host, adapter)
    assert result["outcome"]["status"] == "COMPLETE"


def test_projection_isolation() -> None:
    seen: list[Any] = []
    host = Host()
    adapter = Adapter()

    raw_infer = adapter.infer

    def capture(projection: Any, signal: Any) -> Any:
        seen.append(projection)
        return raw_infer(projection, signal)

    adapter.infer = capture
    outcome = asyncio.run(TypedDecisionElement(adapter).decide(host, REQUEST, lambda: True))
    assert outcome["status"] == "COMPLETE"
    projection = seen[0]
    assert set(projection) == {"decisionId", "goal", "context", "candidates"}
    assert projection["candidates"] == [{"id": "read", "definition": "read only"},
                                        {"id": "ask", "definition": "clarify"}]
    for leaked in ("revision", "factsRef", "planRef", "assetRefs"):
        assert leaked not in projection


# ---------------------------------------------------------------- unknown 族

def test_unknown_candidate_is_unknown_without_actions() -> None:
    host = Host()
    adapter = Adapter(resolve_choice("foreign"))
    result = run_with_adapter(TypedDecisionElement, host, adapter)
    assert result["outcome"] == _stop("UNKNOWN", TYPED_DECISION_INVALID_RESULT)
    assert result["counts"]["infer"] == 1
    assert result["counts"]["applyAction"] == 0
    assert result["records"][1]["selected"] == "adapter-1"
    assert result["records"][1]["reason"] == TYPED_DECISION_INVALID_RESULT
    assert result["records"][1]["outcomeStatus"] == "UNKNOWN"


def test_score_without_semantics_is_unknown() -> None:
    host = Host()
    adapter = Adapter(resolve_choice("read", {"score": 1}))
    result = run_with_adapter(TypedDecisionElement, host, adapter)
    assert result["outcome"] == _stop("UNKNOWN", TYPED_DECISION_INVALID_RESULT)


@pytest.mark.parametrize("score", [float("nan"), float("inf"), float("-inf")],
                         ids=["nan", "inf", "-inf"])
def test_nonfinite_score_is_inference_failed_not_unknown(score: float) -> None:
    """CTRL-ERR-8：非有限分值在响应快照层被拒，catch 归 INFERENCE_FAILED，不是 UNKNOWN。"""
    host = Host()
    adapter = Adapter(resolve_choice("read", {"score": score}), score_semantics="utility-v1")
    result = run_with_adapter(TypedDecisionElement, host, adapter)
    assert result["outcome"] == _stop("FAILED", TYPED_DECISION_INFERENCE_FAILED)


def test_boolean_score_is_unknown() -> None:
    host = Host()
    adapter = Adapter(resolve_choice("read", {"score": True}), score_semantics="utility-v1")
    result = run_with_adapter(TypedDecisionElement, host, adapter)
    assert result["outcome"] == _stop("UNKNOWN", TYPED_DECISION_INVALID_RESULT)


@pytest.mark.parametrize("raw", [
    {"kind": "abstain", "why": "busy"},
    {"kind": "choice", "candidateId": "read", "score": 1, "extra": "x"},
    {"kind": "choice"},
    {"kind": "maybe"},
], ids=["abstain-extra-key", "choice-extra-key", "choice-missing-candidate-id", "bogus-kind"])
def test_malformed_results_are_unknown(raw: dict[str, Any]) -> None:
    host = Host()
    adapter = Adapter(lambda projection, signal: raw)
    result = run_with_adapter(TypedDecisionElement, host, adapter)
    assert result["outcome"] == _stop("UNKNOWN", TYPED_DECISION_INVALID_RESULT)


@pytest.mark.parametrize("label", ["null", "undefined", "cyclic", "response-overflow"])
def test_unrepresentable_results_are_inference_failed(label: str) -> None:
    host = Host()

    def infer(projection: Any, signal: Any) -> Any:
        if label == "null":
            return None
        if label == "undefined":
            return UNDEFINED
        if label == "cyclic":
            cyclic: dict[str, Any] = {}
            cyclic["self"] = cyclic
            return cyclic
        return "x" * 64  # 响应超 responseBytes=16

    adapter = Adapter(infer, limits={"requestBytes": 4096, "responseBytes": 16, "timeoutMs": 2147483647})
    result = run_with_adapter(TypedDecisionElement, host, adapter)
    assert result["outcome"] == _stop("FAILED", TYPED_DECISION_INFERENCE_FAILED), label


# ---------------------------------------------------------------- adapter 族（构造期）

@pytest.mark.parametrize("label, mutate", [
    ("blank-id", lambda a: setattr(a, "id", "  ")),
    ("id-over-1024", lambda a: setattr(a, "id", "x" * 1025)),
    ("infer-missing", lambda a: delattr(a, "infer")),
    ("infer-not-callable", lambda a: setattr(a, "infer", 42)),
    ("zero-limit", lambda a: a.limits.update({"requestBytes": 0})),
    ("non-integer-limit", lambda a: a.limits.update({"requestBytes": 1.5})),
    ("timeout-above-int32-max", lambda a: a.limits.update({"timeoutMs": 2147483648})),
    ("blank-score-semantics", lambda a: setattr(a, "scoreSemantics", "  ")),
], ids=["blank-id", "id-over-1024", "infer-missing", "infer-not-callable",
        "zero-limit", "non-integer-limit", "timeout-above-int32-max", "blank-score-semantics"])
def test_constructor_rejects_invalid_adapters(label: str, mutate: Callable[[Adapter], None]) -> None:
    adapter = Adapter()
    mutate(adapter)
    with pytest.raises(TypedDecisionAdapterInvalidError) as excinfo:
        TypedDecisionElement(adapter)
    error = excinfo.value
    assert error.name == "Error"
    assert error.code == "TYPED_DECISION_ADAPTER_INVALID"
    assert str(error) == "TYPED_DECISION_ADAPTER_INVALID"
    assert vars(error) == {}  # TS 普通 Error 无自有可枚举属性（err.fields == []）


def test_frozen_adapter_copy_and_bound_infer() -> None:
    calls: list[Any] = []
    host = Host()

    class Owner:
        def infer(self, projection: Any, signal: Any) -> Any:
            calls.append("bound")
            return {"kind": "abstain"}

    owner = Owner()
    adapter = Adapter(owner.infer)
    outcome = asyncio.run(TypedDecisionElement(adapter).decide(host, REQUEST, lambda: True))
    assert outcome["status"] == "COMPLETE"
    assert calls == ["bound"]  # infer 以绑定方法保存


# ---------------------------------------------------------------- adapter 族（current/取消/超时）

def test_stale_initial_is_unknown_with_zero_calls() -> None:
    host = Host()
    adapter = Adapter(resolve_choice())
    result = run_with_adapter(TypedDecisionElement, host, adapter, current=lambda: False)
    assert result["outcome"] == _stop("UNKNOWN", TYPED_DECISION_STALE)
    assert result["counts"]["infer"] == 0
    assert result["counts"]["current"] == 1
    assert len(result["records"]) == 0


def test_stale_at_control_is_unknown_before_selected_record() -> None:
    calls = {"n": 0}

    def current() -> bool:
        calls["n"] += 1
        return calls["n"] == 1

    host = Host()
    adapter = Adapter(resolve_choice())
    result = run_with_adapter(TypedDecisionElement, host, adapter, current=current)
    assert result["outcome"] == _stop("UNKNOWN", TYPED_DECISION_STALE)
    assert result["counts"]["infer"] == 0
    assert result["counts"]["recordDecision"] == 0
    assert result["counts"]["invokeOutcome"] == 1


def test_stale_after_inference_keeps_selected_record_and_verification_failure() -> None:
    calls = {"n": 0}

    def current() -> bool:
        calls["n"] += 1
        return calls["n"] <= 2

    host = Host()
    adapter = Adapter(resolve_choice())
    result = run_with_adapter(TypedDecisionElement, host, adapter, current=current)
    assert result["outcome"] == _stop("UNKNOWN", TYPED_DECISION_STALE)
    assert result["counts"] == {"infer": 1, "current": 3, "recordDecision": 2, "invokeOutcome": 1, "applyAction": 0}
    assert result["records"][1]["selected"] == "adapter-1"
    assert result["records"][1]["reason"] == TYPED_DECISION_STALE
    assert result["records"][1]["outcomeStatus"] == "UNKNOWN"


def test_current_throwing_is_stale() -> None:
    def current() -> bool:
        raise RuntimeError("PRIVATE")

    host = Host()
    adapter = Adapter(resolve_choice())
    result = run_with_adapter(TypedDecisionElement, host, adapter, current=current)
    assert result["outcome"] == _stop("UNKNOWN", TYPED_DECISION_STALE)
    assert result["counts"]["current"] == 1


def test_current_returning_non_strict_true_is_stale() -> None:
    host = Host()
    adapter = Adapter(resolve_choice())
    result = run_with_adapter(TypedDecisionElement, host, adapter, current=lambda: 1)
    assert result["outcome"] == _stop("UNKNOWN", TYPED_DECISION_STALE)


def test_root_cancelled_before_call_is_failed_with_zero_calls() -> None:
    host = Host(abort_before=True)
    adapter = Adapter(resolve_choice())
    result = run_with_adapter(TypedDecisionElement, host, adapter)
    assert result["outcome"] == _stop("FAILED", TYPED_DECISION_CANCELLED)
    assert result["counts"] == {"infer": 0, "current": 0, "recordDecision": 0, "invokeOutcome": 0, "applyAction": 0}


def _run_cancel_during_inference(then: str) -> dict[str, Any]:
    host = Host()

    class Owner:
        def infer(self, projection: Any, signal: Any) -> Any:
            async def _wait() -> Any:
                host.signal._fire()
                await _wait_aborted(signal)
                if then == "throw":
                    raise RuntimeError("cancelled-mid")
                return {"kind": "choice", "candidateId": "read"}

            return _wait()

    owner = Owner()
    return run_with_adapter(TypedDecisionElement, host, Adapter(owner.infer))


def test_root_cancel_during_inference_is_cancelled() -> None:
    result = _run_cancel_during_inference("resolve")
    assert result["outcome"] == _stop("FAILED", TYPED_DECISION_CANCELLED)
    assert result["counts"]["infer"] == 1
    assert result["records"][1]["reason"] == TYPED_DECISION_CANCELLED
    assert result["records"][1]["outcomeStatus"] == "FAILED"


def test_infer_throwing_while_cancelled_prefers_cancel_code() -> None:
    result = _run_cancel_during_inference("throw")
    assert result["outcome"] == _stop("FAILED", TYPED_DECISION_CANCELLED)


def _run_timeout(then: str, *, ignore_signal: bool = False) -> dict[str, Any]:
    host = Host()

    def infer(projection: Any, signal: Any) -> Any:
        if ignore_signal:
            return asyncio.sleep(0.15)  # 无视取消信号、自行收敛后晚到

        async def _wait() -> Any:
            await _wait_aborted(signal)
            if then == "throw":
                raise RuntimeError("late")
            return {"kind": "abstain"}

        return _wait()

    adapter = Adapter(infer, limits={"requestBytes": 4096, "responseBytes": 1024, "timeoutMs": 30})
    return run_with_adapter(TypedDecisionElement, host, adapter)


def test_timeout_is_failed_timeout() -> None:
    result = _run_timeout("resolve")
    assert result["outcome"] == _stop("FAILED", TYPED_DECISION_TIMEOUT)
    assert result["counts"]["infer"] == 1
    assert result["records"][1]["reason"] == TYPED_DECISION_TIMEOUT
    assert result["records"][1]["outcomeStatus"] == "FAILED"


def test_timeout_with_signal_ignoring_adapter_still_settles_as_timeout() -> None:
    """适配器晚到（无视取消信号、自行收敛返回值）：仍按超时处置，晚到值被丢弃。"""
    result = _run_timeout("resolve", ignore_signal=True)
    assert result["outcome"] == _stop("FAILED", TYPED_DECISION_TIMEOUT)


def test_infer_throwing_after_timeout_prefers_timeout_code() -> None:
    result = _run_timeout("throw")
    assert result["outcome"] == _stop("FAILED", TYPED_DECISION_TIMEOUT)


def test_control_required_writes_only_one_record_and_zero_infer() -> None:
    host = Host(admit_decision=False)
    adapter = Adapter(resolve_choice())
    result = run_with_adapter(TypedDecisionElement, host, adapter)
    assert result["outcome"] == _stop("FAILED", TYPED_DECISION_CONTROL_REQUIRED)
    assert result["counts"]["recordDecision"] == 1
    assert result["counts"]["infer"] == 0
    assert len(result["records"]) == 1


def test_root_refusal_propagates_host_failure_verbatim() -> None:
    host = Host(refuse_outcome=True)
    adapter = Adapter(resolve_choice())
    result = run_with_adapter(TypedDecisionElement, host, adapter)
    assert result["outcome"] == _stop("FAILED", SCOPE_CLOSED)
    assert result["counts"]["invokeOutcome"] == 1
    assert result["counts"]["infer"] == 0
    assert len(result["records"]) == 0


# ---------------------------------------------------------------- request 族

@pytest.mark.parametrize("label, request_payload", [
    ("decision-id-blank", {**REQUEST, "decisionId": "   "}),
    ("decision-id-over-1024", {**REQUEST, "decisionId": "x" * 1025}),
    ("revision-blank", {**REQUEST, "revision": ""}),
    ("goal-not-string", {**REQUEST, "goal": 42}),
    ("facts-ref-blank", {**REQUEST, "factsRef": "  "}),
    ("plan-ref-blank", {**REQUEST, "planRef": "  "}),
    ("asset-refs-not-array", {**REQUEST, "assetRefs": "asset-v1"}),
    ("asset-refs-item-invalid", {**REQUEST, "assetRefs": ["  "]}),
    ("candidates-not-array", {**REQUEST, "candidates": {"id": "read", "definition": "d"}}),
    ("candidates-empty", {**REQUEST, "candidates": []}),
    ("candidates-item-null", {**REQUEST, "candidates": [None]}),
    ("candidate-id-blank", {**REQUEST, "candidates": [{"id": "  ", "definition": "d"}]}),
    ("candidate-definition-missing", {**REQUEST, "candidates": [{"id": "read"}]}),
    ("duplicate-candidate-ids", {**REQUEST, "candidates": [{"id": "read", "definition": "a"},
                                                           {"id": "read", "definition": "b"}]}),
], ids=["decision-id-blank", "decision-id-over-1024", "revision-blank", "goal-not-string",
        "facts-ref-blank", "plan-ref-blank", "asset-refs-not-array", "asset-refs-item-invalid",
        "candidates-not-array", "candidates-empty", "candidates-item-null", "candidate-id-blank",
        "candidate-definition-missing", "duplicate-candidate-ids"])
def test_request_validation_branches_are_request_invalid(label: str,
                                                         request_payload: dict[str, Any]) -> None:
    host = Host()
    adapter = Adapter()
    result = run_with_adapter(TypedDecisionElement, host, adapter, request_payload)
    assert result["outcome"] == _stop("FAILED", TYPED_DECISION_REQUEST_INVALID)
    assert result["counts"] == {"infer": 0, "current": 1, "recordDecision": 0, "invokeOutcome": 0, "applyAction": 0}
    assert len(result["records"]) == 0


def test_request_snapshot_overflow_is_request_invalid() -> None:
    host = Host()
    adapter = Adapter(limits={"requestBytes": 64, "responseBytes": 1024, "timeoutMs": 2147483647})
    result = run_with_adapter(TypedDecisionElement, host, adapter,
                              {**REQUEST, "context": {"stock": "x" * 100}})
    assert result["outcome"] == _stop("FAILED", TYPED_DECISION_REQUEST_INVALID)


def test_record_sequence_shape_is_identical_except_occurrence() -> None:
    host = Host()
    adapter = Adapter(resolve_choice())
    result = run_with_adapter(TypedDecisionElement, host, adapter)
    selected, verification = result["records"]
    assert list(selected) == ["rule", "version", "applicability", "strategy", "strategyVersion",
                              "factsRef", "guardRef", "occurrenceRef", "selected", "reason", "phase"]
    assert list(verification) == ["rule", "version", "applicability", "strategy", "strategyVersion",
                                  "factsRef", "guardRef", "occurrenceRef", "phase", "verification",
                                  "selected", "reason", "outcomeStatus"]
    raw_selected, raw_verification = host.occurrence_refs
    assert raw_selected == raw_verification  # 同一次裁决的两条记录共享同一 occurrenceRef
    assert UUID_V4.match(raw_selected) and UUID_V4.match(raw_verification)
    for key in ("rule", "version", "applicability", "strategy", "strategyVersion", "factsRef", "guardRef"):
        assert selected[key] == verification[key]
    assert selected == {"rule": "preview", "version": "v1", "applicability": "eligible",
                        "strategy": "adapter-1", "strategyVersion": "r7", "factsRef": "facts-v1",
                        "guardRef": "plan-v1", "occurrenceRef": selected["occurrenceRef"],
                        "selected": "adapter-1", "reason": "typed-inference-admitted", "phase": "selected"}


def test_no_token_ledger_and_no_extra_host_surface() -> None:
    """元素只触碰三成员 + 不调用任何计费/用量接口：宿主侧除五类回调计数外零增量。"""
    host = Host()
    adapter = Adapter(resolve_choice())
    result = run_with_adapter(TypedDecisionElement, host, adapter)
    assert set(host.counts) == {"infer", "current", "recordDecision", "invokeOutcome", "applyAction"}
    assert host.counts["applyAction"] == 0
    assert result["outcome"]["status"] == "COMPLETE"


# ---------------------------------------------------------------- id 边界（RV-M02-1）

EMOJI = "\U0001F642"  # U+1F642：UTF-16 占 2 个码元


@pytest.mark.parametrize("label, mutate, expect_valid", [
    ("adapter-id-512-emoji", lambda a: setattr(a, "id", EMOJI * 512), True),      # UTF-16 1024
    ("adapter-id-513-emoji", lambda a: setattr(a, "id", EMOJI * 513), False),     # UTF-16 1026
    ("adapter-id-bom-only", lambda a: setattr(a, "id", "\uFEFF"), False),         # ECMAScript trim 后为空
    ("adapter-id-bom-wrapped", lambda a: setattr(a, "id", "\uFEFFa\uFEFF"), True),  # trim 后 'a'
    ("adapter-id-nel-only", lambda a: setattr(a, "id", "\u0085"), True),          # ECMAScript trim 不去 NEL
    ("adapter-id-file-separator-only", lambda a: setattr(a, "id", "\u001C"), True),
    ("adapter-revision-trailing-1024", lambda a: setattr(a, "revision", "a" + " " * 1023), True),
    ("adapter-revision-trailing-1025", lambda a: setattr(a, "revision", "a" + " " * 1024), False),
    ("adapter-score-semantics-bom-only", lambda a: setattr(a, "scoreSemantics", "\uFEFF"), False),
    ("adapter-score-semantics-bom-wrapped", lambda a: setattr(a, "scoreSemantics", "\uFEFFu\uFEFF"), True),
], ids=["id-512-emoji", "id-513-emoji", "id-bom-only", "id-bom-wrapped", "id-nel-only",
        "id-file-sep-only", "revision-trailing-1024", "revision-trailing-1025",
        "semantics-bom-only", "semantics-bom-wrapped"])
def test_constructor_id_boundaries_utf16_original_length_ecma_trim(label: str, mutate: Any,
                                                                   expect_valid: bool) -> None:
    """id()（standard-typed-decision.ts:45）三条件逐项：UTF-16 码元长度量**原串**、ECMAScript trim 集合。"""
    adapter = Adapter()
    mutate(adapter)
    if expect_valid:
        host = Host()
        result = run_with_adapter(TypedDecisionElement, host, adapter)
        assert result["outcome"]["status"] == "COMPLETE"
        assert result["counts"]["applyAction"] == 0
    else:
        with pytest.raises(TypedDecisionAdapterInvalidError):
            TypedDecisionElement(adapter)


@pytest.mark.parametrize("label, request_payload, expect_valid", [
    ("decision-id-512-emoji", {**REQUEST, "decisionId": EMOJI * 512}, True),
    ("decision-id-513-emoji", {**REQUEST, "decisionId": EMOJI * 513}, False),
    ("decision-id-bom-wrapped", {**REQUEST, "decisionId": "\uFEFFpreview\uFEFF"}, True),
    ("decision-id-trailing-1024", {**REQUEST, "decisionId": "a" + " " * 1023}, True),
    ("decision-id-trailing-1025", {**REQUEST, "decisionId": "a" + " " * 1024}, False),
    ("goal-bom-wrapped", {**REQUEST, "goal": "\uFEFFpreview\uFEFF"}, True),
    ("candidate-id-nel-only", {**REQUEST, "candidates": [{"id": "\u0085", "definition": "d"}]}, True),
], ids=["decision-id-512-emoji", "decision-id-513-emoji", "decision-id-bom-wrapped",
        "decision-id-trailing-1024", "decision-id-trailing-1025", "goal-bom-wrapped",
        "candidate-id-nel-only"])
def test_request_id_boundaries_utf16_original_length_ecma_trim(label: str, request_payload: dict[str, Any],
                                                                expect_valid: bool) -> None:
    host = Host()
    infer = resolve_choice("\u0085") if label == "candidate-id-nel-only" else None
    adapter = Adapter(infer) if infer is not None else Adapter()
    result = run_with_adapter(TypedDecisionElement, host, adapter, request_payload)
    if expect_valid:
        assert result["outcome"]["status"] == "COMPLETE"
        if label == "decision-id-bom-wrapped":
            assert host.records[0]["rule"] == "\uFEFFpreview\uFEFF"  # id() 只校验不回写
    else:
        assert result["outcome"] == _stop("FAILED", TYPED_DECISION_REQUEST_INVALID)
        assert result["counts"]["current"] == 1 and result["counts"]["infer"] == 0


class CodePointStripId(TypedDecisionElement):
    """RV-M02-1 变异 A：回到第一轮的错误实现——长度按**码点** ``len()`` 量原串、Python 缺省 ``strip`` 集合。"""

    def _is_id(self, value: Any) -> bool:
        if not isinstance(value, str):
            return False
        return len(value.strip()) > 0 and len(value) <= 1024


class TrimmedLengthId(TypedDecisionElement):
    """RV-M02-1 变异 B：长度量**裁剪后**的串（第一轮若写 ``len(value.strip()) <= 1024`` 即此错）。"""

    def _is_id(self, value: Any) -> bool:
        if not isinstance(value, str):
            return False
        trimmed = value.strip()
        return len(trimmed) > 0 and len(trimmed) <= 1024


def _adapter_with(**fields: Any) -> Adapter:
    adapter = Adapter()
    for key, value in fields.items():
        setattr(adapter, key, value)
    return adapter


def test_mutation_codepoint_strip_id_is_detected() -> None:
    """变异 A 自证：改回码点 len() 量原串 + str.strip 集合即失败。"""
    # 513 个 🙂（UTF-16 1026、码点 513）：正确实现拒，变异按码点放行。
    with pytest.raises(TypedDecisionAdapterInvalidError):
        TypedDecisionElement(_adapter_with(id=EMOJI * 513))
    CodePointStripId(_adapter_with(id=EMOJI * 513))  # 变异不抛

    # NEL-only（Python strip 去掉 NEL 后为空）：正确实现收，变异拒。
    TypedDecisionElement(_adapter_with(id="\u0085"))
    with pytest.raises(TypedDecisionAdapterInvalidError):
        CodePointStripId(_adapter_with(id="\u0085"))

    # 请求侧：decisionId=513 🙂 正确实现 REQUEST_INVALID，变异一路放行到 COMPLETE。
    host = Host()
    real = run_with_adapter(TypedDecisionElement, host, Adapter(),
                            {**REQUEST, "decisionId": EMOJI * 513})
    assert real["outcome"] == _stop("FAILED", TYPED_DECISION_REQUEST_INVALID)
    mutated = run_with_adapter(CodePointStripId, Host(), Adapter(),
                               {**REQUEST, "decisionId": EMOJI * 513})
    assert mutated["outcome"]["status"] == "COMPLETE"


def test_mutation_trimmed_length_id_is_detected() -> None:
    """变异 B 自证：长度量裁剪后串即失败（未裁剪原串上限是 TS 合同）。"""
    # 'a'+1024 空格 revision（原串 1025、裁剪后 1）：正确实现拒，变异按裁剪后长度放行。
    with pytest.raises(TypedDecisionAdapterInvalidError):
        TypedDecisionElement(_adapter_with(revision="a" + " " * 1024))
    TrimmedLengthId(_adapter_with(revision="a" + " " * 1024))  # 变异不抛

    # 请求侧：decisionId='a'+1024 空格 正确实现 REQUEST_INVALID，变异放行到 COMPLETE。
    real = run_with_adapter(TypedDecisionElement, Host(), Adapter(),
                            {**REQUEST, "decisionId": "a" + " " * 1024})
    assert real["outcome"] == _stop("FAILED", TYPED_DECISION_REQUEST_INVALID)
    mutated = run_with_adapter(TrimmedLengthId, Host(), Adapter(),
                               {**REQUEST, "decisionId": "a" + " " * 1024})
    assert mutated["outcome"]["status"] == "COMPLETE"


# ---------------------------------------------------------------- 变异自证（9 个错误实现）

def is_finite_score(score: Any) -> bool:
    return is_finite(score)


class LenientSemantics(TypedDecisionElement):
    """变异一：未声明语义也放行带分结果。"""

    def _classify(self, value: Any, candidates: Any, semantics: str | None) -> dict[str, Any] | None:
        return super()._classify(value, candidates, semantics if not is_undefined(semantics) else "lenient-v1")


class AnyCandidate(TypedDecisionElement):
    """变异二：不再校验 candidateId 在候选集合内。"""

    def _classify(self, value: Any, candidates: Any, semantics: str | None) -> dict[str, Any] | None:
        result = super()._classify(value, candidates, semantics)
        if result is None and isinstance(value, dict) and value.get("kind") == "choice" \
                and set(value) <= {"kind", "candidateId", "score"}:
            if "score" not in value:
                return {"status": "COMPLETE", "value": value}
            if semantics is not None and is_finite_score(value["score"]):
                return {"status": "COMPLETE", "value": value}
        return result


class LooseAbstain(TypedDecisionElement):
    """变异三：abstain 不再要求恰好一个键。"""

    def _classify(self, value: Any, candidates: Any, semantics: str | None) -> dict[str, Any] | None:
        if isinstance(value, dict) and value.get("kind") == "abstain":
            return {"status": "COMPLETE", "value": value}
        return super()._classify(value, candidates, semantics)


class SkipResponseSnapshot(TypedDecisionElement):
    """变异四：跳过响应快照直接裁决 → 非有限分值误判为 UNKNOWN（违反 CTRL-ERR-8）。"""

    def _admit_result(self, raw: Any, r: Any) -> dict[str, Any] | None:
        return self._classify(raw, r["candidates"], self._adapter.scoreSemantics)


class AlwaysFresh(TypedDecisionElement):
    """变异五：不再复查新鲜度。"""

    def _is_fresh(self, current: Callable[[], bool]) -> bool:
        return True


class WrongCatchPriority(TypedDecisionElement):
    """变异六：catch 失败码不再区分取消/超时。"""

    @staticmethod
    def _failure_code(root_aborted: bool, timer_aborted: bool) -> str:
        return TYPED_DECISION_INFERENCE_FAILED


class IgnoreControl(TypedDecisionElement):
    """变异七：selected 记录非 COMPLETE 也继续推理。"""

    def _record_selected(self, root: Any, record: dict[str, Any]) -> dict[str, Any]:
        root.record_decision(record)
        return {"status": "COMPLETE", "value": 1}


class SkipVerification(TypedDecisionElement):
    """变异八：不再写 verification 记录。"""

    def _record_verification(self, root: Any, record: dict[str, Any]) -> dict[str, Any]:
        return {"status": "COMPLETE", "value": None}


class UncappedTimeout(TypedDecisionElement):
    """变异九：构造期丢失 timeoutMs ≤ 2^31-1 上限（复刻常见错误实现：其余校验照抄、漏掉上限分支）。"""

    def __init__(self, adapter: Any) -> None:
        from domain_harness.typed._element import (_FrozenAdapter, _FrozenLimits, _declared_semantics,
                                                   _is_positive)
        limits = adapter.limits
        semantics = _declared_semantics(adapter)
        if not self._is_id(adapter.id) or not self._is_id(adapter.revision) \
                or not callable(getattr(adapter, "infer", None)) \
                or not _is_positive(limits.get("requestBytes")) \
                or not _is_positive(limits.get("responseBytes")) \
                or not _is_positive(limits.get("timeoutMs")) \
                or (not is_undefined(semantics) and not self._is_id(semantics)):
            raise TypedDecisionAdapterInvalidError()
        self._adapter = _FrozenAdapter(
            id=adapter.id, revision=adapter.revision,
            limits=_FrozenLimits(requestBytes=limits["requestBytes"], responseBytes=limits["responseBytes"],
                                 timeoutMs=limits["timeoutMs"]),
            infer=adapter.infer, scoreSemantics=semantics)


def test_mutation_lenient_semantics_is_detected() -> None:
    good_host, bad_host = Host(), Host()
    good = run_with_adapter(TypedDecisionElement, good_host,
                            Adapter(resolve_choice("read", {"score": 1})))
    assert good["outcome"] == _stop("UNKNOWN", TYPED_DECISION_INVALID_RESULT)
    bad_adapter = Adapter(resolve_choice("read", {"score": 1}))
    bad = run_with_adapter(LenientSemantics, bad_host, bad_adapter)
    assert bad["outcome"] != good["outcome"]


def test_mutation_any_candidate_is_detected() -> None:
    good_host, bad_host = Host(), Host()
    good = run_with_adapter(TypedDecisionElement, good_host,
                            Adapter(resolve_choice("foreign")))
    assert good["outcome"] == _stop("UNKNOWN", TYPED_DECISION_INVALID_RESULT)
    bad_adapter = Adapter(resolve_choice("foreign"))
    bad = run_with_adapter(AnyCandidate, bad_host, bad_adapter)
    assert bad["outcome"] != good["outcome"]


def test_mutation_loose_abstain_is_detected() -> None:
    raw = {"kind": "abstain", "why": "busy"}
    good_host, bad_host = Host(), Host()
    good = run_with_adapter(TypedDecisionElement, good_host,
                            Adapter(lambda p, s: raw))
    assert good["outcome"] == _stop("UNKNOWN", TYPED_DECISION_INVALID_RESULT)
    bad_adapter = Adapter(lambda p, s: raw)
    bad = run_with_adapter(LooseAbstain, bad_host, bad_adapter)
    assert bad["outcome"] != good["outcome"]


def test_mutation_skip_response_snapshot_is_detected() -> None:
    def infer(projection: Any, signal: Any) -> Any:
        return {"kind": "choice", "candidateId": "read", "score": float("nan")}

    good_host, bad_host = Host(), Host()
    good_adapter = Adapter(infer, score_semantics="u1")
    good = run_with_adapter(TypedDecisionElement, good_host, good_adapter)
    assert good["outcome"] == _stop("FAILED", TYPED_DECISION_INFERENCE_FAILED)  # CTRL-ERR-8
    bad_adapter = Adapter(infer, score_semantics="u1")
    bad = run_with_adapter(SkipResponseSnapshot, bad_host, bad_adapter)
    assert bad["outcome"] != good["outcome"]


def test_mutation_always_fresh_is_detected() -> None:
    calls = {"n": 0}

    def current() -> bool:
        calls["n"] += 1
        return calls["n"] <= 2

    good_host, bad_host = Host(), Host()
    good = run_with_adapter(TypedDecisionElement, good_host,
                            Adapter(resolve_choice()), current=current)
    assert good["outcome"] == _stop("UNKNOWN", TYPED_DECISION_STALE)
    calls["n"] = 0
    bad = run_with_adapter(AlwaysFresh, bad_host,
                           Adapter(resolve_choice()), current=current)
    assert bad["outcome"] != good["outcome"]


def test_mutation_wrong_catch_priority_is_detected() -> None:
    def infer(projection: Any, signal: Any) -> Any:
        async def _wait() -> Any:
            await _wait_aborted(signal)
            raise RuntimeError("late")

        return _wait()

    good_adapter = Adapter(infer, limits={"requestBytes": 4096, "responseBytes": 1024, "timeoutMs": 30})
    bad_adapter = Adapter(infer, limits={"requestBytes": 4096, "responseBytes": 1024, "timeoutMs": 30})
    good = run_with_adapter(TypedDecisionElement, Host(), good_adapter)
    assert good["outcome"] == _stop("FAILED", TYPED_DECISION_TIMEOUT)
    bad = run_with_adapter(WrongCatchPriority, Host(), bad_adapter)
    assert bad["outcome"] != good["outcome"]


def test_mutation_ignore_control_is_detected() -> None:
    good_host, bad_host = Host(admit_decision=False), Host(admit_decision=False)
    good_adapter = Adapter(resolve_choice())
    good = run_with_adapter(TypedDecisionElement, good_host, good_adapter)
    assert good["outcome"] == _stop("FAILED", TYPED_DECISION_CONTROL_REQUIRED)
    assert len(good["records"]) == 1 and good["counts"]["infer"] == 0
    bad_adapter = Adapter(resolve_choice())
    bad = run_with_adapter(IgnoreControl, bad_host, bad_adapter)
    assert bad["outcome"] != good["outcome"]


def test_mutation_skip_verification_is_detected() -> None:
    good_host, bad_host = Host(), Host()
    good_adapter = Adapter(resolve_choice())
    good = run_with_adapter(TypedDecisionElement, good_host, good_adapter)
    assert len(good["records"]) == 2
    bad_adapter = Adapter(resolve_choice())
    bad = run_with_adapter(SkipVerification, bad_host, bad_adapter)
    assert len(bad["records"]) != len(good["records"])


def test_mutation_uncapped_timeout_is_detected() -> None:
    def build(cls: Any) -> Any:
        adapter = Adapter(limits={"requestBytes": 8, "responseBytes": 8, "timeoutMs": 2147483648})
        try:
            cls(adapter)
        except TypedDecisionAdapterInvalidError:
            return "rejected"
        return "constructed"

    assert build(TypedDecisionElement) == "rejected"
    assert build(UncappedTimeout) == "constructed"


# ---------------------------------------------------------------- 第二轮修正的专项与变异（r2）

def test_timeout_then_root_cancel_settles_as_cancelled() -> None:
    """VAL-M02-1：超时先触发、随后根取消、适配器无视信号正常返回——结算时两个取消源都已发生。"""
    host = Host()

    def infer(projection: Any, signal: Any) -> Any:
        async def _wait() -> Any:
            await _wait_aborted(signal)   # 30ms 定时器先触发
            host.signal._fire()           # 随后根取消
            return {"kind": "abstain"}    # 适配器无视信号、自行收敛正常返回
        return _wait()

    adapter = Adapter(infer, limits={"requestBytes": 4096, "responseBytes": 1024, "timeoutMs": 30})
    result = run_with_adapter(TypedDecisionElement, host, adapter)
    assert result["outcome"] == _stop("FAILED", TYPED_DECISION_CANCELLED)
    assert result["counts"] == {"infer": 1, "current": 2, "recordDecision": 2,
                                "invokeOutcome": 1, "applyAction": 0}
    assert result["records"][1]["reason"] == TYPED_DECISION_CANCELLED
    assert result["records"][1]["outcomeStatus"] == "FAILED"


class TimeoutFirst(TypedDecisionElement):
    """VAL-M02-1 变异：结算优先级改回「超时优先于取消」。"""

    def _post_inference_result(self, root: Any, timer: Any, current: Any) -> dict[str, Any] | None:
        if timer.aborted:
            return _stop("FAILED", TYPED_DECISION_TIMEOUT)
        if root.signal.aborted:
            return _stop("FAILED", TYPED_DECISION_CANCELLED)
        if not self._is_fresh(current):
            return _stop("UNKNOWN", TYPED_DECISION_STALE)
        return None


def _run_timeout_then_cancel(element_cls: Any) -> dict[str, Any]:
    host = Host()

    def infer(projection: Any, signal: Any) -> Any:
        async def _wait() -> Any:
            await _wait_aborted(signal)
            host.signal._fire()
            return {"kind": "abstain"}
        return _wait()

    adapter = Adapter(infer, limits={"requestBytes": 4096, "responseBytes": 1024, "timeoutMs": 30})
    return run_with_adapter(element_cls, host, adapter)


def test_mutation_timeout_first_is_detected() -> None:
    real = _run_timeout_then_cancel(TypedDecisionElement)
    assert real["outcome"] == _stop("FAILED", TYPED_DECISION_CANCELLED)
    mutated = _run_timeout_then_cancel(TimeoutFirst)
    assert mutated["outcome"] == _stop("FAILED", TYPED_DECISION_TIMEOUT)
    assert mutated["outcome"] != real["outcome"]


def test_request_missing_context_key_is_request_invalid() -> None:
    """RV-M02-2：缺 ``context`` 键（TS :74 唯一可达路径）→ REQUEST_INVALID；null 仍合法（既有用例）。"""
    request = {key: value for key, value in REQUEST.items() if key != "context"}
    host = Host()
    result = run_with_adapter(TypedDecisionElement, host, Adapter(), request)
    assert result["outcome"] == _stop("FAILED", TYPED_DECISION_REQUEST_INVALID)
    assert result["counts"]["current"] == 1 and result["counts"]["infer"] == 0
    assert len(result["records"]) == 0


class NoContextCheck(TypedDecisionElement):
    """RV-M02-2 变异：删掉「context 键必须存在」分支（只吞缺键失败，其余分支照常）。"""

    def _validate_request(self, r: Any) -> None:
        try:
            super()._validate_request(r)
        except ValueError:
            if isinstance(r, dict) and "context" in r:
                raise


def test_mutation_no_context_check_is_detected() -> None:
    request = {key: value for key, value in REQUEST.items() if key != "context"}
    real = run_with_adapter(TypedDecisionElement, Host(), Adapter(), request)
    assert real["outcome"] == _stop("FAILED", TYPED_DECISION_REQUEST_INVALID)
    mutated = run_with_adapter(NoContextCheck, Host(), Adapter(), request)
    # 错误实现把缺键投影的 context 当 undefined 带给适配器并正常弃权 → COMPLETE
    assert mutated["outcome"]["status"] == "COMPLETE"
    assert mutated["outcome"] != real["outcome"]


def test_projection_and_result_and_limits_are_isolated_new_objects() -> None:
    """RV-M02-4：投影/结果/限额都是新建对象——改动互不回流（TS ``snapshotJson`` 全量复制语义）。"""
    host = Host()
    raw = {"kind": "choice", "candidateId": "read"}
    captured: dict[str, Any] = {}

    def infer(projection: Any, signal: Any) -> Any:
        captured["projection"] = projection
        return raw

    adapter = Adapter(infer)
    request = {**REQUEST}
    element = TypedDecisionElement(adapter)
    outcome = asyncio.run(element.decide(host, request, lambda: True))
    assert outcome == {"status": "COMPLETE", "value": {"kind": "choice", "candidateId": "read"}}

    # 适配器篡改投影：不影响调用方请求与元素的快照（verification 元数据仍用原值）
    captured["projection"]["goal"] = "tampered"
    captured["projection"]["candidates"].append({"id": "ghost", "definition": "x"})
    assert request["goal"] == "preview"
    assert len(request["candidates"]) == 2
    assert host.records[1]["rule"] == "preview"

    # 适配器篡改自己返回的原始对象：不影响已返回的结果
    raw["candidateId"] = "tampered"
    assert outcome["value"]["candidateId"] == "read"
    raw["candidateId"] = "read"  # adapter returns the same object each call - restore to continue

    # 调用方篡改返回结果：不影响宿主记录
    outcome["value"]["candidateId"] = "also-tampered"
    assert host.records[1]["selected"] == "read"

    # 篡改过的请求对象不污染元素：同一元素对新请求照常裁决
    request["decisionId"] = "   "
    outcome2 = asyncio.run(element.decide(Host(), REQUEST, lambda: True))
    assert outcome2["status"] == "COMPLETE"

    # 改适配器 limits 不影响元素的冻结副本（若限额未复制，4 字节上限会令快照失败）
    adapter.limits["requestBytes"] = 4
    outcome3 = asyncio.run(element.decide(Host(), REQUEST, lambda: True))
    assert outcome3["status"] == "COMPLETE"


class AliasingProjection(TypedDecisionElement):
    """RV-M02-4 变异：投影直接复用快照里的候选列表对象（不做新建复制）。"""

    def _build_projection(self, r: Any) -> Any:
        return {"decisionId": r["decisionId"], "goal": r["goal"],
                "context": r.get("context", UNDEFINED), "candidates": r["candidates"]}


def test_mutation_aliasing_projection_is_detected() -> None:
    def infer(projection: Any, signal: Any) -> Any:
        projection["candidates"].append({"id": "ghost", "definition": "x"})  # 篡改投影
        return {"kind": "choice", "candidateId": "ghost"}

    real = run_with_adapter(TypedDecisionElement, Host(), Adapter(infer))
    assert real["outcome"] == _stop("UNKNOWN", TYPED_DECISION_INVALID_RESULT)  # 幽灵候选不进快照
    mutated = run_with_adapter(AliasingProjection, Host(), Adapter(infer))
    assert mutated["outcome"]["status"] == "COMPLETE"  # 别名使幽灵候选混入候选集
    assert mutated["outcome"] != real["outcome"]


class AliasingResult(TypedDecisionElement):
    """RV-M02-4 变异：结果不经快照复制、直接别名适配器返回对象。"""

    def _admit_result(self, raw: Any, r: Any) -> dict[str, Any] | None:
        verdict = self._classify(raw, r["candidates"], self._adapter.scoreSemantics)
        return {"status": "COMPLETE", "value": raw} if verdict is not None else verdict


def test_mutation_aliasing_result_is_detected() -> None:
    raw = {"kind": "choice", "candidateId": "read"}
    real = run_with_adapter(TypedDecisionElement, Host(), Adapter(lambda projection, signal: raw))
    assert real["outcome"]["value"]["candidateId"] == "read"
    raw["candidateId"] = "tampered-after-return"
    assert real["outcome"]["value"]["candidateId"] == "read"  # 快照副本隔离

    raw2 = {"kind": "choice", "candidateId": "read"}
    mutated = run_with_adapter(AliasingResult, Host(), Adapter(lambda projection, signal: raw2))
    assert mutated["outcome"]["value"]["candidateId"] == "read"
    raw2["candidateId"] = "tampered-after-return"
    assert mutated["outcome"]["value"]["candidateId"] == "tampered-after-return"  # 别名回流


class UnfrozenLimits(TypedDecisionElement):
    """RV-M02-4 变异：limits 不做冻结复制、直接引用适配器字典。"""

    def __init__(self, adapter: Any) -> None:
        from domain_harness.typed._element import _FrozenAdapter, _declared_semantics, _is_positive
        limits = adapter.limits
        semantics = _declared_semantics(adapter)
        if not self._is_id(adapter.id) or not self._is_id(adapter.revision) \
                or not callable(getattr(adapter, "infer", None)) \
                or not _is_positive(limits.get("requestBytes")) \
                or not _is_positive(limits.get("responseBytes")) \
                or not _is_positive(limits.get("timeoutMs")) \
                or limits.get("timeoutMs") > 2147483647 \
                or (not is_undefined(semantics) and not self._is_id(semantics)):
            raise TypedDecisionAdapterInvalidError()
        self._adapter = _FrozenAdapter(
            id=adapter.id, revision=adapter.revision, limits=limits,
            infer=adapter.infer, scoreSemantics=semantics)


def test_mutation_unfrozen_limits_is_detected() -> None:
    adapter = Adapter()
    element = UnfrozenLimits(adapter)
    adapter.limits["requestBytes"] = 4
    # 错误实现引用适配器限额：4 字节上限令快照失败
    mutated = run_with_adapter(lambda a: element, Host(), Adapter(), REQUEST)
    assert mutated["outcome"] == _stop("FAILED", TYPED_DECISION_REQUEST_INVALID)

    fresh_adapter = Adapter()
    real = run_with_adapter(TypedDecisionElement, Host(), fresh_adapter)
    assert real["outcome"]["status"] == "COMPLETE"
    fresh_adapter.limits["requestBytes"] = 4
    still_ok = run_with_adapter(TypedDecisionElement, Host(), Adapter(), REQUEST)
    assert still_ok["outcome"]["status"] == "COMPLETE"  # 正确实现的冻结副本不受影响


# ---------------------------------------------------------------- 宿主 outcome 畸形（RV2-M02-2）

class StubOutcomeHost(Host):
    """selected 记录返回畸形六态的宿主（只有违反六态合同的宿主可达，属合同数据路径）。"""

    def __init__(self, returned: Any, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._returned = returned

    def record_decision(self, record: dict[str, Any]) -> Any:
        self.counts["recordDecision"] += 1
        payload = dict(record)
        ref = payload.get("occurrenceRef")
        if isinstance(ref, str) and UUID_V4.match(ref):
            payload["occurrenceRef"] = "<uuid-v4>"
        self.records.append(payload)
        return self._returned


@pytest.mark.parametrize("label, returned", [
    ("missing-status-key", {}),
    ("non-object-string", "not-an-object"),
    ("non-object-number", 7),
    ("non-object-bool", True),
], ids=["missing-status-key", "non-object-string", "non-object-number", "non-object-bool"])
def test_malformed_selected_outcome_is_control_required(label: str, returned: Any) -> None:
    """TS :85 ``admitted.status !== 'COMPLETE'``：缺键与原始值（属性读出 undefined）都判 CONTROL_REQUIRED。"""
    host = StubOutcomeHost(returned)
    result = run_with_adapter(TypedDecisionElement, host, Adapter(resolve_choice()))
    assert result["outcome"] == _stop("FAILED", TYPED_DECISION_CONTROL_REQUIRED)
    assert result["counts"] == {"infer": 0, "current": 2, "recordDecision": 1,
                                "invokeOutcome": 1, "applyAction": 0}
    assert len(result["records"]) == 1


def test_null_selected_outcome_propagates_type_error() -> None:
    """Node 实测：null 的属性读取抛 TypeError（V8 文案）并传播；selected 记录已写、推理未开始。"""
    host = StubOutcomeHost(None)
    with pytest.raises(TypeError, match=r"^Cannot read properties of null \(reading 'status'\)$"):
        asyncio.run(TypedDecisionElement(Adapter(resolve_choice())).decide(host, REQUEST, lambda: True))
    assert len(host.records) == 1 and host.counts["infer"] == 0


def test_undefined_selected_outcome_propagates_type_error() -> None:
    host = StubOutcomeHost(UNDEFINED)
    with pytest.raises(TypeError, match=r"^Cannot read properties of undefined \(reading 'status'\)$"):
        asyncio.run(TypedDecisionElement(Adapter(resolve_choice())).decide(host, REQUEST, lambda: True))
    assert len(host.records) == 1 and host.counts["infer"] == 0


class KeyErrorStatusRead(TypedDecisionElement):
    """RV2-M02-2 变异：改回第一轮的 ``admitted["status"]`` 读法（缺键抛 KeyError）。"""

    @staticmethod
    def _selected_status(admitted: Any) -> Any:
        return admitted["status"]


def test_mutation_key_error_status_read_is_detected() -> None:
    # 缺 status 键：正确实现 CONTROL_REQUIRED，变异抛 KeyError 且观察完全不同。
    real = run_with_adapter(TypedDecisionElement, StubOutcomeHost({}), Adapter(resolve_choice()))
    assert real["outcome"] == _stop("FAILED", TYPED_DECISION_CONTROL_REQUIRED)
    with pytest.raises(KeyError):
        run_with_adapter(KeyErrorStatusRead, StubOutcomeHost({}), Adapter(resolve_choice()))
    # null：正确实现抛 V8 同文案 TypeError，变异的 TypeError 文案不同（下标错误）。
    with pytest.raises(TypeError, match=r"^Cannot read properties of null \(reading 'status'\)$"):
        asyncio.run(TypedDecisionElement(Adapter(resolve_choice())).decide(
            StubOutcomeHost(None), REQUEST, lambda: True))
    with pytest.raises(TypeError) as mutated_error:
        asyncio.run(KeyErrorStatusRead(Adapter(resolve_choice())).decide(
            StubOutcomeHost(None), REQUEST, lambda: True))
    assert "Cannot read properties of null" not in str(mutated_error.value)


# ---------------------------------------------------------------- 监听不累积（RV2-M02-3）

def test_root_signal_listener_count_does_not_grow_across_decides() -> None:
    """RV2-M02-3：同一根连续 decide（成功/超时/取消三种结算），根信号上残留监听数不增长，
    且定时器与根取消的语义在退订后保持不变。"""
    host = Host()
    base = host.signal.listener_count

    ok = run_with_adapter(TypedDecisionElement, host, Adapter(resolve_choice()))
    assert ok["outcome"]["status"] == "COMPLETE"
    assert host.signal.listener_count == base

    def wait_infer(projection: Any, signal: Any) -> Any:
        async def _wait() -> Any:
            await _wait_aborted(signal)
            return {"kind": "abstain"}
        return _wait()

    timed = run_with_adapter(TypedDecisionElement, host,
                             Adapter(wait_infer, limits={"requestBytes": 4096, "responseBytes": 1024,
                                                         "timeoutMs": 20}))
    assert timed["outcome"] == _stop("FAILED", TYPED_DECISION_TIMEOUT)
    assert host.signal.listener_count == base

    def cancel_infer(projection: Any, signal: Any) -> Any:
        async def _wait() -> Any:
            host.signal._fire()
            await _wait_aborted(signal)
            return {"kind": "abstain"}
        return _wait()

    cancelled = run_with_adapter(TypedDecisionElement, host, Adapter(cancel_infer))
    assert cancelled["outcome"] == _stop("FAILED", TYPED_DECISION_CANCELLED)
    assert host.signal.listener_count == base

    # 根已取消后的 decide：取消传播语义不变（:66 先于一切检查）
    aborted = run_with_adapter(TypedDecisionElement, host, Adapter(resolve_choice()))
    assert aborted["outcome"] == _stop("FAILED", TYPED_DECISION_CANCELLED)
    assert host.signal.listener_count == base


class LeakyCombinedSignal(TypedDecisionElement):
    """RV2-M02-3 变异：去掉结算后的监听退订。"""

    def _release_signal(self, signal: Any) -> None:
        pass


def test_mutation_leaky_signal_is_detected() -> None:
    host = Host()
    base = host.signal.listener_count
    for _ in range(3):
        result = run_with_adapter(TypedDecisionElement, host, Adapter(resolve_choice()))
        assert result["outcome"]["status"] == "COMPLETE"
    assert host.signal.listener_count == base, "正确实现：结算后退订，监听数不随次数增长"

    leaky_host = Host()
    for _ in range(3):
        run_with_adapter(LeakyCombinedSignal, leaky_host, Adapter(resolve_choice()))
    assert leaky_host.signal.listener_count == base + 3, "变异：每次 decide 在根信号上残留 1 个监听"
