"""D03 持久记忆，运行真实 SQLite 和清单检验。"""

import pytest
from domain_harness.codec import DurableRebindManifest, accepted, rejected
from domain_harness.durable import _memory
from domain_harness.durable._store import ClientWorkflowStoreElement

from .support import options

SCOPE = {"kind": "task", "id": "task-a"}


def ok(reply):
    assert reply["kind"] == "accepted", reply
    return reply["value"]


def candidate(value="first", revision="1", *, sources=None, scope=SCOPE):
    return {
        "origin": "derived" if sources else "user",
        "value": value,
        "sources": sources or [],
        "provenance": [{"scope": scope, "sourceId": "user-note", "revision": revision}],
    }


@pytest.fixture
def shared(tmp_path):
    checks = []

    def confirm(c):
        checks.append(c["value"])
        if c["value"] == "unknown":
            return {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}
        status = "derived" if c["sources"] else "confirmed"
        return accepted(
            {
                "value": c["value"],
                "confirmation": {"status": status, "source": c["provenance"][0]},
            }
        )

    codec = {"id": "text", "version": 1, "encode": lambda x: x, "decode": accepted}
    f = {
        "codec": codec,
        "scopes": ["task", "user", "workflow"],
        "retentionMs": 500,
        "maxEntries": 10,
        "confirm": confirm,
    }
    domain = {"id": "notes", "pin": "notes-v1", "fields": {"note": f, "summary": f}}
    opts = options(
        tmp_path / "memory.db",
        DurableRebindManifest.declare(lambda r: r.memory(domain)),
    )
    store = ok(ClientWorkflowStoreElement.open(opts, "create-new"))
    try:
        yield store, domain, ok(store.memory(domain)), checks, opts
    finally:
        store.close()


def test_correction_and_revocation(shared):
    store, domain, mem, checks, opts = shared
    ref = ok(mem.capture("note", SCOPE, candidate()))
    assert ok(mem.metadata(ref))["status"] == "confirmed"
    assert checks == ["first"]
    assert ok(mem.read("note", ref))["value"] == "first"
    assert checks == ["first", "first"]
    assert mem.capture("note", SCOPE, candidate()) == rejected("REVISION_CONFLICT")
    assert mem.correct("note", ref, candidate("other")) == rejected("REVISION_CONFLICT")
    updated = ok(mem.correct("note", ref, candidate("second", "2")))
    assert updated == {**ref, "revision": 1}
    assert mem.read("note", ref) == rejected("SCOPE_DENIED")
    assert mem.capture("note", SCOPE, candidate()) == rejected("REVISION_CONFLICT")
    ok(mem.remove(updated))
    tombstone = ok(mem.metadata({**updated, "revision": 2}))
    assert tombstone["status"] == "revoked" and tombstone["provenance"] == []
    ok(store.close())
    reopened = ok(ClientWorkflowStoreElement.open(opts, "open-known"))
    try:
        assert ok(reopened.memory(domain)).capture(
            "note", SCOPE, candidate("second", "2")
        ) == rejected("REVISION_CONFLICT")
    finally:
        reopened.close()


def test_derivation_handoff_and_expiry(shared):
    _store, _domain, mem, _checks, opts = shared
    ref = ok(mem.capture("note", SCOPE, candidate()))
    assert mem.capture(
        "summary", SCOPE, candidate("forged", "2", sources=[ref])
    ) == rejected("SCOPE_DENIED")
    child = ok(mem.capture("summary", SCOPE, candidate("derived", sources=[ref])))
    assert ok(mem.read("summary", child))["sources"] == [ref]
    assert ok(mem.handoff(child, {"kind": "user", "id": "user-a"})) == child
    assert mem.handoff(child, {"kind": "workflow", "id": "unknown"}) == rejected(
        "SCOPE_DENIED"
    )
    ok(mem.revoke(ref))
    assert ok(mem.metadata({**child, "revision": 1}))["status"] == "invalidated"
    assert mem.read("summary", child) == rejected("SCOPE_DENIED")
    other = ok(mem.capture("note", SCOPE, candidate("other")))
    opts["policy"].clock += 500
    assert mem.read("note", other) == rejected("SCOPE_DENIED")


