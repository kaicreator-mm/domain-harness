"""D03 声明实例。先提交 pending 身份，再借用原生作用域，闭合后才允许复用。"""

from __future__ import annotations

import inspect
import json
from copy import deepcopy

from domain_harness.base import UNDEFINED
from domain_harness.codec import accepted, rejected
from domain_harness.codec._codec import (
    bind_durable_definition,
    canonical_durable_json,
    decode_durable_value,
    encode_durable_value,
    lookup_occurrence_declaration,
    lookup_persistent_slot,
    lookup_slot_by_token,
)
from domain_harness.codec._contract import definition_pin_digest
from domain_harness.region._capabilities import capability_data
from domain_harness.region._region import (
    _sources_applicable,
    run_declared_workflow_region,
)
from domain_harness.session._composition import (
    borrow_actor_scope,
    borrow_declared_child_scope,
    guard_live_memory,
)
from domain_harness.session._runtime import managed_failure, snapshot_outcome

from . import _memory
from ._common import digest, encode, key, load, need, save, value


def _failed():
    return managed_failure("WORKFLOW_DURABLE_ADMISSION")


def unsettled(cur):
    return any(
        node.get("status") != "accepted" for node in cur.get("occurrences", {}).values()
    )


def finish_child(r, ident, result, current):
    """ManagedRuntime.close 的真实 frame 检查是签收候选的唯一入口。"""
    finish = r.get("_borrowed", {}).get(ident)
    return bool(
        finish
        and result.get("status") == "COMPLETE"
        and current()
        and finish(result)
        and current()
    )


def _decode(codec, text, p):
    return value(decode_durable_value(codec, text, p, p["maxRecordBytes"]))


def _encode(codec, data, p):
    text = value(encode_durable_value(codec, data, p, p["maxRecordBytes"]))
    _decode(codec, text, p)
    return text


def _stage(decl, stage, text, p):
    need(key(stage, p["maxKeyBytes"]) and stage in decl["stages"])
    check = decl["validateStage"](stage, _decode(decl["input"], text, p))
    if inspect.iscoroutine(check):
        check.close()
    need(not inspect.isawaitable(check) and check["kind"] == "accepted")


def _recheck_region(projection, region, manifest, p):
    frame = region["knowledge"]["current"]()
    limits = region["limits"]
    need(region["current"]() and frame["epoch"] == projection["factRevision"])
    need(
        len(projection["nodes"]) <= min(p["maxOccurrencesPerRun"], limits["maxNodes"])
        and len(projection["slots"]) <= limits["maxBindings"]
        and len(projection["edits"])
        <= min(p["maxOccurrencesPerRun"], p["maxJsonItems"])
    )
    value(
        canonical_durable_json(
            projection, p, min(limits["maxProjectionBytes"], p["maxCheckpointBytes"])
        )
    )
    for entry in projection["slots"]:
        slot = value(lookup_persistent_slot(manifest, entry["declarationKey"], p))
        _decode(slot["codec"], entry["data"], p)
        need(_sources_applicable(entry, frame))
    for node in projection["nodes"]:
        if "obligation" in node:
            need(_sources_applicable(node["obligation"], frame))


def _region_projection(native, manifest, p):
    slots, nodes = [], []

    def collect(ident, entries):
        for name, entry in entries.items():
            slot = value(lookup_slot_by_token(manifest, entry["slot"], p))
            slots.append(
                {
                    "nodeId": ident,
                    "name": name,
                    "declarationKey": slot["key"],
                    "data": _encode(slot["codec"], entry["value"], p),
                    "sources": entry["sources"],
                    "scope": native["frame"]["context"]["scope"],
                }
            )

    collect(None, native["context"])
    for n in native["nodes"]:
        collect(n["id"], n.get("outputs") or {})
        node = {
            k: n[k] for k in ("id", "section", "required", "state", "attempt", "node")
        }
        if n.get("obligation"):
            node["obligation"] = {
                k: n["obligation"][k]
                for k in ("epoch", "scope", "evidenceKeys", "sources")
            }
        nodes.append(node)
    projection = {
        k: native[k]
        for k in ("feedbackRevision", "observationSequence", "planRevision", "edits")
    }
    projection.update(factRevision=native["frame"]["epoch"], slots=slots, nodes=nodes)
    return json.loads(
        value(canonical_durable_json(projection, p, p["maxCheckpointBytes"]))
    )


