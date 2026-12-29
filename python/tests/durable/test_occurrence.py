"""D03 持久实例使用真实原生作用域和 SQLite。"""

import asyncio

import pytest
from domain_harness.codec import DurableRebindManifest, accepted
from domain_harness.durable import ClientWorkflowStoreElement

from .support import options
from .test_oracle import definition, ok


def complete(v):
    return {"status": "COMPLETE", "value": v}


def region_definition(control, calls):
    def plan(view, root):
        calls.append(root.scope_id)
        return complete(
            {
                "source": "native",
                "proposal": {
                    "runId": view["runId"],
                    "regionId": view["regionId"],
                    "planRevision": view.get("planRevision") or 0,
                    "factRevision": view["factRevision"],
                    "action": "finish",
                    "edits": [],
                },
            }
        )

    return {
        "id": "inspect",
        "goal": "price",
        "replay": "pure-read-only",
        "limits": {
            "maxWork": 20000000,
            "maxDescendantDepth": 1,
            "maxCandidateBytes": 16384,
            "maxJsonDepth": 10,
            "maxJsonItems": 1024,
            "maxNodes": 1,
            "maxBindings": 1,
            "maxEdits": 1,
            "maxProjectionBytes": 16384,
        },
        "knowledge": control["knowledge"],
        "current": lambda: True,
        "capabilities": [],
        "contextSlots": {},
        "layout": [],
        "requiredKnowledge": [],
        "optionalKnowledge": [],
        "constraints": [],
        "plan": plan,
        "refresh": lambda *_: complete(
            {"observations": [], "dependencies": [], "changed": [], "slotEvidence": {}}
        ),
        "admit": lambda *_: complete(None),
        "canSkip": lambda *_: complete(None),
        "canRebind": lambda *_: complete(None),
        "complete": lambda *_: complete(42),
    }


def scenario(kind, *, fail=False, epoch=None, crash=False):
    calls, outcomes = [], []

    async def child_step(ctx, n):
        if crash:
            import os

            os._exit(24)
        calls.append(ctx.root.scope_id)
        assert ctx.root.scope_id == ctx.run["id"] != ctx.root.run_id
        return {"kind": "complete", "outcome": complete(n)}

    async def actor_step(stage, n, root):
        calls.append(root.scope_id)
        if fail:
            raise ValueError("actor failed")
        return complete(n)

    empty = DurableRebindManifest.declare(lambda _: None)
    child = definition(empty, "borrowed", {"run": child_step}, "run")
    slot = {
        "key": "calculate",
        "pin": child["pin"],
        "input": child["input"],
        "output": child["output"],
    }
    if kind == "actor":
        slot.update(
            stages=["price"],
            validateStage=lambda *_: accepted(True),
            runStage=actor_step,
        )
    if kind == "region":
        slot.update(definition=region_definition(child["control"](), calls))
        if epoch is not None:
            slot["definition"]["knowledge"]["current"] = lambda: {
                "epoch": epoch[0],
                "context": {"scope": "borrowed", "revisions": {}},
            }

    def register(registry):
        if kind == "child":
            registry.child(slot, child)
        else:
            getattr(registry, kind)(slot)

    manifest = DurableRebindManifest.declare(register)

    async def invoke(ctx, n):
        args = ["price", n] if kind == "actor" else [n]
        result = await getattr(ctx, kind)(slot, "order-1", *args)
        outcomes.append(result)
        return result

    async def first(ctx, n):
        await invoke(ctx, n)
        return {"kind": "checkpoint", "next": "second", "state": n}

    async def second(ctx, n):
        return {"kind": "complete", "outcome": await invoke(ctx, n)}

    d = definition(manifest, "root", {"first": first, "second": second}, "first")
    if kind == "region":
        control = d["control"]()
        control["limits"]["maxWork"] = 30000000
        d["control"] = lambda: control
        d["pin"]["codecManifestDigest"] = ok(DurableRebindManifest.definition_digest(d))
    return manifest, d, calls, outcomes


