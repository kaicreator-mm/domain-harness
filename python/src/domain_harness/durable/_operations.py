"""D03 原始操作的持久意图、独立观察和交付栅栏。任何 I/O 前先提交对应记录。"""

from __future__ import annotations

import asyncio
import inspect
import json
import re

from domain_harness.base import UNDEFINED
from domain_harness.codec import (
    accepted,
    canonical_durable_json,
    decode_durable_value,
    durable_digest,
    registered_operation_adapter,
    rejected,
)
from domain_harness.codec._codec import lookup_operation_adapter
from domain_harness.codec._contract import intersect_durable_limits
from domain_harness.operation import (
    attach_durable_operations,
    classify_operation,
    operation_intent,
    operation_unknown,
)
from domain_harness.session._composition import guard_live_memory
from domain_harness.session._resource import SessionAbortController
from domain_harness.session._runtime import snapshot_outcome

from ._common import (
    digest,
    encode,
    field,
    key,
    load,
    natural,
    need,
    save,
    unknown,
    value,
)


def unsettled(tx, run_id):
    """存在未达到权威结算的原始操作时，不允许发布成功结果。"""
    return (
        tx.get(
            "SELECT 1 AS n FROM dh_ops WHERE run_id=? AND "
            "json_extract(body,'$.state') IS NOT 'settled' LIMIT 1",
            [run_id],
        )
        is not UNDEFINED
    )


def release(tx, run_id):
    """ACK 与已结算资源栅栏的释放在同一事务完成。"""
    need(not unsettled(tx, run_id), "CONTROL_STOPPED")
    tx.run(
        "UPDATE dh_ops SET body=json_set(body,'$.active',0) WHERE run_id=? "
        "AND json_extract(body,'$.state')='settled'",
        [run_id],
    )


def _read(tx, ident, limits):
    row = tx.get(
        "SELECT run_id,body FROM dh_ops WHERE id=? AND length(CAST(body AS BLOB))<=?",
        [ident, limits["maxPayloadBytes"]],
    )
    need(row is not UNDEFINED)
    try:
        op = json.loads(row["body"])
        ref, run = op["ref"], row["run_id"]
        need(
            op["run"] == run
            and ref["operationId"] == ident
            and ident
            == durable_digest(
                encode(["dh-operation-v1", run, run, ref["operationSlot"]])
            )
            and all(
                key(x, limits["maxKeyBytes"])
                for x in (
                    run,
                    ref["operationSlot"],
                    ref["providerId"],
                    ref["resourceNamespace"],
                    ref["resourceKey"],
                    op["adapter"],
                    op["pin"],
                )
            )
            and re.fullmatch("[a-f0-9]{64}", ref["inputDigest"])
            and natural(op["count"])
            and op["state"] in ("uncertain", "settled")
            and op["active"] in (0, 1)
            and (op["active"] or op["state"] == "settled"),
            "STORE_CORRUPT",
        )
        return op
    except (KeyError, ValueError, TypeError):
        return value(rejected("STORE_CORRUPT"))


def _save(tx, op, limits):
    body = encode(op)
    need(len(body.encode()) <= limits["maxPayloadBytes"], "BOUND_EXCEEDED")
    tx.run(
        "INSERT INTO dh_ops(id,run_id,body) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
        [op["ref"]["operationId"], op["run"], body],
    )
    used = tx.get("SELECT sum(length(CAST(body AS BLOB))) AS n FROM dh_ops", [])
    need(used["n"] <= limits["maxPayloadBytes"], "BOUND_EXCEEDED")


def _original(store, op, p):
    ref = op["ref"]
    adapter = value(
        lookup_operation_adapter(
            store._manifest, ref["providerId"], op["adapter"], op["pin"], p
        )
    )
    codec = field(adapter, "descriptor")
    identity = value(
        canonical_durable_json(
            [field(codec, "id"), field(codec, "version")], p, p["maxRecordBytes"]
        )
    )
    need(
        identity == op["descriptorCodec"]
        and durable_digest(op["descriptorJson"]) == op["descriptorDigest"],
        "PIN_MISMATCH",
    )
    descriptor = value(
        decode_durable_value(codec, op["descriptorJson"], p, p["maxRecordBytes"])
    )
    if op["state"] == "settled":
        proof = op["proof"]
        need(
            proof["kind"]
            in ("committed", "authoritative-no-effect", "definitively-never-committed")
            and key(proof["receipt"], p["maxKeyBytes"])
            and decode_durable_value(
                field(adapter, "output"), proof["output"], p, p["maxRecordBytes"]
            )["kind"]
            == "accepted",
            "STORE_CORRUPT",
        )
    return adapter, {"original": dict(ref), "descriptor": descriptor}


def _reserve(tx, store, op, p, live):
    need(op["count"] < p["maxObservationsPerOperation"], "BUDGET_EXHAUSTED")
    adapter, original = _original(store, op, p)
    op["count"] += 1
    if live:
        need(op["active"], "CONTROL_STOPPED")
        op["state"] = "uncertain"
    _save(tx, op, p)
    return op, adapter, original, p


