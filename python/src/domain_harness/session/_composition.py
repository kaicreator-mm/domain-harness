"""组合层与会话（移植 native-workflow-composition.ts，根导出集中在模块尾部）。

限额、路由、根预算、作用域生命周期、借用接线、区域操作、模型调用，
以及 ``NativeWorkflowContext`` / ``StandardWorkflowSession`` / ``route_workflow_outcome`` /
``run_recognition_handling`` 四个根导出值。
"""
from __future__ import annotations

import asyncio
import inspect
import math
import re
import uuid
from typing import Any, Callable
from weakref import WeakKeyDictionary

from domain_harness.base import UNDEFINED, is_safe_integer
from domain_harness.base._sentinel import is_undefined

from ._node import NodeAdmission, admit_node, execute_node, safe_detail
from ._resource import SessionAbortController, WorkflowResourceLedger
from ._runtime import json_stringify  # model_call 的 stamp 与观察元数据序列化
from ._runtime import (
    ManagedRuntime,
    ManagedScope,
    RegionOperationChargeSpec,
    ScopeFrames,
    allocate_native_root_id,
    is_managed_outcome,
    js_opt_prop,
    managed_failure,
    snapshot_outcome,
    EVENT_SCAN_WORK,
)

# ECMAScript String.prototype.trim() 的空白集合（WhiteSpace + LineTerminator，ES2024 §27.1.24）。
# 与 Python str.strip() 缺省集合不同：JS 额外裁 U+FEFF，不去 U+0085 与 U+001C–U+001F。
# 模块私有先例：database/_util.py 的 JS_TRIM_CHARS、decision/_js.py 的 _JS_TRIM_CHARS。
_JS_TRIM_CHARS = (
    "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000\ufeff"
)


def _js_trim(value: str) -> str:
    """ECMAScript ``String.prototype.trim()``；集合必须显式给出，不能用缺省 ``str.strip()``。"""
    return value.strip(_JS_TRIM_CHARS)

__all__ = [
    "AttachedActorScope",
    "AttachedInteractionScope",
    "NativeWorkflowContext",
    "RootBudget",
    "StandardWorkflowSession",
    "WorkflowLimits",
    "WorkflowRoutes",
    "after_join",
    "borrow_actor_scope",
    "borrow_declared_child_scope",
    "borrow_interaction_scope",
    "borrow_region_scope",
    "borrow_workflow_scope",
    "capture_region_structure",
    "create_admission_bound_session",
    "execute_bound_node",
    "execute_declared_actor_stage",
    "execute_declared_child",
    "execute_declared_region",
    "guard_bound_factory",
    "guard_live_memory",
    "has_flow_decision",
    "managed_model_call",
    "prepare_region_proofs",
    "prepay_region_proofs",
    "region_disposition",
    "region_observation_sequence",
    "region_operation",
    "region_replay_safe",
    "route_workflow_outcome",
    "run_recognition_handling",
    "verify_region_proofs",
]

#: 旧调用、步骤与后续 managed 维度的组合层失败码（native-workflow-composition.ts:27-31）。
WORKFLOW_FAILURE_CODES = (
    "WORKFLOW_CALL_BUDGET",
    "WORKFLOW_STEP_BUDGET",
    "WORKFLOW_DEPTH_LIMIT",
    "WORKFLOW_EXECUTION_FAILED",
    "WORKFLOW_HOOK_END_FAILED",
    "WORKFLOW_ALREADY_RUN",
    "WORKFLOW_INVALID_LIMIT",
    "WORKFLOW_SCOPE_CLOSED",
)


def failure(code: str) -> dict:
    """组合层受控失败：注意与 runtime ``managed_failure`` 的 message 不同（:33-35）。"""
    return {"status": "FAILED", "reason": {"code": code, "message": "Workflow could not complete"}}


def _valid_limit(value: Any) -> bool:
    return is_safe_integer(value) and value >= 0


def _absent(value: Any) -> bool:
    """TS ``=== undefined`` 的 Python 对应：``UNDEFINED`` 哨兵或 ``None``（dict 型可选项的自然缺失）。"""
    return value is None or is_undefined(value)


async def route_workflow_outcome(outcome: dict, exits: Any) -> Any:
    """以普通函数显式声明全部结果分支，无中央 FunctionRef/Target（:53-57）。

    TS 在微任务中调用 ``exits[outcome.status](outcome)``；缺键时 TS 抛 ``TypeError``
    （V8 文案 ``exits[outcome.status] is not a function``），Python 复刻同一文案，
    绝不把缺失或非成功分支折叠成 COMPLETE。
    """
    status = outcome["status"]
    handler = None
    if isinstance(exits, dict):
        handler = exits.get(status)
    else:
        handler = getattr(exits, status, None)
    if not callable(handler):
        raise TypeError("exits[outcome.status] is not a function")
    result = handler(outcome)
    if inspect.isawaitable(result):
        result = await result
    return result


class RootBudget:
    """同一根 Workflow 的共享调用和步骤额度（native-workflow-composition.ts:59-74）。"""

    def __init__(self, limits: Any, control: Any = UNDEFINED, ledger: WorkflowResourceLedger | None = None) -> None:
        if ledger is not None:
            self.ledger = ledger
        else:
            # TS `control?.limits`（native-workflow-composition.ts:61）：只有 control 缺失豁免；
            # 显式 null（None）原样传入账本 → managed、零预算（HYG2）。
            limits_arg = UNDEFINED if _absent(control) else js_opt_prop(control, "limits")
            self.ledger = WorkflowResourceLedger(limits["maxCalls"], limits["maxSteps"], limits_arg)

    @property
    def calls(self) -> int:
        return self.ledger.remaining()["calls"]

    @property
    def steps(self) -> int:
        return self.ledger.remaining()["steps"]

    def reserve(self, calls: int, steps: int) -> str | None:
        """旧调用、步骤与后续 managed 维度使用同一个内部账本（:70-73）。"""
        admission = self.ledger.reserve(self, {"calls": calls, "steps": steps})
        return None if admission["ok"] else admission["code"]


