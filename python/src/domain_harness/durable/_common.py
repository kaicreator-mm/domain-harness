"""私有持久记录、校验与拒绝通道。"""

from __future__ import annotations

import hashlib
import json

from domain_harness.base import UNDEFINED
from domain_harness.codec import rejected

SEAL = object()
TERMINAL = {"SUCCEEDED", "FAILED", "REJECTED", "CANCELLED", "TIMED_OUT"}


def field(obj, name):
    return obj[name] if isinstance(obj, dict) else getattr(obj, name)


def natural(value):
    return type(value) is int and 0 <= value < 2**53


def key(value, limit=8192):
    return (
        type(value) is str
        and bool(value.strip())
        and "\0" not in value
        and len(value.encode()) <= limit
    )


def encode(obj):
    return json.dumps(
        obj, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    )


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


class Abort(Exception):
    def __init__(self, reply):
        self.reply = reply
        super().__init__(reply["code"])


def need(ok, code="SCOPE_DENIED"):
    if not ok:
        raise Abort(rejected(code))


def unknown(code):
    raise Abort({"kind": "unknown", "code": code})


def value(reply):
    if reply["kind"] != "accepted":
        raise Abort(reply)
    return reply["value"]


def view(r):
    return {
        k: r[k]
        for k in (
            "id",
            "rootId",
            "pin",
            "phase",
            "revision",
            "controlRevision",
            "epoch",
            "delivery",
            "reason",
        )
        if k in r
    }


def load(tx, ident):
    row = tx.get("SELECT body, checksum FROM dh_runs WHERE id=?", [ident])
    need(row is not UNDEFINED)
    need(digest(row["body"]) == row["checksum"], "STORE_CORRUPT")
    r = json.loads(row["body"])
    need(r["id"] == ident, "STORE_CORRUPT")
    return r


def save(tx, r):
    body = encode(r)
    need(len(body.encode()) <= r["limits"]["maxPayloadBytes"], "BOUND_EXCEEDED")
    tx.run(
        "UPDATE dh_runs SET body=?,checksum=? WHERE id=?", [body, digest(body), r["id"]]
    )
