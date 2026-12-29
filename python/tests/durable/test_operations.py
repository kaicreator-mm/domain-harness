"""D03 真实事务中的原始操作、权威读回、并发竞争及 ACK。"""

import asyncio
from types import SimpleNamespace

import pytest
from domain_harness.codec import DurableRebindManifest, accepted, rejected
from domain_harness.durable import _operations as ops
from domain_harness.durable._common import digest, encode
from domain_harness.durable._store import ClientWorkflowStoreElement
from domain_harness.operation import execute_durable_operation, operation_unknown

from .support import options


class Root:
    run_id = scope_id = "run-1"
    signal = None

    async def work(self, units, action):
        return await action()


def ok(reply):
    assert reply["kind"] == "accepted", reply
    return reply["value"]


@pytest.fixture
def provider(tmp_path, monkeypatch):
    context = SimpleNamespace(
        sent=[], reads=[], result="output", root=Root(), gate=None
    )

    async def dispatch(ref, data, signal):
        context.sent.append((ref["operationId"], data))
        assert ok(store._tx(lambda tx: accepted(ops.unsettled(tx, "run-1"))))
        raise RuntimeError("network lost after effect")

    async def readback(original, signal):
        context.reads.append(original["descriptor"])
        if context.gate:
            await context.gate.wait()
        if context.result is None:
            return operation_unknown()
        return {"status": "COMPLETE", "value": context.result}

    def classify(request, result):
        return accepted(
            {
                "kind": "committed",
                "operationId": request["original"]["operationId"],
                "receiptRef": "r1",
            }
        )

    codec = {"id": "text", "version": 1, "encode": lambda x: x, "decode": accepted}
    context.adapter = {
        "providerId": "example",
        "adapterId": "operation",
        "adapterPin": "v1",
        "resourceNamespace": lambda x: "accounts",
        "resourceKey": lambda x: x,
        "input": codec,
        "descriptor": codec,
        "output": codec,
        "replay": "never",
        "dispatch": dispatch,
        "readback": readback,
        "classify": classify,
        "makeReadback": lambda ref, data: "receipt/" + data,
    }
    manifest = DurableRebindManifest.declare(lambda r: r.operation(context.adapter))
    opts = options(tmp_path / "ops.db", manifest)
    store = context.store = ok(ClientWorkflowStoreElement.open(opts, "create-new"))
    context.opts = opts
    run = dict(
        id="run-1",
        phase="RUNNING",
        executing=True,
        deadline=None,
        **store._time(),
        epoch=1,
        limits=dict(store._limits),
        owner=store._owner(),
    )
    bound = SimpleNamespace(definition={"manifest": manifest}, current=lambda: True)
    body = encode(run)
    ok(
        store._tx(
            lambda tx: accepted(
                tx.run(
                    "INSERT INTO dh_runs VALUES(?,?,?,?)",
                    ["run-1", "request-1", body, digest(body)],
                )
            )
        )
    )
    monkeypatch.setattr(
        ops, "guard_live_memory", lambda root, units, action: action(lambda: True, None)
    )
    context.detach = ops.attach(context.root, store, bound, run)
    try:
        yield context
    finally:
        context.detach()
        store.close()


def execute(p, slot="payment", data="A"):
    return asyncio.run(execute_durable_operation(p.root, slot, data, p.adapter))


def test_dispatch_once_and_fence(provider):
    p = provider
    expected = {"status": "COMPLETE", "value": "output"}
    assert execute(p) == expected
    assert execute(p) == expected
    assert len(p.sent) == 1 and p.reads == ["receipt/A", "receipt/A"]
    assert execute(p, data="B") == operation_unknown()
    assert execute(p, slot="other") == operation_unknown()
    assert not ok(p.store._tx(lambda tx: accepted(ops.unsettled(tx, "run-1"))))
    ok(p.store._tx(lambda tx: accepted(ops.release(tx, "run-1"))))
    assert execute(p, slot="other") == expected
    p.detach()
    assert execute(p) == operation_unknown()


def test_unknown_readback_and_reopen(provider):
    p = provider
    p.result = None
    assert execute(p) == operation_unknown()
    assert execute(p) == operation_unknown()
    assert len(p.sent) == 1
    ident = p.sent[0][0]
    assert ok(p.store._tx(lambda tx: accepted(ops.unsettled(tx, "run-1"))))
    ok(p.store.close())
    p.result = "authority"
    reopened = ok(ClientWorkflowStoreElement.open(p.opts, "open-known"))
    try:
        p.opts["policy"].denied.add("settle")
        assert asyncio.run(reopened.observe_operation(ident)) == rejected(
            "SCOPE_DENIED"
        )
        p.opts["policy"].denied.clear()
        assert ok(asyncio.run(reopened.observe_operation(ident))) == {
            "kind": "committed",
            "operationId": ident,
            "receiptRef": "r1",
        }
        p.result = "changed"
        assert asyncio.run(reopened.observe_operation(ident)) == {
            "kind": "unknown",
            "code": "PROVIDER_UNKNOWN",
        }
        assert len(p.sent) == 1
    finally:
        reopened.close()


def test_concurrent_observer(provider):
    p = provider
    execute(p)
    ident = p.sent[0][0]

    async def race():
        gate = p.gate = asyncio.Event()
        first = asyncio.create_task(p.store.observe_operation(ident))
        while len(p.reads) < 2 and not first.done():
            await asyncio.sleep(0)
        p.gate = None
        ok(await p.store.observe_operation(ident))
        gate.set()
        assert await first == rejected("REVISION_CONFLICT")

    asyncio.run(race())