class ScopeLifetime:
    """每个受控作用域拥有已接纳的本地操作（native-workflow-composition.ts:81-183）。

    关闭先停止准入，再等待真实操作结束；不以 Promise.race 或超时标志替代资源释放。
    子作用域共享原根预算。私有实现，后续 managed control 复用，不构成第二执行器。
    """

    def __init__(
        self,
        parent: "ScopeLifetime | None" = None,
        managed: ManagedRuntime | None = None,
        scope: ManagedScope | None = None,
    ) -> None:
        self.state = "OPEN"
        self.parent = parent
        self.pending: set[Any] = set()
        self.children = 0
        self.direct = 0
        self.published = False
        self.activity_closed = False
        self.active_leaves = 0
        self.waiting_leaves = 0
        self.id = str(uuid.uuid4())
        self.managed = managed
        self.scope = scope
        self.run_id = managed.run_id if managed is not None else (parent.run_id if parent is not None else allocate_native_root_id())
        self._controller = SessionAbortController()
        self.signal = self._controller.signal
        self.upstream = parent.signal if parent is not None else (managed.signal if managed is not None else None)
        # TS composition:119 `abort = () => controller.abort(this.upstream?.reason)` —— 转发上游 reason
        self._abort = lambda: self._controller.abort(getattr(self.upstream, "reason", None))
        if self.upstream is not None and self.upstream.aborted:
            self._abort()
        elif self.upstream is not None:
            self.upstream.add_event_listener("abort", self._abort, once=True)

    def _sync_activity(self) -> None:
        if self.managed is None:
            return
        waiting = 1 if (not self.activity_closed and self.published) else 0
        active = 0 if self.activity_closed else self.direct - waiting + (1 if (self.direct == 0 and self.children == 0) else 0)
        delta_active = active - self.active_leaves
        delta_waiting = waiting - self.waiting_leaves
        self.active_leaves = active
        self.waiting_leaves = waiting
        if delta_active != 0 or delta_waiting != 0:
            self.managed.activity(delta_active, delta_waiting)

    def published_wait(self, waiting: bool) -> None:
        """只有实际已通知且尚未捕获响应的等待可以暂停这一叶子（:103-107）。"""
        if waiting and (self.activity_closed or self.direct < 1 or self.published):
            raise RuntimeError("WORKFLOW_WAIT_INVALID")
        self.published = waiting
        self._sync_activity()

    def finish_activity(self) -> None:
        self.activity_closed = True
        self._sync_activity()

    def admissible(self) -> bool:
        return not self.signal.aborted and self.is_open() and (self.managed.available() if self.managed is not None else True)

    def reserve(self, budget: RootBudget, calls: int, units: int) -> dict:
        if not self.admissible():
            return {"code": "WORKFLOW_SCOPE_CLOSED"}
        if self.managed is not None and self.scope is not None:
            return self.managed.reserve_call(self.scope, calls, units)
        refused = budget.reserve(calls, calls)
        return {} if refused is None else {"code": refused}

    def checked(self, result: Any, frame: ScopeFrames | None = None) -> Any:
        if self.managed is None:
            return result
        result = snapshot_outcome(result)
        if result["status"] != "COMPLETE":
            return result
        if frame is not None and self.admissible() and self.scope is not None and self.managed.check_frames(self.scope, frame):
            return result
        return {"status": "UNKNOWN", "reason": {"code": "WORKFLOW_CURRENTNESS", "message": "Managed result not accepted"}}

    def is_open(self) -> bool:
        return self.state == "OPEN" and (self.parent.is_open() if self.parent is not None else True)

    def begin(self, kind: str = "direct") -> Callable[[], None]:
        """在回调执行前同步登记；释放只能发生在实际操作结算后（:152-164）。"""
        loop = None
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        settled: Any = loop.create_future() if loop is not None else None
        if settled is not None:
            self.pending.add(settled)
        state = {"released": False}
        if kind == "child":
            self.children += 1
        elif kind == "direct":
            self.direct += 1
        self._sync_activity()

        def release() -> None:
            if state["released"]:
                return
            state["released"] = True
            if settled is not None and settled in self.pending:
                self.pending.discard(settled)
                settled.set_result(None)
            if kind == "child":
                self.children -= 1
            elif kind == "direct":
                self.direct -= 1
            self._sync_activity()

        return release

    def stop_admission(self, cancel: bool) -> None:
        """actor 终态先关闭准入；异常仅取消本地作用域及后代（:167-170）。"""
        if self.state == "OPEN":
            self.state = "STOPPING"
        if cancel:
            self._controller.abort("workflow-scope-stopped")

    async def close(self) -> bool:
        """先停止准入，等待全部在途操作真实结算（:172-183）。"""
        self.stop_admission(False)
        outstanding = list(self.pending)
        # 已返回的调用者不能留下永久暂停的孤立用户等待；取消仍等待真实结算。
        if self.managed is not None and len(outstanding) > 0:
            self.stop_admission(True)
        for item in outstanding:
            await item
        self.state = "CLOSED"
        _model_attempts.pop(self, None)
        if self.upstream is not None:
            self.upstream.remove_event_listener("abort", self._abort)
        return len(outstanding) > 0


def after_join(result: Any, unjoined: bool) -> Any:
    """已脱离调用方的操作不能被根/子成功掩盖（native-workflow-composition.ts:186-191）。"""
    if not unjoined or result["status"] != "COMPLETE":
        return result
    return {"status": "UNKNOWN", "reason": {"code": "WORKFLOW_UNJOINED_WORK", "message": "Workflow returned with outstanding owned work"}}


#: 以 NativeWorkflowContext 为键的 WeakMap 三张（native-workflow-composition.ts:193-211）。
scope_lifetimes: "WeakKeyDictionary[Any, ScopeLifetime]" = WeakKeyDictionary()
bound_nodes: "WeakKeyDictionary[Any, Callable[..., Any]]" = WeakKeyDictionary()
scope_borrowers: "WeakKeyDictionary[Any, Callable[..., Any]]" = WeakKeyDictionary()


def _scope_lifetime(context: Any) -> ScopeLifetime:
    try:
        lifetime = scope_lifetimes.get(context)
    except TypeError:
        raise RuntimeError("Missing native workflow scope") from None
    if lifetime is None:
        raise RuntimeError("Missing native workflow scope")
    return lifetime


def guard_bound_factory(root: Any, factory: Callable[[], Any]) -> dict:
    """子区域工厂是同步准备回调，禁止借用其他已捕获作用域重入（:198-203）。"""
    lifetime = _scope_lifetime(root)
    if not lifetime.admissible() or lifetime.managed is None:
        return managed_failure("WORKFLOW_SCOPE_CLOSED")
    try:
        return snapshot_outcome(lifetime.managed.guarded(factory))
    except Exception:
        return managed_failure("WORKFLOW_BINDING_INVALID")


def execute_bound_node(root: Any, definition: Any, options: Any, binding: Any) -> Any:
    """内部动态能力复用同一受控节点；不增加公开执行入口（:206-209）。"""
    runner = bound_nodes.get(root)
    if runner is None:
        return _resolved(managed_failure("WORKFLOW_SCOPE_CLOSED"))
    return runner(definition, options, binding)


def _resolved(value: Any) -> Any:
    async def _run() -> Any:
        return value

    return _run()


def borrow_workflow_scope(root: Any, max_descendant_depth: int, action: Any, max_local_work: Any = UNDEFINED) -> Any:
    """内部 Region/Actor 入口使用同一借用生命周期；不从 SDK 根导出（:214-219）。"""
    try:
        borrow = scope_borrowers.get(root)
    except TypeError:
        borrow = None  # 不可弱引用的对象（如 {}）等价于未登记
    if borrow is None:
        return _resolved(managed_failure("WORKFLOW_SCOPE_CLOSED"))
    return borrow(max_descendant_depth, action, max_local_work)


def borrow_region_scope(
    root: Any,
    depth: int,
    local: int,
    options: Any,
    action: Any,
    prepaid: bool = False,
    occurrence_id: Any = UNDEFINED,
) -> Any:
    """区域沿用借用生命周期，可信区域策略加入祖先策略链（:222-227）。"""
    if _scope_lifetime(root).managed is None:
        return _resolved(managed_failure("WORKFLOW_CONTROL_REQUIRED"))
    try:
        borrow = scope_borrowers.get(root)
    except TypeError:
        borrow = None
    if borrow is None:
        return _resolved(managed_failure("WORKFLOW_SCOPE_CLOSED"))
    return borrow(depth, action, local, UNDEFINED, options, prepaid, occurrence_id)


def borrow_declared_child_scope(
    root: Any, id: str, depth: int, local: int, options: Any, completion: Any, action: Any
) -> Any:
    """登记子定义沿用原生借用与作用域关闭，完成验证也在同一 Session（:230-234）。"""
    try:
        borrow = scope_borrowers.get(root)
    except TypeError:
        borrow = None
    if borrow is None:
        return _resolved(managed_failure("WORKFLOW_SCOPE_CLOSED"))
    return borrow(depth, action, local, UNDEFINED, options, False, id, completion)


def has_flow_decision(root: Any, seq: int, fact_revision: int) -> bool:
    life = _scope_lifetime(root)
    return bool(
        life.managed is not None
        and life.scope is not None
        and life.managed.has_flow_decision(life.scope, seq, fact_revision)
    )


