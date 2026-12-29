"""单库单写事务，业务回调和外部验证不占有 SQL 写锁。"""

from __future__ import annotations

import inspect
import os
import time
import uuid
from collections.abc import Callable, Mapping
from copy import deepcopy
from pathlib import Path
from typing import Literal

from domain_harness.base import UNDEFINED, Undefined
from domain_harness.codec import (
    ControlAction,
    DueWaitPage,
    DurableWorkflowDefinition,
    EffectiveStorePolicy,
    KnownStoreIdentity,
    MemoryDomain,
    OperationObservation,
    RunPage,
    RunView,
    StoreOptions,
    accepted,
    rejected,
)
from domain_harness.codec import _codec as codec
from domain_harness.codec._contract import (
    canonical_policy,
    decode_policy,
    policy_digest,
    resolve_durable_limits,
)
from domain_harness.database import SQLiteDatabaseElement, SQLiteDatabaseError
from domain_harness.database._durable import (
    durable_connection_options,
    set_durable_busy_timeout,
)

from . import _memory
from ._common import (
    SEAL,
    TERMINAL,
    Abort,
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
from ._replies import Reply
from ._workflow import DurableWorkflowElement


def _trust(policy, name, arg):
    try:
        reply = field(policy, name)(deepcopy(arg))
        return type(reply) is dict and reply.get("kind") == "accepted"
    except Exception:  # noqa: BLE001 - untrusted host failures must stay on the reply channel
        return False


def _failure(error):
    if isinstance(error, Abort):
        return error.reply
    if isinstance(error, SQLiteDatabaseError):
        if error.stage in ("COMMIT", "ROLLBACK"):
            return {"kind": "unknown", "code": "COMMIT_UNKNOWN"}
        return rejected(
            "STORE_BUSY" if error.code in ("BUSY", "LOCKED") else "STORE_IO"
        )
    if isinstance(error, OSError):
        return rejected("STORE_IO")
    return rejected("INVALID_DEFINITION")


_DDL = (
    "CREATE TABLE dh_meta(id INTEGER PRIMARY KEY CHECK(id=1), schema_version INTEGER, store TEXT, namespace TEXT, manifest TEXT, revision INTEGER, digest TEXT, limits TEXT)",
    "CREATE TABLE dh_defs(name TEXT PRIMARY KEY, pin TEXT NOT NULL)",
    "CREATE TABLE dh_runs(id TEXT PRIMARY KEY, request TEXT UNIQUE, body TEXT, checksum TEXT)",
    "CREATE TABLE dh_ops(id TEXT PRIMARY KEY, run_id TEXT NOT NULL, body TEXT NOT NULL)",
    "CREATE TABLE dh_events(id TEXT PRIMARY KEY, run_id TEXT NOT NULL, signature TEXT NOT NULL)",
)


def _capacity(tx, policy, path):
    # Logical payload and stage subjects share one owner. A failed check rolls
    # back the write that would exceed the bound, including its dependent rows.
    subjects = 0
    payload = 0
    for table in ("dh_runs", "dh_memory", "dh_ops", "dh_events", "dh_defs"):
        column = {"dh_defs": "pin", "dh_events": "signature"}.get(table, "body")
        row = tx.get(
            f"SELECT count(*) AS n,coalesce(sum(length(CAST({column} AS BLOB))),0) AS size FROM {table}",
            [],
        )
        if table == "dh_defs":
            need(row["n"] <= policy["maxStageSubjects"], "BOUND_EXCEEDED")
        else:
            subjects += row["n"]
        payload += row["size"]
    need(
        subjects <= policy["maxStageSubjects"] and payload <= policy["maxPayloadBytes"],
        "BOUND_EXCEEDED",
    )
    if path != ":memory:":
        files = [
            path + suffix
            for suffix in ("", "-journal", "-wal", "-shm")
            if os.path.exists(path + suffix)
        ]
        need(
            sum(os.path.getsize(f) for f in files) <= policy["maxPhysicalBytes"],
            "BOUND_EXCEEDED",
        )


class ClientWorkflowStoreElement:
    def __init__(self, seal, options):
        if seal is not SEAL:
            raise TypeError("use ClientWorkflowStoreElement.open")
        self._policy = {}
        for name in (
            "authorize",
            "currentOwner",
            "confirmContinuity",
            "trustedNow",
            "verifyCurrentness",
            "confirmExclusiveMaintenance",
            "confirmFormerStopped",
        ):
            method = field(options["policy"], name)
            need(
                callable(method)
                and (
                    name == "verifyCurrentness"
                    or not inspect.iscoroutinefunction(method)
                ),
                "INVALID_DEFINITION",
            )
            self._policy[name] = method
        self._cursor = None
        self._active = {}
        self._namespace = options["namespace"]
        self._manifest = options["declarations"]
        self._bindings = {}
        self._closed = False
        self._busy = False
        self._db = None

    @staticmethod
    def open(
        options: StoreOptions, mode: Literal["open-known", "create-new"]
    ) -> Reply[ClientWorkflowStoreElement]:
        db = None
        try:
            need(
                type(options) is dict
                and mode in ("create-new", "open-known")
                and set(options)
                <= {"path", "namespace", "storeId", "policy", "limits", "declarations"},
                "INVALID_DEFINITION",
            )
            obj = ClientWorkflowStoreElement(SEAL, options)
            create = mode == "create-new"
            p = value(resolve_durable_limits(options.get("limits", UNDEFINED)))
            need(obj._allow("create" if create else "read"))
            path = options["path"]
            need(key(path) and (create or path != ":memory:"), "STORE_UNADMITTED")
            need(
                all(
                    key(options[k], p["maxKeyBytes"]) for k in ("namespace", "storeId")
                ),
                "BOUND_EXCEEDED",
            )
            if create:
                manifest = value(codec.inspect_rebind_manifest(obj._manifest, p))
            if path != ":memory:":
                path = str(Path(path).parent.resolve(strict=True) / Path(path).name)
                need(
                    not any(
                        Path(path + s).is_symlink()
                        for s in ("", "-journal", "-wal", "-shm")
                    ),
                    "STORE_UNADMITTED",
                )
                if create:
                    need(
                        not any(
                            os.path.exists(path + s)
                            for s in ("", "-wal", "-shm", "-journal")
                        ),
                        "STORE_UNADMITTED",
                    )
                    os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
                need(
                    os.path.isfile(path) and os.stat(path).st_nlink == 1,
                    "STORE_UNADMITTED",
                )
            db = SQLiteDatabaseElement(
                path, durable_connection_options(mode, p["busyTimeoutMs"])
            )
            obj._db = db

            def init(tx):
                if create:
                    for ddl in _DDL:
                        tx.run(ddl, [])
                    _memory.install(tx)
                    tx.run(
                        "INSERT INTO dh_meta VALUES(1,1,?,?,?,0,?,?)",
                        [
                            options["storeId"],
                            obj._namespace,
                            manifest,
                            policy_digest(p),
                            canonical_policy(p),
                        ],
                    )
                meta = tx.get("SELECT * FROM dh_meta WHERE id=1", [])
                need(
                    meta is not UNDEFINED
                    and meta["store"] == options["storeId"]
                    and meta["schema_version"] == 1
                    and meta["namespace"] == obj._namespace,
                    "STORE_UNADMITTED",
                )
                obj._limits = value(decode_policy(meta["limits"], meta["digest"]))
                if not create and "limits" in options:
                    need(policy_digest(p) == meta["digest"], "PIN_MISMATCH")
                need(
                    value(codec.inspect_rebind_manifest(obj._manifest, obj._limits))
                    == meta["manifest"],
                    "PIN_MISMATCH",
                )
                obj._identity = {
                    "storeId": meta["store"],
                    "namespace": obj._namespace,
                    "path": path,
                    "generation": 0,
                    "manifestDigest": meta["manifest"],
                    "policyRevision": meta["revision"],
                    "policyDigest": meta["digest"],
                }
                if not create:
                    need(
                        _trust(obj._policy, "confirmContinuity", obj._identity),
                        "RESTORE_UNPROVEN",
                    )
                need(obj._allow("create" if create else "read"))

            db.transaction(init)
            set_durable_busy_timeout(db, obj._limits["busyTimeoutMs"])
            return accepted(obj)
        except Exception as e:  # noqa: BLE001 - untrusted host failures must stay on the reply channel
            if db is not None:
                db.close()
            return _failure(e)

    def _allow(self, action, run_id=None, scope=None):
        req = {
            "action": action,
            "scope": scope or {"kind": "app", "id": self._namespace},
        }
        if run_id is not None:
            req["runId"] = run_id
        return _trust(self._policy, "authorize", req)

    def _time(self):
        try:
            t = value(field(self._policy, "trustedNow")())
            if natural(t["wallMs"]) and key(t["sourceId"], self._limits["maxKeyBytes"]):
                return {"wallMs": t["wallMs"], "sourceId": t["sourceId"]}
        except Exception:  # noqa: BLE001 - untrusted host failures must stay on the reply channel
            unknown("CLOCK_UNPROVEN")
        unknown("CLOCK_UNPROVEN")

    def _now(self):
        return self._time()["wallMs"]

    def _owner(self):
        try:
            owner = dict(field(self._policy, "currentOwner")())
            if (
                len(owner) == 4
                and owner["processId"] == os.getpid()
                and all(
                    key(owner[k], self._limits["maxKeyBytes"])
                    for k in ("id", "hostId", "incarnationNonce")
                )
            ):
                return owner
        except Exception:  # noqa: BLE001 - untrusted host failures must stay on the reply channel
            unknown("OWNER_UNPROVEN")
        unknown("OWNER_UNPROVEN")

    def _tx(self, fn: Callable) -> dict:
        if self._closed or self._busy:
            return rejected("STORE_UNADMITTED")
        self._busy = True
        try:

            def work(tx):
                row = tx.get("SELECT * FROM dh_meta WHERE id=1", [])
                need(
                    row is not UNDEFINED
                    and row["schema_version"] == 1
                    and row["store"] == self._identity["storeId"]
                    and row["namespace"] == self._namespace,
                    "STORE_UNADMITTED",
                )
                need(
                    row["limits"] == canonical_policy(self._limits)
                    and row["revision"] == self._identity["policyRevision"]
                    and row["digest"] == self._identity["policyDigest"]
                    and row["manifest"] == self._identity["manifestDigest"],
                    "REVISION_CONFLICT",
                )
                before = tx.get("SELECT total_changes() AS n", [])["n"]
                reply = fn(tx)
                value(reply)
                if tx.get("SELECT total_changes() AS n", [])["n"] != before:
                    _capacity(tx, self._limits, self._identity["path"])
                return reply

            return self._db.transaction(work)
        except Exception as exc:  # noqa: BLE001 - untrusted host failures must stay on the reply channel
            return _failure(exc)
        finally:
            self._busy = False

    def _live(self, tx, run_id, epoch):
        r = load(tx, run_id)
        from ._workflow import _clock

        return (
            r["executing"]
            and not _clock(self, r)
            and r["epoch"] == epoch
            and r["phase"] in ("RUNNING", "RECOVERING")
            and r["owner"] == self._owner()
            and not r.get("stop")
        )

    def _memory_target(self, tx, run_id):
        r = load(tx, run_id)
        b = self._bindings.get(r["key"])
        return (
            b.definition["manifest"]
            if b and b.current() and r["phase"] == "CREATED"
            else None
        )

    def inspect_identity(self) -> Reply[KnownStoreIdentity]:
        return self._tx(
            lambda tx: (
                accepted(dict(self._identity))
                if self._allow("read")
                else rejected("SCOPE_DENIED")
            )
        )

    def inspect_limits(self) -> Reply[EffectiveStorePolicy]:
        return self._tx(
            lambda tx: (
                accepted(
                    {
                        "revision": self._identity["policyRevision"],
                        "digest": self._identity["policyDigest"],
                        "limits": dict(self._limits),
                    }
                )
                if self._allow("read")
                else rejected("SCOPE_DENIED")
            )
        )

    def configure_limits(
        self, expected_revision: int, limits: Mapping[str, int]
    ) -> Reply[EffectiveStorePolicy]:
        def change(tx):
            need(
                natural(expected_revision)
                and expected_revision == self._identity["policyRevision"],
                "REVISION_CONFLICT",
            )
            need(self._allow("configure-limits"))
            owner = self._owner()
            need(
                _trust(self._policy, "confirmContinuity", self._identity),
                "RESTORE_UNPROVEN",
            )
            need(
                _trust(self._policy, "confirmExclusiveMaintenance", self._identity),
                "OWNER_UNPROVEN",
            )
            p = value(resolve_durable_limits(limits, self._limits))
            need(
                value(codec.inspect_rebind_manifest(self._manifest, p))
                == self._identity["manifestDigest"],
                "PIN_MISMATCH",
            )
            _capacity(tx, p, self._identity["path"])
            if policy_digest(p) == self._identity["policyDigest"]:
                return accepted(
                    {
                        "revision": expected_revision,
                        "digest": policy_digest(p),
                        "limits": dict(p),
                    }
                )
            need(self._allow("configure-limits"))
            need(
                owner == self._owner()
                and _trust(self._policy, "confirmExclusiveMaintenance", self._identity),
                "OWNER_UNPROVEN",
            )
            rev = expected_revision + 1
            tx.run(
                "UPDATE dh_meta SET revision=?,digest=?,limits=? WHERE id=1",
                [rev, policy_digest(p), canonical_policy(p)],
            )
            return accepted(
                {"revision": rev, "digest": policy_digest(p), "limits": dict(p)}
            )

        result = self._tx(change)
        if (
            result["kind"] == "accepted"
            and result["value"]["revision"] != expected_revision
        ):
            self._identity.update(
                policyRevision=result["value"]["revision"],
                policyDigest=result["value"]["digest"],
            )
            self._limits = dict(result["value"]["limits"])
            self._bindings.clear()
            self._cursor = None
            set_durable_busy_timeout(self._db, self._limits["busyTimeoutMs"])
        return result

    def bind(
        self, definition: DurableWorkflowDefinition
    ) -> Reply[DurableWorkflowElement]:
        def register(tx):
            need(self._allow("read"))
            b = value(
                codec.bind_durable_definition(definition, self._manifest, self._limits)
            )
            name = encode([b.pin[k] for k in ("packageId", "definitionId", "version")])
            tx.run("INSERT OR IGNORE INTO dh_defs VALUES(?,?)", [name, b.key])
            need(
                tx.get("SELECT pin FROM dh_defs WHERE name=?", [name])["pin"] == b.key,
                "PIN_MISMATCH",
            )
            return accepted(b)

        reply = self._tx(register)
        if reply["kind"] != "accepted":
            return reply
        b = reply["value"]
        self._bindings[b.key] = b
        return accepted(DurableWorkflowElement(SEAL, self, b))

    def memory(self, domain: MemoryDomain) -> Reply[_memory.WorkflowMemoryElement]:
        def issue(tx):
            value(codec.registered_memory_domain(self._manifest, domain, self._limits))
            return accepted(_memory.issue_memory(self, domain))

        return self._tx(issue)

    def inspect(self, run_id: str) -> Reply[RunView]:
        if not key(run_id, self._limits["maxKeyBytes"]):
            return rejected("INVALID_DEFINITION")
        return self._tx(
            lambda tx: (
                accepted(view(load(tx, run_id)))
                if self._allow("read", run_id)
                else rejected("SCOPE_DENIED")
            )
        )

    def control(
        self, run_id: str, expected_control_revision: int, action: ControlAction
    ) -> Reply[RunView]:
        def change(tx, action=action):
            need(action in ("pause", "resume", "cancel"), "INVALID_DEFINITION")
            need(self._allow("control", run_id) and self._allow("read", run_id))
            r = load(tx, run_id)
            need(
                natural(expected_control_revision)
                and r["controlRevision"] == expected_control_revision,
                "REVISION_CONFLICT",
            )
            need(r["phase"] not in TERMINAL, "CONTROL_STOPPED")
            from ._operations import unsettled
            from ._workflow import _clock

            if _clock(self, r):
                action = "timeout"
            if r.get("executing"):
                need(action != "resume" and not r.get("stop"), "OWNER_BUSY")
                r["stop"] = action
                r["reason"] = "STOP_" + action.upper() + "_REQUESTED"
            elif unsettled(tx, run_id):
                need(False, "CONTROL_STOPPED")
            elif action == "pause":
                need(r["phase"] != "PAUSED", "CONTROL_STOPPED")
                r["prior"] = r["phase"]
                r["phase"] = "PAUSED"
            elif action == "resume":
                need(r["phase"] == "PAUSED", "CONTROL_STOPPED")
                r["phase"] = r.pop("prior")
            else:
                r.update(
                    phase="TIMED_OUT" if action == "timeout" else "CANCELLED",
                    delivery="unavailable",
                )
            r["controlRevision"] += 1
            if action == "resume" and r.get("wait", {}).get("phase") == "pending":
                r["wait"]["expectedControlRevision"] = r["controlRevision"]
            save(tx, r)
            return accepted(view(r))

        reply = self._tx(change)
        if reply["kind"] == "accepted" and reply["value"].get("reason") in (
            "STOP_CANCEL_REQUESTED",
            "STOP_TIMEOUT_REQUESTED",
        ):
            clock = self._active.get(run_id)
            if clock is not None:
                clock.stop("cancelled")
        return reply

    def list(self, limit: int, cursor: str | None = None) -> Reply[RunPage]:
        def page(tx):
            need(
                natural(limit)
                and 0
                < limit
                <= min(
                    self._limits["maxReturnItems"], self._limits["maxExaminedItems"]
                ),
                "BOUND_EXCEEDED",
            )
            need(self._allow("read"))
            after = ""
            if cursor is not None:
                need(self._cursor and self._cursor[0] == cursor)
                after = self._cursor[1]
            end = time.monotonic() + self._limits["pageOperationMs"] / 1000
            records = []
            for _ in range(limit):
                need(time.monotonic() < end, "BOUND_EXCEEDED")
                row = tx.get(
                    "SELECT id FROM dh_runs WHERE id>? ORDER BY id LIMIT 1", [after]
                )
                if row is UNDEFINED:
                    return accepted({"records": records, "complete": True})
                after = row["id"]
                need(self._allow("read", after))
                records.append(view(load(tx, after)))
            return accepted(
                {"records": records, "complete": False, "nextCursor": str(uuid.uuid4())}
            )

        reply = self._tx(page)
        if reply["kind"] == "accepted":
            result = reply["value"]
            self._cursor = (
                None
                if result["complete"]
                else (result["nextCursor"], result["records"][-1]["id"])
            )
        return reply

    def list_due(self, limit: int, cursor: str | None = None) -> Reply[DueWaitPage]:
        from ._wait import list_due

        return list_due(self, limit, cursor)

    async def observe_operation(self, operation_id: str) -> Reply[OperationObservation]:
        from ._operations import observe

        return await observe(self, operation_id)

    def close(self) -> Reply[Undefined]:
        if self._busy:
            return rejected("STORE_BUSY")
        if not self._closed:
            self._db.close()
            self._closed = True
        return accepted(UNDEFINED)
