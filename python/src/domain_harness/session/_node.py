"""节点准入与执行（移植 workflow-managed-node.ts，内部、非根导出）。

「业务回调之前完整预留固定节点额度，后续动态准备复用此执行边界」；
「预约、调用、结果核验、结算、清理分别记录」。
"""
from __future__ import annotations

import asyncio
import inspect
import math
import uuid
from dataclasses import dataclass
from typing import Any, Callable

from domain_harness.base import UNDEFINED, is_safe_integer
from domain_harness.base._sentinel import is_undefined
from domain_harness.base._utf import utf16_length, utf8_byte_length
from domain_harness.decision import resolve_evidence

from ._resource import EVENT_SCAN_WORK, frame_scan_work, knowledge_scan_work, lease_scan_work, valid as valid_limit
from ._runtime import (
    FixedNodeChargeSpec,
    _json_object,
    ManagedRuntime,
    ManagedScope,
    ScopeFrames,
    bounded_text,
    fixed_node_charge,
    managed_failure,
    redact,
    snapshot_outcome,
    json_stringify,
)

__all__ = [
    "BoundNodePreparation",
    "NodeAdmission",
    "admit_node",
    "default_projection",
    "execute_node",
    "not_entered_projection",
    "safe_detail",
]

#: ``stale()`` 的 message 与运行时 ``unknown_outcome`` 不同（workflow-managed-node.ts:16）。
STALE_MESSAGE = "Managed node result not accepted"


def stale() -> dict:
    return {"status": "UNKNOWN", "reason": {"code": "WORKFLOW_CURRENTNESS", "message": STALE_MESSAGE}}


default_projection = {"effect": "unknown", "detail": None}
not_entered_projection = {"effect": "not-applicable", "detail": None}


def safe_detail(value: Any, limit: int) -> Any:
    """仅允许有限 JSON 观察元数据；原生值不经此投影（workflow-managed-node.ts:22-65）。

    Python 特有拒绝（写进模块 README 的已解释差异）：``dict``/``list`` 之外的容器、带
    ``__slots__``/property 的对象、非 ``str`` 键、``float('nan')``/``inf`` 一律
    ``WORKFLOW_PROJECTION_INVALID``（JS 的 Proxy/访问器/包装对象在 Python 无对应物）。
    """
    items = charged = 0
    seen: list[int] = []

    def reject_invalid() -> None:
        raise RuntimeError("WORKFLOW_PROJECTION_INVALID")

    def reject_limit() -> None:
        raise RuntimeError("WORKFLOW_PROJECTION_LIMIT")

    def copy(v: Any, depth: int) -> Any:
        nonlocal items, charged
        items += 1
        if items > 8192 or depth > 32 or charged > limit:
            reject_limit()
        if v is None or isinstance(v, bool):
            charged += 5
            return v
        if isinstance(v, (float, int)):
            if isinstance(v, float) and not math.isfinite(v):
                reject_invalid()
            charged += 32
            return v
        if isinstance(v, str):
            if utf16_length(v) > limit:
                reject_limit()
            charged += utf8_byte_length(json_stringify(v))
            if charged > limit:
                reject_limit()
            return v
        if not isinstance(v, (dict, list)):
            reject_invalid()  # 元组/集合/自定义对象/字节串等非 JSON 容器
        if isinstance(v, list):
            if id(v) in seen:
                reject_invalid()
            if len(v) > 8192 - items:
                reject_limit()
            seen.append(id(v))
            try:
                return [copy(item, depth + 1) for item in v]
            finally:
                seen.pop()
        # dict：键必须为 str；带 __slots__/property 的自定义对象早已被上面的类型检查拒绝
        object_id = id(v)
        if object_id in seen:
            reject_invalid()  # 循环引用
        seen.append(object_id)
        try:
            result: dict = {}
            for key, child in v.items():
                if not isinstance(key, str):
                    reject_invalid()
                if utf16_length(key) > 1024 or items >= 8192:
                    reject_limit()
                charged += utf8_byte_length(json_stringify(key)) + 2
                if charged > limit:
                    reject_limit()
                result[key] = copy(child, depth + 1)
            return result
        finally:
            seen.remove(object_id)

    result = copy(value, 0)
    if utf8_byte_length(json_stringify(result)) > limit:
        raise RuntimeError("WORKFLOW_PROJECTION_LIMIT")
    return result