def capture_region_structure(root: Any, region_id: str, phase: str, revision: int, fact_revision: int, project: Any) -> None:
    life = _scope_lifetime(root)
    if life.managed is not None and life.scope is not None:
        life.managed.capture_region_structure(life.scope, region_id, phase, revision, fact_revision, project)


def region_observation_sequence(root: Any) -> int:
    """持久完成投影使用真实原生观察序号，不产生额外观察记录（:424-426）。"""
    life = _scope_lifetime(root)
    return life.managed.observed_sequence() if life.managed is not None else 0


def region_replay_safe(root: Any) -> bool:
    """实际受控后代出现已提交/未知或未接纳调用时，不得自动重执行区域（:429-432）。"""
    scope = _scope_lifetime(root).scope
    return scope is not None and scope.feedback_count is not None and not scope.unsafe_replay


def region_disposition(root: Any, instance_id: str) -> dict | None:
    """实际已接受节点的效果只用于后续保守重规划判断（:435-437）。"""
    life = _scope_lifetime(root)
    return life.managed.node_disposition(instance_id) if life.managed is not None else None


async def region_operation(
    root: Any,
    units: int,
    calls: int,
    emits: bool,
    action: Any,
    final: bool = False,
    feedback: bool = False,
    extra_checks: int = 0,
    rejection: Any = UNDEFINED,
    skip_records: int = 0,
) -> dict:
    """区域阶段统一在原账本、真实 frame、生命周期和证据接口中执行（:262-329）。"""
    lifetime = _scope_lifetime(root)
    runtime = lifetime.managed
    scope = lifetime.scope
    if (
        not lifetime.admissible()
        or runtime is None
        or scope is None
        or scope.policy is None
        or scope.bound is not None
        or not is_safe_integer(units) or units < 1
        or not is_safe_integer(calls) or calls < 1
        or not is_safe_integer(skip_records) or skip_records < 0 or skip_records > 128
        or (skip_records > 0 and not emits)
    ):
        return managed_failure("WORKFLOW_REGION_ADMISSION")
    ticket = runtime.reserve_region_operation(scope, RegionOperationChargeSpec(units=units, calls=calls, extraChecks=extra_checks, events=int(emits) + skip_records))
    if not ticket["ok"]:
        return managed_failure(ticket["code"])
    finish = lifetime.begin("orchestration")
    try:
        chain = runtime.frames(scope)
        frame = chain.locals[-1]["frame"] if chain is not None and chain.locals else None
        if chain is None or frame is None or not lifetime.admissible():
            return managed_failure("WORKFLOW_CURRENTNESS")
        left = runtime.ledger.remaining()
        remaining = {
            "calls": left["calls"], "steps": left["steps"], "work": left["work"], "events": left["events"],
            "maxDescendantDepth": root.remaining()["maxDescendantDepth"],
            "localWork": runtime.local_remaining(scope),
            **runtime.clock.remaining(),
        }
        feedback_before = scope.feedback_count if scope.feedback_count is not None else 0
        result: Any
        try:
            called = action(frame, remaining, runtime.control["limits"]["maxNoProgress"], lambda: lifetime.admissible() and runtime.check_frames(scope, chain))
            result = snapshot_outcome(await _await(called))
        except Exception:
            result = managed_failure("WORKFLOW_REGION_INVALID")
        if result["status"] != "COMPLETE":
            if (
                not is_undefined(rejection)
                and emits
                and lifetime.admissible()
                and runtime.check_frames(scope, chain)
                and ticket["ticket"].event(scope.owner)
            ):
                record = {
                    **rejection,
                    "kind": "region",
                    "runId": root.run_id,
                    "scopeId": root.scope_id,
                    "parentScopeId": scope.parent_id,
                    "seq": runtime.sequence(),
                    "factRevision": frame["epoch"],
                    "planRevision": rejection["afterRevision"],
                    "stage": rejection["action"],
                }
                if not runtime.deliver(scope, record):
                    return managed_failure("WORKFLOW_EVIDENCE_FAILED")
            return result
        if feedback and (scope.feedback_count if scope.feedback_count is not None else 0) <= feedback_before:
            return managed_failure("WORKFLOW_FEEDBACK_NOT_OBSERVED")
        output = result["value"]
        current = runtime.frames(scope) if feedback else chain
        if (
            current is None
            or not lifetime.admissible()
            or not runtime.check_frames(scope, current, output.get("resolution"), output.get("validate"))
        ):
            return managed_failure("WORKFLOW_CURRENTNESS")
        edit_seq: int | None = None
        skipped_count = len(output.get("skipped") or [])
        if skipped_count != skip_records or (skip_records > 0 and (output.get("event") is None or output.get("event", {}).get("action") != "edit" or output.get("commit") is None)):
            return managed_failure("WORKFLOW_REGION_INVALID")
        if output.get("event") is not None:
            if not emits or not ticket["ticket"].event(scope.owner):
                return managed_failure("WORKFLOW_EVENT_BUDGET")
            record = {
                **output["event"],
                "kind": "region",
                "runId": root.run_id,
                "scopeId": root.scope_id,
                "parentScopeId": scope.parent_id,
                "seq": runtime.sequence(),
                "factRevision": current.locals[-1]["frame"]["epoch"] if current.locals else current.root["epoch"],
                "planRevision": output["event"]["afterRevision"],
                "stage": output["event"]["action"],
            }
            if not runtime.deliver(scope, record, output.get("flowOrigin")) or not lifetime.admissible() \
                    or not runtime.check_frames(scope, current, output.get("resolution"), output.get("validate")):
                return managed_failure("WORKFLOW_CURRENTNESS")
            edit_seq = record["seq"]
        # 编辑候选已交付且当前性通过：只为真实已跳过的逻辑节点分配本地裁定。
        skip_records_out: list[dict] = []
        for item in output.get("skipped") or []:
            if edit_seq is None or output.get("event") is None or not ticket["ticket"].event(scope.owner):
                return managed_failure("WORKFLOW_EVENT_BUDGET")
            occurrence = {"runId": root.run_id, "scopeId": root.scope_id, "parentScopeId": scope.parent_id, **item}
            skip_record = {
                "kind": "node",
                "phase": "skip",
                "occurrence": occurrence,
                "runId": root.run_id,
                "scopeId": root.scope_id,
                "parentScopeId": scope.parent_id,
                "seq": runtime.sequence(),
                "factRevision": current.locals[-1]["frame"]["epoch"] if current.locals else current.root["epoch"],
                "planRevision": output["event"]["afterRevision"],
                "stage": item["definitionId"],
                "entered": False,
                "acceptance": "not-applicable",
                "candidateSeq": edit_seq,
                "delivery": scope.delivery,
                "post": "not-applicable",
                "effect": "not-applicable",
                "reason": "WORKFLOW_REGION_OPTIONAL_SKIPPED",
                "sources": [],
                "detail": None,
            }
            skip_records_out.append(skip_record)
        if output.get("commit") is not None:
            output["commit"](edit_seq)
        for record in skip_records_out:
            runtime.note_skip(record)
        if final:
            scope.bound = current
            if output.get("resolution") is not None:
                scope.resolved = output["resolution"]
            if output.get("validate") is not None:
                scope.final_current = output["validate"]
        return {"status": "COMPLETE", "value": output["value"]}
    except Exception:
        return managed_failure("WORKFLOW_REGION_INVALID")
    finally:
        ticket["ticket"].close(scope.owner)
        finish()


async def _await(value: Any) -> Any:
    if inspect.isawaitable(value):
        return await value
    return value