class _LocalStore:
    """子作用域的本地记忆绑定子实例，epoch、所有者及停止意图仍由根记录控制。"""

    def __init__(self, store, run, child):
        self._store, self._run, self._child = store, run, child

    def __getattr__(self, name):
        return getattr(self._store, name)

    def _live(self, tx, run_id, epoch):
        node = load(tx, self._run)["occurrences"].get(run_id)
        return (
            run_id == self._child
            and node
            and node["status"] == "pending"
            and self._store._live(tx, self._run, epoch)
        )


class OccurrenceMixin:
    async def child(self, slot, instance_key, input):
        return await self._schedule("child", slot, instance_key, input)

    async def actor(self, slot, instance_key, stage, input):
        return await self._schedule("actor", slot, instance_key, input, stage)

    async def region(self, slot, instance_key, input):
        return await self._schedule("region", slot, instance_key, input)

    async def _schedule(self, kind, slot, instance, data, stage=None):
        try:
            return await self._borrow(kind, slot, instance, data, stage)
        except Exception:  # noqa: BLE001 - 域声明、验证器与业务异常均由持久接纳通道隔离。
            return _failed()

    async def _borrow(self, kind, slot, instance, data, stage):
        store, b, r, root = self._store, self._b, self._r, self.root
        run, p, parent = r["id"], r["limits"], root.scope_id
        manifest = b.definition["manifest"]
        need(
            not r.get("recovering")
            and root.run_id == run
            and (parent == run or kind == "child")
        )
        need(key(instance, p["maxKeyBytes"]) and key(slot["key"], p["maxKeyBytes"]))
        decl = value(lookup_occurrence_declaration(manifest, kind, slot["key"], p))
        need(decl["original"] is slot)
        if kind == "region":
            region = decl["regionDefinition"]
            need(
                region["replay"] == "pure-read-only"
                and region.get("clarify", UNDEFINED) is UNDEFINED
                and all(
                    c["kind"] == "function"
                    and capability_data(c).replay == "pure-read-only"
                    for c in region["capabilities"]
                )
            )
        ident = digest(
            encode(["dh-occurrence-v1", run, parent, kind, slot["key"], instance])
        )

        def valid():
            return (
                b.current()
                and store._allow("dispatch", run)
                and store._allow("dispatch", ident)
                and store._allow("advance", ident)
                and store._allow("read", ident)
                and store._allow("advance", run)
            )

        def transaction(action, current):
            def work(tx):
                need(current() and valid() and store._live(tx, run, r["epoch"]))
                record = load(tx, run)
                nodes = record.setdefault("occurrences", {})
                need(record["revision"] == r["revision"] and record.get("executing"))
                need(parent == run or nodes[parent]["status"] == "pending")
                reused = action is register and ident in nodes
                result = action(nodes)
                need(
                    current()
                    and valid()
                    and len(encode(nodes).encode()) <= p["maxCheckpointBytes"]
                )
                if not reused:
                    record["revision"] += 1
                    save(tx, record)
                return accepted((result, record["revision"]))

            result, revision = value(store._tx(work))
            r["revision"] = revision
            return result

        def register(nodes):
            text = _encode(decl["input"], data, p)
            if kind == "actor":
                _stage(decl, stage, text, p)
            request = {
                "id": ident,
                "parentId": parent,
                "kind": kind,
                "key": slot["key"],
                "instanceKey": instance,
                "stage": stage,
                "inputJson": text,
                "inputDigest": digest(text),
                "pinDigest": value(
                    definition_pin_digest(decl["pin"], p["maxKeyBytes"])
                ),
            }
            if ident in nodes:
                old = nodes[ident]
                if old["status"] == "pending":
                    need(
                        r.get("_reenter") == ident
                        and all(old[k] == v for k, v in request.items())
                    )
                    need(store._allow("settle", ident))
                    r.pop("_reenter")
                    return deepcopy(old)
                need(
                    old["status"] == "accepted"
                    and all(old[k] == v for k, v in request.items())
                )
                need(
                    store._allow("read", ident)
                    and old["outputDigest"] == digest(old["outputJson"])
                )
                if kind == "region":
                    _recheck_region(old["projection"], region, manifest, p)
                return deepcopy(old)
            need(
                len(nodes) + 1 < p["maxOccurrencesPerRun"]
                and root.depth < p["maxDepth"]
            )
            need(not r.get("_reenter"))
            if kind == "child":
                need(store._allow("create", ident) and store._allow("read", ident))
            nodes[ident] = {**request, "status": "pending"}
            return nodes[ident]

        node = guard_live_memory(
            root,
            1 + p["maxOccurrencesPerRun"],
            lambda current, _: transaction(register, current),
        )
        need(node and valid())
        if node["status"] == "accepted":
            return {
                "status": "COMPLETE",
                "value": _decode(decl["output"], node["outputJson"], p),
            }

        candidate = {}

        def finish(result):
            encoded = _encode(decl["output"], result["value"], p)
            if kind == "region":
                need("projection" in candidate)
            else:
                need(candidate.get("value") == encoded)
            candidate["output"] = encoded
            return valid()

        def capture(native):
            candidate["projection"] = _region_projection(native, manifest, p)
            _recheck_region(candidate["projection"], region, manifest, p)
            return True

        data = _decode(decl["input"], node["inputJson"], p)

        async def actor(scope, attached):
            need(scope.scope_id == ident and valid())
            result = slot["runStage"](stage, data, scope)
            outcome = snapshot_outcome(
                await result if inspect.isawaitable(result) else result
            )
            if outcome["status"] != "COMPLETE":
                return outcome
            need(valid() and attached.project(slot["key"], lambda: {"stage": stage}))
            candidate["value"] = _encode(decl["output"], outcome["value"], p)
            return {
                "status": "COMPLETE",
                "value": _decode(decl["output"], candidate["value"], p),
            }

        borrowed = r.setdefault("_borrowed", {})
        need(ident not in borrowed)
        borrowed[ident] = finish
        try:
            if kind == "actor":
                result = await borrow_actor_scope(root, 1, actor, ident)
            elif kind == "region":
                result = await run_declared_workflow_region(
                    root, region, data, ident, capture
                )
            else:
                result = await self._run_child(decl, ident, data, valid, candidate)
        finally:
            borrowed.pop(ident, None)
        if result["status"] != "COMPLETE":
            return result
        need("output" in candidate and valid())

        def publish(nodes):
            need(nodes[ident] == node and store._allow("settle", ident) and valid())
            output = candidate["output"]
            need(_encode(decl["output"], result["value"], p) == output)
            nodes[ident].update(
                status="accepted", outputJson=output, outputDigest=digest(output)
            )
            if kind == "region":
                nodes[ident]["projection"] = candidate["projection"]
            result_value = _decode(decl["output"], output, p)
            need(store._allow("settle", ident) and valid())
            return result_value

        return {"status": "COMPLETE", "value": transaction(publish, valid)}

    async def _run_child(self, decl, ident, data, valid, candidate):
        from ._workflow import _native

        store, r = self._store, self._r
        p, definition = r["limits"], decl["childDefinition"]
        child = value(bind_durable_definition(definition, store._manifest, p))
        control, completion = definition["control"](), definition["completion"]
        _native(definition, control, p)
        need(
            not any(k in control for k in ("signal", "evidence", "observe"))
            and "model" not in control["limits"]
        )
        need(
            "observe" not in completion
            and not completion["requiredKnowledge"]
            and completion["terminalReads"] == 0
        )

        def current():
            return valid() and child.current() and control["current"]()

        def validate(output, view):
            codec = definition["output"]
            need(_encode(codec, output, p) == candidate["value"])
            checked = snapshot_outcome(completion["validate"](output, view))
            need(_encode(codec, output, p) == candidate["value"])
            return checked

        async def action(scope):
            need(scope.scope_id == ident and current())
            initial = definition["initialize"](data)
            stage = initial["next"]
            state = _decode(
                definition["state"],
                _encode(definition["state"], initial["state"], p),
                p,
            )
            local = _LocalStore(store, r["id"], ident)
            domain = {
                "id": child.pin["definitionId"],
                "pin": child.key,
                "fields": definition["memory"],
                "manifest": definition["manifest"],
                "goal": completion["goal"],
                "stage": stage,
            }
            memory = _memory.issue_memory(local, domain, ident, r["epoch"])
            detach = _memory.attach(scope, memory, local)

            async def invoke():
                context = _Child(scope, memory, store, child, r, self.root.scope_id)
                step = definition["continuations"][stage](context, state)
                if inspect.isawaitable(step):
                    step = await step
                need(
                    step["kind"] == "complete"
                    and step["outcome"]["status"] == "COMPLETE"
                    and current()
                )
                candidate["value"] = _encode(
                    definition["output"], step["outcome"]["value"], p
                )
                return {
                    "status": "COMPLETE",
                    "value": _decode(definition["output"], candidate["value"], p),
                }

            try:
                return await scope.work(1, invoke)
            finally:
                detach()

        return await borrow_declared_child_scope(
            self.root,
            ident,
            definition["limits"]["maxDepth"],
            control["limits"]["maxWork"],
            {"knowledge": control["knowledge"], "current": current},
            {**completion, "validate": validate},
            action,
        )


