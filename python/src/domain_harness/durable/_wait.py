"""持久等待。发送者在事务外验证，事件、输入和修订在同一个写事务内提交。"""

from __future__ import annotations

import inspect
import json
import time
import uuid

from domain_harness.base import UNDEFINED, Undefined
from domain_harness.codec import PendingWaitView, RunView, WaitEvent, accepted, rejected
from domain_harness.codec import _codec as codec

from ._common import (
    TERMINAL,
    Abort,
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
    view,
)
from ._replies import PendingPage, Reply

_KINDS = ("user", "approval", "child", "external-job", "time", "dependency", "readback")
_MATCH = ("sourceId", "correlation", "decisionKey")


def _canonical(obj, limits):
    return value(codec.canonical_durable_json(obj, limits, limits["maxRecordBytes"]))


def incorporate(r):
    """Only call at a successful seal. A failed attempt must retain the input."""
    w = r.get("wait")
    if w is None:
        return
    need(w["phase"] == "consumed", "CONTROL_STOPPED")
    need("acceptedWait" in r, "STORE_CORRUPT")
    r.setdefault("waitHistory", {})[w["waitId"]] = r.pop("wait")
    r.setdefault("waitInputs", {})[w["waitId"]] = r.pop("acceptedWait")


def publish(store, b, r, step):
    p = r["limits"]
    raw = step.get("wait")
    need(
        type(raw) is dict
        and raw.get("kind") in _KINDS
        and "prompt" in raw
        and all(key(raw.get(k), p["maxKeyBytes"]) for k in (*_MATCH, "inputCodecId")),
        "INVALID_DEFINITION",
    )
    spec = {k: raw[k] for k in (*_MATCH, "kind", "inputCodecId")}
    for k in ("dueAt", "expiresAt"):
        if raw.get(k, UNDEFINED) is not UNDEFINED:
            need(natural(raw[k]), "INVALID_DEFINITION")
            spec[k] = raw[k]
    if "dueAt" in spec and "expiresAt" in spec:
        need(spec["dueAt"] < spec["expiresAt"], "INVALID_DEFINITION")
    prompt = _canonical(raw["prompt"], p)
    _canonical(dict(spec, prompt=prompt), p)
    spec["prompt"] = json.loads(prompt)
    source = value(
        codec.lookup_wait_source(b.definition["manifest"], spec["sourceId"], p)
    )
    coder = field(source, "codec")
    need(
        field(coder, "id") == spec["inputCodecId"] and natural(field(coder, "version")),
        "PIN_MISMATCH",
    )
    rev, run = r["revision"], r["id"]
    need(natural(rev) and key(run, p["maxKeyBytes"]), "INVALID_DEFINITION")
    wait_id = digest(encode(["dh-wait-v1", run, run, spec["correlation"], rev]))
    need(key(wait_id, p["maxKeyBytes"]), "BOUND_EXCEEDED")
    incorporate(r)
    history = r.get("waitHistory", {})
    need(
        all(w["spec"]["correlation"] != spec["correlation"] for w in history.values()),
        "REVISION_CONFLICT",
    )
    need(len(history) < p["maxWaitsPerRun"], "BOUND_EXCEEDED")
    r["wait"] = {
        "runId": run,
        "waitId": wait_id,
        "spec": spec,
        "expectedRevision": rev,
        "publicationRevision": rev,
        "expectedControlRevision": r["controlRevision"],
        "phase": "pending",
        "publication": "pending",
    }
    r["waitPin"] = [field(source, "pin"), field(coder, "version")]
    r["phase"] = "WAITING"


def accepted_wait(store, b, r, source):
    if not codec.registered_wait_source(b.definition["manifest"], source, b.limits):
        return rejected("PIN_MISMATCH")
    event = r.get("acceptedWait")
    if not event or event["sourceId"] != field(source, "id"):
        return accepted(UNDEFINED)
    reply = codec.decode_durable_value(
        field(source, "codec"), event["payload"], b.limits, b.limits["maxRecordBytes"]
    )
    if reply["kind"] != "accepted":
        return reply
    return accepted(
        {
            "eventId": event["eventId"],
            "waitId": event["waitId"],
            "sourceId": event["sourceId"],
            "value": reply["value"],
        }
    )


def _closed(r, w):
    return w["phase"] == "pending" and r["phase"] in TERMINAL


def due_view(r, now):
    w = r.get("wait")
    if not w or w["phase"] != "pending" or _closed(r, w):
        return None
    due = w["spec"].get("dueAt")
    if due is None or due > now:
        return None
    return {
        "runId": r["id"],
        "waitId": w["waitId"],
        "dueAt": due,
        "expectedRevision": w["expectedRevision"],
        "expectedControlRevision": w["expectedControlRevision"],
    }


