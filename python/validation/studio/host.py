"""Synthetic Studio decisions. Imports only the installed public SDK."""

import asyncio
import hashlib
import json
import os
from types import SimpleNamespace

import domain_harness as dh


def success(value):
    return {"status": "COMPLETE", "value": value}


def accepted(value):
    return {"kind": "accepted", "value": value}


def take(reply):
    if reply["kind"] != "accepted":
        raise ValueError(reply)
    return reply["value"]


def evidence(key, values):
    source = {"id": "studio", "scope": "P", "revision": "7"}
    obs = [
        {
            "key": key,
            "origin": "authority",
            "source": source,
            "state": "known",
            "value": v,
        }
        for v in values
    ]
    resolved = dh.resolve_evidence(
        [{"key": key, "accepts": ["authority"]}],
        obs,
        {"scope": "P", "revisions": {"studio": "7"}},
        {"equal": lambda a, b: a == b},
        16,
    )
    return resolved["items"][0]


async def chat():
    missing = evidence("direction", [])
    auth = {"P": True, "Q": False}
    drafts = []
    submissions = []
    executed = []

    def on_prompt(prompt, owner):
        response = {k: prompt[k] for k in ("revision", "decisionKey", "intentId")}
        response.update(action="submit", values={"direction": "A-B"})
        submissions.extend([owner.submit(response), owner.submit(response)])
        auth["P"] = False

    async def decide(state, event, root, signal):
        if event["kind"] == "initial" and missing["status"] == "missing":
            prompt = {
                "decisionKey": "direction",
                "title": "Translation direction",
                "actions": ["submit"],
                "fields": [
                    {
                        "id": "direction",
                        "kind": "string",
                        "label": "Direction",
                        "required": True,
                    }
                ],
            }
            return success({"kind": "clarify", "state": 1, "prompt": prompt})
        drafts.append(event["response"]["values"]["direction"])
        return success({"kind": "ready", "intent": drafts[-1]})

    interaction = dh.InteractionElement({"onPrompt": on_prompt})
    result = await interaction.run(
        {"maxCalls": 4, "maxSteps": 5, "maxDepth": 0},
        lambda scope: scope.resolve(0, decide),
    )
    if result["status"] == "COMPLETE" and auth["P"]:
        executed.append(result["value"])
    return {
        "domain": {"drafts": drafts, "authorized": auth["P"]},
        "sdk": {
            "evidence": missing["status"],
            "submissions": submissions,
            "status": result["status"],
        },
        "effects": {"executions": len(executed)},
    }


async def projects():
    db = dh.SQLiteDatabaseElement(":memory:")
    try:

        def init(tx):
            tx.run(
                "CREATE TABLE project(id TEXT PRIMARY KEY,rev INTEGER,seed INTEGER,display TEXT,tokenizer TEXT)",
                [],
            )
            tx.run("INSERT INTO project VALUES('P',7,0,'old','T1')", [])

        db.transaction(init)

        def update():
            return db.transaction(
                lambda tx: tx.run(
                    "UPDATE project SET display='new',rev=rev+1 WHERE id=? AND rev=?",
                    ["P", 7],
                )["changes"]
            )

        def read(principal):
            return db.transaction(
                lambda tx: tx.get(
                    "SELECT * FROM project WHERE id=? AND id=?", ["P", principal]
                )
            )

        def plan(row):
            body = json.dumps(
                [row["id"], row["seed"], row["tokenizer"]], separators=(",", ":")
            )
            return hashlib.sha256(body.encode()).hexdigest()

        before = read("P")
        writes = [update(), update()]
        after = read("P")
        if before["display"] == after["display"]:
            raise ValueError("the accepted update must change the display name")
        # Proof returned by the SDK is gated independently of the app's SQL.
        manifest = dh.DurableRebindManifest.declare(lambda _: None)
        acl = {"P": True, "Q": False}
        permissions = {"read": acl["P"]}
        store = store_for(manifest, [1000], permissions)
        try:

            async def return_plan(ctx, data):
                return {"kind": "complete", "outcome": success(data)}

            flow = flow_for(store, manifest, return_plan, {})
            start = take(await flow.start("k1", plan(after)))
            take(await flow.resume(start["id"], start["revision"]))
            if take(flow.read_result(start["id"]))["outcome"]["value"] != plan(after):
                raise ValueError("wrong project plan")
            permissions["read"] = acl["Q"]
            hidden = not isinstance(read("Q"), dict) and flow.read_result(
                start["id"]
            ) == {"kind": "rejected", "code": "SCOPE_DENIED"}
        finally:
            store.close()
        return {
            "domain": {
                "revision": after["rev"],
                "seed": after["seed"],
                "hidden": hidden,
                "plans": [
                    plan(before),
                    plan(after),
                    plan({**after, "tokenizer": "T2"}),
                ],
            },
            "sdk": {"cas": writes},
            "effects": {"writes": sum(writes)},
        }
    finally:
        db.close()


