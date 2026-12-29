"""D03 对照 A01 带标签 TS 参考。仅统一对象键序、临时 ID 和不透明存储句柄。"""

import asyncio
import re
from pathlib import Path

from dh_oracle import decode, load_records
from dh_oracle.tagged import UNDEFINED as JS_UNDEFINED
from dh_oracle.tagged import JsBigInt
from domain_harness.base import UNDEFINED
from domain_harness.codec import DurableRebindManifest, accepted, rejected
from domain_harness.durable import ClientWorkflowStoreElement
from testkit import run_reference

from .support import options

REFERENCE = Path(__file__).parent / "oracle" / "reference.jsonl"
SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"


def ok(reply):
    assert reply["kind"] == "accepted", reply
    return reply["value"]


def definition(manifest, name, continuations, first):
    def decode_quantity(n):
        if isinstance(n, str) and re.fullmatch(r"[1-9][0-9]*", n):
            return accepted(JsBigInt(n))
        return rejected("CODEC_INVALID")

    quantity = {
        "id": "quantity",
        "version": 1,
        "encode": str,
        "decode": decode_quantity,
    }
    pin = {
        "definitionId": name,
        "version": "1",
        "packageId": "run-fixtures",
        "packageDigest": "a" * 64,
        "schemaVersion": 1,
        "codecId": "quantity",
        "codecVersion": 1,
        "codecManifestDigest": "0" * 64,
    }

    def control(*_):
        return {
            "limits": {
                "maxWork": 1000000,
                "maxActiveMs": 5000,
                "maxWallMs": 5000,
                "maxSettlementMs": 100,
                "maxNoProgress": 5,
                "maxEvents": 100,
                "maxActiveScopes": 4,
            },
            "knowledge": {
                "maxItems": 10,
                "equal": lambda a, b: a is b,
                "current": lambda: {
                    "epoch": 0,
                    "context": {"scope": name, "revisions": {}},
                },
            },
            "current": lambda: True,
        }

    d = {
        "pin": pin,
        "input": quantity,
        "state": quantity,
        "output": quantity,
        "memory": {},
        "manifest": manifest,
        "limits": {"maxCalls": 40, "maxSteps": 60, "maxDepth": 4},
        "control": control,
        "completion": {
            "goal": name,
            "requiredKnowledge": [],
            "terminalReads": 0,
            "validate": lambda *_: {"status": "COMPLETE", "value": UNDEFINED},
        },
        "initialize": lambda v: {"next": first, "state": v},
        "continuations": continuations,
    }
    pin["codecManifestDigest"] = ok(DurableRebindManifest.definition_digest(d))
    return d


def fixtures():
    counts = {"verifications": 0, "decideRuns": 0}

    def decode_decision(v):
        if (
            isinstance(v, dict)
            and type(v.get("approved")) is bool
            and isinstance(v.get("approver"), str)
        ):
            return accepted(dict(v))
        return rejected("CODEC_INVALID")

    async def verify(e):
        counts["verifications"] += 1
        d = decode_decision(e["payload"])
        if (
            d["kind"] != "accepted"
            or d["value"]["approver"] != "manager-a"
            or e["decisionKey"] != "approve"
        ):
            return rejected("WAIT_MISMATCH")
        return accepted(
            {
                "value": d["value"],
                "sourceRevision": "mgr:manager-a",
                "evidenceRef": "ticket-42",
            }
        )

    source = {
        "id": "manager",
        "pin": "manager-v1",
        "codec": {
            "id": "decision",
            "version": 1,
            "encode": dict,
            "decode": decode_decision,
        },
        "verify": verify,
    }
    manifest = DurableRebindManifest.declare(lambda r: r.wait(source))

    async def finish(_, v):
        return {"kind": "complete", "outcome": {"status": "COMPLETE", "value": v}}

    async def request(_, state):
        return {
            "kind": "wait",
            "next": "decide",
            "state": state,
            "businessStatus": "ASK",
            "wait": {
                "kind": "approval",
                "sourceId": "manager",
                "correlation": "raise-approval",
                "decisionKey": "approve",
                "inputCodecId": "decision",
                "prompt": {"ask": "approve raise", "amount": str(state)},
            },
        }

    async def decide(ctx, v):
        counts["decideRuns"] += 1
        approved = ok(ctx.accepted_wait(source))["value"]["approved"]
        return await finish(ctx, JsBigInt(v * 10) if approved else v)

    simple = definition(manifest, "immediate", {"finish": finish}, "finish")
    root = definition(
        manifest, "owner-catalog", {"request": request, "decide": decide}, "request"
    )
    return manifest, source, simple, root, counts


def event(wait_id, revision, approved=True, who="manager-a"):
    return {
        "waitId": wait_id,
        "expectedRevision": revision,
        "eventId": "evt-" + who,
        "correlation": "raise-approval",
        "sourceId": "manager",
        "decisionKey": "approve",
        "expectedControlRevision": 0,
        "payload": {"approved": approved, "approver": who},
    }


