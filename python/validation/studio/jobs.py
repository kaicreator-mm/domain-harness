"""R05/R06 offline application, using only the installed public SDK."""

import asyncio
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from domain_harness import (
    ClientWorkflowStoreElement,
    DurableRebindManifest,
    execute_durable_operation,
)


def accepted(value=None):
    return {"kind": "accepted", "value": value}


def take(reply):
    if reply["kind"] != "accepted":
        raise RuntimeError(reply["code"])
    return reply["value"]


def success(value):
    return {"status": "COMPLETE", "value": value}


def open_store(path, manifest, known=None, former=None):
    owner = {
        "id": "worker",
        "hostId": "local",
        "processId": os.getpid(),
        "incarnationNonce": f"worker-{os.getpid()}",
    }

    def confirm(ok):
        return accepted() if ok else {"kind": "rejected", "code": "SCOPE_DENIED"}

    policy = {
        "authorize": lambda req: confirm(req["scope"] == {"kind": "app", "id": "P"}),
        "currentOwner": lambda: dict(owner),
        "trustedNow": lambda: accepted(
            {"wallMs": 1000 if known is None else 1010, "sourceId": "logical"}
        ),
        "confirmContinuity": lambda actual: confirm(actual == known),
        "confirmFormerStopped": lambda previous: confirm(previous == former),
        "verifyCurrentness": lambda _: accepted(),
        "confirmExclusiveMaintenance": lambda _: confirm(False),
    }
    opts = {
        "namespace": "P",
        "storeId": "P-7",
        "path": str(path),
        "policy": policy,
        "declarations": manifest,
        "limits": {"busyTimeoutMs": 2000},
    }
    return take(
        ClientWorkflowStoreElement.open(
            opts, "create-new" if known is None else "open-known"
        )
    ), owner


TEXT = {
    "id": "text",
    "version": 1,
    "encode": str,
    "decode": lambda v: (
        accepted(v)
        if isinstance(v, str)
        else {"kind": "rejected", "code": "CODEC_INVALID"}
    ),
}


def definition(manifest, name, steps, initial, recovery=None):
    pin = {
        "definitionId": name,
        "version": "1",
        "packageId": "studio",
        "packageDigest": "a" * 64,
        "schemaVersion": 1,
        "codecId": "text",
        "codecVersion": 1,
        "codecManifestDigest": "0" * 64,
    }
    d = {
        "pin": pin,
        "input": TEXT,
        "state": TEXT,
        "output": TEXT,
        "manifest": manifest,
        "memory": {},
        "limits": {"maxDepth": 4, "maxCalls": 40, "maxSteps": 60},
        "control": lambda: {
            "limits": {
                "maxWork": 4000000,
                "maxActiveMs": 5000,
                "maxWallMs": 10000,
                "maxSettlementMs": 500,
                "maxNoProgress": 5,
                "maxEvents": 100,
                "maxActiveScopes": 4,
            },
            "current": lambda: True,
            "knowledge": {
                "maxItems": 10,
                "equal": lambda a, b: a is b,
                "current": lambda: {
                    "epoch": 0,
                    "context": {"scope": name, "revisions": {}},
                },
            },
        },
        "completion": {
            "goal": name,
            "requiredKnowledge": [],
            "terminalReads": 0,
            "validate": lambda *_: success(None),
        },
        "initialize": lambda state: {"next": initial, "state": state},
        "continuations": steps,
    }
    if recovery:
        d["operationRecovery"] = recovery
    pin["codecManifestDigest"] = take(DurableRebindManifest.definition_digest(d))
    return d


