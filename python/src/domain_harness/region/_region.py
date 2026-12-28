"""动态区域运行时（TS ``workflow-region.ts`` 的逐行移植）。

三通道失败纪律（CTRL-ERR-10）：
- ``fail(code)`` = 受控 FAILED（``managedFailure``，默认码 ``WORKFLOW_REGION_INVALID``）；
- 同步异常（定义校验、``initLayout``、``proposal`` 解析等）由 ``region_operation`` 的
  try/except 收敛为 ``WORKFLOW_REGION_INVALID``，或穿透到节点 envelope；
- ``_stale()`` 是明文 UNKNOWN（``WORKFLOW_REGION_STALE`` / ``Current region obligations
  not accepted``），绝不能转成 FAILED/COMPLETE。
"""
from __future__ import annotations

import asyncio
import inspect
import uuid
from typing import Any, Callable

from domain_harness.base._sentinel import UNDEFINED, is_undefined
from domain_harness.base._utf import utf16_length
from domain_harness.decision._evidence import invalidate_evidence, resolve_evidence
from domain_harness.decision._semantic import dense, opaque_id, valid_limit
from domain_harness.model import _wire as model_wire
from domain_harness.session._composition import (
    borrow_region_scope,
    capture_region_structure,
    guard_bound_factory,
    has_flow_decision,
    prepare_region_proofs,
    region_disposition,
    region_observation_sequence,
    region_operation,
    region_replay_safe,
    verify_region_proofs,
)
from domain_harness.session._resource import knowledge_scan_work, lease_scan_work
from domain_harness.session._runtime import json_stringify, managed_failure, snapshot_outcome

from domain_harness.region._capabilities import _read_js_prop, capability_data, invoke_capability
from domain_harness.region._common import freeze, js_trim, same_value
from domain_harness.region._proposal import candidate, node_proposal, proposal
from domain_harness.region._slots import SlotLeaseScope, slot_declarations

FAIL_DEFAULT = "WORKFLOW_REGION_INVALID"
STALE_CODE = "WORKFLOW_REGION_STALE"
STALE_MESSAGE = "Current region obligations not accepted"


class _RegionError(Exception):
    """与 JS ``new Error(code)`` 等价的同步业务异常。"""


def ok(value: Any) -> dict:
    return {"status": "COMPLETE", "value": value}


def fail(code: str = FAIL_DEFAULT) -> dict:
    return managed_failure(code)


def _stale() -> dict:
    """``workflow-region.ts:22``：明文 UNKNOWN，不是 managedFailure。"""
    return {"status": "UNKNOWN", "reason": {"code": STALE_CODE, "message": STALE_MESSAGE}}


async def _await_value(value: Any) -> Any:
    if inspect.isawaitable(value):
        return await value
    return value


def _start_settlement(outcome: Any) -> Any:
    """把 refresh 回调结果按 TS ``Promise.resolve(...).catch(() => fail())`` 的时序启动。

    JS async 函数一调用就同步执行到首个 await：协程以 ``send(None)`` 在调用处（写租约
    内）跑同步前缀 —— 未挂起即结束（``StopIteration``）则结果就是返回值；挂在首个
    await 处则剩余部分照旧交给事件循环（挂起后的协程仍可被 ``await``，异常经
    ``.catch`` 语义映射为 ``fail()``）。同步前缀里的异常等价于 JS async 函数在首个
    await 前抛出 —— 返回 rejected promise，同样经 ``.catch`` 收敛为 ``fail()``，
    **不得**向外传播。同步（非 awaitable）回调的返回值原样包装；其同步异常由调用方
    write_callback 的「无 catch」结构穿出（RV-W03-2）。
    """
    if inspect.iscoroutine(outcome):
        try:
            outcome.send(None)
        except StopIteration as done:
            async def _done(value: Any = done.value) -> Any:
                return value

            return _done()
        except Exception:
            async def _rejected() -> Any:
                return fail()

            return _rejected()

        # 挂起在首个 await 处：剩余部分交给事件循环。挂起后的协程 cr_await 非空，
        # 直接 await 会抛 "coroutine is being awaited already" —— 以 Task 驱动
        # （Task 用 send(None) 恢复，等价 JS 把 promise 续接到事件循环）。
        async def _settle(started: Any = outcome) -> Any:
            try:
                return await asyncio.ensure_future(started)
            except Exception:
                return fail()

        return _settle()
    if inspect.isawaitable(outcome):
        async def _settle_awaitable(started: Any = outcome) -> Any:
            try:
                return await started
            except Exception:
                return fail()

        return _settle_awaitable()

    async def _done_sync(value: Any = outcome) -> Any:
        return value

    return _done_sync()


def _is_array(v: Any) -> bool:
    return isinstance(v, list)


def _falsy(value: Any) -> bool:
    """TS ``!value``：undefined、null、False、0、NaN、空串/空容器为假。"""
    if is_undefined(value) or value is None or value is False:
        return True
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value == 0
    if isinstance(value, str):
        return value == ""
    if isinstance(value, (list, tuple, dict)):
        return len(value) == 0
    return False


def _valid_limits(l: Any) -> bool:
    """``workflow-region.ts:40-43``。"""
    return (
        bool(l)
        and valid_limit(l.get("maxWork"), 2**31 - 1)
        and valid_limit(l.get("maxDescendantDepth"), 256)
        and valid_limit(l.get("maxCandidateBytes"), 1048576) and l.get("maxCandidateBytes") > 0
        and valid_limit(l.get("maxProjectionBytes"), 1048576)
        and valid_limit(l.get("maxJsonDepth"), 32)
        and valid_limit(l.get("maxJsonItems"), 8192) and l.get("maxJsonItems") > 0
        and valid_limit(l.get("maxNodes"), 256)
        and valid_limit(l.get("maxBindings"), 2048)
        and valid_limit(l.get("maxEdits"), 128)
    )


def _live(n: Any) -> bool:
    return n["state"] not in ("removed", "skipped")


def _pending(n: Any) -> bool:
    return n["state"] in ("pending", "stale")


def _sources_applicable(entry: Any, frame: dict) -> bool:
    """``workflow-region.ts:46-50``。"""
    context = frame["context"]
    if entry.get("scope") != context.get("scope"):
        return False
    revisions = context.get("revisions") or {}
    as_of = context.get("asOf", UNDEFINED)
    for s in entry.get("sources", ()):
        if s.get("scope") != context.get("scope") or revisions.get(s.get("id")) != s.get("revision"):
            return False
        validity = s.get("validity", UNDEFINED)
        if not is_undefined(validity):
            if is_undefined(as_of):
                return False
            if not (validity["from"] <= as_of < validity["until"]):
                return False
    return True


def _source_current(entry: Any, frame: dict) -> bool:
    """``workflow-region.ts:51-53``。"""
    return entry.get("epoch") == frame["epoch"] and _sources_applicable(entry, frame)


def _same_source(a: Any, b: Any) -> bool:
    """``workflow-region.ts:54-59``：``Object.is`` 值相等 + evidenceKeys 互相包含 + 来源逐一等价。"""
    if a.get("slot") is not b.get("slot") or not same_value(a.get("value"), b.get("value")):
        return False
    a_keys, b_keys = a.get("evidenceKeys", ()), b.get("evidenceKeys", ())
    if len(a_keys) != len(b_keys) or any(k not in b_keys for k in a_keys):
        return False
    a_sources, b_sources = a.get("sources", ()), b.get("sources", ())
    if len(a_sources) != len(b_sources):
        return False

    def validity_of(s: Any, field: str) -> Any:
        validity = s.get("validity")
        return None if validity is None or is_undefined(validity) else validity.get(field)

    return all(
        any(t["id"] == s["id"] and t["scope"] == s["scope"] and t["revision"] == s["revision"]
            and validity_of(t, "from") == validity_of(s, "from")
            and validity_of(t, "until") == validity_of(s, "until") for t in b_sources)
        for s in a_sources
    )