def control():
    return {
        "limits": {
            "maxWork": 30000000,
            "maxActiveMs": 5000,
            "maxWallMs": 10000,
            "maxSettlementMs": 100,
            "maxNoProgress": 5,
            "maxEvents": 100,
            "maxActiveScopes": 4,
        },
        "knowledge": {
            "maxItems": 10,
            "equal": lambda a, b: a == b,
            "current": lambda: {"epoch": 0, "context": {"scope": "P", "revisions": {}}},
        },
        "current": lambda: True,
    }


LIMITS = {"maxCalls": 40, "maxSteps": 60, "maxDepth": 4}
COMPLETION = {
    "goal": "P",
    "requiredKnowledge": [],
    "terminalReads": 0,
    "validate": lambda *_: success(None),
}


async def region(data, resolve):
    ctl = control()

    def plan(view, root):
        return success(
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

    definition = {
        "id": "policy",
        "goal": "P",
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
        "knowledge": ctl["knowledge"],
        "current": lambda: True,
        "capabilities": [],
        "contextSlots": {},
        "layout": [],
        "requiredKnowledge": [],
        "optionalKnowledge": [],
        "constraints": [],
        "plan": plan,
        "refresh": lambda *_: success(
            {"observations": [], "dependencies": [], "changed": [], "slotEvidence": {}}
        ),
        "admit": lambda *_: success(None),
        "canSkip": lambda *_: success(None),
        "canRebind": lambda *_: success(None),
        "complete": lambda *_: success(resolve(data)),
    }
    result = await dh.StandardWorkflowSession(LIMITS, ctl).run(
        lambda root: dh.run_workflow_region(root, definition, data), COMPLETION
    )
    if result["status"] != "COMPLETE":
        raise ValueError(result)
    return result


async def fit():
    rows = []
    traces = []

    def choose(info):
        small = min(info["ab"], info["ba"])
        pool = ["C_smoke"]
        if small >= 800:
            pool.extend(["C0", "C25"])
        if small >= 1600 and not info["degraded"]:
            pool.append("C50")
        return [x for x in pool if x != "C_smoke"]

    for count, degraded in (
        (799, False),
        (800, False),
        (1599, False),
        (1600, True),
        (1600, False),
    ):
        left = evidence("ab", [count])
        right = evidence("ba", [1600])
        data = {"ab": left["value"], "ba": right["value"], "degraded": degraded}
        result = await region(data, choose)
        rows.append({**data, "eligible": result["value"]})
        traces.append([left["status"], right["status"], result["status"]])
    return {"domain": rows, "sdk": traces, "effects": {"training": 0}}


async def edges():
    rows = []
    traces = []
    issued = []

    def ready(receipts):
        c50, d2 = receipts["C50"], receipts["D2"]
        conditional = c50["state"] == "success" or (
            c50["state"] == "policy-skip" and bool(c50["reason"])
        )
        return {"C_select": conditional, "E1": d2["state"] == "success"}

    for state in (
        "success",
        "policy-skip",
        "wait",
        "cancel",
        "failure",
        "resource",
        "no-reason",
    ):
        parent = {
            "state": "policy-skip" if state == "no-reason" else state,
            "reason": "retain-J" if state == "policy-skip" else "",
        }
        result = await region({"C50": dict(parent), "D2": dict(parent)}, ready)
        rows.append({"case": state, **result["value"]})
        traces.append(result["status"])
        if parent["state"] == "policy-skip" and parent["reason"]:
            for stage in ("D1", "D2"):
                issued.append(
                    {
                        "stage": stage,
                        "receipt": "k1-" + stage,
                        "reason": parent["reason"],
                    }
                )
    return {"domain": rows, "sdk": traces, "effects": {"skipReceipts": issued}}


def store_for(manifest, clock, auth):
    policy = {
        "authorize": lambda q: (
            accepted(True)
            if auth.get(q["action"], True)
            else {"kind": "rejected", "code": "SCOPE_DENIED"}
        ),
        "currentOwner": lambda: {
            "id": "worker",
            "processId": os.getpid(),
            "hostId": "here",
            "incarnationNonce": "first",
        },
        "trustedNow": lambda: accepted({"wallMs": clock[0], "sourceId": "fake"}),
        **{
            name: lambda *_: accepted(True)
            for name in (
                "confirmContinuity",
                "confirmExclusiveMaintenance",
                "confirmFormerStopped",
                "verifyCurrentness",
            )
        },
    }
    return take(
        dh.ClientWorkflowStoreElement.open(
            {
                "namespace": "P",
                "path": ":memory:",
                "storeId": "app",
                "declarations": manifest,
                "policy": policy,
            },
            "create-new",
        )
    )


def flow_for(store, manifest, action, fields):
    codec = {"id": "text", "version": 1, "encode": str, "decode": accepted}
    pin = {
        "definitionId": "P",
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
        "input": codec,
        "state": codec,
        "output": codec,
        "manifest": manifest,
        "memory": fields,
        "limits": LIMITS,
        "control": control,
        "completion": COMPLETION,
        "initialize": lambda v: {"next": "run", "state": v},
        "continuations": {"run": action},
    }
    pin["codecManifestDigest"] = take(dh.DurableRebindManifest.definition_digest(d))
    return take(store.bind(d))


async def admission():
    rows = []
    calls = []
    dispatched = []
    phases = []

    async def exercise(case):
        now = [1000]
        manifest = dh.DurableRebindManifest.declare(lambda _: None)
        store = store_for(manifest, now, {})
        lease = now[0] + 100
        request = {
            "decisionId": "stage",
            "revision": "7",
            "goal": "P",
            "factsRef": "facts",
            "planRef": "plan",
            "assetRefs": [],
            "context": {"seed": 0},
            "candidates": [{"id": "C0", "definition": "dry run"}],
        }
        decisions = []

        async def infer(projection, signal):
            calls.append(case)
            if case == "late":
                take(store.control(start["id"], 0, "cancel"))
            return {
                "kind": "choice",
                "candidateId": "C99" if case == "invalid" else "C0",
            }

        async def action(ctx, data):
            adapter = SimpleNamespace(
                id="local",
                revision="1",
                limits={"requestBytes": 4096, "responseBytes": 1024, "timeoutMs": 2500},
                infer=infer,
            )
            result = await dh.TypedDecisionElement(adapter).decide(
                ctx.root, request, lambda: now[0] < lease
            )
            decisions.append(result["status"])
            if (
                result["status"] == "COMPLETE"
                and result["value"]["candidateId"] == "C0"
                and now[0] < lease
                and not ctx.root.signal.aborted
            ):
                dispatched.append(case)
            return {
                "kind": "complete",
                "outcome": success(data)
                if case in dispatched
                else {
                    "status": "REJECT",
                    "reason": {"code": "BLOCKED", "message": "admission denied"},
                },
            }

        try:
            flow = flow_for(store, manifest, action, {})
            start = take(await flow.start("k1", "seed0"))
            if case == "expired":
                now[0] += 10000
            if case == "lease":
                now[0] = lease
            reply = await flow.resume(start["id"], 0)
            terminal = take(store.inspect(start["id"]))
            rows.append({"case": case, "eligible": case in dispatched})
            phases.append(
                {
                    "phase": terminal["phase"],
                    "decision": decisions,
                    "resume": reply["kind"],
                }
            )
        finally:
            store.close()

    for case in ("valid", "expired", "lease", "invalid", "late"):
        await exercise(case)
    return {
        "domain": rows,
        "sdk": phases,
        "effects": {"inferences": calls, "dispatch": dispatched},
    }


async def experience():
    reports = []
    suggestions = []
    rows = []
    for label, counts, gain in (
        ("missing", [1600], 2),
        ("denominator", [1599, 1600], 2),
        ("flat", [1600, 1600], 0),
        ("negative", [1600, 1600], -1),
        ("positive", [1600, 1600], 1),
    ):
        reports.append({"case": label, "counts": counts, "gain": gain})
    scope = {"kind": "task", "id": "P"}
    note = {
        "codec": {"id": "text", "version": 1, "encode": str, "decode": accepted},
        "scopes": ["task", "workflow"],
        "retentionMs": 500,
        "maxEntries": 10,
        "confirm": lambda c: accepted(
            {
                "value": c["value"],
                "confirmation": {"status": "confirmed", "source": c["provenance"][0]},
            }
        ),
    }
    domain = {"id": "history", "pin": "v1", "fields": {"note": note}}
    manifest = dh.DurableRebindManifest.declare(lambda r: r.memory(domain))
    permissions = {"memory-read": True}
    store = store_for(manifest, [1000], permissions)
    projections = []
    try:
        memory = take(store.memory(domain))
        ref = take(
            memory.capture(
                "note",
                scope,
                {
                    "origin": "user",
                    "value": json.dumps(reports, separators=(",", ":")),
                    "provenance": [
                        {"scope": scope, "sourceId": "report", "revision": "7"}
                    ],
                    "sources": [],
                },
            )
        )

        # A recommendation may only use facts already stored and independently re-read.
        facts = []
        for report in json.loads(take(memory.read("note", ref))["value"]):
            label = report["case"]
            facts.append(label)
            items = [
                evidence(direction, report["counts"][i : i + 1])
                for i, direction in enumerate(("ab", "ba"))
            ]
            comparable = all(
                item["status"] == "resolved" and item["value"] == 1600 for item in items
            )
            if comparable and report["gain"] > 0:
                suggestions.append(label)
            rows.append(
                {
                    "case": label,
                    "comparable": comparable,
                    "choice": "candidate" if label in suggestions else "J",
                }
            )

        async def action(ctx, data):
            for granted in (True, False):
                permissions["memory-read"] = granted
                answer = dh.select_memory_context(
                    ctx.root, ctx.memory, 2, 4096, {"required": [ref], "optional": []}
                )
                projections.append(answer.get("code", answer["kind"]))
            return {"kind": "complete", "outcome": success(data)}

        flow = flow_for(store, manifest, action, domain["fields"])
        start = take(await flow.start("k1", "P"))
        take(memory.handoff(ref, {"kind": "workflow", "id": start["id"]}))
        terminal = take(await flow.resume(start["id"], 0))
        return {
            "domain": rows,
            "sdk": {"projections": projections, "phase": terminal["phase"]},
            "effects": {"facts": facts, "suggestions": suggestions, "automatic": 0},
        }
    finally:
        store.close()


async def main():
    print(
        json.dumps(
            {
                "R01": await chat(),
                "R02": await projects(),
                "R03": await fit(),
                "R04": await edges(),
                "R07": await admission(),
                "R08": await experience(),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