async def handoff(path, available):
    # A local authority survives closing the SDK database. No provider exists.
    receipts = {}
    effects = {"dispatches": 0, "reads": 0}
    active = False
    first = []

    async def dispatch(ref, key, signal):
        effects["dispatches"] += 1
        receipts[ref["operationId"]] = "receipt:" + key
        raise TimeoutError("lost receipt")

    async def read(request, signal):
        effects["reads"] += 1
        ident = request["original"]["operationId"]
        if active and request["descriptor"] == ident and ident in receipts:
            return success(receipts[ident])
        return {
            "status": "UNKNOWN",
            "reason": {"code": "UNAVAILABLE", "message": "no authority"},
        }

    def classify(request, result):
        if result["status"] == "COMPLETE":
            return accepted(
                {
                    "kind": "committed",
                    "operationId": request["original"]["operationId"],
                    "receiptRef": result["value"],
                }
            )
        return {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}

    adapter = {
        "providerId": "offline",
        "adapterId": "handoff",
        "adapterPin": "v1",
        "input": TEXT,
        "descriptor": TEXT,
        "output": TEXT,
        "replay": "never",
        "resourceNamespace": lambda k: "P",
        "resourceKey": str,
        "dispatch": dispatch,
        "readback": read,
        "classify": classify,
        "makeReadback": lambda ref, k: ref["operationId"],
    }
    manifest = DurableRebindManifest.declare(lambda r: r.operation(adapter))

    async def send(ctx, key):
        first.append(
            (await execute_durable_operation(ctx.root, "handoff", key, adapter))[
                "status"
            ]
        )
        return {
            "kind": "unknown",
            "next": "send",
            "state": key,
            "reason": "lost receipt",
        }

    async def reconcile(ctx, key):
        return {
            "kind": "complete",
            "outcome": await execute_durable_operation(
                ctx.root, "handoff", key, adapter
            ),
        }

    d = definition(
        manifest,
        "handoff",
        {"send": send, "reconcile": reconcile},
        "send",
        {"send": {"slot": "handoff", "resume": "reconcile"}},
    )
    store, _ = open_store(path, manifest)
    try:
        known = take(store.inspect_identity())
        flow = take(store.bind(d))
        job = take(await flow.start("k1", "k1"))
        ident = job["id"]
        duplicate = take(await flow.start("k1", "k1"))
        halted = await flow.resume(ident, job["revision"])
        assert halted["kind"] != "accepted" and "outcome" not in take(
            flow.read_result(ident)
        )
    finally:
        take(store.close())
    store, _ = open_store(path, manifest, known)
    try:
        flow = take(store.bind(d))
        active = available
        proof = await store.observe_operation(next(iter(receipts)))
        view = take(store.inspect(ident))
        if proof["kind"] == "accepted":
            resumed = take(await flow.resume(ident, view["revision"]))
            assert resumed["phase"] == "SUCCEEDED"
        else:
            assert proof["kind"] == "unknown"
            blocked = await flow.resume(ident, view["revision"])
            assert blocked["kind"] != "accepted" and take(store.inspect(ident)) == view
        prior = take(flow.read_result(ident))
        # A new attempt is a distinct durable record, never an automatic dispatch.
        retry = take(await flow.start("k1:attempt:2", "k1"))
        assert first == ["UNKNOWN"] and retry["id"] != ident
        result = prior.get("outcome", {})
        return (
            {
                "status": result.get("status", first[0]),
                "receipt": result.get("value"),
                "attempts": len(take(store.list(5))["records"]),
                "priorVisible": take(flow.read_result(ident)) == prior,
            },
            {
                "sameRun": duplicate == job,
                "initial": first[0],
                "observation": proof["value"]["kind"]
                if proof["kind"] == "accepted"
                else proof["code"],
                "retry": retry["phase"],
                "published": "outcome" in prior,
            },
            effects,
        )
    finally:
        take(store.close())


FULL = {
    "weights": "w7",
    "optimizer": "opt7",
    "scheduler": "lr7",
    "randomState": "rng7",
    "scaler": "amp7",
    "cursor": 700,
    "step": 7,
    "seed": 0,
}


def has_full_state(snapshot):
    return all(
        type(snapshot.get(k)) in (float, int) and snapshot[k] == v
        if type(v) is int
        else snapshot.get(k) == v
        for k, v in FULL.items()
    )


def checkpoint():
    effects = {"verified": 0, "resumed": 0}

    async def verify(event):
        effects["verified"] += 1
        return accepted(
            {"value": event["payload"], "sourceRevision": "7", "evidenceRef": "P:7"}
        )

    source = {
        "id": "snapshot",
        "pin": "snapshot-7",
        "verify": verify,
        "codec": {
            "id": "state",
            "version": 1,
            "encode": dict,
            "decode": lambda x: accepted(dict(x)),
        },
    }
    manifest = DurableRebindManifest.declare(lambda r: r.wait(source))

    async def wait(ctx, state):
        return {
            "kind": "wait",
            "businessStatus": "WAIT",
            "next": "inspect",
            "state": state,
            "wait": {
                "kind": "external-job",
                "sourceId": "snapshot",
                "correlation": "P:7",
                "decisionKey": "restore",
                "prompt": {"project": "P"},
                "inputCodecId": "state",
                "dueAt": 1005,
                "expiresAt": 1500,
            },
        }

    async def inspect(ctx, state):
        effects["resumed"] += 1
        snapshot = take(ctx.accepted_wait(source))["value"]
        exact = has_full_state(snapshot)
        return {
            "kind": "complete",
            "outcome": success("EXACT_RESUME" if exact else "WARM_START"),
        }

    return (
        manifest,
        definition(manifest, "restore", {"wait": wait, "inspect": inspect}, "wait"),
        effects,
    )