def test_bounded_page_and_authorization(shared):
    _store, _domain, mem, _checks, opts = shared
    assert mem.capture("note", SCOPE, candidate("unknown"))["kind"] == "unknown"
    for value in ("one", "two"):
        ok(mem.capture("note", SCOPE, candidate(value)))
    request = {"scope": SCOPE, "limit": 1, "maxExamined": 2}
    page = ok(mem.query("note", request))
    assert not page["complete"] and page["examined"] == 1
    after = dict(request, cursor=page["nextCursor"])
    assert mem.query_metadata("note", after) == rejected("SCOPE_DENIED")
    assert ok(mem.query("note", after))["records"] != page["records"]
    assert mem.query("note", after) == rejected("SCOPE_DENIED")
    opts["policy"].denied.add("memory-read")
    assert mem.query("note", request) == rejected("SCOPE_DENIED")
    assert mem.read("note", page["records"][0]["ref"]) == rejected("SCOPE_DENIED")


def test_live_and_projection(shared, monkeypatch):
    from domain_harness.memory import current_memory_context, select_memory_context

    store, domain, mem, _checks, opts = shared
    run = "run-1"
    root = type("Root", (), {})()
    scope = {"kind": "workflow", "id": run}
    bound = {
        "id": "definition",
        "pin": "a" * 64,
        "fields": domain["fields"],
        "manifest": opts["declarations"],
        "goal": "goal",
        "stage": "read",
    }
    live = _memory.issue_memory(store, bound, run, 1)
    parent = ok(mem.capture("note", SCOPE, candidate()))
    monkeypatch.setattr(
        store, "_live", lambda tx, rid, epoch: rid == run and epoch == 1
    )

    def guard(actual, work, action, project):
        assert actual is root and work > 1
        return action(
            lambda: True,
            lambda goal, stage: {
                "goal": goal,
                "stage": stage,
                "runId": run,
                "scopeId": run,
            },
        )

    monkeypatch.setattr(_memory, "guard_live_memory", guard)
    detach = _memory.attach(root, live, store)
    assert live.capture("note", SCOPE, candidate()) == rejected("SCOPE_DENIED")
    local = ok(live.capture("note", scope, candidate("local", sources=[parent])))
    assert ok(live.read("note", local))["value"] == "local"
    assert live.revoke(local) == rejected("CONTROL_STOPPED")
    assert live.read("note", parent) == rejected("SCOPE_DENIED")
    selected = {"required": [local], "optional": [parent]}
    projection = ok(select_memory_context(root, live, 2, 10000, selected))
    assert projection.memory == [local, parent] and current_memory_context(
        root, projection
    )
    ok(mem.revoke(parent))
    assert not current_memory_context(root, projection)
    assert ok(live.metadata({**local, "revision": 1}))["status"] == "invalidated"
    detach()
    assert live.metadata(local) == rejected("CONTROL_STOPPED")
    assert select_memory_context(root, live, 2, 10000, selected) == rejected(
        "SCOPE_DENIED"
    )


def test_clock_and_owner_changes_rollback(shared, monkeypatch):
    _store, _domain, mem, _checks, opts = shared
    policy = opts["policy"]
    changed = dict(policy.owner, incarnationNonce="second")
    owners = iter([policy.owner, changed])
    policy.owners = owners
    assert mem.capture("note", SCOPE, candidate()) == {
        "kind": "unknown",
        "code": "OWNER_UNPROVEN",
    }
    del policy.owners
    ok(mem.capture("note", SCOPE, candidate()))
    policy.clock -= 1
    assert mem.query("note", {"scope": SCOPE, "limit": 1, "maxExamined": 1}) == {
        "kind": "unknown",
        "code": "CLOCK_UNPROVEN",
    }