def _settle(tx, store, reservation, observed):
    previous, adapter, _, p = reservation
    ident = previous["ref"]["operationId"]
    op = _read(tx, ident, p)
    need(op == previous, "REVISION_CONFLICT")
    actual, original = _original(store, op, p)
    need(actual is adapter, "PIN_MISMATCH")
    result = value(classify_operation(adapter, original, observed, p))
    proof = {k: result[k] for k in ("kind", "receipt", "output")}
    if "proof" in op and op["proof"] != proof:
        unknown("PROVIDER_UNKNOWN")
    need(registered_operation_adapter(store._manifest, adapter, p), "PIN_MISMATCH")
    op.update(state="settled", proof=proof)
    _save(tx, op, p)
    return result


async def _call(callback, *args):
    answer = callback(*args)
    return await answer if inspect.isawaitable(answer) else answer


async def observe(store, operation_id):
    """独立权威观察只扣观察额度，不取得运行所有权，也不重发操作。"""
    if not key(operation_id, store._limits["maxKeyBytes"]):
        return rejected("STORE_UNADMITTED")
    revision = store._identity["policyRevision"]

    def allowed(run):
        return (
            not store._closed
            and store._identity["policyRevision"] == revision
            and store._allow("read", run)
            and store._allow("settle", run)
        )

    def reserve(tx):
        op = _read(tx, operation_id, store._limits)
        need(allowed(op["run"]))
        run = load(tx, op["run"])
        p = value(intersect_durable_limits(run["limits"], store._limits))
        reserved = _reserve(tx, store, op, p, False)
        need(allowed(op["run"]), "CONTROL_STOPPED")
        return accepted(reserved)

    reply = store._tx(reserve)
    if reply["kind"] != "accepted":
        return reply
    reservation = reply["value"]
    op, adapter, original, p = reservation
    controller = SessionAbortController()
    uncertain = {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}
    if not allowed(op["run"]) or not registered_operation_adapter(
        store._manifest, adapter, p
    ):
        return uncertain
    task = asyncio.create_task(
        _call(field(adapter, "readback"), original, controller.signal)
    )
    try:
        done, _ = await asyncio.wait([task], timeout=p["observationMs"] / 1000)
        if not done:
            return uncertain
        observed = task.result()
    except Exception:  # noqa: BLE001 - untrusted host failures must stay on the reply channel
        return uncertain
    finally:
        if not task.done():
            task.cancel()
            task.add_done_callback(lambda t: None if t.cancelled() else t.exception())
            controller.abort()
    if store._closed or store._identity["policyRevision"] != revision:
        return uncertain

    def settle(tx):
        need(allowed(op["run"]), "REVISION_CONFLICT")
        result = _settle(tx, store, reservation, observed)
        need(allowed(op["run"]), "CONTROL_STOPPED")
        return accepted(
            {
                "kind": result["kind"],
                "operationId": operation_id,
                "receiptRef": result["receipt"],
            }
        )

    return store._tx(settle)