class ModelAttempt:
    def __init__(self, id: str, attempt: int, profile: Any) -> None:  # noqa: A002 - TS 字段名
        self.id = id
        self.attempt = attempt
        self.profile = profile
        self.state = "pending"
        self.retryable = False


_model_attempts: "WeakKeyDictionary[Any, dict[str, ModelAttempt]]" = WeakKeyDictionary()


def _frame_stamp(frames: list[Any]) -> str:
    # 保留修订值，防止键集相同但依据过期时续接旧轮次。
    return json_stringify([
        [f["epoch"], f["context"]["scope"], [[k, v] for k, v in sorted(f["context"]["revisions"].items())]]
        for f in frames
    ])


async def managed_model_call(
    root: Any,
    profile: Any,
    request: Any,
    prepare: Callable[[str, int], Any],
    action: Any,
    memory_bound: bool = False,
) -> dict:
    """模型请求沿用根账本、祖先 frame 和实际本地结算；不提供公开执行入口（:334-395）。"""
    life = _scope_lifetime(root)
    runtime = life.managed
    scope = life.scope
    if not life.admissible() or runtime is None or scope is None:
        return managed_failure("WORKFLOW_MODEL_CONTROL_REQUIRED")
    key = request.get("requestKey")
    kind = request.get("action")
    output = request.get("maxOutputTokens")
    reason = request.get("reason")
    if (
        not isinstance(key, str)
        or re.fullmatch(r"[a-zA-Z0-9_.:-]{1,128}", key) is None
        or kind not in ("initial", "continue", "retry", "fallback")
        or not isinstance(reason, str)
        # TS `!reason.trim()`（composition.ts:345）用 ECMAScript 空白集合，不是 Python
        # str.strip() 缺省集合：JS 裁 U+FEFF、不去 U+0085/U+001C–U+001F（RV2-W02-6）。
        or not _js_trim(reason)
        # TS Buffer.byteLength(reason) 量未裁剪原串的 UTF-8 字节。
        or len(reason.encode("utf-8")) > 1024
        or not is_safe_integer(output) or output < 1
        or output > profile["limits"]["maxOutputTokens"]
    ):
        return managed_failure("MODEL_INVALID_REQUEST")
    history = _model_attempts.get(life)
    if history is None:
        history = {}
        _model_attempts[life] = history
    previous = history.get(key)
    retry = kind in ("retry", "fallback")
    if retry:
        if previous is None or previous.state != "failed" or not previous.retryable:
            return managed_failure("MODEL_ATTEMPT_INVALID")
        if (kind == "retry" and previous.profile is not profile) or (kind == "fallback" and previous.profile is profile):
            return managed_failure("MODEL_ATTEMPT_INVALID")
    elif previous is not None:
        return managed_failure("MODEL_ATTEMPT_INVALID")
    charge_request = {
        "calls": 1,
        "steps": 1,
        "modelCalls": 1,
        "modelRetries": int(retry),
        "outputTokens": output,
        "events": 2,
        "work": 3 + math.ceil((profile["limits"]["requestBytes"] + profile["limits"]["responseBytes"]) / 256)
        + 4 * 8192 + 2 * EVENT_SCAN_WORK + 8 * runtime.frame_chain_cost(scope),
    }
    charge = runtime.reserve_model(scope, charge_request, memory_bound)
    if not charge["ok"]:
        return managed_failure(charge["code"])
    entry = ModelAttempt(previous.id if previous is not None else str(uuid.uuid4()), (previous.attempt if previous is not None else 0) + 1, profile)
    history[key] = entry
    finish = life.begin()
    unavailable = {"input": None, "output": None, "total": None, "kind": "unavailable"}
    try:
        frame = runtime.frames(scope)
        checks = 0

        def check() -> bool:
            nonlocal checks
            checks += 1
            return checks <= 7 and frame is not None and life.admissible() and runtime.check_frames(scope, frame)

        def emit(phase: str, usage: dict, detail: Any) -> bool:
            if not charge["ticket"].event(scope.owner):
                return False
            # TS 键序（composition.ts:369-373）：parentScopeId 在 scopeId 后、seq 前（RV2-W02-5）。
            record: dict = {
                "kind": "model",
                "action": phase,
                "requestId": entry.id,
                "attempt": entry.attempt,
                "profileId": profile["id"],
                "model": profile["model"],
                "protocol": profile["protocol"],
                "reason": "MODEL_RESULT" if phase == "result" else reason,
                "usage": usage,
                "detail": detail,
                "runId": root.run_id,
                "scopeId": root.scope_id,
            }
            if scope.parent_id is not None:
                record["parentScopeId"] = scope.parent_id
            record["seq"] = runtime.sequence()
            record["factRevision"] = (frame.locals[-1]["frame"]["epoch"] if frame is not None and frame.locals else (frame.root["epoch"] if frame is not None else 0))
            record["stage"] = "model"
            return runtime.deliver(scope, record)

        if frame is None or not check():
            return managed_failure("WORKFLOW_CURRENTNESS")
        # 已捕获 frame 的有界身份；先生成不可变请求，再向观察者交付选择记录。
        frames_list = [frame.root, *[x["frame"] for x in frame.locals]]
        stamp = _frame_stamp(frames_list)
        prepared = prepare(stamp, output)
        if not emit("retry" if retry else "selected", unavailable, None) or not check():
            return managed_failure("WORKFLOW_CURRENTNESS")
        if prepared["status"] == "COMPLETE":
            actual = await action(entry.id, entry.attempt, check, life.signal, stamp, prepared["value"])
        else:
            actual = {"outcome": prepared, "usage": unavailable, "retryable": False}
        result = snapshot_outcome(actual["outcome"])
        delivered = emit("result", actual["usage"], {"status": result["status"], "code": "MODEL_COMPLETE" if result["status"] == "COMPLETE" else result["reason"]["code"]})
        if result["status"] != "COMPLETE" and result["reason"]["code"] == "MODEL_OUTPUT_OVERRUN":
            runtime.clock.stop("cancelled")
            return result
        if not delivered or not check():
            return managed_failure("WORKFLOW_CURRENTNESS")
        entry.state = "accepted" if result["status"] == "COMPLETE" else "failed"
        entry.retryable = result["status"] != "COMPLETE" and bool(actual["retryable"])
        return result
    except Exception:
        return managed_failure("MODEL_EXECUTION_FAILED")
    finally:
        if entry.state == "pending":
            entry.state = "failed"
        charge["ticket"].close(scope.owner)
        finish()


def prepare_region_proofs(root: Any, proofs: Any) -> Any:
    """已知输入的子域证明只构建一次有限扫描计划；由节点完整接纳预付（:398-402）。"""
    lifetime = _scope_lifetime(root)
    if not lifetime.admissible() or lifetime.managed is None or lifetime.scope is None:
        return None
    return lifetime.managed.detached_plan(proofs)


def prepay_region_proofs(root: Any, proofs: Any, checks: int) -> Callable[[], bool] | None:
    """子域实际结算后才知道的新证明，在首次使用前一次性预付剩余检查（:405-415）。"""
    life = _scope_lifetime(root)
    runtime = life.managed
    scope = life.scope
    if not life.admissible() or runtime is None or scope is None or not is_safe_integer(checks) or checks < 1 or checks > 15:
        return None
    plan = runtime.detached_plan(proofs)
    if plan is None:
        return None
    admission = runtime.ledger.reserve(scope.owner, {"calls": 0, "steps": 0, "work": checks * plan["work"]}, scope.local)
    if not admission["ok"]:
        return None
    admission["ticket"].close(scope.owner)
    remaining_checks = {"count": checks}

    def verify() -> bool:
        if remaining_checks["count"] <= 0:
            return False
        remaining_checks["count"] -= 1
        return bool(plan["check"]())

    return verify