def test_real_managed_memory(shared):
    import asyncio

    from domain_harness.memory import select_memory_context

    from .test_oracle import definition

    store, domain, mem, _, opts = shared
    shared_ref = ok(mem.capture("note", SCOPE, candidate()))
    observed = []

    async def run(ctx, data):
        scope = {"kind": "workflow", "id": ctx.root.scope_id}
        local = ok(
            ctx.memory.capture("note", scope, candidate("local", sources=[shared_ref]))
        )
        projection = ok(
            select_memory_context(
                ctx.root,
                ctx.memory,
                2,
                4096,
                {"required": [local], "optional": [shared_ref]},
            )
        )
        observed.append((ctx.memory, local, projection))
        return {"kind": "complete", "outcome": {"status": "COMPLETE", "value": data}}

    async def exercise():
        definition_body = definition(
            opts["declarations"], "memory-run", {"go": run}, "go"
        )
        definition_body["memory"] = domain["fields"]
        definition_body["pin"]["codecManifestDigest"] = ok(
            DurableRebindManifest.definition_digest(definition_body)
        )
        flow = ok(store.bind(definition_body))
        start = ok(await flow.start("first", 42))
        assert (
            ok(mem.handoff(shared_ref, {"kind": "workflow", "id": start["id"]}))
            == shared_ref
        )
        terminal = ok(await flow.resume(start["id"], start["revision"]))
        assert terminal["phase"] == "SUCCEEDED", terminal
        live, local, projection = observed[0]
        assert projection.memory == [local, shared_ref]
        assert live.read("note", local) == rejected("CONTROL_STOPPED")
        assert mem.handoff(
            shared_ref, {"kind": "workflow", "id": start["id"]}
        ) == rejected("SCOPE_DENIED")

    asyncio.run(exercise())


@pytest.mark.parametrize("action", ["revoke", "correct"])
@pytest.mark.parametrize(("vertices", "edges"), [(10, 10), (7, 100)])
def test_quarantine_covers_entire_previous_generation(shared, action, vertices, edges):
    store, domain, mem, checks, opts = shared
    # 七个闭包共需复核 21 项，或由根和七个子项先触达八个不同顶点。
    ok(
        store.configure_limits(
            0,
            {
                "maxDepth": vertices,
                "maxDependencyVertices": vertices,
                "maxDependencyEdges": edges,
            },
        )
    )
    source = ok(mem.capture("note", SCOPE, candidate()))
    other = ok(mem.capture("note", SCOPE, candidate("unrelated")))
    children = [
        ok(mem.capture("summary", SCOPE, candidate(str(i), sources=[source])))
        for i in range(7)
    ]
    unrelated = ok(mem.capture("summary", SCOPE, candidate("other", sources=[other])))
    if action == "revoke":
        ok(mem.revoke(source))
    else:
        revised = ok(mem.correct("note", source, candidate("updated", "2")))
        assert ok(mem.read("note", revised))["value"] == "updated"
    assert mem.read("note", source) == rejected("SCOPE_DENIED")
    assert ok(mem.read("note", other))["value"] == "unrelated"
    prior = list(checks)
    for old in [*children, unrelated]:
        # 同一个旧引用可查失效状态；不得留下部分已写入的新修订。
        metadata = ok(mem.metadata(old))
        assert metadata["status"] == "invalidated"
        assert metadata["provenance"] == metadata["confirmations"] == []
        assert mem.read("summary", old) == rejected("SCOPE_DENIED")
    assert checks == prior
    new = ok(mem.capture("summary", SCOPE, candidate("fresh", sources=[other])))
    assert ok(mem.read("summary", new))["value"] == "fresh"
    ok(mem.revoke(unrelated))
    assert ok(mem.metadata({**unrelated, "revision": 1}))["status"] == "revoked"
    ok(store.close())
    reopened = ok(ClientWorkflowStoreElement.open(opts, "open-known"))
    try:
        restored = ok(reopened.memory(domain))
        assert ok(restored.metadata(children[0]))["status"] == "invalidated"
        assert ok(restored.read("summary", new))["value"] == "fresh"
    finally:
        reopened.close()


def test_invalidation_diamond_changes_revision_once(shared):
    _, _, mem, _, _ = shared
    source = ok(mem.capture("note", SCOPE, candidate()))
    branches = [
        ok(mem.capture("summary", SCOPE, candidate(name, sources=[source])))
        for name in ("a", "b")
    ]
    leaf = ok(mem.capture("summary", SCOPE, candidate("merged", sources=branches)))
    ok(mem.revoke(source))
    assert ok(mem.metadata({**leaf, "revision": 1}))["status"] == "invalidated"