def attach(root, store, b, r):
    """仅实际运行根可生成 intent。重复调用同一槽位只会再次做权威观察。"""
    manifest, run, epoch = b.definition["manifest"], r["id"], r["epoch"]
    p = value(intersect_durable_limits(r["limits"], store._limits))
    active = True

    async def runner(slot, input, adapter):
        def allowed():
            return (
                active
                and root.scope_id == root.run_id == run
                and b.current()
                and registered_operation_adapter(manifest, adapter, p)
                and registered_operation_adapter(store._manifest, adapter, p)
                and all(
                    store._allow(action, run)
                    for action in ("advance", "dispatch", "settle")
                )
            )

        def transaction(action):
            def work(current, _view):
                def perform(tx):
                    need(
                        current() and allowed() and store._live(tx, run, epoch),
                        "CONTROL_STOPPED",
                    )
                    answer = action(tx)
                    need(
                        current() and allowed() and store._live(tx, run, epoch),
                        "CONTROL_STOPPED",
                    )
                    return accepted(answer)

                return store._tx(perform)

            reply = guard_live_memory(
                root, 1 + (p["maxRecordBytes"] + 255) // 256, work
            )
            return value(reply or rejected("BUDGET_EXHAUSTED"))

        def prepare(tx):
            intent = value(
                operation_intent(manifest, run, run, slot, input, adapter, p)
            )
            ref = intent["ref"]
            ident = ref["operationId"]
            fields = {
                "run": run,
                "adapter": field(adapter, "adapterId"),
                "pin": field(adapter, "adapterPin"),
                "ref": dict(ref),
                "descriptorJson": intent["descriptorJson"],
                "descriptorDigest": intent["descriptorDigest"],
                "descriptorCodec": intent["descriptorCodec"],
            }
            if tx.get("SELECT id FROM dh_ops WHERE id=?", [ident]) is not UNDEFINED:
                old = _read(tx, ident, p)
                need(
                    old["active"] and all(old[k] == v for k, v in fields.items()),
                    "REVISION_CONFLICT",
                )
                if r.get("recovering"):
                    need(
                        ident == r["recovering"] and old["state"] == "settled",
                        "CONTROL_STOPPED",
                    )
                return intent, False
            need(not r.get("recovering"), "CONTROL_STOPPED")
            if decl := b.definition.get("operationRecovery", {}).get(r.get("next")):
                need(decl["slot"] == slot, "CONTROL_STOPPED")
                cur = load(tx, run)
                need(
                    not cur.get("seal")
                    and not cur.get("wait")
                    and not cur.get("waitHistory"),
                    "CONTROL_STOPPED",
                )
                cur["seal"] = {
                    "ident": ident,
                    "descriptor": intent["descriptorDigest"],
                    "checkpoint": digest(encode([cur["next"], cur["state"]])),
                    "slot": slot,
                    "resume": decl["resume"],
                }
                save(tx, cur)
            busy = tx.get(
                "SELECT id FROM dh_ops WHERE json_extract(body,'$.active')=1 "
                "AND json_extract(body,'$.ref.providerId')=? "
                "AND json_extract(body,'$.ref.resourceNamespace')=? "
                "AND json_extract(body,'$.ref.resourceKey')=? LIMIT 1",
                [ref["providerId"], ref["resourceNamespace"], ref["resourceKey"]],
            )
            need(busy is UNDEFINED, "CONTROL_STOPPED")
            need(
                tx.get("SELECT count(*) AS n FROM dh_ops WHERE run_id=?", [run])["n"]
                < p["maxOperationsPerRun"],
                "BOUND_EXCEEDED",
            )
            _save(tx, dict(fields, active=1, count=0, state="uncertain"), p)
            return intent, True

        try:
            intent, dispatch = transaction(prepare)
            ident = intent["ref"]["operationId"]
            if dispatch:

                async def send():
                    if not allowed():
                        return operation_unknown()
                    try:
                        await _call(
                            field(adapter, "dispatch"),
                            intent["ref"],
                            intent["input"],
                            root.signal,
                        )
                    except Exception:  # noqa: BLE001 - untrusted host failures must stay on the reply channel
                        # 调度异常可能发生在外部效果之后，只能以原始读回为准。
                        return {"status": "COMPLETE", "value": UNDEFINED}
                    return {"status": "COMPLETE", "value": UNDEFINED}

                if (await root.work(1, send))["status"] != "COMPLETE":
                    return operation_unknown()

            reservation = transaction(
                lambda tx: _reserve(tx, store, _read(tx, ident, p), p, True)
            )

            async def read():
                if not allowed() or reservation[1] is not adapter:
                    return operation_unknown()
                return snapshot_outcome(
                    await _call(field(adapter, "readback"), reservation[2], root.signal)
                )

            observed = await root.work(1, read)
            result = transaction(lambda tx: _settle(tx, store, reservation, observed))
            if result["kind"] == "definitively-never-committed":
                return operation_unknown()
            if r.get("recovering") == ident:
                r["verified"] = True
            return {"status": "COMPLETE", "value": result["value"]}
        except Exception:  # noqa: BLE001 - untrusted host failures must stay on the reply channel
            return operation_unknown()

    clear = attach_durable_operations(root, runner)

    def detach():
        nonlocal active
        active = False
        clear()

    return detach


def recover(tx, store, b, r):
    """Only a previously sealed, now authoritatively settled slot can resume."""
    seal = r["seal"]
    decl = b.definition.get("operationRecovery", {}).get(r["next"])
    need(
        decl == {"slot": seal["slot"], "resume": seal["resume"]}
        and seal["checkpoint"] == digest(encode([r["next"], r["state"]])),
        "PIN_MISMATCH",
    )
    op = _read(tx, seal["ident"], r["limits"])
    need(
        op["run"] == r["id"]
        and op["active"]
        and op["state"] == "settled"
        and op["proof"]["kind"] in ("committed", "authoritative-no-effect")
        and op["ref"]["operationSlot"] == seal["slot"]
        and op["descriptorDigest"] == seal["descriptor"]
        and not unsettled(tx, r["id"]),
        "CONTROL_STOPPED",
    )
    adapter, _ = _original(store, op, r["limits"])
    need(
        registered_operation_adapter(b.definition["manifest"], adapter, r["limits"]),
        "PIN_MISMATCH",
    )
    r.update(next=seal["resume"], recovering=seal["ident"])
    r.pop("seal")


def verify_all(tx, store, r):
    after = ""
    for _ in range(r["limits"]["maxOperationsPerRun"] + 1):
        row = tx.get(
            "SELECT id FROM dh_ops WHERE run_id=? AND id>? ORDER BY id LIMIT 1",
            [r["id"], after],
        )
        if row is UNDEFINED:
            return
        after = row["id"]
        op = _read(tx, after, r["limits"])
        need(
            op["state"] == "settled"
            and op["proof"]["kind"] in ("committed", "authoritative-no-effect")
            and op["active"] == (r["delivery"] == "pending"),
            "STORE_CORRUPT",
        )
        _original(store, op, r["limits"])
    need(False, "BOUND_EXCEEDED")