def verify_region_proofs(root: Any, proofs: Any) -> bool:
    """私有子域来源校验由实际所属根和作用域承担（:418-421）。"""
    lifetime = _scope_lifetime(root)
    return lifetime.managed is not None and lifetime.scope is not None and lifetime.managed.check_detached(lifetime.scope, proofs)


class AttachedInteractionScope:
    """Interaction 复用同一受控子作用域（:440-460）。"""

    def __init__(self, lifetime: ScopeLifetime) -> None:
        self._lifetime = lifetime

    def cancel(self) -> None:
        self._lifetime.stop_admission(True)

    def waiting(self, waiting: bool) -> None:
        self._lifetime.published_wait(waiting)

    def admissible(self) -> bool:
        return self._lifetime.admissible()

    def feedback(self) -> dict:
        life = self._lifetime
        if life.admissible() and life.managed is not None and life.scope is not None:
            return life.managed.feedback_checkpoint(life.scope)
        return managed_failure("WORKFLOW_SCOPE_CLOSED")


def borrow_interaction_scope(root: Any, action: Any) -> Any:
    """Interaction 复用同一受控子作用域；取消仅关闭该作用域及后代（:440-453）。"""
    if _scope_lifetime(root).managed is None:
        return _resolved(managed_failure("WORKFLOW_CONTROL_REQUIRED"))
    depth = max(0, root.remaining()["maxDescendantDepth"] - 1)

    async def run() -> Any:
        def handler(child: Any) -> Any:
            lifetime = _scope_lifetime(child)
            return action(child, AttachedInteractionScope(lifetime))

        return await _await(borrow_workflow_scope(root, depth, handler))

    return run()


class AttachedActorScope:
    """私有 actor 接线，不暴露账本、票据或新的根任务（:469-475）。"""

    def __init__(self, lifetime: ScopeLifetime, runtime: ManagedRuntime, scope: ManagedScope, frame: ScopeFrames) -> None:
        self.signal = lifetime.signal
        self._lifetime = lifetime
        self._runtime = runtime
        self._scope = scope
        self._frame = frame

    def input(self, factory: Callable[[], Any]) -> Any:
        lifetime = self._lifetime
        if not lifetime.admissible():
            raise RuntimeError("WORKFLOW_SCOPE_CLOSED")
        value = self._runtime.guarded(factory)
        if not lifetime.admissible() or not self._runtime.check_frames(self._scope, self._frame):
            raise RuntimeError("WORKFLOW_CURRENTNESS")
        return value

    def project(self, definition_id: str, callback: Callable[[], Any]) -> bool:
        lifetime = self._lifetime
        actor = self._scope.actor
        if not lifetime.admissible() or actor is None or actor["remaining"] == 0 or not self._scope.ticket.event(self._scope.owner):
            return False
        actor["remaining"] -= 1
        try:
            detail = self._runtime.guarded(callback, lambda value: safe_detail(value, 65536 - 1024))
            frame = self._frame
            record: dict = {
                "kind": "actor",
                "definitionId": definition_id,
                "detail": detail,
                "runId": self._runtime.run_id,
                "scopeId": self._scope.id,
                "parentScopeId": self._scope.parent_id,
                "seq": self._runtime.sequence(),
                "factRevision": frame.locals[-1]["frame"]["epoch"] if frame.locals else frame.root["epoch"],
                "stage": "actor",
            }
            delivered = self._runtime.deliver(self._scope, record)
            return bool(delivered and lifetime.admissible() and self._runtime.check_frames(self._scope, frame))
        except Exception:
            return False

    def map(self, callback: Callable[[], Any]) -> Any:
        lifetime = self._lifetime
        if not lifetime.admissible():
            return managed_failure("WORKFLOW_SCOPE_CLOSED")
        result = self._runtime.guarded(callback)
        return snapshot_outcome(result)

    def stop(self, cancel: bool) -> None:
        self._lifetime.stop_admission(cancel)


def borrow_actor_scope(root: Any, max_projections: int, action: Any, occurrence_id: Any = UNDEFINED) -> Any:
    """W01 的 ``run_in`` 依赖的根作用域入口（:477-517）。"""
    try:
        borrow = scope_borrowers.get(root)
    except TypeError:
        borrow = None  # 不可弱引用的对象（如 {}）等价于未登记
    if borrow is None or not is_safe_integer(max_projections) or max_projections < 1 or max_projections > 65536:
        return _resolved(managed_failure("WORKFLOW_INVALID_LIMIT"))
    depth = max(0, root.remaining()["maxDescendantDepth"] - 1)

    async def handler(child: Any) -> Any:
        lifetime = _scope_lifetime(child)
        runtime = lifetime.managed
        scope = lifetime.scope
        actor = scope.actor if scope is not None else None
        if runtime is None or scope is None or actor is None or actor.get("frame") is None:
            return managed_failure("WORKFLOW_ACTOR_ADMISSION")
        frame = actor["frame"]
        attached = AttachedActorScope(lifetime, runtime, scope, frame)

        async def run_action() -> Any:
            return await _await(action(child, attached))

        return await run_action()

    return borrow(depth, handler, UNDEFINED, max_projections, UNDEFINED, False, occurrence_id)


class AncestorLimit:
    def __init__(self, depth: int, descendants: int) -> None:
        self.depth = depth
        self.descendants = descendants


