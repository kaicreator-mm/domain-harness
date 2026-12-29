"""D03 · 共享与执行期记忆。读取和写入均在当前存储事务内重新核验声明、授权与来源。"""

from __future__ import annotations

import inspect
import json
import re
from collections import deque
from copy import deepcopy
from hashlib import sha256
from time import monotonic
from uuid import uuid4

from domain_harness.base import UNDEFINED, Undefined
from domain_harness.codec import (
    MemoryCandidate,
    MemoryMetadata,
    MemoryPage,
    MemoryQuery,
    MemoryRecord,
    MemoryRef,
    MemoryScope,
    accepted,
    rejected,
)
from domain_harness.codec._codec import (
    canonical_durable_json,
    decode_durable_value,
    encode_durable_value,
    lookup_registered_memory_domain,
    registered_memory_domain,
)
from domain_harness.memory import (
    ContextProjection,
    attach_memory_context,
    project_memory_records,
)
from domain_harness.session._composition import guard_live_memory

from ._replies import MetadataPage, Reply

_SEAL = object()
_MAX = (1 << 53) - 1
_STRIDE = 1 << 32  # TS memoryGenerationStride，高位为隔离纪元。
_DEAD = ("revoked", "invalidated")
_SHARED = ("app", "task", "user", "session")


def install(tx):
    """body 存放有界规范负载；反向索引用于同事务传播修订和撤销。"""
    for sql in (
        (
            "CREATE TABLE IF NOT EXISTS dh_memory(id TEXT PRIMARY KEY,bucket TEXT NOT NULL,"
            "run_id TEXT NOT NULL,revision INTEGER NOT NULL,status TEXT NOT NULL,body TEXT NOT NULL,checksum TEXT NOT NULL)"
        ),
        "CREATE INDEX IF NOT EXISTS dh_memory_page ON dh_memory(bucket,id)",
        "CREATE INDEX IF NOT EXISTS dh_memory_local ON dh_memory(run_id)",
        "CREATE TABLE IF NOT EXISTS dh_memory_edge(source TEXT,child TEXT,PRIMARY KEY(source,child))",
        "CREATE INDEX IF NOT EXISTS dh_memory_source ON dh_memory_edge(child)",
        "CREATE TABLE IF NOT EXISTS dh_memory_clock(run_id TEXT PRIMARY KEY,n INTEGER NOT NULL)",
    ):
        tx.run(sql, [])


class _Stop(Exception):
    def __init__(self, reply):
        self.reply = reply


def _require(ok, code="SCOPE_DENIED"):
    if not ok:
        raise _Stop(rejected(code))


def _value(reply):
    if reply["kind"] != "accepted":
        raise _Stop(reply)
    return reply["value"]


def _shape(obj, required, optional=""):
    return type(obj) is dict and set(required.split()) <= obj.keys() <= set(
        required.split() + optional.split()
    )


def _time(t):
    return type(t) in (int, float) and 0 <= t <= _MAX and int(t) == t


def _check(callback):
    try:
        return accepted(callback())
    except _Stop as stop:
        return stop.reply
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return rejected("CODEC_INVALID")


def _digest(text):
    return sha256(text.encode()).hexdigest()


