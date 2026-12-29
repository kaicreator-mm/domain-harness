"""D03 wait races, independent of the captured TS approval trace."""

import asyncio
import hashlib
import json

from domain_harness.codec import DurableRebindManifest, accepted, rejected
from domain_harness.durable._store import ClientWorkflowStoreElement as Store

from .support import options
from .test_oracle import event, fixtures, ok


def _setup(tmp_path, verify=None):
    manifest, source, _, root, _ = fixtures()
    if verify:
        source["verify"] = verify
        manifest = DurableRebindManifest.declare(lambda registry: registry.wait(source))
        root["manifest"] = manifest
    opts = options(tmp_path / "wait.db", manifest)
    now = opts["policy"].clock
    original = root["continuations"]["request"]

    async def request(ctx, amount):
        step = await original(ctx, amount)
        step["wait"].update(dueAt=now + amount, expiresAt=now + 200)
        return step

    root["continuations"]["request"] = request
    store = ok(Store.open(opts, "create-new"))
    return store, ok(store.bind(root)), opts, root


async def _waiting(flow, amount=12):
    run = ok(await flow.start(str(amount), amount))
    rid = run["id"]
    waiting = ok(await flow.resume(rid, run["revision"]))
    assert waiting["phase"] == "WAITING"
    (w,) = ok(flow.list_pending_waits(rid, 1))["records"]
    data = ["dh-wait-v1", rid, rid, "raise-approval", waiting["revision"]]
    assert (
        w["waitId"]
        == hashlib.sha256(json.dumps(data, separators=(",", ":")).encode()).hexdigest()
    )
    return rid, event(w["waitId"], waiting["revision"])


def test_due_page_is_read_only_opaque_and_ordered(tmp_path):
    async def run():
        store, flow, opts, _ = _setup(tmp_path)
        try:
            waits = [await _waiting(flow, amount) for amount in (19, 2, 35)]
            assert ok(store.list_due(2)) == {"complete": True, "records": []}
            opts["policy"].clock += 20
            page = ok(store.list_due(1))
            assert not page["complete"] and page["records"][0]["runId"] == waits[1][0]
            assert store.list_due(1, "forged") == rejected("SCOPE_DENIED")
            end = ok(store.list_due(1, page["nextCursor"]))
            assert end["complete"] and end["records"][0]["runId"] == waits[0][0]
            assert store.list_due(1, page["nextCursor"]) == rejected("SCOPE_DENIED")
            opts["policy"].denied.add("read")
            assert ok(store.list_due(1)) == {"complete": True, "records": []}
            opts["policy"].denied.clear()
            for rid, e in waits:
                assert ok(store.inspect(rid))["revision"] == e["expectedRevision"]
                assert ok(flow.pending_wait(rid, e["waitId"]))["phase"] == "pending"
        finally:
            store.close()

    asyncio.run(run())


def test_wait_verification_rechecks_authority_clock_and_identity(tmp_path):
    async def run():
        async def verify(e):
            ok(store.inspect(rid))  # Reentrant read must run outside any transaction.
            if action == "deny":
                opts["policy"].denied.add("read")
            elif action == "mutate":
                e["payload"]["approved"] = False
            elif action == "expire":
                opts["policy"].clock += 200
            elif action == "error":
                raise RuntimeError()
            elif action == "invalid":
                return accepted(
                    {"value": {}, "sourceRevision": "rev", "evidenceRef": "ticket"}
                )
            return accepted(
                {
                    "value": e["payload"],
                    "sourceRevision": "rev",
                    "evidenceRef": "ticket",
                }
            )

        store, flow, opts, _ = _setup(tmp_path, verify)
        try:
            rid, e = await _waiting(flow)
            for action, code in [
                ("deny", "SCOPE_DENIED"),
                ("mutate", "REVISION_CONFLICT"),
                ("error", "PROVIDER_UNKNOWN"),
                ("invalid", "CODEC_INVALID"),
                ("expire", "WAIT_EXPIRED"),
            ]:
                msg = event(e["waitId"], e["expectedRevision"])
                reply = await flow.resolve_wait(rid, msg)
                assert reply["code"] == code
                opts["policy"].denied.clear()
                assert ok(store.inspect(rid))["revision"] == e["expectedRevision"]
                assert ok(flow.pending_wait(rid, e["waitId"]))["phase"] == "pending"
        finally:
            store.close()

    asyncio.run(run())


def test_concurrent_verifiers_one_commit_and_duplicate_after_seal(tmp_path):
    async def run():
        started, release = asyncio.Event(), asyncio.Event()
        calls = []

        async def verify(e):
            calls.append(e["eventId"])
            started.set()
            await release.wait()
            return accepted(
                {
                    "value": e["payload"],
                    "sourceRevision": "rev",
                    "evidenceRef": "ticket",
                }
            )

        store, flow, opts, root = _setup(tmp_path, verify)
        peer = ok(Store.open(opts, "open-known"))
        try:
            other = ok(peer.bind(root))
            rid, e = await _waiting(flow)
            first = asyncio.create_task(flow.resolve_wait(rid, e))
            await asyncio.wait_for(started.wait(), 2)
            second = asyncio.create_task(other.resolve_wait(rid, e))
            await asyncio.sleep(0)
            release.set()
            a, b = await asyncio.gather(first, second)
            assert a == b and ok(a)["revision"] == e["expectedRevision"] + 1
            assert len(calls) == 2
            done = ok(await other.resume(rid, ok(a)["revision"]))
            assert done["phase"] == "SUCCEEDED"
            assert ok(await flow.resolve_wait(rid, e)) == done
            assert len(calls) == 2
            assert ok(flow.pending_wait(rid, e["waitId"]))["phase"] == "consumed"
            assert ok(flow.list_pending_waits(rid, 1))["records"] == []
        finally:
            peer.close()
            store.close()

    asyncio.run(run())


def test_wait_pause_resume_rebinds_control_revision(tmp_path):
    async def run():
        store, flow, _, _ = _setup(tmp_path)
        try:
            rid, e = await _waiting(flow)
            ok(store.control(rid, 0, "pause"))
            assert await flow.resolve_wait(rid, e) == rejected("WAIT_MISMATCH")
            ok(store.control(rid, 1, "resume"))
            assert await flow.resolve_wait(rid, e) == rejected("REVISION_CONFLICT")
            assert (
                ok(flow.pending_wait(rid, e["waitId"]))["expectedControlRevision"] == 2
            )
            ok(await flow.resolve_wait(rid, dict(e, expectedControlRevision=2)))
        finally:
            store.close()

    asyncio.run(run())


def test_event_identity_scoped_to_source_and_cancel_hides_prompt(tmp_path):
    async def run():
        store, flow, _, _ = _setup(tmp_path)
        try:
            rid, first = await _waiting(flow, 10)
            other, second = await _waiting(flow, 11)
            ok(await flow.resolve_wait(rid, first))
            assert await flow.resolve_wait(other, second) == rejected("WAIT_MISMATCH")
            assert ok(store.inspect(other))["revision"] == second["expectedRevision"]
            assert ok(store.control(other, 0, "cancel"))["phase"] == "CANCELLED"
            assert not ok(flow.list_pending_waits(other, 1))["records"]
            assert flow.pending_wait(other, second["waitId"]) == rejected(
                "SCOPE_DENIED"
            )
            assert flow.acknowledge_wait_publication(
                other, second["waitId"], second["expectedRevision"]
            ) == rejected("CONTROL_STOPPED")
        finally:
            store.close()

    asyncio.run(run())
