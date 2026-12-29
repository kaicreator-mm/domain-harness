"""Durable admission and publication fail closed on authority changes."""

import asyncio

import pytest
from domain_harness.codec import DurableRebindManifest, accepted, rejected
from domain_harness.durable import ClientWorkflowStoreElement

from .support import options
from .test_oracle import definition, ok


async def done(ctx, n):
    return {"kind": "complete", "outcome": {"status": "COMPLETE", "value": n}}


def setup(tmp_path, handler=done, customize=None):
    opts = options(tmp_path / "db")
    policy = opts["policy"]
    policy.hide = False
    original = policy.authorize
    policy.authorize = lambda q: (
        rejected("SCOPE_DENIED") if policy.hide and "runId" in q else original(q)
    )
    s = ok(ClientWorkflowStoreElement.open(opts, "create-new"))
    d = definition(opts["declarations"], "auth", {"run": handler}, "run")
    if customize:
        customize(d)
        d["pin"]["codecManifestDigest"] = ok(DurableRebindManifest.definition_digest(d))
    return s, ok(s.bind(d)), opts


def test_fixed_authority_and_pages(tmp_path):
    s, b, opts = setup(tmp_path)
    policy = opts["policy"]
    policy.authorize = lambda q: accepted(True)
    ident = ok(asyncio.run(b.start("key", 1)))["id"]
    page = ok(s.list(1))
    assert not page["complete"] and ident not in page["nextCursor"]
    assert ok(s.list(1, page["nextCursor"])) == {"records": [], "complete": True}
    assert s.list(1, page["nextCursor"]) == rejected("SCOPE_DENIED")
    policy.hide = True
    assert s.list(1) == s.control(ident, 0, "cancel") == rejected("SCOPE_DENIED")
    policy.hide = False
    assert ok(s.configure_limits(0, {}))["revision"] == 0
    assert ok(asyncio.run(b.resume(ident, 0)))["phase"] == "SUCCEEDED"
    policy.denied.add("settle")
    assert b.acknowledge_result(ident, 4) == rejected("SCOPE_DENIED")
    assert ok(b.read_result(ident))["run"]["delivery"] == "pending"
    ok(s.close())
    opts["limits"] = {"busyTimeoutMs": 123}
    assert ClientWorkflowStoreElement.open(opts, "open-known") == rejected(
        "PIN_MISMATCH"
    )


@pytest.mark.parametrize(
    "change,code",
    [
        ({"maxActiveMs": 0}, "CONTROL_STOPPED"),
        ({"maxWallMs": 0}, "CONTROL_STOPPED"),
        ({"maxWork": 0}, "BUDGET_EXHAUSTED"),
    ],
)
def test_native_preview(tmp_path, change, code):
    def customize(d):
        control = d["control"]

        def adjusted():
            c = control()
            c["limits"].update(change)
            return c

        d["control"] = adjusted

    s, b, _ = setup(tmp_path, customize=customize)
    assert asyncio.run(b.start("x", 1)) == rejected(code)
    assert ok(s.list(1))["records"] == []
    ok(s.close())


@pytest.mark.parametrize(
    "probe,revision",
    [("same", 3), ("unknown", 4), ("error", 4), ("bad", 4), ("revoked", 3)],
)
def test_nonpublishable_step(tmp_path, probe, revision):
    async def action(ctx, n):
        if probe == "same":
            return {"kind": "checkpoint", "next": "run", "state": n}
        if probe == "unknown":
            return {"kind": "unknown", "next": "run", "state": n, "reason": "unknown"}
        if probe == "error":
            raise ValueError
        if probe == "revoked":
            opts["policy"].denied.add("settle")
        return await done(ctx, -1 if probe == "bad" else n)

    s, b, opts = setup(tmp_path, action)
    ident = ok(asyncio.run(b.start("x", 1)))["id"]
    assert asyncio.run(b.resume(ident, 0)) == rejected("CONTROL_STOPPED")
    opts["policy"].denied.clear()
    r = ok(s.inspect(ident))
    assert (r["phase"], r["revision"]) == ("RUNNING", revision)
    assert asyncio.run(b.resume(ident, revision)) == rejected("OWNER_BUSY")
    assert "outcome" not in ok(b.read_result(ident))
    ok(s.close())


def test_control_signal(tmp_path):
    signals = []

    async def action(ctx, n):
        ok(s.control(ctx.run["id"], 0, "cancel"))
        signals.append(ctx.root.signal.aborted)
        return await done(ctx, n)

    s, b, _ = setup(tmp_path, action)
    ident = ok(asyncio.run(b.start("x", 1)))["id"]
    assert ok(asyncio.run(b.resume(ident, 0)))["phase"] == "CANCELLED"
    assert signals == [True]
    ok(s.close())


def test_mutating_validator(tmp_path):
    validations = []

    def change(d):
        d["output"] = {
            "id": "answer",
            "version": 1,
            "encode": lambda x: x,
            "decode": accepted,
        }

        def validate(answer, *args):
            answer["n"] = 99
            validations.append(True)
            return {"status": "COMPLETE", "value": None}

        d["completion"]["validate"] = validate

    async def action(ctx, n):
        return await done(ctx, {"n": int(n)})

    s, b, _ = setup(tmp_path, action, change)
    ident = ok(asyncio.run(b.start("x", 12)))["id"]
    assert asyncio.run(b.resume(ident, 0)) == rejected("CONTROL_STOPPED")
    assert validations == [True]
    assert "outcome" not in ok(b.read_result(ident))
    ok(s.close())


def test_limits_after_rebind_and_metadata(tmp_path):
    def change(d):
        d["output"] = {"id": "str", "version": 1, "encode": str, "decode": accepted}
        definitions.append(d)

    async def large(ctx, data):
        return await done(ctx, "x" * 6144)

    definitions = []
    s, b, _ = setup(tmp_path, large, change)
    ident = ok(asyncio.run(b.start("x", 12)))["id"]
    assert ok(s.configure_limits(0, {"maxRecordBytes": 4096}))["revision"] == 1
    assert b.read_result(ident) == rejected("STORE_UNADMITTED")
    bound = ok(s.bind(definitions[0]))
    assert asyncio.run(bound.resume(ident, 0)) == rejected("CONTROL_STOPPED")
    assert "outcome" not in ok(bound.read_result(ident))
    s._db.transaction(lambda tx: tx.run("UPDATE dh_meta SET namespace='changed'", []))
    assert s.inspect(ident) == rejected("STORE_UNADMITTED")
    ok(s.close())