async def replay(path, amount):
    manifest, _, simple, root, counts = fixtures()
    opts = options(path, manifest)
    rows = []
    ids = {}

    def normalize(v, k=None):
        if k in ("id", "rootId", "runId", "waitId"):
            assert isinstance(v, str) and v
            prefix = "wait-" if k == "waitId" else "run-"
            return ids.setdefault(v, prefix + str(len(ids) + 1))
        if v is UNDEFINED:
            return JS_UNDEFINED
        if isinstance(v, ClientWorkflowStoreElement):
            return {}
        if isinstance(v, dict):
            return {key: normalize(v[key], key) for key in sorted(v)}
        if isinstance(v, (list, tuple)):
            return [normalize(x) for x in v]
        return v

    def trace(name, reply):
        rows.append({"name": name, "reply": normalize(reply)})
        return reply

    store = ok(ClientWorkflowStoreElement.open(opts, "create-new"))
    try:
        ok(store.inspect_identity())
        for d in (simple, root):
            b = ok(store.bind(d))
            key = d["pin"]["definitionId"]
            trace("definition", d["pin"])
            c = ok(trace("start", await b.start(key, amount)))
            rid = c["id"]
            trace("repeat", await b.start(key, amount))
            trace("conflict", await b.start(key, JsBigInt(amount + 1)))
            trace("stale", await b.resume(rid, c["revision"] + 10))
            trace("earlyResult", b.read_result(rid))
            first, second = await asyncio.gather(
                b.resume(rid, c["revision"]), b.resume(rid, c["revision"])
            )
            r = ok(trace("resume", first))
            trace("race", second)
            if d is root:
                trace("blocked", await b.resume(rid, r["revision"]))
                w = ok(trace("pending", b.list_pending_waits(rid, 10)))["records"][0]
                trace("due", store.list_due(10))
                wid, pub = w["waitId"], w["publicationRevision"]
                for rev in (pub + 1, pub, pub):
                    trace(
                        "publicationAck", b.acknowledge_wait_publication(rid, wid, rev)
                    )
                trace("published", b.pending_wait(rid, wid))
                revision = r["revision"]
                good = event(wid, revision)
                for e in (
                    event(wid, revision, who="manager-b"),
                    good,
                    good,
                    event(wid, revision, False),
                ):
                    a = trace("resolve", await b.resolve_wait(rid, e))
                    if a["kind"] == "accepted":
                        r = a["value"]
                trace("consumed", b.list_pending_waits(rid, 10))
                ok(store.close())
                store = ok(
                    trace("reopen", ClientWorkflowStoreElement.open(opts, "open-known"))
                )
                b = ok(store.bind(d))
                r = ok(trace("resumeAfterWait", await b.resume(rid, r["revision"])))
                trace("after", b.list_pending_waits(rid, 10))
            trace("terminalResume", await b.resume(rid, r["revision"]))
            result = ok(trace("result", b.read_result(rid)))
            opts["policy"].denied.add("read")
            trace("revoked", b.read_result(rid))
            opts["policy"].denied.clear()
            rr = result["resultRevision"]
            for rev in (rr + 1, rr, rr):
                trace("resultAck", b.acknowledge_result(rid, rev))
            trace("readAfterAck", b.read_result(rid))
            trace("lateRepeat", await b.start(key, amount))
        trace("counts", counts)
        return rows
    finally:
        store.close()


def reference():
    (record,) = load_records(REFERENCE, whitelist={})
    assert record.ts_sha == SHA and record.case == "durable-approval"
    return record


def test_reference_invariants():
    rows = decode(reference().expected.value)
    assert len(rows) == 48

    def replies(name):
        return [r["reply"] for r in rows if r["name"] == name]

    _, _, simple, root, _ = fixtures()
    assert replies("definition") == [simple["pin"], root["pin"]]
    assert [(ok(r)["phase"], ok(r)["revision"]) for r in replies("start")] == [
        ("CREATED", 0)
    ] * 2
    assert [(ok(r)["phase"], ok(r)["revision"]) for r in replies("resume")] == [
        ("SUCCEEDED", 4),
        ("WAITING", 4),
    ]
    assert replies("race") == [rejected("REVISION_CONFLICT")] * 2
    assert replies("revoked") == [rejected("SCOPE_DENIED")] * 2
    assert [r.get("code") or ok(r)["revision"] for r in replies("resolve")] == [
        "WAIT_MISMATCH",
        5,
        5,
        "WAIT_MISMATCH",
    ]
    assert [
        (ok(r)["resultRevision"], ok(r)["outcome"]["value"]) for r in replies("result")
    ] == [(4, 12), (9, 120)]
    assert replies("publicationAck") == [
        rejected("REVISION_CONFLICT"),
        accepted(JS_UNDEFINED),
        accepted(JS_UNDEFINED),
    ]
    assert [r.get("code") or ok(r)["delivery"] for r in replies("resultAck")] == [
        "REVISION_CONFLICT",
        "acknowledged",
        "acknowledged",
    ] * 2
    assert replies("blocked") == [rejected("CONTROL_STOPPED")]
    assert replies("terminalResume") == [rejected("CONTROL_STOPPED")] * 2
    assert [ok(r)["outcome"] for r in replies("result")] == [
        ok(r)["outcome"] for r in replies("readAfterAck")
    ]
    assert replies("counts") == [{"verifications": 2, "decideRuns": 1}]


def test_ts_durable_differential(tmp_path):
    run_reference(reference(), lambda ctx, args: replay(tmp_path / "oracle.db", *args))