async def worker(config):
    manifest, d, counts = checkpoint()
    store, _ = open_store(config["path"], manifest, config["known"], config["former"])
    try:
        flow = take(store.bind(d))
        print("ready", flush=True)
        if input() != "go":
            raise RuntimeError("barrier failed")
        r = await flow.resume(config["id"], config["revision"])
        print(
            json.dumps(
                [
                    take(r)["phase"] if r["kind"] == "accepted" else r["code"],
                    counts["resumed"],
                ]
            )
        )
    finally:
        take(store.close())


async def race(config):
    children = []
    try:
        for _ in range(2):
            children.append(
                await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-B",
                    "-I",
                    str(Path(__file__).resolve()),
                    json.dumps(config),
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                )
            )
        async with asyncio.timeout(40):
            for child in children:
                ready = await child.stdout.readline()
                assert ready.strip() == b"ready"
            for child in children:
                child.stdin.write(b"go\n")
            results = await asyncio.gather(*(c.communicate() for c in children))
            assert all(c.returncode == 0 for c in children)
            return [json.loads(out) for out, _ in results]
    finally:
        for child in children:
            if child.returncode is None:
                child.kill()
                await child.wait()


async def restore(path, snapshot):
    manifest, d, counts = checkpoint()
    store, owner = open_store(path, manifest)
    try:
        known = take(store.inspect_identity())
        flow = take(store.bind(d))
        created = take(await flow.start("restore", "P:7"))
        ident = created["id"]
        waiting = take(await flow.resume(ident, 0))
        assert waiting["phase"] == "WAITING"
    finally:
        take(store.close())
    store, _ = open_store(path, manifest, known)
    try:
        flow = take(store.bind(d))
        due = take(store.list_due(5))["records"]
        readonly = take(store.inspect(ident)) == waiting
        event = {
            "waitId": due[0]["waitId"],
            "eventId": "P:restore:7",
            "expectedRevision": waiting["revision"],
            "correlation": "P:7",
            "sourceId": "snapshot",
            "decisionKey": "restore",
            "expectedControlRevision": 0,
            "payload": snapshot,
        }
        resolved = take(await flow.resolve_wait(ident, event))
        replay = take(await flow.resolve_wait(ident, event))
        once = replay == resolved and replay["revision"] == waiting["revision"] + 1
    finally:
        take(store.close())
    outcomes = await race(
        {
            "path": str(path),
            "id": ident,
            "revision": resolved["revision"],
            "known": known,
            "former": owner,
        }
    )
    store, _ = open_store(path, manifest, known)
    try:
        answer = take(take(store.bind(d)).read_result(ident))["outcome"]["value"]
        counts["resumed"] += sum(count for _, count in outcomes)
        return (
            answer,
            {
                "due": len(due),
                "readOnly": readonly,
                "consumedOnce": once,
                "race": sorted(status for status, _ in outcomes),
            },
            counts,
        )
    finally:
        take(store.close())


async def main():
    if len(sys.argv) > 1:
        return await worker(json.loads(sys.argv[1]))
    for missing in FULL:
        assert not has_full_state({k: v for k, v in FULL.items() if k != missing})
    report = {}
    with TemporaryDirectory() as tmp:
        for name, run, cases in [
            ("R05", handoff, [True, False]),
            ("R06", restore, [{"weights": "w7"}, FULL]),
        ]:
            rows = [
                await run(Path(tmp) / f"{name}-{i}.db", arg)
                for i, arg in enumerate(cases)
            ]
            report[name] = {
                k: [row[i] for row in rows]
                for i, k in enumerate(["domain", "sdk", "effects"])
            }
    print(json.dumps(report))


if __name__ == "__main__":
    asyncio.run(main())