def _string_bytes(text: str) -> int:
    """TS ``Buffer.byteLength(text)``：原始 UTF-8 字节，不含引号（node.ts:91/:271、runtime.ts:671）。"""
    return utf8_byte_length(text)


@dataclass
class BoundNodePreparation:
    """动态输入和编码预留在同一次节点接纳中（workflow-managed-node.ts:68-77）。"""

    maxBindings: int
    child: bool
    current: Callable[[dict], bool]
    input: Callable[[], Any]
    encode: Callable[[Any, Any], Any]
    knownProofWork: int | None = None
    predecessorFence: Any | None = None
    occurrence: dict | None = None


@dataclass
class NodeAdmission:
    """节点接纳结果（workflow-managed-node.ts:79-84）。"""

    definition: dict
    options: dict
    scope: ManagedScope
    binding: BoundNodePreparation | None = None


def admit_node(
    runtime: ManagedRuntime,
    parent: ManagedScope,
    definition: Any,
    options: Any,
    binding: BoundNodePreparation | None = None,
) -> dict:
    """业务回调之前完整预留固定节点额度（workflow-managed-node.ts:87-127）。"""
    if not runtime.available():
        return {"code": "WORKFLOW_STOPPED"}
    if binding is not None and (
        not valid_limit(binding.maxBindings, 2048)
        or not valid_limit(binding.knownProofWork or 0)
        or not valid_limit(binding.predecessorFence.work if binding.predecessorFence is not None else 0)
    ):
        return {"code": "WORKFLOW_INVALID_LIMIT"}
    node_knowledge = options.get("knowledge") if isinstance(options, dict) else None
    node_id = definition.get("id") if isinstance(definition, dict) else None
    node_goal = definition.get("goal") if isinstance(definition, dict) else None
    required = definition.get("requiredKnowledge") if isinstance(definition, dict) else None
    terminal_reads = definition.get("terminalReads") if isinstance(definition, dict) else None
    replay = definition.get("replay", UNDEFINED) if isinstance(definition, dict) else None
    plan_revision = options.get("planRevision", UNDEFINED) if isinstance(options, dict) else None
    if (
        not isinstance(definition, dict)
        or not isinstance(options, dict)
        or not isinstance(node_knowledge, dict)
        or not bounded_text(node_id)
        or utf8_byte_length(node_id) > 128
        or not bounded_text(node_goal)
        or not valid_limit(node_knowledge.get("maxItems"), 4096)  # 缺失即 None → 非法（node.ts:93）
        or not isinstance(required, list)
        or len(required) > node_knowledge.get("maxItems", 0)
        or (len(required) > 0 and not callable(definition.get("knowledge")))
        or not valid_limit(terminal_reads if terminal_reads is not None else 0)
        # TS `options.planRevision !== undefined`（node.ts:95）：显式 null 也视为已提供并拒绝；
        # 缺失（undefined）放行。UNDEFINED 哨兵即 JS undefined，None 即 JS null（RV2-W02-3）。
        or (not is_undefined(plan_revision) and binding is None)
        or not callable(options.get("current"))
        or not callable(node_knowledge.get("current"))
        or not callable(node_knowledge.get("equal"))
        or any(not callable(definition.get(name)) for name in ("before", "run", "after", "project"))
        or any(
            # TS `x !== undefined && typeof x !== 'function'`（node.ts:99）：显式 null 必须拒绝，
            # 只有缺失/undefined 豁免（RV2-W02-3）。
            not is_undefined(definition.get(name, UNDEFINED)) and not callable(definition.get(name))
            for name in ("knowledge", "cleanup", "context")
        )
        or (not is_undefined(node_knowledge.get("rank", UNDEFINED)) and not callable(node_knowledge.get("rank")))
        or (not is_undefined(replay) and replay not in ("pure-read-only", "never"))
    ):
        return {"code": "WORKFLOW_NODE_INVALID"}
    node = dict(definition)
    local_knowledge = dict(node_knowledge)
    bound_options = dict(options)
    bound_options["knowledge"] = local_knowledge
    owner = object()
    reads = terminal_reads if terminal_reads is not None else 0
    # TS `node.knowledge !== undefined`（node.ts:108）；null 已在上方准入被拒，此处仅剩缺失/回调。
    has_knowledge = not is_undefined(definition.get("knowledge", UNDEFINED))
    has_cleanup = not is_undefined(definition.get("cleanup", UNDEFINED))
    has_context = not is_undefined(definition.get("context", UNDEFINED))
    has_binding = binding is not None
    binding_child = bool(binding.child) if has_binding else False
    n = 4 + int(has_knowledge) + int(has_cleanup) + reads + int(has_context) + (2 + int(binding_child) if has_binding else 0)
    fence_work = binding.predecessorFence.work if has_binding and binding.predecessorFence is not None else 0
    f = runtime.frame_chain_cost(parent) + frame_scan_work(local_knowledge.get("maxItems", 0)) + fence_work
    # 子区域工厂返回事实策略之前无法得知其 maxItems，使用合同上限 4096 预付入口和活动占位。
    child_work = (4 + 3 * EVENT_SCAN_WORK + 4 * (f + frame_scan_work(4096))) if binding_child else 0
    context_work = (4 * 4096 + math.ceil(65536 / 256)) if has_context else 0
    use_fixed_charge = (
        node.get("replay") == "pure-read-only"
        and reads == 0
        and not binding_child
        and (not has_binding or binding.occurrence is not None)
    )
    spec: FixedNodeChargeSpec | None = None
    if use_fixed_charge:
        binding_spec = None
        if has_binding and binding.occurrence is not None:
            binding_spec = {
                "maxBindings": binding.maxBindings,
                "predecessorWork": binding.predecessorFence.work if binding.predecessorFence is not None else 0,
                "proofWork": binding.knownProofWork or 0,
                "instanceId": binding.occurrence["instanceId"],
                "attempt": binding.occurrence["attempt"],
                "planRevision": binding.occurrence["planRevision"],
            }
        spec = FixedNodeChargeSpec(
            nodeId=node["id"],
            maxItems=local_knowledge.get("maxItems", 0),
            knowledge=has_knowledge,
            cleanup=has_cleanup,
            context=has_context,
            binding=binding_spec,
        )
    charge = {
        "calls": n,
        "steps": n + int(binding_child),
        "work": n + 4 + 4 * EVENT_SCAN_WORK + (16 + reads) * f + knowledge_scan_work(local_knowledge.get("maxItems", 0))
        + (2 * lease_scan_work(binding.maxBindings) + 15 * (binding.knownProofWork or 0) if has_binding else 0)
        + 2 * runtime.progress_scan_cost + context_work + child_work,
        "events": 4 + 3 * int(binding_child),
        "activeScopes": 1 + int(binding_child),
        "terminalReads": reads,
    }
    if use_fixed_charge and spec is not None:
        charge = fixed_node_charge(spec, runtime.frame_chain_cost(parent), runtime.progress_scan_cost)
    reservation = runtime.reserve_fixed_node(parent, owner, charge, spec)
    if not reservation["ok"]:
        return {"code": reservation["code"]}
    policy_local = None if parent.local is None else parent.local
    scope = ManagedScope(
        id=str(uuid.uuid4()),
        owner=owner,
        ticket=reservation["ticket"],
        parent=parent,
        local=policy_local,
        policy=None,
        parent_id=parent.id,
    )
    from ._runtime import LocalFramePolicy

    scope.policy = LocalFramePolicy(knowledge=local_knowledge, current=options["current"])
    if binding is not None and binding.predecessorFence is not None:
        scope.predecessor_fence = binding.predecessorFence
    if child_work:
        scope.prepaid_child_work = child_work
    return {
        "definition": node,
        "options": bound_options,
        "binding": binding,
        "scope": scope,
    }