class NativeWorkflowContext:
    """Standard 层的执行上下文仅组合原生回调，不是动态任务图解释器（:528-744）。"""

    def __init__(self, budget: RootBudget, ancestors: list[AncestorLimit], depth: int) -> None:
        self._budget = budget
        self._ancestors = ancestors
        self._depth = depth
        scope_lifetimes[self] = ScopeLifetime()
        bound_nodes[self] = lambda definition, options, binding: self._run_node(definition, binding["input"], options, binding)
        scope_borrowers[self] = self._borrow_entry

    # -- 属性 ---------------------------------------------------------------

    @property
    def depth(self) -> int:
        return self._depth

    @property
    def signal(self) -> Any:
        return _scope_lifetime(self).signal

    @property
    def run_id(self) -> str:
        return _scope_lifetime(self).run_id

    @property
    def scope_id(self) -> str:
        lifetime = _scope_lifetime(self)
        return lifetime.scope.id if lifetime.scope is not None else lifetime.id

    def _borrow_entry(self, depth: int, action: Any, local: Any = UNDEFINED, actor_projections: Any = UNDEFINED,
                      region: Any = UNDEFINED, prepaid: bool = False, occurrence_id: Any = UNDEFINED,
                      child_completion: Any = UNDEFINED) -> Any:
        return self.borrow(depth, action, local, actor_projections, region, prepaid, occurrence_id, child_completion)

    # -- work ---------------------------------------------------------------

    async def work(self, units: int, action: Any) -> dict:
        """显式有限工作；仅受控 Session 可接纳（:544-553）。"""
        lifetime = _scope_lifetime(self)
        if lifetime.managed is None or not is_safe_integer(units) or units <= 0:
            return managed_failure("WORKFLOW_INVALID_LIMIT")
        reserved = lifetime.reserve(self._budget, 1, units)
        if "code" in reserved:
            return managed_failure(reserved["code"]) if lifetime.managed is not None else failure(reserved["code"])
        finish = lifetime.begin()
        try:
            if not lifetime.admissible():
                return failure("WORKFLOW_SCOPE_CLOSED")
            return lifetime.checked(await _await(action()), reserved.get("frame"))
        except Exception:
            return failure("WORKFLOW_EXECUTION_FAILED")
        finally:
            finish()

    # -- node ---------------------------------------------------------------

    async def node(self, definition: Any, input_value: Any, options: Any) -> dict:
        """同一根任务中的类型化节点尝试；普通固定代码与未来动态结构共用（:556-558）。"""
        return await self._run_node(definition, lambda: {"status": "COMPLETE", "value": input_value}, options, None)

    async def _run_node(self, definition: Any, input_factory: Any, options: Any, binding: Any) -> dict:
        parent = _scope_lifetime(self)
        if not parent.admissible() or parent.managed is None or parent.scope is None:
            return managed_failure("WORKFLOW_NODE_CONTROL_REQUIRED")
        runtime = parent.managed
        if binding is not None and binding.child and self.remaining()["maxDescendantDepth"] < 1:
            return managed_failure("WORKFLOW_DEPTH_LIMIT")
        try:
            admitted = admit_node(runtime, parent.scope, definition, options, binding)
            if isinstance(admitted, dict) and "code" in admitted and "scope" not in admitted:
                return managed_failure(admitted["code"])
            admission = NodeAdmission(
                definition=admitted["definition"], options=admitted["options"], scope=admitted["scope"],
                binding=admitted.get("binding"),
            )
            finish = parent.begin("child")
            lifetime = ScopeLifetime(parent, runtime, admission.scope)
            # 尝试不是子 Workflow 层级；嵌套 child 仍按原有祖先深度合同。
            attempt = NativeWorkflowContext(self._budget, self._ancestors, self.depth)
            scope_lifetimes[attempt] = lifetime
            try:
                return await execute_node(
                    runtime, admission,
                    input_factory if input_factory is not None else (lambda: {"status": "COMPLETE", "value": None}),
                    attempt,
                    lambda: lifetime.close(),
                    lambda: parent.admissible(),
                )
            finally:
                lifetime.finish_activity()
                finish()
        except Exception:
            return managed_failure("WORKFLOW_NODE_INVALID")

    # -- 记录 ---------------------------------------------------------------

    def record_decision(self, decision_input: dict) -> dict:
        """记录应用明确选择的规则、版本及适用依据，不推断业务成功（:580-584）。"""
        life = _scope_lifetime(self)
        if not life.admissible() or life.managed is None or life.scope is None:
            return managed_failure("WORKFLOW_CONTROL_REQUIRED")
        return life.managed.capture_decision(life.scope, decision_input)

    def record_model_decision(self, reason: str, action: str) -> dict:
        """显式记录领域不调用模型的决定（:587-591）。"""
        lifetime = _scope_lifetime(self)
        if lifetime.admissible() and lifetime.managed is not None and lifetime.scope is not None:
            return lifetime.managed.model_decision(lifetime.scope, reason, action)
        return managed_failure("WORKFLOW_CONTROL_REQUIRED")

    # -- 余额 ---------------------------------------------------------------

    def remaining(self) -> Any:
        """当前共享根余额及本层可用子层深度；只读快照，不预留或增加额度（:594-600，``Object.freeze``）。"""
        from types import MappingProxyType

        return MappingProxyType({
            "calls": self._budget.calls,
            "steps": self._budget.steps,
            "maxDescendantDepth": min(item.descendants - (self.depth - item.depth) for item in self._ancestors),
        })

    # -- invoke / invokeOutcome --------------------------------------------

    async def invoke(self, action: Any) -> dict:
        """只处理普通值；业务 Outcome 对象会被原样包装成 value（:606-619）。"""
        lifetime = _scope_lifetime(self)
        reserved = lifetime.reserve(self._budget, 1, 1)
        if "code" in reserved:
            return managed_failure(reserved["code"]) if lifetime.managed is not None else failure(reserved["code"])
        finish = lifetime.begin()
        try:
            if not lifetime.admissible():
                return failure("WORKFLOW_SCOPE_CLOSED")
            return lifetime.checked({"status": "COMPLETE", "value": await _await(action())}, reserved.get("frame"))
        except Exception:
            return failure("WORKFLOW_EXECUTION_FAILED")
        finally:
            finish()

    async def invoke_outcome(self, action: Any) -> dict:
        """直接采用业务返回的六态，同样在副作用前收取一次预算（:625-640）。"""
        lifetime = _scope_lifetime(self)
        reserved = lifetime.reserve(self._budget, 1, 1)
        if "code" in reserved:
            return managed_failure(reserved["code"]) if lifetime.managed is not None else failure(reserved["code"])
        finish = lifetime.begin()
        try:
            if not lifetime.admissible():
                return failure("WORKFLOW_SCOPE_CLOSED")
            return lifetime.checked(await _await(action()), reserved.get("frame"))
        except Exception:
            return failure("WORKFLOW_EXECUTION_FAILED")
        finally:
            finish()

    # -- child / borrow -----------------------------------------------------

    async def child(self, max_descendant_depth: int, action: Any) -> dict:
        """受祖先与自身约束的子 Workflow，额度不复制、不重置（:643-648）。"""
        return await self.borrow(max_descendant_depth, action)

    async def borrow(
        self,
        max_descendant_depth: int,
        action: Any,
        max_local_work: Any = UNDEFINED,
        actor_projections: Any = UNDEFINED,
        region: Any = UNDEFINED,
        prepaid: bool = False,
        occurrence_id: Any = UNDEFINED,
        child_completion: Any = UNDEFINED,
    ) -> Any:
        parent = _scope_lifetime(self)
        if not parent.admissible():
            return failure("WORKFLOW_SCOPE_CLOSED")
        if not _valid_limit(max_descendant_depth) or (parent.managed is not None and max_descendant_depth > 2**31 - 1):
            return failure("WORKFLOW_INVALID_LIMIT")
        next_depth = self.depth + 1
        if any(next_depth - item.depth > item.descendants for item in self._ancestors):
            return failure("WORKFLOW_DEPTH_LIMIT")
        managed = parent.managed
        has_child_completion = not _absent(child_completion)
        if has_child_completion and (
            managed is None or is_undefined(region) or is_undefined(occurrence_id)
            # TS `childCompletion.observe !== undefined`（composition.ts:657）：显式 null 也算已提供
            # 的观察者，只有缺失豁免（RV2-W02-3）。
            or not is_undefined(child_completion.get("observe", UNDEFINED))
            or child_completion["terminalReads"] != 0
            or len(child_completion["requiredKnowledge"]) != 0
        ):
            return managed_failure("WORKFLOW_DURABLE_ADMISSION")
        scope: ManagedScope | None = None
        if managed is not None:
            admitted = managed.reserve_scope(
                self.scope_id, UNDEFINED, parent.scope,
                max_local_work, actor_projections, region, prepaid, occurrence_id, has_child_completion,
            )
            if "code" in admitted:
                return managed_failure(admitted["code"])
            scope = admitted["scope"]
        else:
            if not _absent(max_local_work) or not _absent(actor_projections) or not _absent(region):
                return managed_failure("WORKFLOW_CONTROL_REQUIRED")
            refused = self._budget.reserve(0, 1)
            if refused is not None:
                return failure(refused)
        finish = parent.begin("child")
        lifetime = ScopeLifetime(parent, managed, scope)
        child = NativeWorkflowContext(self._budget, [*self._ancestors, AncestorLimit(depth=next_depth, descendants=max_descendant_depth)], next_depth)
        scope_lifetimes[child] = lifetime
        frame: ScopeFrames | None = None
        if managed is not None and scope is not None:
            frame = managed.frames(scope)
        if scope is not None and frame is not None and (_absent(region) or has_child_completion):
            scope.bound = frame
        if scope is not None and scope.actor is not None and frame is not None:
            scope.actor["frame"] = frame
        result: Any
        try:
            if managed is not None and scope is not None and (
                frame is None or not managed.open(scope) or not managed.check_frames(scope, frame) or not parent.admissible()
            ):
                result = managed_failure("WORKFLOW_CHILD_ADMISSION")
            else:
                result = await _await(action(child))
        except Exception:
            result = failure("WORKFLOW_EXECUTION_FAILED")
        if managed is not None:
            result = snapshot_outcome(result)
        try:
            unjoined = await lifetime.close()
            if managed is not None and not is_managed_outcome(result):
                result = managed_failure("WORKFLOW_INVALID_OUTCOME")
            result = after_join(result, unjoined)
            if managed is not None and scope is not None:
                if result["status"] == "COMPLETE" and not parent.admissible():
                    result = managed_failure("WORKFLOW_SCOPE_CLOSED")
                if has_child_completion:
                    final = await managed.complete(scope, result, child_completion, [], max_descendant_depth, local=True)
                    return managed.close(scope, final["result"], final.get("frame"), final.get("resolution"), final.get("chain") or frame)
                region_arg = scope.resolved if not _absent(region) else UNDEFINED
                chain_arg = scope.bound if not _absent(region) else frame
                return managed.close(scope, result, UNDEFINED, region_arg, chain_arg)
            return result
        finally:
            lifetime.finish_activity()
            finish()

    # -- leaf ---------------------------------------------------------------

    async def leaf(self, options: Any) -> dict:
        """直接调用业务 Element Function，并按已进入的 Hook 负责最终 end（:704-743）。"""
        lifetime = _scope_lifetime(self)
        if not lifetime.admissible():
            return failure("WORKFLOW_SCOPE_CLOSED")
        # 预算与执行必须使用同一组已接纳的回调；调用方可能持有可变别名。
        start = options.get("start")
        run = options.get("run")
        end = options.get("end")
        calls = 1 + int(start is not None) + int(end is not None)
        reserved = lifetime.reserve(self._budget, calls, calls)
        if "code" in reserved:
            return managed_failure(reserved["code"]) if lifetime.managed is not None else failure(reserved["code"])
        finish = lifetime.begin()
        if not lifetime.admissible():
            finish()
            return failure("WORKFLOW_SCOPE_CLOSED")
        result: dict | None = None
        try:
            if start is not None:
                await _await(start())
            frames_ok = True
            if lifetime.managed is not None:
                frames_ok = (
                    reserved.get("frame") is not None
                    and lifetime.scope is not None
                    and lifetime.managed.check_frames(lifetime.scope, reserved["frame"])
                )
            result = (
                (await _await(run()))
                if (lifetime.admissible() and (lifetime.managed is None or frames_ok))
                else failure("WORKFLOW_SCOPE_CLOSED")
            )
        except Exception:
            result = failure("WORKFLOW_EXECUTION_FAILED")
        finally:
            if lifetime.managed is not None and result is not None:
                result = snapshot_outcome(result)
            # 进入 start / run 后总是等待 end；end 不是 Package Exit。
            if end is not None:
                try:
                    await _await(end())
                except Exception:
                    # 保留更早的非成功结果，成功结果不能掩盖 end 失败。
                    if result is None or result["status"] == "COMPLETE":
                        result = failure("WORKFLOW_HOOK_END_FAILED")
            finish()
        return lifetime.checked(result if result is not None else failure("WORKFLOW_EXECUTION_FAILED"), reserved.get("frame"))