def list_due(store, limit, cursor=None):
    """Keyset order is independent of run ids. Only expose a cursor for a visible wait."""

    def page(tx):
        p = store._limits
        need(natural(limit) and 0 < limit <= p["maxReturnItems"], "INVALID_DEFINITION")
        after, ident = -1, ""
        if cursor is not None:
            prior = getattr(store, "_due_cursor", None)
            need(prior and prior[0] == cursor and prior[1] is p)
            after, ident = prior[2:]
        now = store._now()
        records = []
        query = """
            SELECT id, json_extract(body,'$.wait.spec.dueAt') AS due,
                   json_extract(body,'$.wait.waitId') AS wid
              FROM dh_runs
             WHERE json_extract(body,'$.wait.phase')='pending'
               AND json_extract(body,'$.phase') IN ('WAITING','PAUSED')
               AND due<=? AND (due>? OR (due=? AND wid>?))
             ORDER BY due,wid LIMIT 1
        """
        for _ in range(p["maxExaminedItems"]):
            row = tx.get(query, [now, after, after, ident])
            if row is UNDEFINED:
                return accepted({"records": records, "complete": True})
            after, ident = row["due"], row["wid"]
            if not store._allow("read", row["id"]):
                continue
            if len(records) == limit:
                return accepted(
                    {
                        "records": records,
                        "complete": False,
                        "nextCursor": uuid.uuid4().hex,
                    }
                )
            item = due_view(load(tx, row["id"]), now)
            need(item is not None, "STORE_CORRUPT")
            records.append(item)
        return rejected("BOUND_EXCEEDED")

    result = store._tx(page)
    if result["kind"] == "accepted":
        page_result = result["value"]
        store._due_cursor = None
        if not page_result["complete"]:
            last = page_result["records"][-1]
            store._due_cursor = (
                page_result["nextCursor"],
                store._limits,
                last["dueAt"],
                last["waitId"],
            )
    return result


def _event_digest(event, p):
    keys = (*_MATCH, "waitId", "eventId")
    need(
        type(event) is dict
        and all(key(event.get(k), p["maxKeyBytes"]) for k in keys)
        and natural(event.get("expectedRevision"))
        and natural(event.get("expectedControlRevision")),
        "WAIT_MISMATCH",
    )
    fields = {
        k: event[k] for k in (*keys, "expectedRevision", "expectedControlRevision")
    }
    fields["payloadJson"] = _canonical(event.get("payload", UNDEFINED), p)
    return digest(_canonical(fields, p))


def _lookup(r, wait_id, code="SCOPE_DENIED"):
    w = r.get("wait")
    if not w or w["waitId"] != wait_id:
        w = r.get("waitHistory", {}).get(wait_id)
    need(w is not None, code)
    return w