@pytest.mark.parametrize("kind", ["child", "actor", "region"])
def test_durable_instance_reuse(tmp_path, kind):
    async def run():
        manifest, d, calls, outcomes = scenario(kind)
        opts = options(tmp_path / "flow.db", manifest)
        store = ok(ClientWorkflowStoreElement.open(opts, "create-new"))
        try:
            flow = ok(store.bind(d))
            r = ok(await flow.start("request", 42))
            first = ok(await flow.resume(r["id"], r["revision"]))
            assert outcomes and outcomes[0]["status"] == "COMPLETE", (
                outcomes,
                calls,
                first,
            )
            assert len(calls) == 1 and calls[0] != r["id"]
            ok(store.close())
            store = ok(ClientWorkflowStoreElement.open(opts, "open-known"))
            flow = ok(store.bind(d))
            last = ok(await flow.resume(r["id"], first["revision"]))
            assert last["phase"] == "SUCCEEDED", (last, outcomes)
            assert len(calls) == 1 and len(outcomes) == 2 and outcomes[0] == outcomes[1]
        finally:
            store.close()

    asyncio.run(run())


def test_failed_borrow_cannot_be_ignored(tmp_path):
    async def run():
        manifest, d, calls, outcomes = scenario("actor", fail=True)
        store = ok(
            ClientWorkflowStoreElement.open(
                options(tmp_path / "failed.db", manifest), "create-new"
            )
        )
        try:
            flow = ok(store.bind(d))
            r = ok(await flow.start("request", 42))
            after = await flow.resume(r["id"], r["revision"])
            assert len(calls) == 1 and outcomes[0]["status"] == "FAILED"
            assert after == {"kind": "rejected", "code": "CONTROL_STOPPED"}
            assert (await flow.resume(r["id"], ok(store.inspect(r["id"]))["revision"]))[
                "kind"
            ] == "rejected"
            assert len(calls) == 1
        finally:
            store.close()

    asyncio.run(run())


def test_nested_child_and_declaration_checks(tmp_path):
    entered, rejected_calls = [], []

    def slot_for(d):
        return {
            "key": d["pin"]["definitionId"],
            "pin": d["pin"],
            "input": d["input"],
            "output": d["output"],
        }

    async def leaf(ctx, number):
        entered.append((ctx.run["id"], ctx.run["parentId"]))
        return {"kind": "complete", "outcome": complete(number)}

    leaf_d = definition(
        DurableRebindManifest.declare(lambda _: None), "leaf", {"go": leaf}, "go"
    )
    leaf_slot = slot_for(leaf_d)

    async def parent(ctx, number):
        entered.append((ctx.run["id"], ctx.run["parentId"]))
        out = await ctx.child(leaf_slot, "one", number)
        return {"kind": "complete", "outcome": out}

    children = DurableRebindManifest.declare(
        lambda registry: registry.child(leaf_slot, leaf_d)
    )
    parent_d = definition(children, "parent", {"go": parent}, "go")
    parent_slot = slot_for(parent_d)

    def register(registry):
        registry.child(leaf_slot, leaf_d)
        registry.child(parent_slot, parent_d)

    manifest = DurableRebindManifest.declare(register)

    async def invoke(ctx, number):
        rejected_calls.append(await ctx.child(dict(parent_slot), "one", number))
        result = await ctx.child(parent_slot, "one", number)
        rejected_calls.append(await ctx.child(parent_slot, "one", 77))
        return {"kind": "complete", "outcome": result}

    async def run():
        store = ok(
            ClientWorkflowStoreElement.open(
                options(tmp_path / "family.db", manifest), "create-new"
            )
        )
        try:
            flow = ok(store.bind(definition(manifest, "top", {"go": invoke}, "go")))
            start = ok(await flow.start("request", 42))
            final = ok(await flow.resume(start["id"], start["revision"]))
            assert final["phase"] == "SUCCEEDED"
            assert (
                len(entered) == 2
                and entered[0][1] == start["id"]
                and entered[1][1] == entered[0][0]
            )
            assert all(
                r["reason"]["code"] == "WORKFLOW_DURABLE_ADMISSION"
                for r in rejected_calls
            )
        finally:
            store.close()

    asyncio.run(run())