def _remap(ref: Any, aliases: dict[str, str]) -> Any:
    """``workflow-region.ts:60-62``。"""
    if ref.get("kind") == "result":
        mapped = aliases.get(ref["node"])
        return freeze({**ref, "node": ref["node"] if mapped is None else mapped})
    return ref


def _bounded_names(values: Any, max: int) -> bool:
    """``workflow-region.ts:63-65``。"""
    return (
        _is_array(values) and len(values) <= max and dense(values)
        and len(set(values)) == len(values) and all(opaque_id(v) for v in values)
    )


def _identity_index(nodes: list[Any], item: Any) -> int:
    """TS ``Array.prototype.indexOf``：按对象身份。"""
    for i, candidate_node in enumerate(nodes):
        if candidate_node is item:
            return i
    return -1


class Region:
    """区域只维护有界顺序、当前数据流和真实节点义务（``workflow-region.ts:74``）。"""

    def __init__(self, root: Any, d: Any, input: Any, initial: Any = UNDEFINED,
                 capture: Callable[[Any], bool] | None = None) -> None:
        self.root = root
        self.d = d
        self.input = input
        self.initial = initial
        self.capture = capture
        self.id: str = root.scope_id
        self.limits: Any = d["limits"]
        self.allowed: dict[str, Any] = {}
        self.leases = SlotLeaseScope(
            lambda: None if root.signal.aborted else self._frame
        )
        self.gaps: dict[str, Any] = {}
        self.requirements: Any = tuple(d["requiredKnowledge"]) + tuple(d["optionalKnowledge"])
        self.options: Any = {"knowledge": d["knowledge"], "current": d["current"]}
        self._frame: dict | None = None
        self._facts: Any = None
        self._context: dict[str, Any] = {}
        self._nodes: list[Any] = []
        self._revision = 0
        self._edits: list[Any] = []
        self._feedback = 0
        self._initialized = False
        self._no_progress = 0
        self._replays = 0
        self._max_no_progress = 0
        self._fact_revision = 0
        self._plan_origin: Any = None
        self._flow_topology: dict[str, str] = {}
        self.final_proof: Any = None

    # -- 预算公式 ------------------------------------------------------------

    @property
    def structural_work(self) -> int:
        l = self.limits
        return 1 + -(-l["maxCandidateBytes"] // 256) + 4 * (l["maxJsonItems"] + l["maxNodes"] + l["maxBindings"] + l["maxEdits"])

    @property
    def view_work(self) -> int:
        l = self.limits
        return 1 + -(-l["maxProjectionBytes"] // 256) + 4 * (l["maxJsonItems"] + l["maxBindings"]) + lease_scan_work(l["maxBindings"])

    @property
    def graph_work(self) -> int:
        return 1 + 4 * (self.d["knowledge"]["maxItems"] + 16384)

    # -- 结构捕获与事件 --------------------------------------------------------

    def _capture_structure(self, phase: str, candidate_seq: Any = None,
                           rebound: Any = ()) -> None:
        """``workflow-region.ts:115-125``。"""

        def project() -> dict:
            nodes = [
                {
                    "instanceId": n["id"], "definitionId": n["capability"]["id"], "section": n["section"],
                    "required": n["required"], "state": n["state"],
                    "input": {key: ({"kind": "literal"} if ref["kind"] == "literal" else dict(ref))
                              for key, ref in n["node"]["input"].items()},
                }
                for n in self._nodes
            ]
            next_topology = {n["instanceId"]: json_stringify(n) for n in nodes}
            upsert = [n for n in nodes if phase == "initial" or self._flow_topology.get(n["instanceId"]) != next_topology.get(n["instanceId"])]
            removed = [k for k in self._flow_topology if k not in next_topology]
            self._flow_topology = next_topology
            return {
                "candidateSeq": None if candidate_seq is None else candidate_seq,
                "origin": None if candidate_seq is None else self._plan_origin,
                "upsert": upsert,
                "removed": removed,
                "rebound": [dict(x) for x in rebound],
                "order": [n["instanceId"] for n in nodes],
            }

        capture_region_structure(self.root, self.id, phase, self._revision, self._fact_revision, project)

    def _event(self, action: str, before: int, after: int, reason: str, detail: Any = None) -> dict:
        """``workflow-region.ts:126-128``。"""
        return {
            "regionId": self.id, "action": action, "beforeRevision": before,
            "afterRevision": after, "reason": reason, "detail": detail,
        }

    def _set_frame(self, frame: dict) -> None:
        self._frame = frame

    # -- 条目与证明 --------------------------------------------------------------

    def _entries(self, nodes: Any = None, context: Any = None) -> dict[str, Any]:
        """``workflow-region.ts:131-137``。"""
        nodes = self._nodes if nodes is None else nodes
        context = self._context if context is None else context
        out = dict(context)
        for n in nodes:
            if n["state"] == "accepted":
                for name, entry in (n.get("outputs") or {}).items():
                    out[n["id"] + "/" + name] = entry
        return out

    def _proofs(self, nodes: Any = None) -> list[Any]:
        """``workflow-region.ts:138-147``：按身份去重，插入序。"""
        nodes = self._nodes if nodes is None else nodes
        proofs: dict[int, Any] = {}
        for n in nodes:
            if n["state"] == "accepted":
                if not n.get("obligation"):
                    raise _RegionError("WORKFLOW_OBLIGATION_MISSING")
                child_proof = n.get("childProof")
                if child_proof:
                    proofs[id(child_proof)] = child_proof
                for proof in n["obligation"].get("children") or ():
                    proofs[id(proof)] = proof
                if len(proofs) > 256:
                    raise _RegionError("WORKFLOW_CHILD_PROOF_LIMIT")
        return list(proofs.values())

    def _obligations_current(self, frame: dict, nodes: Any = None) -> bool:
        """``workflow-region.ts:148-155``。"""
        nodes = self._nodes if nodes is None else nodes
        links = 0
        for n in nodes:
            if n["state"] == "accepted":
                proof = n.get("obligation")
                if not proof:
                    return False
                links += len(proof.get("sources", ())) + len(proof.get("evidenceKeys", ()))
                if links > 16384 or not _source_current(proof, frame):
                    return False
        return True

    def _current_entries(self, frame: dict, proofs_checked: bool = False) -> dict[str, Any]:
        """``workflow-region.ts:156-158``。"""
        return {
            key: entry for key, entry in self._entries().items()
            if _source_current(entry, frame)
            and (proofs_checked or verify_region_proofs(self.root, entry.get("children") or ()))
        }

    # -- 视图 ----------------------------------------------------------------

    def _view(self, reader: Any, remaining: Any, stage: str, frame: dict) -> Any:
        """``workflow-region.ts:159-170``；元数据只计结构名称（不含 knowledge 与 reader）。"""
        results_plain = [
            {"node": n["id"], "slots": list((n.get("outputs") or {}).keys())}
            for n in self._nodes if n["state"] == "accepted"
        ]
        progress_plain = [
            {"instanceId": n["id"], "definitionId": n["capability"]["id"], "state": n["state"]}
            for n in self._nodes
        ]
        view_data: dict[str, Any] = {
            "runId": self.root.run_id,
            "scopeId": self.root.scope_id,
            "regionId": self.id,
            "goal": self.d["goal"],
            "stage": stage,
            "factRevision": frame["epoch"],
            "planRevision": self._revision,
            "knowledge": self._facts,
            "capabilities": list(self.allowed.keys()),
            "constraints": self.d["constraints"],
            "progress": [freeze(item) for item in progress_plain],
            "feedbackRevision": self._feedback,
            "remaining": remaining,
            "slots": list(self._context.keys()),
            "results": [freeze(item) for item in results_plain],
            "reader": reader,
        }
        metadata = {k: v for k, v in view_data.items() if k not in ("knowledge", "reader")}
        metadata["progress"] = progress_plain
        metadata["results"] = results_plain
        if len(json_stringify(metadata).encode("utf-8")) > self.limits["maxProjectionBytes"]:
            raise _RegionError("WORKFLOW_REGION_VIEW_LIMIT")
        return freeze(view_data)

    async def _with_view(self, frame: dict, remaining: Any, stage: str,
                         callback: Callable[[Any], Any], prepaid: Callable[[], bool] | None = None) -> dict:
        """``workflow-region.ts:171-184``。"""
        check = prepaid if prepaid is not None else (lambda: verify_region_proofs(self.root, self._proofs()))
        if not self._obligations_current(frame) or not check():
            return _stale()
        lease = self.leases.view_lease(
            self._current_entries(frame, True), self.limits["maxBindings"],
            lambda fn: guard_bound_factory(self.root, fn),
        )
        actual: Any
        try:
            try:
                actual = callback(self._view(lease.reader, remaining, stage, frame))
            except Exception:
                return fail()
            finally:
                lease.close()
            try:
                result = snapshot_outcome(await _await_value(actual))
                return result if lease.valid() and (stage == "clarify" or check()) \
                    else fail("WORKFLOW_SLOT_CLOSED")
            except Exception:
                return fail()
        finally:
            pass

    # -- 节点创建与数据流静态校验 -------------------------------------------------

    def _create(self, p: Any, section: int, required: bool, aliases: dict[str, str]) -> Any:
        """``workflow-region.ts:185-193``。"""
        if p["alias"] in aliases:
            raise _RegionError("WORKFLOW_ALIAS_DUPLICATE")
        capability = self.allowed.get(p["capability"])
        if not capability or (not is_undefined(p.get("initial", UNDEFINED)) and capability["kind"] != "region"):
            raise _RegionError("WORKFLOW_CAPABILITY_DENIED")
        node_input = freeze({name: _remap(ref, aliases) for name, ref in p["input"].items()})
        node_id = str(uuid.uuid4())
        aliases[p["alias"]] = node_id
        return freeze({
            "id": node_id, "section": section, "required": required, "capability": capability,
            "node": freeze({**p, "input": node_input}), "state": "pending", "attempt": 0,
        })

    def _validate(self, nodes: Any, context: Any) -> bool:
        """``workflow-region.ts:194-223``：数据流静态校验。"""
        if len(nodes) + self._replays > self.limits["maxNodes"]:
            return False
        bindings = 0
        visible = len(context)
        prior: dict[str, Any] = {}
        for n in nodes:
            if not _live(n):
                continue
            data = capability_data(n["capability"])
            if data is None:
                return False
            declared = slot_declarations(data.inputs, self.limits["maxBindings"])
            outputs = slot_declarations(data.outputs, self.limits["maxBindings"])
            visible += len(outputs)
            if visible > self.limits["maxBindings"]:
                return False
            refs = list(n["node"]["input"].items())
            bindings += len(refs)
            if len(refs) != len(declared) or bindings > self.limits["maxBindings"]:
                return False
            for name, ref in refs:
                token = declared.get(name)
                if not token:
                    return False
                if ref["kind"] == "literal":
                    if guard_bound_factory(self.root, lambda: self.leases.literal(token, ref["value"]))["status"] != "COMPLETE":
                        return False
                elif ref["kind"] == "context":
                    entry = context.get(ref["slot"])
                    if (entry.get("slot") if entry is not None else None) is not token:
                        return False
                else:
                    producer = prior.get(ref["node"])
                    producer_data = capability_data(producer["capability"]) if producer is not None else None
                    producer_token = producer_data.outputs.get(ref["slot"]) if producer_data is not None else None
                    accepted_entry = (producer.get("outputs") or {}).get(ref["slot"]) \
                        if producer is not None and producer["state"] == "accepted" else None
                    if not producer or producer_token is not token \
                            or (producer["state"] == "accepted"
                                and (accepted_entry is None or accepted_entry.get("slot") is not token)):
                        return False
            prior[n["id"]] = n
        return True

    def _init_layout(self, context: Any) -> list[Any]:
        """``workflow-region.ts:224-265``；抛异常由 region_operation 收敛。"""
        d = self.d
        constraints = d["constraints"]
        goal = d["goal"]
        if (
            not opaque_id(d["id"]) or not isinstance(goal, str) or _falsy(_js_trim_text(goal))
            or utf16_length(goal) > 1024
            or not _is_array(d["capabilities"]) or len(d["capabilities"]) > self.limits["maxNodes"]
            or not dense(d["capabilities"])
            or not _is_array(d["layout"]) or len(d["layout"]) > self.limits["maxNodes"]
            or not dense(d["layout"])
            or not _is_array(constraints) or len(constraints) > 4096
            or any(not isinstance(c, str) or utf16_length(c) > 1024 for c in constraints)
            or (d["replay"] not in ("never", "pure-read-only"))
        ):
            raise _RegionError("WORKFLOW_REGION_INVALID")
        for c in d["capabilities"]:
            if capability_data(c) is None or c["id"] in self.allowed:
                raise _RegionError("WORKFLOW_CAPABILITY_DENIED")
            self.allowed[c["id"]] = c
        slot_declarations(d["contextSlots"], self.limits["maxBindings"])
        candidate(d["layout"], self.limits)
        if not is_undefined(self.initial):
            candidate(self.initial, self.limits)
        ids: set[str] = set()
        aliases: dict[str, str] = {}
        nodes: list[Any] = []
        initial: Any = self.initial
        initial_seed: Any = () if is_undefined(initial) or initial is None else initial
        for section, part in enumerate(d["layout"]):
            if not opaque_id(part["id"]) or part["id"] in ids:
                raise _RegionError("WORKFLOW_LAYOUT_INVALID")
            ids.add(part["id"])
            if part["kind"] == "anchor":
                nodes.append(self._create(node_proposal(candidate(part["node"], self.limits), self.limits),
                                          section, True, aliases))
            elif part["kind"] == "gap":
                templates: dict[str, Any] = {}
                seed = part["seed"]
                raw_templates = part["templates"]
                if not _bounded_names(seed, self.limits["maxNodes"]) or not _is_array(raw_templates) \
                        or len(raw_templates) > self.limits["maxNodes"]:
                    raise _RegionError("WORKFLOW_LAYOUT_INVALID")
                for raw in raw_templates:
                    p = node_proposal(candidate(raw, self.limits), self.limits)
                    if p["alias"] in templates or p["capability"] not in self.allowed:
                        raise _RegionError("WORKFLOW_LAYOUT_INVALID")
                    templates[p["alias"]] = p
                self.gaps[part["id"]] = {"id": part["id"], "section": section, "templates": templates}
                for name in seed:
                    p = templates.get(name)
                    if not p:
                        raise _RegionError("WORKFLOW_TEMPLATE_INVALID")
                    nodes.append(self._create(p, section, False, aliases))
                for raw in initial_seed:
                    nodes.append(self._create(node_proposal(candidate(raw, self.limits), self.limits),
                                              section, False, aliases))
                initial = None
            else:
                raise _RegionError("WORKFLOW_LAYOUT_INVALID")
        if (initial is not None and not is_undefined(initial) and len(initial) > 0) \
                or not self._validate(nodes, context):
            raise _RegionError("WORKFLOW_LAYOUT_INVALID")
        return nodes

    # -- refresh ----------------------------------------------------------------

    async def refresh(self) -> dict:
        """``workflow-region.ts:266-353``。"""
        work = self.structural_work + self.view_work + 3 * self.graph_work \
            + knowledge_scan_work(self.d["knowledge"]["maxItems"]) + lease_scan_work(self.limits["maxBindings"])

        async def action(frame: dict, left: Any, max_no_progress: int, _check: Any) -> dict:
            self._set_frame(frame)
            self._max_no_progress = max_no_progress
            max_items = self.d["knowledge"]["maxItems"]
            # TS ``this.requirements.map(r => r.key)``（workflow-region.ts:270）：JS 属性
            # 读取——null/undefined 条目抛 V8 同文案 TypeError（由 region_operation 收敛
            # 为 WORKFLOW_REGION_INVALID），非映射条目静默为 UNDEFINED（原始值装箱读取）。
            requirement_keys = [_read_js_prop(r, "key") for r in self.requirements]
            if len(self.requirements) > max_items or len(set(requirement_keys)) != len(requirement_keys):
                return fail("WORKFLOW_REGION_KNOWLEDGE")
            previous = None
            if self._initialized:
                previous = self.leases.view_lease(
                    self._current_entries(frame), self.limits["maxBindings"],
                    lambda fn: guard_bound_factory(self.root, fn),
                )
            settlement: Any = None
            late = {"called": False}

            def write_callback(writer: Any) -> dict:
                nonlocal settlement
                try:
                    view = self._view(previous.reader, left, "refresh", frame) if previous is not None else None
                    wrapped = freeze({"put": lambda name, slot, value:
                                      guard_bound_factory(self.root, lambda: writer["put"](name, slot, value))})
                    # TS ``Promise.resolve(this.d.refresh(...))``（workflow-region.ts:273-283）：
                    # JS async 函数一调用就同步执行到首个 await —— 同步前缀里的 writer.put
                    # 在写租约开启期间执行并成功；await 之后的 put 两端都是 SLOT_CLOSED。
                    # Python 对协程以 ``send(None)`` 在租约内启动同步前缀；同步回调直接调用。
                    # 回调同步抛出时本回调无 catch（:273-281），异常穿出 write 的 execute
                    # 收敛为 WORKFLOW_SLOT_INVALID，refresh 再映射为 WORKFLOW_SLOT_CLOSED。
                    outcome = self.d["refresh"](self.input, self.root, view, wrapped)
                finally:
                    if previous is not None:
                        previous.close()
                settlement = _start_settlement(outcome)
                return ok(settlement)

            def mark_late() -> None:
                late["called"] = True

            stage = self.leases.write(self.d["contextSlots"], self.limits["maxBindings"],
                                      write_callback, False, mark_late)
            if previous is not None:
                previous.close()
            settled = fail() if settlement is None else snapshot_outcome(await settlement)
            if stage["status"] != "COMPLETE" or late["called"] \
                    or (previous is not None and not previous.valid()):
                return fail("WORKFLOW_SLOT_CLOSED")
            if settled["status"] != "COMPLETE":
                return settled
            refresh = settled["value"]
            resolved_outcome = guard_bound_factory(
                self.root,
                lambda: ok(resolve_evidence(self.requirements, refresh["observations"],
                                            frame["context"], self.d["knowledge"], max_items)),
            )
            resolved = resolved_outcome.get("value")
            required_ok = False
            if resolved_outcome["status"] == "COMPLETE" and resolved.get("complete"):
                def _resolved_key(r: Any) -> bool:
                    # TS ``x.key === r.key``（workflow-region.ts:290）：``r.key`` 是 JS
                    # 属性读取（同 :270 口径）——宿主条目缺 key 静默为 undefined
                    # （UNDEFINED 哨兵）；null/undefined 条目抛 V8 同文案 TypeError。
                    found = next((x for x in resolved["items"]
                                  if x["key"] == _read_js_prop(r, "key")), None)
                    return found is not None and found["status"] == "resolved"

                required_ok = all(_resolved_key(r) for r in self.d["requiredKnowledge"])
            if resolved_outcome["status"] != "COMPLETE" or not (resolved or {}).get("complete") or not required_ok:
                return fail("WORKFLOW_REGION_KNOWLEDGE")
            entries_outcome = self.leases.context_entries(stage["value"], refresh["slotEvidence"], resolved)
            if entries_outcome["status"] != "COMPLETE":
                return entries_outcome
            changed_list = refresh["changed"]
            if not _is_array(changed_list) or len(changed_list) > max_items or not dense(changed_list) \
                    or len(set(changed_list)) != len(changed_list) \
                    or any(not isinstance(k, str) or _falsy(_js_trim_text(k)) or utf16_length(k) > 1024
                           for k in changed_list):
                return fail("WORKFLOW_REGION_DEPENDENCY")
            changed: dict[str, None] = {k: None for k in changed_list}
            if self._initialized and (self._facts or {}).get("complete"):
                for old in self._facts["items"]:
                    next_item = next((i for i in resolved["items"] if i["key"] == old["key"]), None)
                    if next_item is None or next_item["status"] != old["status"] \
                            or (old["status"] == "resolved" and next_item["status"] == "resolved"
                                and not same_value(old.get("value"), next_item.get("value"))) \
                            or len(old["evidence"]) != len(next_item["evidence"]) \
                            or any(not any(n["source"]["id"] == e["source"]["id"]
                                           and n["source"]["scope"] == e["source"]["scope"]
                                           and n["source"]["revision"] == e["source"]["revision"]
                                           and _validity_field(n["source"], "from") == _validity_field(e["source"], "from")
                                           and _validity_field(n["source"], "until") == _validity_field(e["source"], "until")
                                           for n in next_item["evidence"]) for e in old["evidence"]):
                        changed[old["key"]] = None
            changed_slots: dict[str, None] = {}
            if self._initialized:
                for name, old in self._context.items():
                    nxt = entries_outcome["value"].get(name)
                    if not nxt or not _same_source(old, nxt):
                        changed_slots[name] = None
                        for key in old.get("evidenceKeys", ()):
                            changed[key] = None
                        for key in (nxt or {}).get("evidenceKeys", ()):
                            changed[key] = None
            invalid = invalidate_evidence(
                list(requirement_keys), list(changed), refresh["dependencies"],
                {"maxItems": max_items, "maxDependencies": 16384},
            )
            if not invalid.get("complete"):
                return fail("WORKFLOW_REGION_DEPENDENCY")
            affected = set(invalid["stale"])
            stale_ids: dict[str, None] = {}
            nodes: list[Any] = [] if self._initialized else self._init_layout(entries_outcome["value"])
            replays = self._replays
            obligation_links = 0
            if self._initialized:
                for n in self._nodes:
                    if n["state"] != "accepted":
                        nodes.append(n)
                        continue
                    touched = any(
                        ref["kind"] == "context" and ref["slot"] in changed_slots
                        or ref["kind"] == "result" and ref["node"] in stale_ids
                        for ref in n["node"]["input"].values()
                    )
                    obligation = n.get("obligation")
                    if obligation is None:
                        return fail("WORKFLOW_OBLIGATION_LIMIT")
                    obligation_links += len(obligation.get("sources", ())) + len(obligation.get("evidenceKeys", ()))
                    if obligation_links > 16384:
                        return fail("WORKFLOW_OBLIGATION_LIMIT")
                    has_proof = len(obligation.get("evidenceKeys", ())) > 0
                    child_current = verify_region_proofs(self.root, obligation.get("children") or ())
                    cannot_retain = (
                        touched or not child_current or not _sources_applicable(obligation, frame)
                        or any(k in affected for k in obligation.get("evidenceKeys", ()))
                        or (not has_proof and not n.get("childProof") and len(affected) > 0)
                    )
                    retained = fail() if cannot_retain else self.leases.retain(n.get("outputs") or {}, affected)
                    if retained["status"] == "COMPLETE":
                        nodes.append(freeze({**n, "outputs": retained["value"],
                                             "obligation": freeze({**obligation, "epoch": frame["epoch"]})}))
                        continue
                    actual = region_disposition(self.root, n["id"])
                    data = capability_data(n["capability"])
                    if data is None or data.replay != "pure-read-only" \
                            or (n["capability"]["kind"] == "region"
                                and not (n.get("childProof") or {}).get("replayable", False)) \
                            or actual is None or actual.get("effect") != "none" \
                            or actual.get("acceptance") != "accepted":
                        return _stale()
                    stale_ids[n["id"]] = None
                    replays += 1
                    rest = {k: v for k, v in n.items() if k not in ("outputs", "childProof", "obligation")}
                    nodes.append(freeze({**rest, "state": "stale"}))
            if len(nodes) + replays > self.limits["maxNodes"]:
                return fail("WORKFLOW_REGION_LIMIT")
            progress = (not self._initialized) or len(stale_ids) > 0 or len(changed) > 0 or len(changed_slots) > 0
            nxt = self._revision + (1 if self._initialized and progress else 0)
            out: dict[str, Any] = {
                "value": {
                    "entries": entries_outcome["value"], "facts": resolved, "nodes": nodes,
                    "replays": replays, "next": nxt, "frame": frame, "progress": progress,
                },
                "resolution": resolved,
                "validate": lambda now: self._obligations_current(now, nodes),
            }
            if self._initialized and progress:
                out["event"] = self._event("revalidate", self._revision, nxt, "WORKFLOW_REGION_REFRESH",
                                           {"stale": list(stale_ids)})
            return ok(out)

        result = await region_operation(self.root, work, 1, True, action)
        if result["status"] != "COMPLETE":
            return result
        r = result["value"]
        initial_run = not self._initialized
        self._context = r["entries"]
        self._facts = r["facts"]
        self._nodes = r["nodes"]
        self._replays = r["replays"]
        self._revision = r["next"]
        self._fact_revision = r["frame"]["epoch"]
        self._initialized = True
        if initial_run or r["progress"]:
            self._capture_structure("initial" if initial_run else "committed")
        return ok(r["progress"])

    # -- edit -----------------------------------------------------------------

    async def _edit(self, p: Any) -> dict:
        """``workflow-region.ts:355-421``：编辑批次在 commit 前只改副本，失败保持原状。"""
        l = self.limits
        work = self.structural_work + (self.view_work + self.graph_work) * (1 + len(p["edits"])) + 2 * self.graph_work
        skip_count = sum(1 for e in p["edits"] if e["kind"] == "skip")
        check_calls = 1 + sum(1 for e in p["edits"] if e["kind"] in ("skip", "rebind"))

        async def action(frame: dict, left: Any, _max: int, check: Any) -> dict:
            self._set_frame(frame)
            if (
                p["runId"] != self.root.run_id or p["regionId"] != self.id
                or p["planRevision"] != self._revision or p["factRevision"] != frame["epoch"]
                or self._fact_revision != frame["epoch"]
            ):
                return _stale()
            nodes = list(self._nodes)
            skipped: list[Any] = []
            rebound: list[Any] = []
            aliases: dict[str, str] = {}

            def locate(node_id: str) -> int:
                target = aliases.get(node_id, node_id)
                for i, n in enumerate(nodes):
                    if n["id"] == target:
                        return i
                return -1

            next_pending = next((n["section"] for n in self._nodes if _pending(n)), len(self.d["layout"]))
            previous_anchor = -1
            for n in self._nodes:
                if n["required"] and n["state"] == "accepted" and n["section"] < next_pending:
                    previous_anchor = n["section"]
            cursor = previous_anchor + 1

            def insert(n: Any, before: Any) -> None:
                has_before = not (before is None or is_undefined(before))
                if not has_before:
                    at = next((i for i, x in enumerate(nodes) if x["section"] > n["section"]), -1)
                    if at == -1:
                        at = len(nodes)
                else:
                    at = locate(before)
                if at < 0:
                    raise _RegionError("WORKFLOW_EDIT_ORDER")
                if has_before:
                    target = nodes[at] if at < len(nodes) else None
                    if target is None or target["section"] != n["section"] or not _pending(target):
                        raise _RegionError("WORKFLOW_EDIT_ORDER")
                nodes.insert(at, n)

            for e in p["edits"]:
                if e["kind"] in ("insert", "reuse"):
                    gap = self.gaps.get(e["gap"])
                    if not gap or gap["section"] < cursor:
                        return fail("WORKFLOW_EDIT_GAP")
                    raw = e["node"] if e["kind"] == "insert" else gap["templates"].get(e["template"])
                    if not raw:
                        return fail("WORKFLOW_TEMPLATE_INVALID")
                    created = self._create({**raw, "alias": e["alias"]} if e["kind"] == "reuse" else raw,
                                           gap["section"], False, aliases)
                    insert(created, e.get("before"))
                else:
                    i = locate(e["node"])
                    n = nodes[i] if 0 <= i < len(nodes) else None
                    if not n or not _pending(n) or (e["kind"] != "rebind" and (n["required"] or n["state"] != "pending")):
                        return fail("WORKFLOW_EDIT_TARGET")
                    if e["kind"] == "skip":
                        allowed = await self._with_view(frame, left, "skip",
                                                        lambda view: self.d["canSkip"](n["id"], view))
                        if allowed["status"] != "COMPLETE" or not check():
                            return fail("WORKFLOW_EDIT_POLICY")
                        nodes[i] = freeze({**n, "state": "skipped"})
                        skipped.append(freeze({"instanceId": n["id"], "definitionId": n["capability"]["id"]}))
                    elif e["kind"] == "remove":
                        nodes[i] = freeze({**n, "state": "removed"})
                    elif e["kind"] == "move":
                        nodes.pop(i)
                        insert(n, e.get("before"))
                    elif e["kind"] == "rebind":
                        from_ref = n["node"]["input"].get(e["input"])
                        if not from_ref:
                            return fail("WORKFLOW_EDIT_INPUT")
                        to_ref = _remap(e["to"], aliases)
                        allowed = await self._with_view(
                            frame, left, "rebind",
                            lambda view: self.d["canRebind"](n["id"], e["input"], from_ref, to_ref, view),
                        )
                        if allowed["status"] != "COMPLETE" or not check():
                            return fail("WORKFLOW_EDIT_POLICY")
                        new_input = dict(n["node"]["input"])
                        new_input[e["input"]] = to_ref
                        nodes[i] = freeze({**n, "node": freeze({**n["node"], "input": freeze(new_input)})})
                        if json_stringify(from_ref) != json_stringify(to_ref):
                            rebound.append({"node": n["id"], "input": e["input"]})
                if len(nodes) + self._replays > l["maxNodes"]:
                    return fail("WORKFLOW_REGION_LIMIT")
            if not self._validate(nodes, self._context):
                return fail("WORKFLOW_BINDING_INVALID")
            allowed_admit = await self._with_view(frame, left, "admit",
                                                  lambda view: self.d["admit"](view, p))
            if allowed_admit["status"] != "COMPLETE" or not check():
                return fail("WORKFLOW_EDIT_POLICY")
            progress = len(nodes) != len(self._nodes) or any(
                (i >= len(self._nodes)) or self._nodes[i]["id"] != n["id"]
                or self._nodes[i]["state"] != n["state"]
                or json_stringify(self._nodes[i]["node"]["input"]) != json_stringify(n["node"]["input"])
                for i, n in enumerate(nodes)
            )
            nxt = self._revision + (1 if progress else 0)

            def commit(candidate_seq: Any) -> None:
                self._nodes = nodes
                self._revision = nxt
                if progress:
                    self._capture_structure("committed", candidate_seq, rebound)
                if progress and self.capture is not None:
                    self._edits.append({"afterRevision": nxt, "proposal": p})

            out: dict[str, Any] = {
                "value": progress,
                "flowOrigin": self._plan_origin,
                "validate": lambda now: self._obligations_current(now, nodes),
                "commit": commit,
                "skipped": freeze(skipped),
            }
            if progress:
                detail: dict[str, Any] = {"edits": len(p["edits"])}
                if skipped:
                    detail["skipped"] = skipped
                out["event"] = self._event("edit", self._revision, nxt, "WORKFLOW_EDIT_ACCEPTED", detail)
            if self._facts is not None:
                out["resolution"] = self._facts
            return ok(out)

        rejection = self._event("proposal-rejected", self._revision, self._revision, "WORKFLOW_EDIT_REJECTED")
        return await region_operation(self.root, work, check_calls, True, action,
                                      False, False, 2 * l["maxEdits"], rejection, skip_count)

    # -- predecessorFence / execute ---------------------------------------------

    def _predecessor_fence(self) -> Any:
        """``workflow-region.ts:425-439``。"""
        obligations: list[Any] = []
        links = 0
        for node in self._nodes:
            if node["state"] == "accepted":
                proof = node.get("obligation")
                if not proof:
                    raise _RegionError("WORKFLOW_OBLIGATION_LIMIT")
                links += len(proof.get("evidenceKeys", ())) + len(proof.get("sources", ()))
                if links > 16384:
                    raise _RegionError("WORKFLOW_OBLIGATION_LIMIT")
                obligations.append(proof)
        if not obligations:
            return None
        detached = prepare_region_proofs(self.root, self._proofs())
        if not detached:
            raise _RegionError("WORKFLOW_CHILD_PROVENANCE")
        work = 1 + 4 * (len(obligations) + links) + detached["work"]

        def check(frame: dict) -> bool:
            return all(_source_current(proof, frame) for proof in obligations) and bool(detached["check"]())

        # W02 的节点接纳以属性读取 fence（``binding.predecessorFence.work``），
        # 复用其 ``PredecessorFence`` 数据类本身，不自造 dict 形状。
        from domain_harness.session._runtime import PredecessorFence

        return PredecessorFence(work=work, check=check)

    async def _execute_node(self, n: Any) -> dict:
        """``workflow-region.ts:440-477``。"""
        work = self.structural_work + 3 * self.graph_work + lease_scan_work(self.limits["maxBindings"])

        def action(frame: dict, left: Any, _max: int, _check: Any) -> dict:
            self._set_frame(frame)
            if frame["epoch"] != self._fact_revision or not self._obligations_current(frame) \
                    or not self._validate(self._nodes, self._context):
                return _stale()
            data = capability_data(n["capability"])
            if data is None:
                return fail()
            inputs: dict[str, Any] = {}
            for name, ref in n["node"]["input"].items():
                token = data.inputs.get(name)
                if not token:
                    return fail()
                if ref["kind"] == "literal":
                    literal = guard_bound_factory(self.root, lambda: self.leases.literal(token, ref["value"]))
                    if literal["status"] != "COMPLETE":
                        return literal
                    inputs[name] = literal["value"]
                else:
                    if ref["kind"] == "context":
                        value = self._context.get(ref["slot"])
                    else:
                        producer = next((x for x in self._nodes if x["id"] == ref["node"]
                                         and x["state"] == "accepted"), None)
                        value = (producer.get("outputs") or {}).get(ref["slot"]) if producer is not None else None
                    if not value or value.get("slot") is not token or not _source_current(value, frame):
                        return _stale()
                    inputs[name] = value
            fence = self._predecessor_fence()
            value_out: dict[str, Any] = {"inputs": inputs}
            if fence is not None:
                value_out["fence"] = fence
            out: dict[str, Any] = {
                "value": value_out,
                "validate": lambda now: self._obligations_current(now),
            }
            if self._facts is not None:
                out["resolution"] = self._facts
            return ok(out)

        prepared = await region_operation(self.root, work, 1, False, action)
        if prepared["status"] != "COMPLETE":
            return prepared
        revision = self._revision
        held: dict[str, Any] = {"childProof": None, "obligation": None}

        def accepted_child(proof: Any) -> None:
            held["childProof"] = proof

        def accepted_obligation(proof: Any) -> None:
            held["obligation"] = proof

        prepared_inputs = prepared["value"]["inputs"]
        invocation: dict[str, Any] = {
            "root": self.root,
            "leases": self.leases,
            "inputs": prepared_inputs,
            "maxBindings": self.limits["maxBindings"],
            "options": {
                **self.options,
                "planRevision": revision,
                "current": lambda: revision == self._revision and self.d["current"](),
            },
            "occurrence": {"instanceId": n["id"], "attempt": n["attempt"] + 1, "planRevision": revision},
            "runRegion": run_region_with_proof,
            "delegated": list(self.allowed.values()),
            "acceptedChild": accepted_child,
            "acceptedObligation": accepted_obligation,
        }
        if "fence" in prepared["value"]:
            invocation["predecessorFence"] = prepared["value"]["fence"]
        node_initial = n["node"].get("initial", UNDEFINED)
        if not is_undefined(node_initial):
            invocation["initial"] = node_initial
        actual = await invoke_capability(n["capability"], list(self.allowed.values()), invocation)
        if actual["status"] != "COMPLETE":
            return actual
        index = _identity_index(self._nodes, n)
        if index < 0 or not held["obligation"]:
            return _stale()
        accepted_node: dict[str, Any] = {
            **n, "state": "accepted", "attempt": n["attempt"] + 1,
            "outputs": actual["value"], "obligation": held["obligation"],
        }
        if held["childProof"] is not None:
            accepted_node["childProof"] = held["childProof"]
        self._nodes[index] = freeze(accepted_node)
        return ok(None)

    # -- modelAccess / choose ----------------------------------------------------

    def _model_access(self, p: Any, access: Any, frame: dict) -> bool:
        """``workflow-region.ts:479-536``：模型只得到显式投影能力及实际当前 slot。"""
        if (
            not access
            or not _bounded_names(access.get("capabilities"), self.limits["maxNodes"])
            or not _is_array(access.get("contextSlots"))
            or len(access["contextSlots"]) > self.limits["maxBindings"]
            or not _is_array(access.get("resultSlots"))
            or len(access["resultSlots"]) > self.limits["maxBindings"]
        ):
            return False
        caps = dict.fromkeys(access["capabilities"])
        contexts = dict.fromkeys(access["contextSlots"])
        results: dict[str, None] = {}
        if len(contexts) != len(access["contextSlots"]):
            return False
        for cap_id in caps:
            cap = self.allowed.get(cap_id)
            data = capability_data(cap) if cap is not None else None
            if cap is None or data is None or data.model is None:
                return False
        current = self._current_entries(frame)
        for name in contexts:
            if name not in self._context or name not in current:
                return False
        for ref in access["resultSlots"]:
            if not ref or not isinstance(ref.get("node"), str) or not isinstance(ref.get("slot"), str):
                return False
            key = ref["node"] + "/" + ref["slot"]
            if key in results or key not in current \
                    or not any(n["id"] == ref["node"] and n["state"] == "accepted" for n in self._nodes):
                return False
            results[key] = None
        aliases: dict[str, Any] = {}

        def outputs_of(capability: Any) -> Any:
            if capability is None:
                return {}
            data = capability_data(capability)
            return data.outputs if data is not None else {}

        def permitted_ref(ref: Any) -> bool:
            if ref["kind"] == "literal":
                return True
            if ref["kind"] == "context":
                return ref["slot"] in contexts
            prior_alias = aliases.get(ref["node"])
            return (ref["node"] + "/" + ref["slot"] in results) or (
                prior_alias is not None
                and _has_own(outputs_of(self.allowed.get(prior_alias["capability"])), ref["slot"])
            )

        nested_count = {"n": 0}

        def nested(nodes_list: Any, depth: int) -> bool:
            if depth > self.limits["maxDescendantDepth"]:
                return False
            nested_count["n"] += len(nodes_list)
            if nested_count["n"] > self.limits["maxNodes"]:
                return False
            local: dict[str, Any] = {}
            for node in nodes_list:
                cap = self.allowed.get(node["capability"])
                if not cap or node["capability"] not in caps or node["alias"] in local:
                    return False
                for ref in node["input"].values():
                    if ref["kind"] == "context":
                        return False
                    if ref["kind"] == "result":
                        prior = local.get(ref["node"])
                        if not prior or not _has_own(outputs_of(self.allowed.get(prior["capability"])),
                                                     ref["slot"]):
                            return False
                if not is_undefined(node.get("initial", UNDEFINED)) \
                        and (cap["kind"] != "region" or not nested(node["initial"], depth + 1)):
                    return False
                local[node["alias"]] = node
            return True

        def permitted_node(node: Any) -> bool:
            cap = self.allowed.get(node["capability"])
            if not cap or node["capability"] not in caps \
                    or not all(permitted_ref(ref) for ref in node["input"].values()):
                return False
            if not is_undefined(node.get("initial", UNDEFINED)) \
                    and (cap["kind"] != "region" or not nested(node["initial"], 1)):
                return False
            aliases[node["alias"]] = node
            return True

        for edit in p["edits"]:
            if edit["kind"] == "insert":
                if not permitted_node(edit["node"]):
                    return False
            elif edit["kind"] == "reuse":
                gap = self.gaps.get(edit["gap"])
                template = gap["templates"].get(edit["template"]) if gap is not None else None
                if not template or not permitted_node({**template, "alias": edit["alias"]}):
                    return False
            else:
                existing = next((n["node"] for n in self._nodes if n["id"] == edit["node"]), None)
                target = existing if existing is not None else aliases.get(edit["node"])
                if not target or target["capability"] not in caps:
                    return False
                if edit["kind"] == "rebind" and not permitted_ref(edit["to"]):
                    return False
        return True

    async def _choose(self) -> dict:
        """``workflow-region.ts:537-560``。"""
        work = self.structural_work + self.view_work + 2 * self.graph_work

        async def action(frame: dict, left: Any, _max: int, _check: Any) -> dict:
            self._set_frame(frame)
            if frame["epoch"] != self._fact_revision:
                return _stale()
            plan = model_wire.begin_model_plan(self.root)
            try:
                planned = await self._with_view(frame, left, "plan",
                                                lambda view: self.d["plan"](view, self.root))
            finally:
                model_wire.end_model_plan(self.root, plan)
            if planned["status"] != "COMPLETE":
                return planned
            self._plan_origin = None
            raw = planned["value"]["proposal"]
            parsed = proposal(raw, self.limits)
            if planned["value"]["source"] == "model":
                if not model_wire.consume_model_json(raw, self.root.run_id, self.root.scope_id, plan) \
                        or not self._model_access(parsed, planned["value"]["access"], frame):
                    return fail("WORKFLOW_MODEL_ACCESS_DENIED")
                origin = model_wire.consumed_model_origin(raw)
                if not origin:
                    return fail("WORKFLOW_MODEL_ACCESS_DENIED")
                self._plan_origin = {"source": "model", **origin}
            elif planned["value"]["source"] != "native" or model_wire.is_model_json(raw):
                return fail("WORKFLOW_MODEL_ACCESS_DENIED")
            else:
                self._plan_origin = {"source": "native"}
            decision_seq = planned["value"].get("decisionSeq", UNDEFINED)
            if not is_undefined(decision_seq) \
                    and has_flow_decision(self.root, decision_seq, frame["epoch"]):
                self._plan_origin = {**self._plan_origin, "decisionSeq": decision_seq}
            out: dict[str, Any] = {
                "value": parsed,
                "validate": lambda now: self._obligations_current(now),
            }
            if self._facts is not None:
                out["resolution"] = self._facts
            return ok(out)

        rejection = self._event("proposal-rejected", self._revision, self._revision,
                                "WORKFLOW_PROPOSAL_REJECTED")
        return await region_operation(self.root, work, 1, True, action, False, False, 0, rejection)

    # -- run 循环 -------------------------------------------------------------------

    async def run(self) -> dict:
        """``workflow-region.ts:561-656``。"""
        try:
            refreshed = await self.refresh()
            if refreshed["status"] != "COMPLETE":
                return refreshed
            while True:
                probe_work = self.view_work + self.graph_work

                def probe_action(frame: dict, left: Any, _max: int, _check: Any) -> dict:
                    self._set_frame(frame)
                    needs = (
                        frame["epoch"] != self._fact_revision
                        or not self._obligations_current(frame)
                        or not verify_region_proofs(self.root, self._proofs())
                        or any(not _source_current(e, frame) for e in self._entries().values())
                    )
                    return ok({"value": needs})

                probe = await region_operation(self.root, probe_work, 1, False, probe_action)
                if probe["status"] != "COMPLETE":
                    return probe
                if probe["value"]:
                    refreshed = await self.refresh()
                    if refreshed["status"] != "COMPLETE":
                        return refreshed
                    self._no_progress = 0 if refreshed["value"] else self._no_progress + 1
                    if self._no_progress > self._max_no_progress:
                        return fail("WORKFLOW_REGION_NO_PROGRESS")
                    continue
                choice = await self._choose()
                if choice["status"] != "COMPLETE":
                    return choice
                p = choice["value"]
                changed = await self._edit(p)
                if changed["status"] != "COMPLETE":
                    return changed
                if p["action"] == "stop":
                    return fail("WORKFLOW_REGION_STOPPED")
                if p["action"] == "finish":
                    finalized = await self._finish(changed)
                    return finalized
                if p["action"] == "clarify":
                    clarified = await self._clarify()
                    if clarified["status"] != "COMPLETE":
                        return clarified
                    self._feedback += 1
                    self._revision += 1
                    refreshed = await self.refresh()
                    if refreshed["status"] != "COMPLETE":
                        return refreshed
                    self._no_progress = 0 if refreshed["value"] else self._no_progress + 1
                else:
                    nxt = next((n for n in self._nodes if _pending(n)), None)
                    if nxt is not None:
                        run_outcome = await self._execute_node(nxt)
                        if run_outcome["status"] != "COMPLETE":
                            return run_outcome
                        self._no_progress = 0
                        refreshed = await self.refresh()
                        if refreshed["status"] != "COMPLETE":
                            return refreshed
                    else:
                        self._no_progress = 0 if changed["value"] else self._no_progress + 1
                if self._no_progress > self._max_no_progress:
                    return fail("WORKFLOW_REGION_NO_PROGRESS")
        finally:
            self.leases.close()

    async def _finish(self, changed: dict) -> dict:
        """``workflow-region.ts:585-627``：finish 的终态接纳与子域来源证明。"""
        if any((n["required"] and n["state"] != "accepted") or _pending(n) for n in self._nodes):
            return fail("WORKFLOW_REGION_OBLIGATION")
        proof_plan = prepare_region_proofs(self.root, self._proofs())
        if not proof_plan:
            return _stale()
        checks = {"n": 6}

        def check_proof() -> bool:
            ok_flag = checks["n"] > 0
            checks["n"] -= 1
            return bool(ok_flag and proof_plan["check"]())

        capture = self.capture
        work = self.view_work + 6 * self.graph_work + knowledge_scan_work(self.d["knowledge"]["maxItems"]) \
            + 6 * proof_plan["work"] + ((self.structural_work + 2 * self.view_work + self.graph_work)
                                        if capture is not None else 0)

        async def action(frame: dict, left: Any, _max: int, _check: Any) -> dict:
            self._set_frame(frame)
            entries = list(self._entries().values())

            def valid(now: dict) -> bool:
                return (
                    now["epoch"] == self._fact_revision
                    and all(_source_current(e, now) for e in entries)
                    and self._obligations_current(now)
                    and check_proof()
                )

            if not valid(frame) or not (self._facts or {}).get("complete"):
                return _stale()
            complete = await self._with_view(frame, left, "complete",
                                             lambda view: self.d["complete"](view, self.root), check_proof)
            if complete["status"] != "COMPLETE":
                return complete
            sources: dict[int, Any] = {}
            links = 0
            checked: set[int] = set()
            proof_items = [
                *entries,
                *[n["obligation"] for n in self._nodes if n["state"] == "accepted"],
            ]
            for entry in proof_items:
                entry_sources = entry["sources"]
                if id(entry_sources) in checked:
                    continue
                checked.add(id(entry_sources))
                for source in entry_sources:
                    links += 1
                    if links > 16384:
                        return fail("WORKFLOW_SLOT_LIMIT")
                    sources[id(source)] = source
            for item in self._facts["items"]:
                if item["status"] == "resolved":
                    for evidence in item["evidence"]:
                        links += 1
                        if links > 16384:
                            return fail("WORKFLOW_SLOT_LIMIT")
                        sources[id(evidence["source"])] = evidence["source"]
            children = freeze(self._proofs())

            def node_replayable(n: Any) -> bool:
                if n["attempt"] == 0:
                    return True
                data = capability_data(n["capability"])
                disposition = region_disposition(self.root, n["id"])
                return (
                    n["state"] == "accepted" and data is not None and data.replay == "pure-read-only"
                    and disposition is not None and disposition.get("effect") == "none"
                )

            replayable = (
                self.d["replay"] == "pure-read-only"
                and region_replay_safe(self.root)
                and all(c["replayable"] for c in children)
                and all(node_replayable(n) for n in self._nodes)
            )
            proof = freeze({
                "frame": frame, "knowledge": self.d["knowledge"], "current": self.d["current"],
                "sources": freeze(list(sources.values())), "children": children, "replayable": replayable,
            })
            out: dict[str, Any] = {
                "value": {"result": complete["value"], "proof": proof},
                "resolution": self._facts,
                "validate": valid,
                "event": self._event("complete", self._revision, self._revision, "WORKFLOW_REGION_COMPLETE"),
            }
            return ok(out)

        finalized = await region_operation(self.root, work, 1, True, action, True)
        if finalized["status"] != "COMPLETE":
            return finalized
        if capture is not None:
            projection = None
            if finalized["value"]["proof"]["replayable"] and self._frame is not None:
                projection = {
                    "frame": self._frame,
                    "planRevision": self._revision,
                    "feedbackRevision": self._feedback,
                    "observationSequence": region_observation_sequence(self.root),
                    "nodes": self._nodes,
                    "context": self._context,
                    "edits": self._edits,
                }
            if projection is None or not capture(projection):
                return fail("WORKFLOW_DURABLE_ADMISSION")
        self.final_proof = finalized["value"]["proof"]
        return ok(finalized["value"]["result"])

    async def _clarify(self) -> dict:
        """``workflow-region.ts:629-642``：feedback 事件 → revision+1 → 再 refresh。"""
        clarify = self.d.get("clarify")
        if not clarify or is_undefined(clarify):
            return fail("WORKFLOW_REGION_CLARIFY_REQUIRED")
        work = self.view_work + self.graph_work

        async def action(frame: dict, left: Any, _max: int, _check: Any) -> dict:
            self._set_frame(frame)
            response = await self._with_view(frame, left, "clarify", lambda view: clarify(view, self.root))
            if response["status"] != "COMPLETE":
                return response
            return ok({
                "value": UNDEFINED,
                "event": self._event("feedback", self._revision, self._revision + 1,
                                     "WORKFLOW_REGION_FEEDBACK"),
            })

        feedback = await region_operation(self.root, work, 1, True, action, False, True)
        return feedback


def _js_trim_text(value: str) -> str:
    return js_trim(value)


def _validity_field(source: Any, field: str) -> Any:
    validity = source.get("validity")
    if validity is None or is_undefined(validity):
        return None
    return validity.get(field)


def _has_own(mapping: Any, key: str) -> bool:
    return key in mapping


# -- 入口 ------------------------------------------------------------------------

async def run_region_with_proof(root: Any, definition: Any, input: Any, initial: Any = UNDEFINED,
                                receive_proof: Any = UNDEFINED, occurrence_id: Any = UNDEFINED,
                                capture: Callable[[Any], bool] | None = None) -> dict:
    """``workflow-region.ts:671-695``：定义校验失败直接返回 FAILED（CTRL-ERR-10）。"""
    try:
        knowledge = definition.get("knowledge") if isinstance(definition, dict) else None
        limits = definition.get("limits") if isinstance(definition, dict) else None
        callbacks = [definition.get(name) for name in
                     ("refresh", "plan", "admit", "canSkip", "canRebind", "complete")] \
            if isinstance(definition, dict) else [None]
        if (
            not definition
            or not _valid_limits(limits)
            or not knowledge
            or not valid_limit(knowledge.get("maxItems"), 4096)
            or not _is_array(definition.get("requiredKnowledge"))
            or not _is_array(definition.get("optionalKnowledge"))
            or len(definition["requiredKnowledge"]) + len(definition["optionalKnowledge"]) > knowledge["maxItems"]
            or any(not callable(f) for f in callbacks)
        ):
            return fail()
        # 同一可信声明快照用于预算和执行；可变的事实由 current/refresh 提供。
        d = freeze({
            **definition,
            "limits": freeze(dict(limits)),
            "knowledge": freeze(dict(knowledge)),
        })
        held: dict[str, Any] = {"proof": None}

        async def action(child: Any) -> dict:
            region = Region(child, d, input, initial, capture)
            outcome = await region.run()
            held["proof"] = region.final_proof
            return outcome

        prepaid = not is_undefined(receive_proof)
        result = await borrow_region_scope(
            root, d["limits"]["maxDescendantDepth"], d["limits"]["maxWork"],
            {"knowledge": d["knowledge"], "current": d["current"]},
            action, prepaid, occurrence_id,
        )
        if result["status"] == "COMPLETE" and receive_proof is not None and not is_undefined(receive_proof):
            if not held["proof"]:
                return fail("WORKFLOW_CHILD_PROVENANCE")
            receive_proof(held["proof"])
        return result
    except Exception:
        return fail()


async def run_workflow_region(root: Any, definition: Any, input: Any, initial: Any = UNDEFINED) -> dict:
    """``workflow-region.ts:663-666``：公开签名不转发子证明（TS-OBS-6）。"""
    return await run_region_with_proof(root, definition, input, initial)


async def run_declared_workflow_region(root: Any, definition: Any, input: Any, occurrence_id: str,
                                       capture: Callable[[Any], bool] | None = None) -> dict:
    """``workflow-region.ts:668-670``：持久 occurrence 提供 scope 标识；D01/D02/D03 复用。"""
    return await run_region_with_proof(root, definition, input, UNDEFINED, UNDEFINED, occurrence_id, capture)