class _Access:
    """一次访问的授权集和有效期水位；不在不同事务之间缓存业务值。"""

    def __init__(self, handle, tx, deadline):
        self.deadline = deadline
        self.h = handle
        self.store = handle._store
        self.tx = tx
        self.p = self.store._limits
        self.size = self.p["maxRecordBytes"]
        self.owner = self.store._owner()
        self.now = self.observe_clock()
        self.until = _MAX
        self.checks = []
        self.domains = {}
        self.cursor = None
        self.quarantine = False

    def observe_clock(self):
        clock = self.store._time()
        previous = getattr(self.store, "_memory_clock", None)
        if previous and (
            clock["sourceId"] != previous["sourceId"]
            or clock["wallMs"] < previous["wallMs"]
        ):
            raise _Stop({"kind": "unknown", "code": "CLOCK_UNPROVEN"})
        self.store._memory_clock = dict(clock)
        return clock["wallMs"]

    def text(self, obj, size=None):
        return _value(canonical_durable_json(obj, self.p, size or self.size))

    def snap(self, obj):
        return json.loads(self.text(obj))

    def key(self, obj):
        return (
            type(obj) is str
            and obj.strip()
            and "\x00" not in obj
            and len(obj.encode()) <= self.p["maxKeyBytes"]
        )

    def guard(self, check):
        _require(check())
        self.checks.append(check)

    def authorize(self, scope, write=False, run=None):
        def allowed():
            return self.store._allow("read", run) and self.store._allow(
                "memory-write" if write else "memory-read", run, dict(scope)
            )

        self.guard(allowed)

    def clock(self, run):
        row = self.tx.get("SELECT n FROM dh_memory_clock WHERE run_id=?", [run or ""])
        return 0 if row is UNDEFINED else row["n"]

    def scope(self, scope, local=False):
        _require(_shape(scope, "kind id") and self.key(scope["id"]))
        if local:
            _require(scope == {"kind": "workflow", "id": self.h._run})
        else:
            _require(
                scope["kind"] in _SHARED
                and (scope["kind"] != "app" or scope["id"] == self.store._namespace)
            )

    def reference(self, domain, key, scope, local, ident=None, revision=0):
        self.scope(scope, local)
        _require(type(key) is str and key in domain["fields"])
        field = domain["fields"][key]
        codec = field["codec"]
        if ident is None:
            ident = str(uuid4())
        _require(
            all(
                self.key(x)
                for x in (
                    self.store._namespace,
                    domain["id"],
                    domain["pin"],
                    key,
                    codec["id"],
                    ident,
                )
            )
            and _time(revision)
            and _time(codec["version"])
            and codec["version"] > 0
            and scope["kind"] in field["scopes"],
            "PIN_MISMATCH",
        )
        if local:
            _require(re.fullmatch("[a-f0-9]{64}", domain["pin"]), "PIN_MISMATCH")
        location = (
            {"kind": "local", "runId": self.h._run, "definitionId": domain["id"]}
            if local
            else {"kind": "shared"}
        )
        return {
            "id": ident,
            "revision": revision,
            "scope": scope,
            "fieldKey": key,
            "domainId": domain["id"],
            "domainPin": domain["pin"],
            "codecId": codec["id"],
            "codecVersion": codec["version"],
            "location": location,
        }

    def resolve(self, ref, parent=None):
        _require(
            _shape(
                ref,
                "id revision fieldKey scope location domainId domainPin codecId codecVersion",
            )
        )
        local = ref["location"].get("kind") == "local"
        if local:
            _require(
                self.h._run
                and (
                    not parent
                    or (
                        parent["fieldKey"] == ref["fieldKey"]
                        and parent["location"] == ref["location"]
                    )
                )
            )
            domain = self.h._domain
        else:
            if parent and parent["location"]["kind"] == "shared":
                _require(parent["scope"] == ref["scope"])
            domain = _value(
                lookup_registered_memory_domain(
                    self.store._manifest, ref["domainId"], ref["domainPin"], self.p
                )
            )
            if self.h._run:
                _require(
                    registered_memory_domain(
                        self.h._domain["manifest"], domain, self.p
                    )["kind"]
                    == "accepted"
                )
            self.domains[domain["id"]] = domain
        expected = self.reference(
            domain, ref["fieldKey"], ref["scope"], local, ref["id"], ref["revision"]
        )
        _require(self.text(expected) == self.text(ref))
        self.authorize(ref["scope"], run=self.h._run if local else None)
        return domain["fields"][ref["fieldKey"]]

    def bucket(self, ref):
        return _digest(
            self.text({k: v for k, v in ref.items() if k not in ("revision", "id")})
        )

    def fact(self, entry):
        ref, src = entry["ref"], entry["provenance"][0]
        identity = {
            k: ref[k]
            for k in (
                "domainId",
                "domainPin",
                "fieldKey",
                "codecId",
                "codecVersion",
                "scope",
            )
        }
        identity.update(sourceId=src["sourceId"], sourceRevision=src["revision"])
        return _digest(
            "dh-memory-fact-v1\0" + self.text(identity) + "\0" + entry["valueJson"]
        )

    def confirm(self, field, entry):
        codec, encoded = field["codec"], entry["valueJson"]
        typed = _value(decode_durable_value(codec, encoded, self.p, self.size))
        candidate = deepcopy(
            {
                k: entry[k]
                for k in ("origin", "sources", "provenance", "validUntil")
                if k in entry
            }
        )
        try:
            result = field["confirm"]({**candidate, "value": typed})
        except Exception as exc:
            raise _Stop(rejected("CODEC_INVALID")) from exc
        if inspect.isawaitable(result):
            if inspect.iscoroutine(result):
                result.close()
            raise _Stop(rejected("INVALID_DEFINITION"))
        if _shape(result, "kind code") and result["kind"] == "unknown":
            raise _Stop({"kind": "unknown", "code": "PROVIDER_UNKNOWN"})
        _require(_shape(result, "kind value") and result["kind"] == "accepted")
        confirmed = result["value"]
        _require(_shape(confirmed, "value confirmation"))
        proof = confirmed["confirmation"]
        _require(_shape(proof, "status source", "confirmedAt"))
        statuses = {
            "authority": ("confirmed", "observed"),
            "user": ("confirmed",),
            "derived": ("derived",),
        }
        _require(
            proof["status"] in statuses[entry["origin"]]
            and self.text(proof["source"]) == self.text(entry["provenance"][0])
            and _time(proof.get("confirmedAt", 0))
            and proof.get("confirmedAt", 0) <= self.now
        )
        result = encode_durable_value(codec, confirmed["value"], self.p, self.size)
        _require(result == accepted(encoded), "CODEC_INVALID")
        if "confirmation" in entry:
            _require(proof["status"] == entry["confirmation"]["status"])
        else:
            entry["confirmation"] = {
                "status": proof["status"],
                "source": entry["provenance"][0],
                "confirmedAt": self.now,
            }

    def load(self, ref):
        _require(monotonic() < self.deadline, "BOUND_EXCEEDED")
        row = self.tx.get(
            "SELECT status,body,checksum,run_id FROM dh_memory WHERE id=? AND bucket=? AND revision=? "
            "AND length(CAST(body AS BLOB))<=?",
            [
                ref["id"],
                self.bucket(ref),
                ref["revision"],
                self.p["maxLocalMemoryBytes"],
            ],
        )
        _require(row is not UNDEFINED)
        try:
            _require(
                row["checksum"] == _digest(row["body"])
                and row["run_id"] == ref["location"].get("runId", ""),
                "STORE_CORRUPT",
            )
            entry = json.loads(row["body"])
            history = entry["retired"]
            _require(
                self.text(entry, self.p["maxLocalMemoryBytes"]) == row["body"]
                and self.text(entry["ref"]) == self.text(ref)
                and _time(entry["retentionUntil"])
                and history == sorted(set(history))
                and len(history) <= self.size // 67
                and all(re.fullmatch("[0-9a-f]{64}", h) for h in history),
                "STORE_CORRUPT",
            )
            if row["status"] in _DEAD:
                _require(
                    _shape(entry, "ref retired status retentionUntil")
                    and entry["status"] == row["status"],
                    "STORE_CORRUPT",
                )
            else:
                _require(
                    _shape(
                        entry,
                        "ref retired origin retentionUntil validUntil confirmation sources provenance valueJson",
                        "generation" if row["status"] == "derived" else "",
                    )
                    and type(entry["valueJson"]) is str
                    and len(entry["valueJson"].encode()) <= self.size
                    and type(entry["sources"]) is list
                    and type(entry["provenance"]) is list
                    and 1 <= len(entry["provenance"]) <= self.p["maxDependencyVertices"]
                    and _shape(entry["confirmation"], "status source confirmedAt")
                    and row["status"]
                    in {
                        "authority": ("confirmed", "observed"),
                        "user": ("confirmed",),
                        "derived": ("derived",),
                    }[entry["origin"]]
                    and entry["confirmation"]["status"] == row["status"]
                    and entry["confirmation"]["source"] == entry["provenance"][0]
                    and _time(entry["validUntil"])
                    and entry["validUntil"] <= entry["retentionUntil"]
                    and _time(entry["confirmation"]["confirmedAt"])
                    and entry["confirmation"]["confirmedAt"] < entry["validUntil"]
                    and (entry["origin"] == "derived") == bool(entry["sources"])
                    and (not entry["sources"] or not history)
                    and all(
                        entry["validUntil"] <= x.get("validUntil", _MAX)
                        for x in entry["provenance"]
                    )
                    and self.fact(entry) not in history,
                    "STORE_CORRUPT",
                )
            if row["status"] == "derived":
                generation = entry.get("generation", 0)
                current = self.clock(None)
                _require(_time(generation) and generation <= current, "STORE_CORRUPT")
                if generation // _STRIDE < current // _STRIDE:
                    # 不读取旧纪元的依赖闭包，不向调用者暴露原值、来源或证明。
                    return {
                        "ref": ref,
                        "status": "invalidated",
                        "retired": [],
                        "quarantined": True,
                        "retentionUntil": entry["retentionUntil"],
                    }
            count = self.tx.get(
                "SELECT count(*) AS n FROM dh_memory_edge WHERE child=?", [ref["id"]]
            )
            _require(count["n"] == len(entry.get("sources", [])), "STORE_CORRUPT")
            return entry
        except (TypeError, ValueError, KeyError, IndexError, AttributeError):
            raise _Stop(rejected("STORE_CORRUPT")) from None

    def graph(self, ref, values, parent=None, path=(), budget=None):
        # 先验证全部来源再确认派生值；各字段使用各自的已注册 Codec。
        if budget is None:
            budget = [set(), 0]
        _require(ref["id"] not in path, "STORE_CORRUPT")
        budget[0].add(ref["id"])
        _require(
            len(path) < self.p["maxDepth"]
            and len(budget[0]) <= self.p["maxDependencyVertices"],
            "BOUND_EXCEEDED",
        )
        field = self.resolve(ref, parent)
        entry = self.load(ref)
        if entry.get("status") in _DEAD:
            _require(not values and not parent)
            return entry
        _require(entry["confirmation"]["confirmedAt"] <= self.now < entry["validUntil"])
        self.until = min(self.until, entry["validUntil"])
        sources = entry["sources"]
        budget[1] += len(sources)
        _require(budget[1] <= self.p["maxDependencyEdges"], "BOUND_EXCEEDED")
        if sources:
            inherited = []
            for dep in sources:
                _require(
                    self.tx.get(
                        "SELECT 1 AS n FROM dh_memory_edge WHERE source=? AND child=?",
                        [dep["id"], ref["id"]],
                    )
                    is not UNDEFINED,
                    "STORE_CORRUPT",
                )
                proof = self.graph(dep, values, ref, (*path, ref["id"]), budget)
                _require(entry["validUntil"] <= proof["validUntil"], "STORE_CORRUPT")
                for item in proof["provenance"]:
                    if item not in inherited:
                        inherited.append(item)
            _require(inherited == entry["provenance"], "STORE_CORRUPT")
        else:
            self.source(entry["provenance"], ref, "STORE_CORRUPT")
        if values:
            self.confirm(field, entry)
        return entry

    def source(self, items, ref, code="SCOPE_DENIED"):
        _require(type(items) is list and len(items) == 1, code)
        item = items[0]
        _require(
            _shape(item, "sourceId revision scope", "validUntil")
            and self.key(item["sourceId"])
            and self.key(item["revision"])
            and item["scope"] == ref["scope"]
            and _time(item.get("validUntil", 0)),
            code,
        )

    def expected(self, supplied, key=UNDEFINED):
        ref = self.snap(supplied)
        _require(
            _shape(
                ref,
                "id revision fieldKey scope location domainId domainPin codecId codecVersion",
            )
            and (key is UNDEFINED or ref.get("fieldKey") == key)
        )
        exact = self.reference(
            self.h._domain,
            ref["fieldKey"],
            ref["scope"],
            bool(self.h._run),
            ref["id"],
            ref["revision"],
        )
        _require(self.text(ref) == self.text(exact))
        return exact

    def prepare(self, ref, candidate, correcting=False):
        _require(
            _shape(candidate, "value origin sources provenance", "validUntil"),
            "CODEC_INVALID",
        )
        field = self.h._domain["fields"][ref["fieldKey"]]
        entry = {k: self.snap(v) for k, v in candidate.items() if k != "value"}
        sources, provenance = entry["sources"], entry["provenance"]
        expiry = self.now + field["retentionMs"]
        _require(_time(entry.get("validUntil", 0)), "CODEC_INVALID")
        until = min(expiry, entry.get("validUntil", expiry))
        if entry["origin"] == "derived":
            _require(not correcting)
            _require(
                type(sources) is list
                and 1
                <= len(sources)
                <= min(
                    self.p["maxDependencyEdges"], self.p["maxDependencyVertices"] - 1
                ),
                "BOUND_EXCEEDED",
            )
            inherited, seen = [], set()
            budget = [{ref["id"]}, len(sources)]
            for dep in sources:
                _require(
                    type(dep) is dict
                    and self.key(dep.get("id"))
                    and dep["id"] not in seen
                )
                seen.add(dep["id"])
                parent = self.graph(dep, True, ref, (ref["id"],), budget)
                until = min(until, parent["validUntil"])
                for item in parent["provenance"]:
                    if item not in inherited:
                        inherited.append(item)
            _require(self.text(inherited) == self.text(provenance))
        else:
            _require(entry["origin"] in ("authority", "user") and sources == [])
            self.source(provenance, ref)
        for item in provenance:
            until = min(until, item.get("validUntil", expiry))
        entry.update(
            ref=ref,
            retired=[],
            retentionUntil=expiry,
            valueJson=_value(
                encode_durable_value(
                    field["codec"], candidate["value"], self.p, self.size
                )
            ),
        )
        self.confirm(field, entry)
        _require(_time(expiry) and self.now < until)
        entry["validUntil"] = until
        self.until = min(self.until, until)
        return entry

    def next_row(self, bucket, after):
        return self.tx.get(
            "SELECT id,revision FROM dh_memory WHERE bucket=? AND id>? ORDER BY id LIMIT 1",
            [bucket, after],
        )

    def fresh(self, entry):
        ref = entry["ref"]
        digest, bucket, after = self.fact(entry), self.bucket(ref), ""
        for _ in range(self.p["maxExaminedItems"]):
            row = self.next_row(bucket, after)
            if row is UNDEFINED:
                return
            after = row["id"]
            existing = self.load({**ref, **row})
            _require(
                digest not in existing["retired"]
                and (
                    existing.get("origin") not in ("authority", "user")
                    or self.fact(existing) != digest
                ),
                "REVISION_CONFLICT",
            )
        _require(self.next_row(bucket, after) is UNDEFINED, "BOUND_EXCEEDED")

    def persist(self, entry):
        ref = entry["ref"]
        run = ref["location"].get("runId", "")
        _require(
            _time(ref["revision"]) and len(entry["retired"]) <= self.size // 67,
            "BOUND_EXCEEDED",
        )
        if entry.get("origin") == "derived":
            entry = dict(entry, generation=self.clock(None))
        body = self.text(entry, self.p["maxLocalMemoryBytes"])
        status = entry.get("status") or entry["confirmation"]["status"]
        self.tx.run(
            "INSERT INTO dh_memory VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
            "revision=excluded.revision,status=excluded.status,body=excluded.body,checksum=excluded.checksum",
            [
                ref["id"],
                self.bucket(ref),
                run,
                ref["revision"],
                status,
                body,
                _digest(body),
            ],
        )
        self.tx.run("DELETE FROM dh_memory_edge WHERE child=?", [ref["id"]])
        for source in entry.get("sources", []):
            self.tx.run(
                "INSERT INTO dh_memory_edge VALUES(?,?)", [source["id"], ref["id"]]
            )
        # 同一批次的共享失效只在最终修订或撤销根记录时推进一次有效性水位。
        if run or status != "invalidated":
            current = self.clock(run)
            next_clock = (
                (current // _STRIDE + 1) * _STRIDE
                if self.quarantine and not run
                else current + 1
            )
            _require(_time(next_clock), "BOUND_EXCEEDED")
            self.tx.run(
                "INSERT INTO dh_memory_clock VALUES(?,?) ON CONFLICT(run_id) DO UPDATE SET n=excluded.n",
                [run, next_clock],
            )
        if run:
            used = self.tx.get(
                "SELECT sum(length(CAST(body AS BLOB))+68) AS n FROM dh_memory WHERE run_id=?",
                [run],
            )["n"]
            _require(used <= self.p["maxLocalMemoryBytes"], "BOUND_EXCEEDED")

    def capture(self, key, scope, candidate):
        ref = self.reference(self.h._domain, key, self.snap(scope), bool(self.h._run))
        self.authorize(ref["scope"], True, self.h._run)
        entry = self.prepare(ref, candidate)
        if not entry["sources"]:
            self.fresh(entry)
        field = self.h._domain["fields"][key]
        _require(
            self.tx.get(
                "SELECT count(*) AS n FROM dh_memory WHERE bucket=? AND status NOT IN "
                "('revoked','invalidated')",
                [self.bucket(ref)],
            )["n"]
            < field["maxEntries"]
            and self.tx.get("SELECT count(*) AS n FROM dh_memory", [])["n"]
            < self.p["maxMemoryRecords"]
            and self.tx.get("SELECT count(*) AS n FROM dh_memory_edge", [])["n"]
            + len(entry["sources"])
            <= self.p["maxDependencyEdges"],
            "BOUND_EXCEEDED",
        )
        self.persist(entry)
        return ref

    def tombstone(self, entry, status):
        ref = entry["ref"]
        history = entry["retired"]
        if entry.get("origin") in ("authority", "user"):
            history = sorted({*history, self.fact(entry)})
        self.persist(
            {
                "ref": {**ref, "revision": ref["revision"] + 1},
                "status": status,
                "retired": history,
                "retentionUntil": entry["retentionUntil"],
            }
        )

    def closure_cost(self, entry, remaining):
        """内部失效只核验存储结构，既不回调业务确认，也不要求来源仍在有效期内。"""
        seen, edges = set(), 0
        stack = [(entry, 1)]
        while stack:
            node, depth = stack.pop()
            ident = node["ref"]["id"]
            if ident in seen:
                continue
            seen.add(ident)
            edges += len(node["sources"])
            _require(
                depth <= self.p["maxDepth"]
                and len(seen) <= self.p["maxDependencyVertices"]
                and edges <= self.p["maxDependencyEdges"]
                and len(seen) + edges <= remaining,
                "BOUND_EXCEEDED",
            )
            for source in node["sources"]:
                linked = self.tx.get(
                    "SELECT 1 AS n FROM dh_memory_edge WHERE source=? AND child=?",
                    [source["id"], ident],
                )
                _require(linked is not UNDEFINED, "STORE_CORRUPT")
                ancestor = self.load(source)
                _require(ancestor.get("status") not in _DEAD, "STORE_CORRUPT")
                stack.append((ancestor, depth + 1))
        return len(seen) + edges

    def invalidation_plan(self, ref):
        queue = deque([(ref, 1)])
        seen, pending = {ref["id"]}, []
        examined = 0
        remaining = self.p["maxDependencyEdges"] + self.p["maxDependencyVertices"]
        while queue:
            parent, depth = queue.popleft()
            after = ""
            while True:
                row = self.tx.get(
                    "SELECT child FROM dh_memory_edge WHERE source=? AND child>? ORDER BY child LIMIT 1",
                    [parent["id"], after],
                )
                if row is UNDEFINED:
                    break
                examined += 1
                _require(
                    examined <= self.p["maxDependencyEdges"]
                    and depth < self.p["maxDepth"],
                    "BOUND_EXCEEDED",
                )
                after = row["child"]
                stored = self.tx.get(
                    "SELECT body FROM dh_memory WHERE id=? AND length(CAST(body AS BLOB))<=?",
                    [after, self.p["maxLocalMemoryBytes"]],
                )
                _require(
                    stored is not UNDEFINED and after != ref["id"], "STORE_CORRUPT"
                )
                child = json.loads(stored["body"])["ref"]
                old = self.load(child)
                if old.get("quarantined"):
                    continue
                _require(
                    child["id"] == after
                    and old.get("origin") == "derived"
                    and parent in old["sources"],
                    "STORE_CORRUPT",
                )
                remaining -= self.closure_cost(old, remaining)
                if after in seen:
                    continue
                seen.add(after)
                _require(len(seen) <= self.p["maxDependencyVertices"], "BOUND_EXCEEDED")
                pending.append(old)
                queue.append((child, depth + 1))
        return pending

    def invalidate(self, ref):
        # 全部计划可用才写入墓碑。超限时在根操作的同一事务原子隔离所有旧派生值。
        try:
            pending = self.invalidation_plan(ref)
        except _Stop as stop:
            if stop.reply != rejected("BOUND_EXCEEDED"):
                raise
            self.quarantine = True
            return
        for old in pending:
            self.tombstone(old, "invalidated")

    def change(self, supplied, key=UNDEFINED, candidate=None, revoke=False):
        ref = self.expected(supplied, key)
        self.authorize(ref["scope"], True)
        old = self.load(ref)
        if revoke:
            if old.get("status") not in _DEAD or old.get("quarantined"):
                self.invalidate(ref)
                self.tombstone(old, "revoked")
            return UNDEFINED
        _require(
            old.get("origin") in ("authority", "user") and self.now < old["validUntil"]
        )
        revised = {**ref, "revision": ref["revision"] + 1}
        entry = self.prepare(revised, candidate, True)
        before, after = old["provenance"][0], entry["provenance"][0]
        _require(
            after["sourceId"] == before["sourceId"]
            and after["revision"] != before["revision"],
            "REVISION_CONFLICT",
        )
        self.fresh(entry)
        entry["retired"] = sorted([*old["retired"], self.fact(old)])
        self.invalidate(ref)
        self.persist(entry)
        return revised

    def handoff(self, supplied, target):
        ref, recipient = self.expected(supplied), self.snap(target)
        _require(_shape(recipient, "kind id") and self.key(recipient["id"]))
        run = recipient["id"] if recipient["kind"] == "workflow" else None
        if not run:
            self.scope(recipient)
        self.authorize(recipient, run=run)
        self.graph(ref, True)
        if run:

            def declared():
                manifest = self.store._memory_target(self.tx, run)
                return manifest is not None and all(
                    registered_memory_domain(manifest, domain, self.p)["kind"]
                    == "accepted"
                    for domain in self.domains.values()
                )

            self.guard(declared)
        return ref

    def record(self, ref, metadata=False, encoded=False):
        entry = self.graph(ref, not metadata)
        if entry.get("status") in _DEAD:
            return {
                "ref": ref,
                "status": entry["status"],
                "provenance": [],
                "confirmations": [],
                "retentionUntil": entry["retentionUntil"],
            }
        out = {
            "ref": ref,
            "status": entry["confirmation"]["status"],
            "provenance": entry["provenance"],
            "validUntil": entry["validUntil"],
        }
        if metadata:
            return dict(
                out,
                confirmations=[entry["confirmation"]],
                retentionUntil=entry["retentionUntil"],
            )
        domain = (
            self.h._domain
            if ref["location"]["kind"] == "local"
            else self.domains[ref["domainId"]]
        )
        codec = domain["fields"][ref["fieldKey"]]["codec"]
        value = _value(
            decode_durable_value(codec, entry["valueJson"], self.p, self.size)
        )
        record = dict(out, value=value, sources=entry["sources"])
        return {"record": record, "encoded": entry["valueJson"]} if encoded else record

    def page(self, key, request, metadata):
        _require(
            _shape(request, "scope limit maxExamined", "cursor"), "INVALID_DEFINITION"
        )
        q = self.snap(request)
        limit, maximum = q["limit"], q["maxExamined"]
        _require(
            _time(limit)
            and _time(maximum)
            and 1 <= limit <= self.p["maxReturnItems"]
            and limit <= maximum <= self.p["maxExaminedItems"],
            "BOUND_EXCEEDED",
        )
        ref = self.reference(self.h._domain, key, q["scope"], bool(self.h._run))
        self.authorize(ref["scope"], run=self.h._run)
        bucket = self.bucket(ref)
        binding = (
            bucket,
            metadata,
            self.clock(self.h._run),
            self.clock(None),
            self.store._identity["policyRevision"],
        )
        after, records, examined, complete = "", [], 0, False
        if "cursor" in q:
            prior = getattr(self.store, self.h._cursor_name, None)
            _require(
                self.key(q["cursor"]) and prior and prior[:2] == (q["cursor"], binding)
            )
            after = prior[2]
        while examined < maximum and len(records) < limit:
            row = self.next_row(bucket, after)
            if row is UNDEFINED:
                complete = True
                break
            after = row["id"]
            examined += 1
            actual = {**ref, **row}
            entry = self.load(actual)
            if entry.get("status") in _DEAD:
                if not metadata:
                    continue
            elif (
                not entry["confirmation"]["confirmedAt"]
                <= self.now
                < entry["validUntil"]
            ):
                continue
            records.append(self.record(actual, metadata))
        page = {"records": records, "examined": examined, "complete": complete}
        if not complete:
            page["nextCursor"] = str(uuid4())
            self.cursor = (page["nextCursor"], binding, after)
        return page

    def project(self, view, selection, items, size):
        self.authorize({"kind": "workflow", "id": self.h._run}, run=self.h._run)

        def read(ref):
            return _check(lambda: self.record(ref, encoded=True))

        facts = _value(project_memory_records(read, selection, items, size, self.p))
        domain = self.h._domain
        return ContextProjection(
            **facts,
            current=view(domain["goal"], domain["stage"]),
            projectionRevision=self.clock(self.h._run),
            sharedRevision=self.clock(None),
        )


class WorkflowMemoryElement:
    """共享管理句柄或受当前 continuation 控制的本地句柄。"""

    __slots__ = (
        "__weakref__",
        "_cursor_name",
        "_domain",
        "_epoch",
        "_root",
        "_run",
        "_store",
    )

    def __init__(self, seal, store, domain, run, epoch):
        if seal is not _SEAL:
            raise TypeError("DH_DURABLE_MEMORY_UNADMITTED")
        self._store, self._domain, self._run, self._epoch = store, domain, run, epoch
        self._root = None
        self._cursor_name = "_local_memory_cursor" if run else "_shared_memory_cursor"

    def _call(
        self, operation, *, management=False, mutation=False, page=False, count=None
    ):
        store = self._store
        completed = None

        def execute(current, view):
            nonlocal completed

            pending_cursor = None
            deadline = (
                monotonic()
                + store._limits["pageOperationMs" if page else "localOperationMs"]
                / 1000
            )

            def work(tx):
                nonlocal pending_cursor
                try:
                    a = _Access(self, tx, deadline)
                except _Stop as stop:
                    return stop.reply

                def verify():
                    if self._run:
                        _require(
                            current() and store._live(tx, self._run, self._epoch),
                            "CONTROL_STOPPED",
                        )
                    else:
                        _value(
                            registered_memory_domain(store._manifest, self._domain, a.p)
                        )

                def perform():
                    verify()
                    result = operation(a, view)
                    _require(all(check() for check in a.checks))
                    verify()
                    if a.owner != store._owner():
                        raise _Stop({"kind": "unknown", "code": "OWNER_UNPROVEN"})
                    _require(a.observe_clock() < a.until)
                    if mutation:
                        used = tx.get(
                            "SELECT coalesce(sum(length(CAST(body AS BLOB))),0) AS n FROM dh_memory",
                            [],
                        )
                        _require(used["n"] <= a.p["maxPayloadBytes"], "BOUND_EXCEEDED")
                    _require(monotonic() < deadline, "BOUND_EXCEEDED")
                    return result

                reply = _check(perform)
                if page and reply["kind"] == "accepted":
                    pending_cursor = a.cursor
                return reply

            completed = store._tx(work)
            if page and completed["kind"] == "accepted":
                setattr(store, self._cursor_name, pending_cursor)
            return completed

        if self._run is None:
            return execute(None, None)
        if management or self._root is None:
            return rejected("CONTROL_STOPPED")
        p = store._limits
        cost = 1 + 4 * (
            p["maxExaminedItems"] + p["maxDependencyVertices"] + p["maxDependencyEdges"]
        )
        cost += (p["maxLocalMemoryBytes"] + 255) // 256
        if count is not None:
            cost = 1 + max(1, count) * cost
        result = guard_live_memory(self._root, cost, execute, count is not None)
        if (
            result is None
            and mutation
            and completed
            and completed["kind"] == "accepted"
        ):
            return {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}
        return result if result is not None else rejected("BUDGET_EXHAUSTED")

    def capture(
        self, key: str, scope: MemoryScope, candidate: MemoryCandidate
    ) -> Reply[MemoryRef]:
        return self._call(lambda a, _: a.capture(key, scope, candidate), mutation=True)

    def read(self, key: str, ref: MemoryRef) -> Reply[MemoryRecord]:
        return self._call(lambda a, _: a.record(a.expected(ref, key)))

    def metadata(self, ref: MemoryRef) -> Reply[MemoryMetadata]:
        return self._call(lambda a, _: a.record(a.expected(ref), True))

    def query(self, key: str, request: MemoryQuery) -> Reply[MemoryPage]:
        return self._call(lambda a, _: a.page(key, request, False), page=True)

    def query_metadata(self, key: str, request: MemoryQuery) -> Reply[MetadataPage]:
        return self._call(lambda a, _: a.page(key, request, True), page=True)

    queryMetadata = query_metadata

    def correct(
        self, key: str, ref: MemoryRef, candidate: MemoryCandidate
    ) -> Reply[MemoryRef]:
        return self._call(
            lambda a, _: a.change(ref, key, candidate), management=True, mutation=True
        )

    def revoke(self, ref: MemoryRef) -> Reply[Undefined]:
        return self._call(
            lambda a, _: a.change(ref, revoke=True), management=True, mutation=True
        )

    def remove(self, ref: MemoryRef) -> Reply[Undefined]:
        return self.revoke(ref)

    def handoff(self, ref: MemoryRef, target: MemoryScope) -> Reply[MemoryRef]:
        return self._call(lambda a, _: a.handoff(ref, target), management=True)


def issue_memory(store, domain, run_id=None, epoch=None):
    return WorkflowMemoryElement(_SEAL, store, domain, run_id, epoch)


def attach(root, handle, store):
    def project(selection, items, size):
        p = store._limits
        snapshot = canonical_durable_json(selection, p, p["maxLocalMemoryBytes"])
        if snapshot["kind"] != "accepted":
            return snapshot
        chosen = json.loads(snapshot["value"])
        if not _shape(chosen, "required optional") or any(
            type(v) is not list for v in chosen.values()
        ):
            return rejected("INVALID_DEFINITION")
        count = len(chosen["required"]) + len(chosen["optional"])
        if (
            count > p["maxExaminedItems"]
            or not _time(items)
            or not 1 <= items <= p["maxReturnItems"]
            or len(chosen["required"]) > items
            or not _time(size)
            or not 2 <= size <= p["maxLocalMemoryBytes"]
        ):
            return rejected("BOUND_EXCEEDED")
        return handle._call(
            lambda a, view: a.project(view, chosen, items, size), count=count
        )

    clear = attach_memory_context(
        root, handle, project, store._limits["maxRecordBytes"]
    )
    handle._root = root

    def detach():
        if handle._root is root:
            handle._root = None
            clear()

    return detach