# ---------------------------------------------------------------------------
# 持久接线（非根导出，D03 使用；W02 只提供登记表与入口）

_declared_actor_runners: "WeakKeyDictionary[Any, Any]" = WeakKeyDictionary()
_declared_region_runners: "WeakKeyDictionary[Any, Any]" = WeakKeyDictionary()
_declared_child_runners: "WeakKeyDictionary[Any, Any]" = WeakKeyDictionary()


def _declared_root_gate(root: Any) -> Any:
    try:
        life = scope_lifetimes.get(root)
    except TypeError:
        life = None
    if life is None or not life.admissible():
        return _resolved(managed_failure("WORKFLOW_SCOPE_CLOSED"))
    return None


def execute_declared_child(root: Any, occurrence_id: str) -> Any:
    """内部真实登记子流程候选；公共恢复仍需完整原子闭包（:752-755）。"""
    gate = _declared_root_gate(root)
    if gate is not None:
        return gate
    runner = _declared_child_runners.get(root)
    if runner is None:
        return _resolved(managed_failure("WORKFLOW_DURABLE_ADMISSION"))
    return runner(root, occurrence_id)


def execute_declared_actor_stage(root: Any, occurrence_id: str) -> Any:
    """只由已绑定的持久根上下文执行真实登记阶段（:757-760）。"""
    gate = _declared_root_gate(root)
    if gate is not None:
        return gate
    runner = _declared_actor_runners.get(root)
    if runner is None:
        return _resolved(managed_failure("WORKFLOW_DURABLE_ADMISSION"))
    return runner(root, occurrence_id)


def execute_declared_region(root: Any, occurrence_id: str) -> Any:
    """持久 Region 入口仅对真实已绑定根开放（:762-765）。"""
    gate = _declared_root_gate(root)
    if gate is not None:
        return gate
    runner = _declared_region_runners.get(root)
    if runner is None:
        return _resolved(managed_failure("WORKFLOW_DURABLE_ADMISSION"))
    return runner(root, occurrence_id)


def guard_live_memory(root: Any, work: int, action: Any, project_context: bool = False) -> Any:
    """同步本地 Memory 通过实际受控作用域扣账（:767-791）。"""
    try:
        life = scope_lifetimes.get(root)
    except TypeError:
        life = None
    if life is None or not life.admissible() or life.managed is None or life.scope is None:
        return None
    reserved = life.managed.reserve_call(life.scope, 1, work + (life.managed.progress_scan_cost if project_context else 0))
    if "code" in reserved or reserved.get("frame") is None:
        return None
    finish = life.begin()
    try:
        if not life.admissible():
            return None
        managed = life.managed
        scope = life.scope
        frame = reserved["frame"]

        def current() -> bool:
            return life.admissible() and managed.check_frames(scope, frame)

        def view(goal: str, stage: str) -> dict:
            if not project_context:
                raise RuntimeError("DH_CONTEXT_UNADMITTED")
            remaining = managed.ledger.remaining()
            return {
                "runId": root.run_id,
                "scopeId": root.scope_id,
                "goal": goal,
                "stage": stage,
                "factRevision": frame.locals[-1]["frame"]["epoch"] if frame.locals else frame.root["epoch"],
                "knowledge": scope.resolved,
                "capabilities": [],
                "constraints": [],
                "progress": managed.progress(scope.id),
                "feedbackRevision": scope.feedback_count if scope.feedback_count is not None else 0,
                "remaining": {
                    **remaining,
                    **managed.clock.remaining(),
                    "maxDescendantDepth": root.remaining()["maxDescendantDepth"],
                    "localWork": managed.local_remaining(scope),
                },
            }

        result = action(current, view)
        return result if current() else None
    finally:
        finish()


_admission_bound_session_factory: Callable[..., Any] | None = None


def create_admission_bound_session(
    limits: Any,
    runtime: ManagedRuntime,
    actor: Any = UNDEFINED,
    region: Any = UNDEFINED,
    allow_complete: bool = False,
    checkpoint: Any = UNDEFINED,
    child: Any = UNDEFINED,
) -> "StandardWorkflowSession":
    """内部持久准入使用原有 Session 和实际作用域关闭；不增加 SDK 根入口（:796-798）。"""
    if _admission_bound_session_factory is None:
        raise RuntimeError("WORKFLOW_DURABLE_ADMISSION")
    return _admission_bound_session_factory(limits, runtime, actor, region, allow_complete, checkpoint, child)


