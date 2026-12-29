"""Pinned workflows. Never hold a transaction across an application await."""

from __future__ import annotations

import time
from collections.abc import Mapping
from copy import deepcopy
from inspect import isawaitable

from domain_harness.base import UNDEFINED, Undefined
from domain_harness.codec import DurableResultView, RunView, accepted, rejected
from domain_harness.codec._codec import decode_durable_value, encode_durable_value
from domain_harness.codec._contract import (
    intersect_durable_limits,
    resolve_durable_limits,
)
from domain_harness.session._composition import (
    StandardWorkflowSession,
    create_admission_bound_session,
)
from domain_harness.session._runtime import (
    ManagedRuntime,
    allocate_native_root_id,
    managed_root_charge,
    snapshot_completion_requirements,
    valid_managed_completion,
    valid_managed_control,
)

from . import _memory, _occurrence, _store, _wait
from ._common import (
    SEAL,
    TERMINAL,
    digest,
    encode,
    key,
    load,
    natural,
    need,
    save,
    unknown,
    value,
    view,
)
from ._replies import Reply


def _decode(codec, text, p):
    return value(decode_durable_value(codec, text, p, p["maxRecordBytes"]))


def _pack(codec, data, p):
    text = value(encode_durable_value(codec, data, p, p["maxRecordBytes"]))
    _decode(codec, text, p)
    return text


def _clock(store, r):
    clock = store._time()
    if clock["sourceId"] != r["sourceId"] or clock["wallMs"] < r["wallMs"]:
        unknown("CLOCK_UNPROVEN")
    r.update(clock)
    return r["deadline"] is not None and r["wallMs"] >= r["deadline"]


def _checkpoint(d, r, step):
    p = r["limits"]
    name = step["next"]
    need(
        key(name, p["maxKeyBytes"]) and name in d["continuations"], "INVALID_DEFINITION"
    )
    state = _pack(d["state"], step["state"], p)
    need(len(state.encode()) <= p["maxCheckpointBytes"], "BOUND_EXCEEDED")
    r.update(next=name, state=state)


def _native(d, control, p):
    need(valid_managed_control(control), "INVALID_DEFINITION")
    count = control["knowledge"]["maxItems"]
    completion = d["completion"]
    need(
        valid_managed_completion(completion, count)
        and snapshot_completion_requirements(completion) is not None,
        "INVALID_DEFINITION",
    )
    c = control["limits"]
    n = d["limits"]
    need(
        set(n) == {"maxCalls", "maxSteps", "maxDepth"}
        and set(c)
        <= {
            "maxWork",
            "maxActiveMs",
            "maxWallMs",
            "maxSettlementMs",
            "maxNoProgress",
            "maxEvents",
            "maxActiveScopes",
            "model",
        },
        "INVALID_DEFINITION",
    )
    need(
        n["maxDepth"] <= p["maxDepth"]
        and all(
            natural(v) and v <= 2147483647
            for k, v in {**c, **n}.items()
            if k != "model"
        ),
        "BOUND_EXCEEDED",
    )
    charge = managed_root_charge(
        count, c["maxEvents"], completion["terminalReads"], "observe" in completion
    )
    ledger = StandardWorkflowSession(n, control)._budget.ledger
    budget = ledger.remaining()
    need(ledger.reserve({}, charge)["ok"], "BUDGET_EXHAUSTED")
    need(
        c["maxActiveMs"]
        and c.get("maxWallMs", 1)
        and not getattr(control.get("signal"), "aborted", False),
        "CONTROL_STOPPED",
    )
    return dict(**n, **c, rootCharge=charge, knowledgeMaxItems=count), budget


class _Context(_occurrence.OccurrenceMixin):
    def __init__(self, root, memory, store, b, r):
        self._store, self._b, self._r = store, b, r
        self.root = root
        self.memory = memory
        self.run = deepcopy(view(r))
        self.accepted_wait = lambda source: _wait.accepted_wait(store, b, r, source)
        self.acceptedWait = self.accepted_wait