class _Child(OccurrenceMixin):
    def __init__(self, scope, memory, store, b, r, parent):
        self._store, self._b, self._r = store, b, r
        self.root, self.memory = scope, memory
        self.run = {
            "id": scope.scope_id,
            "rootId": r["id"],
            "parentId": parent,
            "pin": dict(b.pin),
            "epoch": r["epoch"],
            "phase": "RUNNING",
            "revision": 0,
            "controlRevision": 0,
            "delivery": "pending",
        }

    def accepted_wait(self, source):
        return rejected("CONTROL_STOPPED")

    acceptedWait = accepted_wait


def interrupted(tx, store, r):
    """Only one interrupted native leaf may re-enter, with no unsealed effects."""
    nodes = r.get("occurrences", {})
    pending = [k for k, v in nodes.items() if v["status"] == "pending"]
    need(
        not r.get("closedAttempt") and not r.get("stop") and not r.get("unsafeEffect"),
        "CONTROL_STOPPED",
    )
    need(
        len(pending) == 1
        and pending[0] == r.get("tail")
        and r.get("entered") == pending[0],
        "CONTROL_STOPPED",
    )
    ident = pending[0]
    need(nodes[ident]["parentId"] == r["id"], "CONTROL_STOPPED")
    need(
        tx.get("SELECT 1 AS n FROM dh_ops WHERE run_id=? LIMIT 1", [r["id"]])
        is UNDEFINED,
        "CONTROL_STOPPED",
    )
    need(
        tx.get(
            "SELECT 1 AS n FROM dh_memory WHERE run_id IN (?,?) LIMIT 1",
            [r["id"], ident],
        )
        is UNDEFINED,
        "CONTROL_STOPPED",
    )
    need(all(store._allow(a, ident) for a in ("read", "advance", "dispatch", "settle")))
    return ident