class WaitMixin:
    def pending_wait(self, run_id: str, wait_id: str) -> Reply[PendingWaitView]:
        def read(tx):
            r = self._record(tx, run_id)
            w = _lookup(r, wait_id)
            need(not _closed(r, w) and self._store._allow("read", run_id))
            return accepted(w)

        return self._store._tx(read)

    def list_pending_waits(
        self, run_id: str, limit: int, cursor: str | None = None
    ) -> Reply[PendingPage]:
        def read(tx):
            p = self._b.limits
            need(
                natural(limit)
                and 0 < limit <= p["maxReturnItems"]
                and (cursor is None or key(cursor, p["maxKeyBytes"]))
            )
            r = self._record(tx, run_id)
            w = r.get("wait")
            visible = w and not _closed(r, w) and w["waitId"] > (cursor or "")
            need(
                not visible or limit > 1 or p["maxExaminedItems"] >= 2, "BOUND_EXCEEDED"
            )
            need(self._store._allow("read", run_id))
            return accepted({"records": [w] if visible else [], "complete": True})

        return self._store._tx(read)

    def acknowledge_wait_publication(
        self, run_id: str, wait_id: str, expected_revision: int
    ) -> Reply[Undefined]:
        def ack(tx):
            need(natural(expected_revision) and self._store._allow("read", run_id))
            r = self._record(tx, run_id, "advance")
            w = _lookup(r, wait_id)
            need(expected_revision == w["publicationRevision"], "REVISION_CONFLICT")
            need(
                self._store._allow("read", run_id)
                and self._store._allow("advance", run_id)
            )
            if w["publication"] != "acknowledged":
                need(not _closed(r, w), "CONTROL_STOPPED")
                w["publication"] = "acknowledged"
                save(tx, r)
            return accepted(UNDEFINED)

        return self._store._tx(ack)

    async def resolve_wait(self, run_id: str, event: WaitEvent) -> Reply[RunView]:
        store, b = self._store, self._b
        p = b.limits
        started = time.monotonic()

        def review(tx, verified=None):
            need(store._allow("read", run_id))
            r = self._record(tx, run_id, "advance")
            signature = _event_digest(event, p)
            w = _lookup(r, event["waitId"], "WAIT_MISMATCH")
            spec = w["spec"]
            event_id = event["eventId"]
            event_key = encode([store._namespace, event["sourceId"], event_id])
            old = tx.get(
                "SELECT run_id, signature FROM dh_events WHERE id=?", [event_key]
            )
            if old is not UNDEFINED:
                need(
                    old["run_id"] == run_id and old["signature"] == signature,
                    "WAIT_MISMATCH",
                )
                need(store._allow("read", run_id) and store._allow("advance", run_id))
                return accepted(view(r))
            need(
                r["phase"] == "WAITING"
                and w["phase"] == "pending"
                and all(spec[k] == event[k] for k in _MATCH),
                "WAIT_MISMATCH",
            )
            need(
                r["revision"] == event["expectedRevision"] == w["expectedRevision"]
                and r["controlRevision"]
                == event["expectedControlRevision"]
                == w["expectedControlRevision"],
                "REVISION_CONFLICT",
            )
            need(not r.get("stop"), "CONTROL_STOPPED")
            source = value(
                codec.lookup_wait_source(b.definition["manifest"], spec["sourceId"], p)
            )
            coder = field(source, "codec")
            need(
                spec["inputCodecId"] == field(coder, "id")
                and r["waitPin"] == [field(source, "pin"), field(coder, "version")],
                "PIN_MISMATCH",
            )
            now = store._time()
            if now["sourceId"] != r["sourceId"] or now["wallMs"] < r["wallMs"]:
                unknown("CLOCK_UNPROVEN")
            need(
                r["deadline"] is None or now["wallMs"] < r["deadline"],
                "DEADLINE_EXPIRED",
            )
            need(
                "expiresAt" not in spec or now["wallMs"] < spec["expiresAt"],
                "WAIT_EXPIRED",
            )
            if verified is None:
                return accepted((source, signature))
            previous, payload, revision, evidence = verified
            need(previous == signature, "REVISION_CONFLICT")
            need(natural(r["revision"] + 1), "BOUND_EXCEEDED")
            need(
                b.current()
                and store._allow("read", run_id)
                and store._allow("advance", run_id)
            )
            w["phase"] = "consumed"
            r["revision"] += 1
            r["acceptedWait"] = {
                "sourceId": spec["sourceId"],
                "eventId": event_id,
                "waitId": w["waitId"],
                "inputRevision": r["revision"],
                "payload": payload,
                "sourceRevision": revision,
                "evidenceRef": evidence,
            }
            tx.run(
                "INSERT INTO dh_events(id,run_id,signature) VALUES(?,?,?)",
                [event_key, run_id, signature],
            )
            save(tx, r)
            need(
                (time.monotonic() - started) * 1000 < p["localOperationMs"],
                "BOUND_EXCEEDED",
            )
            return accepted(view(r))

        prepared = store._tx(review)
        if prepared["kind"] != "accepted" or not isinstance(prepared["value"], tuple):
            return prepared
        source, signature = prepared["value"]
        try:
            result = field(source, "verify")(event)
            if inspect.isawaitable(result):
                result = await result
        except Exception:  # noqa: BLE001 - external verifier failures have unknown outcome.
            return {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}
        if type(result) is dict and result.get("kind") == "unknown":
            return result
        data = (
            result.get("value")
            if type(result) is dict and result.get("kind") == "accepted"
            else None
        )
        if (
            type(data) is not dict
            or "value" not in data
            or not all(
                key(data.get(k), p["maxKeyBytes"])
                for k in ("sourceRevision", "evidenceRef")
            )
        ):
            return rejected("WAIT_MISMATCH")
        if not b.current():
            return rejected("PIN_MISMATCH")
        revision, evidence = data["sourceRevision"], data["evidenceRef"]
        try:
            coder = field(source, "codec")
            payload = value(
                codec.encode_durable_value(coder, data["value"], p, p["maxRecordBytes"])
            )
            value(codec.decode_durable_value(coder, payload, p, p["maxRecordBytes"]))
        except Abort as error:
            return error.reply
        verified = (signature, payload, revision, evidence)
        return store._tx(lambda tx: review(tx, verified))