class StandardWorkflowSession:
    """每个业务根 Workflow 显式创建独立会话，内部不包含 KDP/Package Loader（:804-923）。"""

    def __init__(self, limits: Any, control: Any = UNDEFINED) -> None:
        # 同一时点读取不可变快照；验证、余额和祖先深度必须使用同一份值。
        # TS `control === undefined ? undefined : snapshotControl(control)`（composition.ts:825）：
        # 只有缺失豁免；显式 null（None）进入快照并按 TS 属性读取顺序抛 V8 同文案
        # TypeError（先 reading 'limits'，HYG2）。
        self._limits = {"maxCalls": limits["maxCalls"], "maxSteps": limits["maxSteps"], "maxDepth": limits["maxDepth"]}
        self._control = UNDEFINED if is_undefined(control) else snapshot_control(control)
        self._budget = RootBudget(self._limits, self._control)
        self._started = False
        self._admission_only = False
        self._declared_actor = None
        self._declared_region = None
        self._declared_child = None
        self._checkpoint = None
        self._managed: ManagedRuntime | None = None

    def execution_flow(self) -> dict:
        """可选记录的完整性，不代表业务成功（TS ``this.control?.executionFlow === undefined ? …``，composition.ts:832）。

        HYG2：只有缺失豁免；快照把显式 null 归一为 ``{}``（键仍在）→ incomplete。
        """
        if self._managed is not None:
            return self._managed.execution_flow()
        if is_undefined(self._control) or is_undefined(self._control.get("executionFlow", UNDEFINED)):
            return {"status": "disabled", "records": []}
        return {"status": "incomplete", "records": []}

    def dispositions(self) -> list[dict]:
        if self._managed is not None:
            return self._managed.dispositions()
        return []

    async def run(self, action: Any, completion: Any = UNDEFINED) -> Any:
        if self._started:
            return failure("WORKFLOW_ALREADY_RUN")
        self._started = True
        if not all(_valid_limit(v) for v in (self._limits["maxCalls"], self._limits["maxSteps"], self._limits["maxDepth"])):
            return failure("WORKFLOW_INVALID_LIMIT")
        if not is_undefined(self._control):
            if self._limits["maxDepth"] > 2**31 - 1:
                return failure("WORKFLOW_INVALID_LIMIT")
            return await self._run_managed(action, completion)
        if not _absent(completion):
            return managed_failure("WORKFLOW_CONTROL_REQUIRED")
        refused = self._budget.reserve(0, 1)
        if refused is not None:
            return failure(refused)
        lifetime = ScopeLifetime()
        root = NativeWorkflowContext(self._budget, [AncestorLimit(depth=0, descendants=self._limits["maxDepth"])], 0)
        scope_lifetimes[root] = lifetime
        try:
            result = await _await(action(root))
        except Exception:
            result = failure("WORKFLOW_EXECUTION_FAILED")
        return after_join(result, await lifetime.close())

    async def _run_managed(self, action: Any, completion: Any) -> Any:
        managed: ManagedRuntime
        try:
            managed = self._managed if self._managed is not None else ManagedRuntime(self._control, self._budget.ledger)
        except Exception:
            return managed_failure("WORKFLOW_INVALID_LIMIT")
        self._managed = managed
        try:
            if not managed.valid_completion(completion):
                return managed_failure("WORKFLOW_COMPLETION_REQUIRED")
            # 读取一次可信完成策略，预算和执行使用同一份回调与声明。
            policy = dict(completion)
            admitted = managed.reserve_scope(UNDEFINED, policy)
            if "code" in admitted:
                return managed_failure(admitted["code"])
            scope = admitted["scope"]
            lifetime = ScopeLifetime(None, managed, scope)
            root = NativeWorkflowContext(self._budget, [AncestorLimit(depth=0, descendants=self._limits["maxDepth"])], 0)
            scope_lifetimes[root] = lifetime
            if self._declared_actor is not None:
                _declared_actor_runners[root] = self._declared_actor
            if self._declared_region is not None:
                _declared_region_runners[root] = self._declared_region
            if self._declared_child is not None:
                _declared_child_runners[root] = self._declared_child
            requirements: list | None
            frame: dict | None
            result: Any
            try:
                requirements = managed.requirements(policy)
                frame = managed.frame()
                if requirements is not None and frame is not None and managed.open(scope) and managed.check(frame):
                    result = await _await(action(root))
                else:
                    result = managed_failure("WORKFLOW_ROOT_ADMISSION")
            except Exception:
                result = failure("WORKFLOW_EXECUTION_FAILED")
            result = snapshot_outcome(result)
            unjoined = await lifetime.close()
            result = after_join(result, unjoined)
            checkpoint = self._checkpoint
            if unjoined and checkpoint is not None and result["status"] in ("REJECT", "FAILED"):
                result = {"status": "UNKNOWN", "reason": {"code": "WORKFLOW_UNJOINED_WORK", "message": "Workflow returned with outstanding owned work"}}
            if checkpoint is not None and checkpoint["requested"]() and result["status"] == "COMPLETE":
                if frame is not None and not unjoined and managed.suspend_root(scope, checkpoint["prepare"], frame):
                    return {"status": "UNKNOWN", "reason": {"code": "WORKFLOW_CHECKPOINT", "message": "No business result published"}}
                return managed_failure("WORKFLOW_DURABLE_ADMISSION")
            # 持久准入接线尚未接纳结果发布；根回调的成功候选不能获得完成权限。
            if self._admission_only and result["status"] == "COMPLETE":
                result = managed_failure("WORKFLOW_DURABLE_ADMISSION")
            if requirements is None:
                return managed.close(scope, result)
            try:
                final = await managed.complete(scope, result, policy, requirements, self._limits["maxDepth"])
                return managed.close(scope, final["result"], final.get("frame"), final.get("resolution"), final.get("chain"))
            except Exception:
                return managed.close(scope, managed_failure("WORKFLOW_COMPLETION_INVALID"))
        finally:
            managed.clock.finish()


def _issue_admission_bound_session(
    limits: Any,
    runtime: ManagedRuntime,
    actor: Any = UNDEFINED,
    region: Any = UNDEFINED,
    allow_complete: bool = False,
    checkpoint: Any = UNDEFINED,
    child: Any = UNDEFINED,
) -> StandardWorkflowSession:
    session = StandardWorkflowSession(limits, runtime.control)
    session._budget = RootBudget(session._limits, session._control, runtime.ledger)
    session._managed = runtime
    session._admission_only = not allow_complete
    session._declared_actor = None if is_undefined(actor) else actor
    session._declared_region = None if is_undefined(region) else region
    session._declared_child = None if is_undefined(child) else child
    session._checkpoint = None if is_undefined(checkpoint) else checkpoint
    return session


_admission_bound_session_factory = _issue_admission_bound_session


async def run_recognition_handling(limits: Any, recognize: Any, handle: Any) -> dict:
    """两个固定叶子角色的便捷组合：识别 COMPLETE 才进入处理，两个角色共享一根额度（:933-943）。

    完整成功路径需要 2 次调用、5 个步骤和 1 层深度；不是业务全量预算预检或等待恢复协议。
    """
    async def action(root: NativeWorkflowContext) -> Any:
        recognized = await root.child(0, lambda child: child.invoke_outcome(recognize))
        if recognized["status"] != "COMPLETE":
            return recognized
        return await root.child(0, lambda child: child.invoke_outcome(lambda: handle(recognized["value"])))

    return await StandardWorkflowSession(limits).run(action)


def snapshot_control(control: Any) -> dict:
    """控制快照转发到 runtime 实现（TS 中组合层与运行时共用同一函数）。"""
    from ._runtime import snapshot_control as _snapshot

    return _snapshot(control)