def test_real_managed_workflow(tmp_path):
    from .test_oracle import definition

    calls = []
    codec = {"id": "string", "version": 1, "encode": str, "decode": accepted}

    async def dispatch(ref, data, signal):
        calls.append(ref["operationId"])

    async def readback(original, signal):
        return {"status": "COMPLETE", "value": original["descriptor"]}

    def classify(request, result):
        return accepted(
            {
                "kind": "committed",
                "operationId": request["original"]["operationId"],
                "receiptRef": "r1",
            }
        )

    adapter = {
        "providerId": "example",
        "adapterId": "operation",
        "adapterPin": "v1",
        "resourceNamespace": lambda x: "account",
        "resourceKey": lambda x: "same",
        "input": codec,
        "descriptor": codec,
        "output": codec,
        "replay": "never",
        "dispatch": dispatch,
        "readback": readback,
        "classify": classify,
        "makeReadback": lambda ref, data: data,
    }
    manifest = DurableRebindManifest.declare(lambda r: r.operation(adapter))

    async def pay(ctx, data):
        outcome = await execute_durable_operation(
            ctx.root, "payment", str(data), adapter
        )
        return {"kind": "complete", "outcome": outcome}

    async def run():
        store = ok(
            ClientWorkflowStoreElement.open(
                options(tmp_path / "managed.db", manifest), "create-new"
            )
        )
        try:
            flow = ok(store.bind(definition(manifest, "payment", {"pay": pay}, "pay")))
            for request in ("first", "second"):
                start = ok(await flow.start(request, 42))
                terminal = ok(await flow.resume(start["id"], start["revision"]))
                assert terminal["phase"] == "SUCCEEDED", terminal
                result = ok(flow.read_result(start["id"]))
                assert str(result["outcome"]["value"]) == "42"
                ok(flow.acknowledge_result(start["id"], result["resultRevision"]))
            assert len(set(calls)) == 2
        finally:
            store.close()

    asyncio.run(run())


def test_observation_budget_debited_before_unknown_io(provider):
    p = provider
    p.result = None
    assert execute(p) == operation_unknown()
    ident = p.sent[0][0]
    limit = p.store._limits["maxObservationsPerOperation"]
    for _ in range(limit - 1):
        assert asyncio.run(p.store.observe_operation(ident)) == {
            "kind": "unknown",
            "code": "PROVIDER_UNKNOWN",
        }
    assert asyncio.run(p.store.observe_operation(ident)) == rejected("BUDGET_EXHAUSTED")
    assert execute(p) == operation_unknown()
    assert len(p.reads) == limit and len(p.sent) == 1


def test_sealed_operation_recovery_only_after_authority(tmp_path):
    from .test_oracle import definition

    sent = []
    steps = []
    codec = {"id": "number-text", "version": 1, "encode": str, "decode": accepted}
    observed = []

    async def dispatch(ref, data, signal):
        sent.append(ref["operationId"])

    async def read(original, signal):
        if not observed:
            return operation_unknown()
        return {"status": "COMPLETE", "value": original["descriptor"]}

    def classify(request, result):
        if result["status"] != "COMPLETE":
            return {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}
        return accepted(
            {
                "kind": "committed",
                "operationId": request["original"]["operationId"],
                "receiptRef": "ack",
            }
        )

    adapter = {
        "providerId": "test",
        "adapterId": "number",
        "adapterPin": "1",
        "resourceNamespace": lambda x: "ns",
        "resourceKey": str,
        "input": codec,
        "descriptor": codec,
        "output": codec,
        "replay": "never",
        "dispatch": dispatch,
        "readback": read,
        "classify": classify,
        "makeReadback": lambda ref, data: data,
    }
    manifest = DurableRebindManifest.declare(lambda r: r.operation(adapter))

    async def send(ctx, data):
        steps.append("send")
        await execute_durable_operation(ctx.root, "payment", str(data), adapter)
        return {
            "kind": "unknown",
            "reason": "interrupted",
            "next": "send",
            "state": data,
        }

    async def reconcile(ctx, data):
        steps.append("reconcile")
        out = await execute_durable_operation(ctx.root, "payment", str(data), adapter)
        return {"kind": "complete", "outcome": out}

    d = definition(manifest, "pay", {"send": send, "reconcile": reconcile}, "send")
    d["operationRecovery"] = {"send": {"slot": "payment", "resume": "reconcile"}}
    d["pin"]["codecManifestDigest"] = ok(DurableRebindManifest.definition_digest(d))

    async def run():
        opts = options(tmp_path / "sealed.db", manifest)
        s = ok(ClientWorkflowStoreElement.open(opts, "create-new"))
        f = ok(s.bind(d))
        ident = ok(await f.start("request", 42))["id"]
        assert await f.resume(ident, 0) == rejected("CONTROL_STOPPED")
        rev = ok(s.inspect(ident))["revision"]
        assert (await f.resume(ident, rev))["kind"] != "accepted"
        ok(s.close())
        s = ok(ClientWorkflowStoreElement.open(opts, "open-known"))
        observed.append(True)
        ok(await s.observe_operation(sent[0]))
        f = ok(s.bind(d))
        assert ok(await f.resume(ident, rev))["phase"] == "SUCCEEDED"
        assert steps == ["send", "reconcile"] and len(sent) == 1
        assert ok(f.read_result(ident))["outcome"]["value"] == 42
        ok(s.close())

    asyncio.run(run())