def test_stale_region_does_not_replay_or_reuse(tmp_path):
    async def run():
        epoch = [0]
        manifest, d, calls, outcomes = scenario("region", epoch=epoch)
        store = ok(
            ClientWorkflowStoreElement.open(
                options(tmp_path / "stale.db", manifest), "create-new"
            )
        )
        try:
            flow = ok(store.bind(d))
            r = ok(await flow.start("request", 42))
            first = ok(await flow.resume(r["id"], r["revision"]))
            assert outcomes[0]["status"] == "COMPLETE"
            epoch[0] += 1
            second = await flow.resume(r["id"], first["revision"])
            assert second.get("value", {}).get("phase") != "SUCCEEDED"
            assert outcomes[1]["reason"]["code"] == "WORKFLOW_DURABLE_ADMISSION"
            assert len(calls) == 1
        finally:
            store.close()

    asyncio.run(run())


@pytest.mark.parametrize("deny", ["read", "advance", "create", "settle", "dispatch"])
def test_child_authority(tmp_path, deny):
    manifest, d, calls, outcomes = scenario("child")
    opts = options(tmp_path / "auth.db", manifest)
    root = []

    def authorize(q):
        if q.get("runId") and q["runId"] not in root and q["action"] == deny:
            return {"kind": "rejected", "code": "SCOPE_DENIED"}
        return accepted(True)

    opts["policy"].authorize = authorize
    s = ok(ClientWorkflowStoreElement.open(opts, "create-new"))
    f = ok(s.bind(d))
    root.append(ok(asyncio.run(f.start("order", 12)))["id"])
    asyncio.run(f.resume(root[0], 0))
    assert outcomes[0]["status"] != "COMPLETE"
    if deny != "settle":
        assert not calls
    assert "outcome" not in ok(f.read_result(root[0]))
    ok(s.close())


def _interrupt_child(path, ident):
    import os

    manifest, d, _, _ = scenario("child", crash=True)
    opts = options(path, manifest)
    opts["policy"].clock = 1_700_000_000_000  # Shared synthetic clock across spawn.
    s = ok(ClientWorkflowStoreElement.open(opts, "open-known"))
    f = ok(s.bind(d))
    asyncio.run(f.resume(ident, 0))
    os._exit(1)


def test_proven_interrupted_child_reentry(tmp_path):
    import multiprocessing

    path = tmp_path / "crash.db"
    manifest, d, calls, _ = scenario("child")
    opts = options(path, manifest)
    opts["policy"].clock = 1_700_000_000_000  # Shared synthetic clock across spawn.
    s = ok(ClientWorkflowStoreElement.open(opts, "create-new"))
    f = ok(s.bind(d))
    ident = ok(asyncio.run(f.start("order", 42)))["id"]
    ok(s.close())
    child = multiprocessing.get_context("spawn").Process(
        target=_interrupt_child, args=(path, ident)
    )
    child.start()
    child.join(20)
    if child.is_alive():
        child.kill()
        child.join()
    assert child.exitcode == 24
    policy = opts["policy"]
    policy.clock += 1
    s = ok(ClientWorkflowStoreElement.open(opts, "open-known"))
    f = ok(s.bind(d))
    rev = ok(s.inspect(ident))["revision"]
    assert asyncio.run(f.resume(ident, rev))["code"] == "OWNER_UNPROVEN"
    policy.stopped = True
    progress = ok(asyncio.run(f.resume(ident, rev)))
    assert progress["phase"] == "RECOVERING" and progress["epoch"] == 2
    result = ok(asyncio.run(f.resume(ident, progress["revision"])))
    assert result["phase"] == "SUCCEEDED" and len(calls) == 1
    ok(s.close())