class DurableWorkflowElement(_wait.WaitMixin):
    def __init__(self, seal, store, b):
        if seal is not SEAL:
            raise TypeError("use store.bind")
        self._store = store
        self._b = b
        self._policy_revision = store._identity["policyRevision"]

    def _check(self):
        need(
            self._policy_revision == self._store._identity["policyRevision"]
            and self._b.current(),
            "STORE_UNADMITTED",
        )

    def _record(self, tx, run_id, action="read"):
        self._check()
        need(key(run_id, self._b.limits["maxKeyBytes"]), "INVALID_DEFINITION")
        need(self._store._allow(action, run_id))
        r = load(tx, run_id)
        need(
            r["key"] == self._b.key and r["pin"] == self._b.pin,
            "PIN_MISMATCH" if action == "read" else "SCOPE_DENIED",
        )
        r["limits"] = value(
            intersect_durable_limits(
                r.get("initialLimits", r["limits"]), self._b.limits
            )
        )
        return r

    async def start(
        self,
        request_key: str,
        input: object,
        limits: Mapping[str, int] | Undefined = UNDEFINED,
    ) -> Reply[RunView]:
        store, b = self._store, self._b
        try:
            self._check()
            need(not store._closed, "STORE_UNADMITTED")
            need(key(request_key, b.limits["maxKeyBytes"]), "INVALID_DEFINITION")
            need(store._allow("create"))
            owner = store._owner()
            d = b.definition
            p = value(resolve_durable_limits(limits, b.limits, "run"))
            need(key(request_key, p["maxKeyBytes"]), "BOUND_EXCEEDED")
            raw = _pack(d["input"], input, p)
            control = d["control"]()
            native, budget = _native(d, control, p)
            signature = digest(encode([b.key, raw, p, self._policy_revision, native]))

            def existing(tx):
                self._check()
                need(store._allow("create"))
                row = tx.get("SELECT id FROM dh_runs WHERE request=?", [request_key])
                if row is UNDEFINED:
                    return accepted(None)
                r = load(tx, row["id"])
                need(signature == r["inputDigest"], "REVISION_CONFLICT")
                need(store._allow("read", r["id"]))
                return accepted(view(r))

            prior = value(store._tx(existing))
            if prior is not None:
                return accepted(prior)
            clock = store._time()
            ident = allocate_native_root_id()
            need(key(ident, p["maxKeyBytes"]), "BOUND_EXCEEDED")
            wall = native.get("maxWallMs")
            deadline = None if wall is None else clock["wallMs"] + wall
            need(deadline is None or natural(deadline), "DEADLINE_EXPIRED")
            r = dict(
                id=ident,
                rootId=ident,
                key=b.key,
                pin=dict(b.pin),
                revision=0,
                controlRevision=0,
                epoch=0,
                phase="CREATED",
                delivery="pending",
                limits=p,
                initialLimits=p,
                inputDigest=signature,
                deadline=deadline,
                budget=budget,
                native=native,
                activeMs=0,
                **clock,
            )
            _checkpoint(d, r, d["initialize"](_decode(d["input"], raw, p)))

            def insert(tx):
                old = existing(tx)
                if value(old) is not None:
                    return old
                need(not _clock(store, r), "DEADLINE_EXPIRED")
                if owner != store._owner():
                    unknown("OWNER_UNPROVEN")
                need(
                    tx.get("SELECT count(*) AS n FROM dh_runs", [])["n"]
                    < min(p["maxRuns"], p["maxStageSubjects"]),
                    "BOUND_EXCEEDED",
                )
                tx.run(
                    "INSERT INTO dh_runs(id,request) VALUES(?,?)", [ident, request_key]
                )
                save(tx, r)
                return accepted(view(r))

            return store._tx(insert)
        except Exception as exc:  # noqa: BLE001 - untrusted host failures must stay on the reply channel
            return _store._failure(exc)

    def read_result(self, run_id: str) -> Reply[DurableResultView]:
        def read(tx):
            r = self._record(tx, run_id)
            result = {"run": view(r)}
            if "result" in r:
                from ._operations import verify_all

                verify_all(tx, self._store, r)
                outcome = dict(r["result"])
                if outcome["status"] == "COMPLETE":
                    outcome["value"] = _decode(
                        self._b.definition["output"], outcome["value"], r["limits"]
                    )
                result.update(resultRevision=r["resultRevision"], outcome=outcome)
            self._check()
            need(self._store._allow("read", run_id))
            return accepted(result)

        return self._store._tx(read)

    def acknowledge_result(self, run_id: str, result_revision: int) -> Reply[RunView]:
        def ack(tx):
            from ._operations import release, verify_all

            need(natural(result_revision) and self._store._allow("settle", run_id))
            r = self._record(tx, run_id, "settle")
            need("result" in r, "CONTROL_STOPPED")
            need(
                natural(result_revision) and result_revision == r.get("resultRevision"),
                "REVISION_CONFLICT",
            )
            verify_all(tx, self._store, r)
            if r["result"]["status"] == "COMPLETE":
                _decode(self._b.definition["output"], r["result"]["value"], r["limits"])
            self._check()
            need(
                self._store._allow("read", run_id)
                and self._store._allow("settle", run_id)
            )
            if r["delivery"] != "acknowledged":
                r["delivery"] = "acknowledged"
                release(tx, run_id)
                save(tx, r)
            return accepted(view(r))

        return self._store._tx(ack)

    async def resume(self, run_id: str, expected_revision: int) -> Reply[RunView]:
        store = self._store

        def claim(tx):
            need(natural(expected_revision), "INVALID_DEFINITION")
            r = self._record(tx, run_id, "dispatch")
            need(store._allow("advance", run_id))
            need(r["revision"] == expected_revision, "REVISION_CONFLICT")
            need(
                r["phase"] not in TERMINAL | {"PAUSED"}
                and (r["phase"] != "UNKNOWN" or r.get("seal")),
                "CONTROL_STOPPED",
            )
            owner = store._owner()
            if r.get("owner", owner) != owner and (
                r["owner"]["hostId"] != owner["hostId"]
                or not _store._trust(store._policy, "confirmFormerStopped", r["owner"])
            ):
                unknown("OWNER_UNPROVEN")
            if owner != store._owner():
                unknown("OWNER_UNPROVEN")
            if r.get("seal") and not r.get("stop") and not _clock(store, r):
                from ._operations import recover

                if r.get("executing") and not r.pop("closedAttempt", False):
                    need(owner != r["owner"], "OWNER_BUSY")
                recover(tx, store, self._b, r)
                r.update(
                    phase="RECOVERING" if r["epoch"] else "RUNNING",
                    owner=owner,
                    epoch=r["epoch"] + 1,
                    executing=True,
                    revision=r["revision"] + 1,
                )
            elif r.get("executing"):
                need(owner != r["owner"], "OWNER_BUSY")
                if r.get("stop") in ("cancel", "timeout"):
                    need(
                        all(
                            store._allow(a, run_id)
                            for a in ("read", "control", "settle")
                        )
                    )
                    phase = "CANCELLED" if r.pop("stop") == "cancel" else "TIMED_OUT"
                    r.pop("reason", None)
                    r.update(
                        phase=phase,
                        delivery="unavailable",
                        owner=owner,
                        epoch=r["epoch"] + 1,
                        executing=False,
                        revision=r["revision"] + 1,
                    )
                elif _occurrence.unsettled(r):
                    need(not _clock(store, r), "DEADLINE_EXPIRED")
                    _occurrence.interrupted(tx, store, r)
                    r.update(
                        phase="RECOVERING",
                        owner=owner,
                        epoch=r["epoch"] + 1,
                        executing=True,
                        revision=r["revision"] + 1,
                    )
                else:
                    r.update(
                        phase="UNKNOWN", executing=False, revision=r["revision"] + 1
                    )
            elif _clock(store, r):
                r.update(
                    phase="TIMED_OUT",
                    delivery="unavailable",
                    controlRevision=r["controlRevision"] + 1,
                )
            else:
                need(r.get("wait", {}).get("phase") != "pending", "CONTROL_STOPPED")
                r.update(
                    phase="RECOVERING" if r["epoch"] else "RUNNING",
                    owner=owner,
                    epoch=r["epoch"] + 1,
                    executing=True,
                    revision=r["revision"] + 1,
                )
            save(tx, r)
            if r.get("executing") and _occurrence.unsettled(r):
                r["_reenter"] = r["tail"]
            return accepted(r)

        reply = store._tx(claim)
        if reply["kind"] != "accepted":
            return reply
        r = reply["value"]
        if not r.get("executing"):
            return accepted(view(r))
        return await self._execute(r)

    async def _execute(self, r):
        from domain_harness.session._resource import WorkflowResourceLedger

        from . import _operations

        store, b = self._store, self._b
        d = b.definition
        ident = r["id"]
        epoch = r["epoch"]
        started = time.monotonic()
        prepared = {}
        failure = []

        def fence(tx):
            cur = self._record(tx, ident, "advance")
            need(store._allow("dispatch", ident))
            need(
                cur["epoch"] == epoch
                and cur.get("executing")
                and cur["owner"] == store._owner(),
                "REVISION_CONFLICT",
            )
            return cur

        def reserve(kind, charge, *args):
            def debit(tx):
                cur = fence(tx)
                need(not cur.get("stop"), "CONTROL_STOPPED")
                need(not _clock(store, cur), "DEADLINE_EXPIRED")
                for name in cur["budget"]:
                    if name != "activeScopes":
                        cur["budget"][name] -= charge[name]
                        need(cur["budget"][name] >= 0, "BUDGET_EXHAUSTED")
                cur["tail"] = (
                    args[2] if len(args) > 2 and isinstance(args[2], str) else None
                )
                if kind in ("actor", "region", "child-entry"):
                    cur["entered"] = cur["tail"]
                if charge.get("modelCalls"):
                    cur["unsafeEffect"] = True
                cur["revision"] += 1
                r["revision"] = cur["revision"]
                save(tx, cur)
                return accepted(True)

            reply = store._tx(debit)
            if reply["kind"] != "accepted":
                failure.append(reply)
                return None
            return {"settle": lambda: True}

        async def action(root):
            return await root.work(1, lambda: invoke(root))

        async def invoke(root):
            domain = {
                "id": b.pin["definitionId"],
                "pin": b.key,
                "fields": d["memory"],
                "manifest": d["manifest"],
                "goal": d["completion"]["goal"],
                "stage": r["next"],
            }
            memory = _memory.issue_memory(store, domain, ident, epoch)
            detach = _memory.attach(root, memory, store)
            try:
                remove = _operations.attach(root, store, b, r)
                try:
                    ctx = _Context(root, memory, store, b, r)
                    state = _decode(d["state"], r["state"], r["limits"])
                    self._check()
                    need(store._allow("dispatch", ident))
                    step = d["continuations"][r["next"]](ctx, state)
                    if isawaitable(step):
                        step = await step
                    if step["kind"] == "complete":
                        candidate = step["outcome"]
                        status = candidate["status"]
                        if status == "COMPLETE":
                            packed = _pack(d["output"], candidate["value"], r["limits"])
                            prepared["business"] = {"status": status, "value": packed}
                            return {
                                "status": status,
                                "value": _decode(d["output"], packed, r["limits"]),
                            }
                        need(status in ("REJECT", "FAILED"), "CONTROL_STOPPED")
                        reason = {
                            k: candidate["reason"][k] for k in ("code", "message")
                        }
                        need(
                            key(reason["code"], r["limits"]["maxKeyBytes"])
                            and key(reason["message"], r["limits"]["maxRecordBytes"]),
                            "CONTROL_STOPPED",
                        )
                        prepared["business"] = {
                            "status": status,
                            "reason": dict(reason),
                        }
                        return {"status": status, "reason": reason}
                    if step["kind"] in ("wait", "checkpoint"):
                        prepared["step"] = dict(step)
                        return {"status": "COMPLETE", "value": UNDEFINED}
                finally:
                    remove()
            finally:
                detach()
            return {
                "status": "UNKNOWN",
                "reason": {
                    "code": "WORKFLOW_DURABLE_ADMISSION",
                    "message": "Unconfirmed step",
                },
            }

        def prepare(current):
            prior = r["next"], r["state"]
            _checkpoint(d, r, prepared["step"])
            if prepared["step"]["kind"] == "checkpoint" and prior == (
                r["next"],
                r["state"],
            ):
                prepared["unchanged"] = True
                return False
            prepared["checkpoint"] = current()
            return prepared["checkpoint"]

        def finish(outcome, current):
            if not prepared.get("business") or not current():
                return False
            final = dict(outcome)
            if final["status"] == "COMPLETE":
                final["value"] = _pack(d["output"], outcome["value"], r["limits"])
            else:
                final["reason"] = {k: outcome["reason"][k] for k in ("code", "message")}
            if not current():
                return False
            if final != prepared["business"]:
                return False
            prepared["result"] = final
            return True

        try:
            control = d["control"]()
            lim = dict(control["limits"])
            need(_native(d, control, r["limits"])[0] == r["native"], "PIN_MISMATCH")
            left = r["budget"]
            lim["maxActiveMs"] = min(
                lim["maxActiveMs"] - r["activeMs"], r["limits"]["activeSliceMs"]
            )
            need(lim["maxActiveMs"] > 0, "BUDGET_EXHAUSTED")
            if r["deadline"] is not None:
                lim["maxWallMs"] = r["deadline"] - r["wallMs"]
            limits = {
                "maxWork": left["work"],
                "maxEvents": left["events"],
                "maxActiveScopes": left["activeScopes"],
            }
            if "model" in lim:
                limits["model"] = dict(
                    lim["model"],
                    maxCalls=left["modelCalls"],
                    maxRetries=left["modelRetries"],
                )
            ledger = WorkflowResourceLedger(left["calls"], left["steps"], limits)
            runtime = ManagedRuntime(
                dict(control, limits=lim),
                ledger,
                {
                    "runId": ident,
                    "reserve": reserve,
                    "finishRoot": finish,
                    "finishChild": lambda ident, result, current: (
                        _occurrence.finish_child(r, ident, result, current)
                    ),
                },
            )
            session = create_admission_bound_session(
                d["limits"],
                runtime,
                allow_complete=True,
                checkpoint={
                    "requested": lambda: "step" in prepared,
                    "prepare": prepare,
                },
            )
            store._active[ident] = runtime.clock
            try:
                outcome = await session.run(action, d["completion"])
            finally:
                store._active.pop(ident, None)
        except Exception as exc:  # noqa: BLE001 - untrusted host failures must stay on the reply channel
            failure.append(_store._failure(exc))
            outcome = {}

        if prepared.get("unchanged"):
            return rejected("CONTROL_STOPPED")

        def seal(tx):
            cur = fence(tx)
            need(store._allow("settle", ident), "CONTROL_STOPPED")
            elapsed = int((time.monotonic() - started) * 1000)
            cur["activeMs"] += elapsed
            cur.update(executing=False, revision=cur["revision"] + 1)
            stop = cur.pop("stop", None)
            cur.pop("reason", None)
            if _clock(store, cur) or stop == "cancel":
                cur.update(
                    phase="CANCELLED" if stop == "cancel" else "TIMED_OUT",
                    delivery="unavailable",
                )
            elif (
                failure
                or _occurrence.unsettled(cur)
                or _operations.unsettled(tx, ident)
                or (r.get("recovering") and not r.get("verified"))
            ):
                cur.update(phase="UNKNOWN")
            elif (
                "result" in prepared
                and outcome.get("status") == prepared["result"]["status"]
            ):
                _wait.incorporate(cur)
                phase = {
                    "COMPLETE": "SUCCEEDED",
                    "FAILED": "FAILED",
                    "REJECT": "REJECTED",
                }[outcome["status"]]
                cur.update(
                    phase=phase,
                    result=prepared["result"],
                    resultRevision=cur["revision"],
                )
            elif (
                prepared.get("checkpoint")
                and outcome.get("reason", {}).get("code") == "WORKFLOW_CHECKPOINT"
            ):
                cur.update(next=r["next"], state=r["state"])
                if prepared["step"]["kind"] == "wait":
                    _wait.publish(store, b, cur, prepared["step"])
                else:
                    _wait.incorporate(cur)
                if stop == "pause":
                    cur.update(prior=cur["phase"], phase="PAUSED")
            else:
                cur["phase"] = "UNKNOWN"
            if cur["phase"] == "UNKNOWN":
                cur.update(phase=r["phase"], executing=True, closedAttempt=True)
                save(tx, cur)
                return accepted(None)
            else:
                cur.pop("seal", None)
                cur.pop("recovering", None)
            self._check()
            need(
                store._allow("advance", ident)
                and store._allow("dispatch", ident)
                and store._allow("settle", ident)
            )
            save(tx, cur)
            return accepted(view(cur))

        sealed = store._tx(seal)
        if sealed["kind"] == "accepted" and sealed["value"] is None:
            return rejected("CONTROL_STOPPED")
        return sealed