async def _maybe(value: Any) -> Any:
    if inspect.isawaitable(value):
        return await value
    return value


async def execute_node(
    runtime: ManagedRuntime,
    admission: NodeAdmission,
    initial: Callable[[], Any],
    context: Any,
    close_attempt: Callable[[], Any],
    parent_open: Callable[[], bool],
) -> dict:
    """逐行复现 execute_node（workflow-managed-node.ts:129-313）。"""
    node = admission.definition
    options = admission.options
    scope = admission.scope
    binding = admission.binding
    prepared = False
    input_value: Any = None
    occurrence: dict = {
        "runId": runtime.run_id,
        "scopeId": scope.id,
        "parentScopeId": scope.parent_id,
        "definitionId": node["id"],
        "instanceId": binding.occurrence["instanceId"] if binding is not None and binding.occurrence is not None else str(uuid.uuid4()),
        "attempt": binding.occurrence["attempt"] if binding is not None and binding.occurrence is not None else 1,
    }
    frames: ScopeFrames | None = None
    resolution: Any = None
    enter_record = False
    entered = False
    post = "not-applicable"
    projection = dict(not_entered_projection)
    sources: list[dict] = []
    result: dict = managed_failure("WORKFLOW_NODE_INVALID")
    candidate_seq: int | None = None
    current_checks = 0

    def current() -> bool:
        nonlocal current_checks
        current_checks += 1
        return (
            current_checks <= 15
            and frames is not None
            and parent_open()
            and runtime.check_frames(scope, frames, resolution, binding.current if binding is not None else None)
        )

    def record(phase: str, acceptance: str, value: dict | None = None) -> dict:
        # TS 键序（node.ts:147-153）：planRevision 在 stage 后、receiptId 在 effect 后、
        # detail/sources 在 reason/delivery 前、outcome/candidateSeq 最后（RV2-W02-5）。
        rec: dict = {
            "kind": "node",
            "phase": phase,
            "occurrence": occurrence,
            "runId": runtime.run_id,
            "scopeId": scope.id,
            "parentScopeId": scope.parent_id,
            "seq": runtime.sequence(),
            "factRevision": (frames.locals[-1]["frame"]["epoch"] if frames is not None and frames.locals else 0),
            "stage": node["id"],
        }
        if binding is not None and binding.occurrence is not None:
            rec["planRevision"] = binding.occurrence["planRevision"]
        rec["entered"] = entered
        rec["acceptance"] = acceptance
        rec["post"] = post
        rec["effect"] = projection["effect"]
        if not is_undefined(projection.get("receiptId", UNDEFINED)):
            rec["receiptId"] = projection["receiptId"]
        rec["detail"] = None if phase == "disposition" else projection.get("detail")
        rec["sources"] = [] if phase == "disposition" else list(sources)
        rec["reason"] = (
            "WORKFLOW_OBSERVER_FAILED" if scope.diagnostic
            else ("WORKFLOW_NODE_CANDIDATE" if value is not None and value["status"] == "COMPLETE" else "WORKFLOW_NODE_OBSERVATION")
        )
        rec["delivery"] = (
            scope.delivery if phase == "disposition"
            # TS `runtime.control.evidence === undefined ? 'not-required' : 'pending'`（node.ts:152）：
            # 只有缺失豁免（HYG2；null 已于校验期拒绝，本行不可达 null 形态，按源码口径对齐）。
            else ("not-required" if is_undefined(runtime.control.get("evidence", UNDEFINED)) else "pending")
        )
        if value is not None:
            rec["outcome"] = redact(value)
        if candidate_seq is not None and phase != "candidate":
            rec["candidateSeq"] = candidate_seq
        return rec

    def emit(phase: str, value: dict | None = None) -> bool:
        nonlocal enter_record, candidate_seq
        if not scope.ticket.event(scope.owner):
            return False
        rec = record(phase, "pending", value)
        if phase == "enter":
            enter_record = True
            runtime.note_node(rec, scope)
        if phase == "candidate":
            candidate_seq = rec["seq"]
        return runtime.deliver(scope, rec)

    def reject_if_complete(code: str) -> None:
        nonlocal result
        if result["status"] == "COMPLETE":
            result = managed_failure(code)

    actual: dict | None = None
    pre_entered = False
    try:
        frames = runtime.frames(scope)
        requirements = runtime.requirements(node)
        if frames is None or requirements is None or not parent_open():
            raise RuntimeError("WORKFLOW_NODE_ADMISSION")
        scope.bound = frames
        local = frames.locals[-1]["frame"] if frames.locals else None
        if local is None:
            raise RuntimeError("WORKFLOW_NODE_FRAME")
        if binding is not None and not current():
            raise RuntimeError("WORKFLOW_CURRENTNESS")
        # TS：accept(binding ? runtime.guarded(initial) : initial()) —— accept 是同步快照，
        # 非绑定 initial() 返回 Promise 时 snapshotOutcome 判非法（node.ts:173-174）；
        # 引擎侧 runtime.sync()（runtime.ts:34-38）只观察拒绝不等待——Python 以 ensure_future
        # 消费协程，避免「coroutine never awaited」告警。
        raw_initial = runtime.guarded(initial) if binding is not None else initial()
        if inspect.isawaitable(raw_initial):
            task = asyncio.ensure_future(raw_initial)
            task.add_done_callback(lambda done: done.exception())
            raw_initial = task
        assembled = snapshot_outcome(raw_initial)
        if assembled["status"] != "COMPLETE":
            result = assembled
            raise RuntimeError("WORKFLOW_INPUT")
        input_value = assembled["value"]
        prepared = True
        if binding is not None and not current():
            raise RuntimeError("WORKFLOW_CURRENTNESS")

        constraints: list[str] = []
        capabilities: list[str] = []
        feedback_revision = 0
        if node.get("context") is not None:
            projected = runtime.guarded(lambda: node["context"](input_value))
            if (
                not isinstance(projected, dict)
                or not isinstance(projected.get("constraints"), list)
                or not isinstance(projected.get("capabilities"), list)
                or len(projected["constraints"]) + len(projected["capabilities"]) > 4096
                or any(not bounded_text(x) for x in projected["constraints"])
                or any(not bounded_text(x) for x in projected["capabilities"])
                or not is_safe_integer(projected.get("feedbackRevision"))
                or projected.get("feedbackRevision", -1) < 0
            ):
                raise RuntimeError("WORKFLOW_CONTEXT_INVALID")
            context_bytes = 0
            for item in [*projected["constraints"], *projected["capabilities"]]:
                context_bytes += _string_bytes(json_stringify(item)) + 1
                if context_bytes > 65536:
                    raise RuntimeError("WORKFLOW_CONTEXT_LIMIT")
            constraints = list(projected["constraints"])
            capabilities = list(projected["capabilities"])
            feedback_revision = projected["feedbackRevision"]
            if not current():
                raise RuntimeError("WORKFLOW_CURRENTNESS")
        raw: list = []
        if node.get("knowledge") is not None:
            observed = snapshot_outcome(await _maybe(node["knowledge"](input_value, context)))
            if observed["status"] != "COMPLETE":
                result = observed
                raise RuntimeError("WORKFLOW_KNOWLEDGE")
            raw = observed["value"]
            if not current():
                raise RuntimeError("WORKFLOW_CURRENTNESS")
        max_items = options["knowledge"]["maxItems"]
        if (
            not isinstance(raw, list)
            or len(raw) > max_items
            or any(
                not isinstance(x, dict)
                or not bounded_text(x.get("key"))
                or not isinstance(x.get("source"), dict)
                or not bounded_text(x["source"].get("id"))
                or not bounded_text(x["source"].get("scope"))
                or not bounded_text(x["source"].get("revision"))
                for x in raw
            )
        ):
            raise RuntimeError("WORKFLOW_KNOWLEDGE_LIMIT")
        resolution = runtime.guarded(
            lambda: resolve_evidence(requirements, raw, local["context"], options["knowledge"], max_items)
        )
        if not resolution.get("complete") or any(x["status"] != "resolved" for x in resolution["items"]) or not current():
            raise RuntimeError("WORKFLOW_KNOWLEDGE")
        scope.resolved = resolution
        projected_sources: list[dict] = []
        source_bytes = 2
        for item in resolution["items"]:
            for evidence in item.get("evidence", ()):
                source = {
                    "key": item["key"],
                    "id": evidence["source"]["id"],
                    "scope": evidence["source"]["scope"],
                    "revision": evidence["source"]["revision"],
                    "status": item["status"],
                }
                # 与 json_stringify 同一条对象口径（RV-M01-2）：键序/键名/重名规则一致。
                source_bytes += _string_bytes(_json_object(list(source.items()))) + 1
                if source_bytes > 65536 - 2048:
                    raise RuntimeError("WORKFLOW_SOURCE_LIMIT")
                projected_sources.append(source)
        sources = projected_sources

        def view(stage: str) -> dict:
            remaining = runtime.ledger.remaining()
            return {
                "runId": runtime.run_id,
                "scopeId": scope.id,
                "goal": node["goal"],
                "stage": stage,
                "factRevision": local["epoch"],
                "knowledge": resolution,
                "capabilities": capabilities,
                "constraints": constraints,
                "feedbackRevision": feedback_revision,
                "progress": runtime.progress(scope.parent_id),
                "remaining": {
                    "calls": remaining["calls"],
                    "steps": remaining["steps"],
                    "work": remaining["work"],
                    "events": remaining["events"],
                    "localWork": runtime.local_remaining(scope),
                    "maxDescendantDepth": context.remaining()["maxDescendantDepth"],
                    **runtime.clock.remaining(),
                },
            }

        before_view = view("before")
        if not parent_open():
            raise RuntimeError("WORKFLOW_NODE_ADMISSION")
        pre_entered = True
        pre = snapshot_outcome(await _maybe(node["before"](input_value, context, before_view)))
        if pre["status"] != "COMPLETE":
            result = pre
            raise RuntimeError("WORKFLOW_PRE_REJECT")
        if not current():
            raise RuntimeError("WORKFLOW_CURRENTNESS")
        # enter 记录不代表实际调用；若证据交付使当前性失效，禁止调用。
        if not emit("enter") or not current():
            raise RuntimeError("WORKFLOW_NODE_ADMISSION")
        run_view = view("run")
        if not parent_open():
            raise RuntimeError("WORKFLOW_NODE_ADMISSION")
        entered = True
        post = "pending"
        try:
            result = snapshot_outcome(await _maybe(node["run"](input_value, context, run_view)))
            actual = {"kind": "returned", "outcome": result}
        except Exception:
            clock_reason = runtime.clock.reason
            kind = "cancelled" if clock_reason == "cancelled" else ("timeout" if clock_reason is not None else "exception")
            actual = {"kind": kind, "code": "WORKFLOW_EXECUTION_FAILED"}
            result = managed_failure("WORKFLOW_EXECUTION_FAILED")
        if not current() and result["status"] == "COMPLETE":
            result = stale()
    except Exception:
        if result["status"] == "COMPLETE":
            result = managed_failure("WORKFLOW_NODE_INVALID")
    finally:
        outstanding = await _maybe(close_attempt())
        if outstanding and result["status"] == "COMPLETE":
            result = stale()
        if entered and actual is not None and prepared:
            terminal = runtime.terminal(scope, None, frames, True)
            try:
                observed = snapshot_outcome(await _maybe(node["after"](input_value, actual, terminal["context"])))
                post = "passed" if observed["status"] == "COMPLETE" else "failed"
                if observed["status"] != "COMPLETE" and result["status"] == "COMPLETE":
                    result = observed
            except Exception:
                post = "failed"
                reject_if_complete("WORKFLOW_POST_FAILED")
            finally:
                if await terminal["close"]():
                    post = "unknown"
                    reject_if_complete("WORKFLOW_TERMINAL_READ_FAILED")
            if not current() and result["status"] == "COMPLETE":
                result = stale()
            try:
                if node.get("cleanup") is not None:
                    await _maybe(node["cleanup"](input_value, actual))
            except Exception:
                reject_if_complete("WORKFLOW_CLEANUP_FAILED")
            if not current() and result["status"] == "COMPLETE":
                result = stale()
            try:
                def run_project() -> Any:
                    if inspect.iscoroutinefunction(node["project"]):
                        raise RuntimeError("WORKFLOW_ASYNC_PROJECT")
                    return node["project"](actual)

                def validate_project(value: Any) -> Any:
                    if (
                        not isinstance(value, dict)
                        or value.get("effect") not in ("none", "committed", "unknown", "not-applicable")
                        or (
                            # TS `value.receiptId !== undefined && (!boundedText || bytes>128)`
                            # （node.ts:271）：显式 null 必须拒绝，只有缺失豁免（RV2-W02-3）。
                            not is_undefined(value.get("receiptId", UNDEFINED))
                            and (not bounded_text(value["receiptId"]) or utf8_byte_length(value["receiptId"]) > 128)
                        )
                    ):
                        raise RuntimeError("WORKFLOW_PROJECT_INVALID")
                    return value

                p = runtime.guarded(run_project, validate_project)
                projection = {"effect": p["effect"]}
                # TS `...(p.receiptId === undefined ? {} : { receiptId: p.receiptId })`（node.ts:274）。
                if not is_undefined(p.get("receiptId", UNDEFINED)):
                    projection["receiptId"] = p["receiptId"]
                projection["detail"] = None
                try:
                    projection["detail"] = safe_detail(p.get("detail"), 65536 - len(json_stringify(sources).encode("utf-8")) - 2048)
                except Exception:
                    reject_if_complete("WORKFLOW_PROJECT_INVALID")
            except Exception:
                projection = dict(default_projection)
                reject_if_complete("WORKFLOW_PROJECT_INVALID")
            if projection["effect"] == "unknown":
                reject_if_complete("WORKFLOW_EFFECT_UNKNOWN")
            if not current() and result["status"] == "COMPLETE":
                result = stale()
            emit_value = actual["outcome"] if actual["kind"] == "returned" else managed_failure(actual["code"])
            if not emit("actual", emit_value):
                reject_if_complete("WORKFLOW_EVIDENCE_FAILED")
        else:
            if pre_entered and prepared and node.get("cleanup") is not None:
                try:
                    await _maybe(node["cleanup"](input_value, {"kind": "unsettled", "code": "WORKFLOW_PRE_REJECT"}))
                except Exception:
                    reject_if_complete("WORKFLOW_CLEANUP_FAILED")
            # 已输出 enter 时复用实际观察记录，不增加第五条。
            if enter_record:
                emit("actual", result)
            else:
                emit("pre-reject", result)
        if result["status"] == "COMPLETE" and (not current() or runtime.critical_failed):
            result = stale()
        if binding is not None and result["status"] == "COMPLETE":
            try:
                if is_undefined(resolution) or resolution is None:
                    reject_if_complete("WORKFLOW_OUTPUT")
                else:
                    encoded = snapshot_outcome(
                        await _maybe(runtime.guarded(lambda: binding.encode(result["value"], resolution)))
                    )
                    if encoded["status"] != "COMPLETE":
                        result = encoded
            except Exception:
                reject_if_complete("WORKFLOW_OUTPUT")
            if result["status"] == "COMPLETE" and not current():
                result = stale()
        if not emit("candidate", result):
            reject_if_complete("WORKFLOW_EVIDENCE_FAILED")
        if result["status"] == "COMPLETE" and (not current() or runtime.critical_failed):
            result = stale()
        if scope.ticket.event(scope.owner):
            if not scope.ticket.close(scope.owner):
                result = managed_failure("WORKFLOW_DURABLE_ADMISSION")
            else:
                acceptance = (
                    "accepted" if result["status"] == "COMPLETE"
                    else ("stale" if result["status"] == "UNKNOWN" else "rejected")
                )
                runtime.note_node(record("disposition", acceptance, result), scope)
        else:
            reject_if_complete("WORKFLOW_EVENT_BUDGET")
            if not scope.ticket.close(scope.owner):
                result = managed_failure("WORKFLOW_DURABLE_ADMISSION")
    return result
