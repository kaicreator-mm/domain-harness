"""Python candidate runners mirroring ``ts/scenarios.mjs`` step for step (B05).

Each function in ``RUNNERS`` executes the same sequence of public API operations against real
``sqlite3`` temporary databases and returns the same plain projection dict shape as the JS runner,
so ``dh_oracle.observe.observe`` + ``diff_observation`` compare observations with zero differences.

Fault scenarios (``classify`` / ``commit-unknown`` / ``rollback-failed`` / ``provenance``) use real
SQLite databases and CONTROLLED_FAULT_INJECTION at the transaction-control boundary by wrapping the
private connection handle on the instance from the test (production class has no test hooks).
"""
from __future__ import annotations

import inspect
import sqlite3
import tempfile
import traceback
import weakref
from pathlib import Path
from typing import Any, Callable

from dh_oracle import JsBigInt
from domain_harness.base import UNDEFINED

from domain_harness.database import SQLiteDatabaseElement, SQLiteDatabaseError
from domain_harness.database import _durable as dc
from domain_harness.database._util import is_undefined

_DURABLE_APP_ID = 0x44484C31


class _BizError(Exception):
    """JS ``BizError`` analogue: ``name == 'Error'``, ``message`` and non-enumerable tag in slot."""

    __slots__ = ("biz_tag",)
    name = "Error"

    def __init__(self, message: str, tag: str) -> None:
        super().__init__(message)
        self.biz_tag = tag


def proj_val(v: Any) -> Any:
    if is_undefined(v):
        return {"$undef": True}
    if v is None:
        return None
    if isinstance(v, JsBigInt):
        return f"bigint:{int(v)}"
    if isinstance(v, (bool, str)):
        return v
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, (bytes, bytearray, memoryview)):
        return bytes(v)
    if isinstance(v, list):
        return [proj_val(x) for x in v]
    if isinstance(v, dict):
        return {k: proj_val(x) for k, x in v.items()}
    if callable(v):
        return {"$function": True}
    return {"$otherType": type(v).__name__}


def proj_err(e: BaseException) -> dict[str, Any]:
    if isinstance(e, SQLiteDatabaseError):
        c = e.__cause__
        cause_proj: Any = None
        if c is not None:
            c_is_sqlite = isinstance(c, SQLiteDatabaseError)
            c_is_biz = isinstance(c, _BizError)
            cause_proj = {
                "isSqlite": c_is_sqlite,
                "name": c.name if (c_is_sqlite or c_is_biz) else None,
                "message": str(c) if (c_is_sqlite or c_is_biz) else None,
                "code": proj_val(getattr(c, "code", UNDEFINED)) if c_is_sqlite else None,
                "stage": proj_val(getattr(c, "stage", UNDEFINED)) if c_is_sqlite else None,
                "innerCauseUndef": getattr(c, "__cause__", None) is None,
            }
        return {
            "kind": "sqlite-error",
            "name": getattr(e, "name", type(e).__name__),
            "message": str(e),
            "ownKeysNoName": [k for k in vars(e).keys() if k != "name"],
            "code": proj_val(getattr(e, "code", UNDEFINED)),
            "stage": proj_val(getattr(e, "stage", UNDEFINED)),
            "primaryCode": proj_val(getattr(e, "primaryCode", UNDEFINED)),
            "rollbackCode": proj_val(getattr(e, "rollbackCode", UNDEFINED)),
            "hasPrimaryOwn": "primaryCode" in vars(e),
            "hasRollbackOwn": "rollbackCode" in vars(e),
            "cause": cause_proj,
        }
    if isinstance(e, _BizError):
        return {
            "kind": "business-error",
            "name": "Error",
            "message": str(e),
            "bizTag": e.biz_tag,
            "ownKeysNoName": [k for k in vars(e).keys() if k != "name"],
            "isSqlite": False,
        }
    return {
        "kind": "native-error",
        "isSqlite": False,
        "isTypeError": isinstance(e, TypeError),
        "isErrorName": "TypeError" if isinstance(e, TypeError) else "Error",
    }


def _is_undef_marker_obj(v: Any) -> bool:
    return v is UNDEFINED or is_undefined(v)


def _make_attempt(dir_path: Path, secrets: list[str]) -> Callable[[Callable[[], Any]], dict[str, Any]]:
    def attempt(fn: Callable[[], Any]) -> dict[str, Any]:
        try:
            return {"ok": True, "value": proj_val(fn())}
        except BaseException as e:
            out: dict[str, Any] = {"ok": False, "err": proj_err(e)}
            if isinstance(e, SQLiteDatabaseError):
                needles = [dir_path.name, *secrets]
                needles = [n for n in needles if isinstance(n, str) and n]

                def tb_text(exc: BaseException) -> str:
                    return "".join(traceback.format_tb(exc.__traceback__))

                c = e.__cause__
                cause_txt = "" if c is None else f"{c}{tb_text(c)}"
                views = {
                    "str": str(e),
                    "message": str(e),
                    "stack": str(e) + tb_text(e),
                    "cause": cause_txt,
                }
                out["leaks"] = [k for k, txt in views.items() if any(n in txt for n in needles)]
            else:
                out["leaks"] = None
            return out

    return attempt


class _Trk:
    def __init__(self) -> None:
        self.handles: list[Any] = []

    def track(self, h: Any) -> Any:
        self.handles.append(h)
        return h

    def close_all(self) -> None:
        for h in reversed(self.handles):
            try:
                h.close()
            except Exception:
                pass


def _open_db(path: str, options: Any, trk: _Trk) -> SQLiteDatabaseElement:
    db = SQLiteDatabaseElement(path) if _is_undef_marker_obj(options) else SQLiteDatabaseElement(path, options)
    trk.track(db)
    return db


def _open_raw(path: str, trk: _Trk) -> sqlite3.Connection:
    raw = sqlite3.connect(path, isolation_level=None)
    trk.track(raw)
    return raw


def _init_resource(db: SQLiteDatabaseElement) -> None:
    def work(tx: Any) -> None:
        tx.run("CREATE TABLE resource (id INTEGER PRIMARY KEY, version INTEGER NOT NULL, label TEXT UNIQUE)", [])
        tx.run("INSERT INTO resource VALUES (?, ?, ?)", [1, 0, "original"])

    db.transaction(work)


def _resource_snapshot(db: SQLiteDatabaseElement) -> dict[str, Any]:
    return {
        "version": [r["version"] for r in db.select("SELECT version FROM resource WHERE id=?", [1], 1)],
        "rows": [r["id"] for r in db.select("SELECT id FROM resource ORDER BY id", [], 10)],
    }


def _version_of(db: SQLiteDatabaseElement) -> Any:
    return db.select("SELECT version FROM resource WHERE id=1", [], 1)[0]["version"]


def _ret_undef(fn: Callable[[], Any]) -> Any:
    fn()
    return UNDEFINED


class _Env:
    """Per-run temp directory, handle tracker and `attempt` bound to path-leak checks."""

    def __init__(self, secrets: list[str] | None = None) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="dh-py-b05-case-"))
        # Keep basename shape similar to TS `dh-b05-case-*` so leak needles match equivalent things;
        # the needle checked is this specific run's basename.
        self.trk = _Trk()
        self.attempt = _make_attempt(self.dir, secrets or [])
        self.secrets = secrets or []

    def path(self, rel: str) -> str:
        return str(self.dir / rel)

    def cleanup(self) -> None:
        import shutil
        self.trk.close_all()
        shutil.rmtree(self.dir, ignore_errors=False)
        # On Windows an unclosed sqlite handle makes rmtree raise above -> fail loudly (leak guard).

    def db_close_attempt(self, db: Any) -> dict[str, Any]:
        return self.attempt(lambda: _ret_undef(lambda: db.close()))


# ------------------------------------------------------------------ statement probe helper


def _run_statement_probe(mode_path: str, sql: Any, params: Any, limit: Any) -> dict[str, Any]:
    env = _Env()
    try:
        db = _open_db(":memory:", UNDEFINED, env.trk)
        _init_resource(db)

        def run_one() -> Any:
            if mode_path == "select":
                return db.select(sql, params, limit)
            if mode_path == "tx.run":
                return db.transaction(lambda tx: tx.run(sql, params))
            if mode_path in ("tx.get", "get"):
                return db.transaction(lambda tx: tx.get(sql, params))
            raise ValueError(f"unknown modePath {mode_path}")

        result = env.attempt(run_one)
        after = env.attempt(lambda: {
            "snap": _resource_snapshot(db),
            "txChanges": db.transaction(lambda tx: tx.run("UPDATE resource SET label=label WHERE id=?", [1])["changes"]),
        })
        db.close()
        return {"result": result, "after": after}
    finally:
        env.cleanup()


# ------------------------------------------------------------------ regular runners


def _r_ctor_open(args: list[Any], ctx: Any) -> Any:
    path_spec, options = args[0], args[1]
    env = _Env()
    try:
        path = env.path(path_spec["$tmp"]) if isinstance(path_spec, dict) and "$tmp" in path_spec else path_spec

        def open_one() -> str:
            nonlocal_db = _open_db(path, options, env.trk)
            env_db.append(nonlocal_db)
            return "opened"

        env_db: list[Any] = []
        opened = env.attempt(open_one)
        if not opened["ok"]:
            return {"open": opened}
        db = env_db[0]
        probe = env.attempt(lambda: db.select("SELECT 1 AS v", [], 1))
        closed_once = env.attempt(lambda: _ret_undef(lambda: (db.close(), db.close())))
        after_close_select = env.attempt(lambda: db.select("SELECT 1", [], 1))
        after_close_tx = env.attempt(lambda: db.transaction(lambda tx: 1))
        after_close_close = env.db_close_attempt(db)
        return {
            "open": opened,
            "probe": probe,
            "closedOnce": closed_once,
            "afterCloseSelect": after_close_select,
            "afterCloseTx": after_close_tx,
            "afterCloseClose": after_close_close,
        }
    finally:
        env.cleanup()


def _r_open_special(args: list[Any], ctx: Any) -> Any:
    variant = args[0]
    env = _Env(["SECRET_PATH_TOKEN"])
    try:
        file = env.path("special.sqlite")
        if variant == "missing-dir":
            return env.attempt(lambda: _open_db(env.path("missing-subdir/secret.sqlite"), UNDEFINED, env.trk))
        if variant == "ro-missing":
            return env.attempt(lambda: _open_db(env.path("missing.sqlite"), {"readOnly": True}, env.trk))
        if variant == "garbage-file":
            Path(file).write_text("THIS IS NOT A SQLITE DATABASE FILE - SECRET_PATH_TOKEN 0123456789abcdef" * 8, encoding="utf-8")
            return env.attempt(lambda: _open_db(file, UNDEFINED, env.trk))
        seed = _open_db(file, UNDEFINED, env.trk)
        _init_resource(seed)
        if variant == "ro-existing":
            seed.close()
            ro = _open_db(file, {"readOnly": True}, env.trk)
            out = {
                "select": env.attempt(lambda: ro.select("SELECT version FROM resource WHERE id=1", [], 1)),
                "txUpdate": env.attempt(lambda: ro.transaction(lambda tx: tx.run("UPDATE resource SET version=99 WHERE id=1", []))),
                "txBeginOnly": env.attempt(lambda: ro.transaction(lambda tx: tx.get("SELECT version FROM resource WHERE id=1", []))),
                "selectUpdate": env.attempt(lambda: ro.select("UPDATE resource SET version=99 WHERE id=1 RETURNING version", [], 1)),
                "snap": env.attempt(lambda: _resource_snapshot(ro)),
            }
            ro.close()
            return out
        if variant == "nul-path":
            return env.attempt(lambda: _open_db("nonexistent\0name.sqlite", UNDEFINED, env.trk))
        raise ValueError(f"unknown open-special variant {variant}")
    finally:
        env.cleanup()


def _r_scalar(args: list[Any], ctx: Any) -> Any:
    (val,) = args
    env = _Env()
    try:
        db = _open_db(":memory:", UNDEFINED, env.trk)
        q_val_type = env.attempt(lambda: db.select("SELECT ? AS v, typeof(?) AS t", [val, val], 2))
        q_type_only = env.attempt(lambda: db.select("SELECT typeof(?) AS t", [val], 2))

        def untyped_work() -> dict[str, Any]:
            db.transaction(lambda tx: tx.run("CREATE TABLE untyped (x)", []))
            run_res = db.transaction(lambda tx: tx.run("INSERT INTO untyped VALUES (?)", [val]))
            rows = db.select("SELECT x, typeof(x) AS t FROM untyped", [], 2)
            by_param = db.select("SELECT x FROM untyped WHERE x = ?", [val], 2)
            return {"runRes": run_res, "rows": rows, "byParamCount": len(by_param)}

        untyped = env.attempt(untyped_work)
        db.close()
        return {"qValType": q_val_type, "qTypeOnly": q_type_only, "untyped": untyped}
    finally:
        env.cleanup()


def _r_literal_select(args: list[Any], ctx: Any) -> Any:
    sql = args[0]
    params = args[1] if len(args) > 1 else []
    limit = args[2] if len(args) > 2 else 10
    env = _Env()
    try:
        db = _open_db(":memory:", UNDEFINED, env.trk)
        result = env.attempt(lambda: db.select(sql, params, limit))
        tx_get = env.attempt(lambda: db.transaction(lambda tx: tx.get(sql, params)))
        db.close()
        return {"result": result, "txGet": tx_get}
    finally:
        env.cleanup()


def _r_select_limit(args: list[Any], ctx: Any) -> Any:
    return _run_statement_probe("select", "SELECT id FROM resource ORDER BY id", [], args[0])


def _r_statement_guard(args: list[Any], ctx: Any) -> Any:
    mode_path, sql, params = args[0], args[1], args[2]
    limit = args[3] if len(args) > 3 else 5
    return _run_statement_probe(mode_path, sql, params, limit)


def _r_authorizer(args: list[Any], ctx: Any) -> Any:
    mode_path, sql = args[0], args[1]
    return _run_statement_probe(mode_path, sql, [], 10)


def _r_param_read_once(args: list[Any], ctx: Any) -> Any:
    env = _Env()
    try:
        db = _open_db(":memory:", UNDEFINED, env.trk)
        reads = [0]

        class Changing:
            def __iter__(self):
                reads[0] += 1
                yield "first" if reads[0] == 1 else "a\0b"

        result = env.attempt(lambda: db.select("SELECT ? AS v", Changing(), 1))
        db.close()
        return {"result": result, "reads": reads[0]}
    finally:
        env.cleanup()


def _r_fk_default(args: list[Any], ctx: Any) -> Any:
    env = _Env()
    try:
        db = _open_db(":memory:", UNDEFINED, env.trk)

        def create() -> str:
            def work(tx: Any) -> None:
                tx.run("CREATE TABLE parent (id INTEGER PRIMARY KEY)", [])
                tx.run("CREATE TABLE child (pid INTEGER NOT NULL REFERENCES parent(id), v TEXT UNIQUE)", [])
            db.transaction(work)
            return "created"

        out = {
            "create": env.attempt(create),
            "insertParent": env.attempt(lambda: db.transaction(lambda tx: tx.run("INSERT INTO parent VALUES (?)", [1]))["changes"]),
            "validChild": env.attempt(lambda: db.transaction(lambda tx: tx.run("INSERT INTO child VALUES (?, ?)", [1, "a"]))["changes"]),
            "orphan": env.attempt(lambda: db.transaction(lambda tx: tx.run("INSERT INTO child VALUES (?, ?)", [999, "b"]))["changes"]),
            "uniqueDup": env.attempt(lambda: db.transaction(lambda tx: tx.run("INSERT INTO child VALUES (1, 'a')", []))["changes"]),
            "notNull": env.attempt(lambda: db.transaction(lambda tx: tx.run("INSERT INTO child (pid, v) VALUES (NULL, ?)", ["c"]))["changes"]),
            "pragmaFk": env.attempt(lambda: db.select("PRAGMA foreign_keys", [], 1)),
        }
        db.close()
        return out
    finally:
        env.cleanup()


def _r_tx_value_returns(args: list[Any], ctx: Any) -> Any:
    (val,) = args
    env = _Env()
    try:
        db = _open_db(":memory:", UNDEFINED, env.trk)
        result = env.attempt(lambda: db.transaction(lambda tx: val))
        db.close()
        return result
    finally:
        env.cleanup()


def _r_tx_run_get_shapes(args: list[Any], ctx: Any) -> Any:
    env = _Env()
    try:
        db = _open_db(":memory:", UNDEFINED, env.trk)

        def seq_work() -> Any:
            def body(tx: Any) -> list[dict[str, Any]]:
                steps = [
                    ("create", tx.run("CREATE TABLE t (id INTEGER PRIMARY KEY, v INTEGER)", [])),
                    ("ins1", tx.run("INSERT INTO t (v) VALUES (?)", [10])),
                    ("create2AfterInsert", tx.run("CREATE TABLE t2 (id INTEGER)", [])),
                    ("insMany", tx.run("INSERT INTO t (v) VALUES (?), (?), (?)", [20, 30, 40])),
                    ("updNone", tx.run("UPDATE t SET v=? WHERE id=?", [99, 999])),
                    ("updAll", tx.run("UPDATE t SET v=v+1 WHERE v >= ?", [10])),
                    ("insertIgnore", tx.run("INSERT OR IGNORE INTO t (id, v) VALUES (?, ?)", [1, 777])),
                    ("runReturning", tx.run("INSERT INTO t (v) VALUES (?) RETURNING id", [50])),
                    ("runSelect", tx.run("SELECT * FROM t", [])),
                    ("getOne", tx.get("SELECT v FROM t WHERE id=?", [1])),
                    ("getMissing", tx.get("SELECT v FROM t WHERE id=?", [999])),
                    ("getFirstOfMany", tx.get("SELECT id FROM t ORDER BY id", [])),
                ]
                return [{"k": k, "r": proj_val(r)} for k, r in steps]
            return db.transaction(body)

        seq = env.attempt(seq_work)
        tx_get_null_row = env.attempt(lambda: db.transaction(lambda tx: tx.get("SELECT NULL AS a, 1 AS b WHERE 0", [])))
        db.close()
        return {"seq": seq, "txGetNullRow": tx_get_null_row}
    finally:
        env.cleanup()


def _r_tx_active_stale(args: list[Any], ctx: Any) -> Any:
    env = _Env()
    try:
        db = _open_db(":memory:", UNDEFINED, env.trk)
        _init_resource(db)
        inside: list[bool] = []
        stale = db.transaction(lambda tx: (inside.append(tx.active), tx)[1])
        after_commit_active = stale.active
        stale_run_after_commit = env.attempt(lambda: stale.run("UPDATE resource SET version=99 WHERE id=1", []))
        stale_get_after_commit = env.attempt(lambda: stale.get("SELECT 1 AS v", []))

        orig2 = _BizError("identity rollback", "RB2")
        box: dict[str, Any] = {"stale2": None}
        same2 = False
        rb_err_proj = None
        try:
            def body2(tx: Any) -> Any:
                box["stale2"] = tx
                tx.run("UPDATE resource SET version=7 WHERE id=1", [])
                raise orig2
            db.transaction(body2)
        except BaseException as e:
            same2 = e is orig2
            rb_err_proj = proj_err(e)
        stale2 = box["stale2"]
        stale2_active_after_rollback = stale2.active
        stale2_run_after_rollback = env.attempt(lambda: stale2.get("SELECT version FROM resource WHERE id=1", []))
        after_rollback_version = db.select("SELECT version FROM resource WHERE id=?", [1], 1)[0]["version"]

        db.close()
        stale_active_after_close = stale.active
        stale_run_after_close = env.attempt(lambda: stale.run("UPDATE resource SET version=1", []))
        return {
            "inside": inside,
            "afterCommitActive": after_commit_active,
            "staleRunAfterCommit": stale_run_after_commit,
            "staleGetAfterCommit": stale_get_after_commit,
            "rbSameIdentity": same2,
            "rbErrProj": rb_err_proj,
            "stale2ActiveAfterRollback": stale2_active_after_rollback,
            "stale2RunAfterRollback": stale2_run_after_rollback,
            "afterRollbackVersion": after_rollback_version,
            "staleActiveAfterClose": stale_active_after_close,
            "staleRunAfterClose": stale_run_after_close,
        }
    finally:
        env.cleanup()


def _r_tx_business_throw(args: list[Any], ctx: Any) -> Any:
    (kind,) = args
    env = _Env(["SECRET_BIZ_TOKEN"])
    try:
        db = _open_db(":memory:", UNDEFINED, env.trk)
        _init_resource(db)
        secret_msg = "business secret at SECRET_BIZ_TOKEN in UPDATE resource"
        box: dict[str, Any] = {"orig": None, "expectedInner": None}

        def work(tx: Any) -> Any:
            tx.run("UPDATE resource SET version=42 WHERE id=1", [])
            if kind == "plain-error":
                orig = _BizError(secret_msg, "PLAIN_BIZ")
                box["orig"] = orig
                raise orig
            if kind == "public-sqlite-error":
                orig = SQLiteDatabaseError("CONSTRAINT", "business-stage", {"primaryCode": "BUSY"})
                box["orig"] = orig
                raise orig
            inner = None
            try:
                tx.run("INSERT INTO resource VALUES (1, 1, 'other')", [])
            except BaseException as e:
                inner = e
            box["expectedInner"] = inner
            inner.code = "MUTATED_CODE"  # type: ignore[attr-defined]
            inner.stage = "MUTATED_STAGE"  # type: ignore[attr-defined]
            inner.message = "MUTATED_MESSAGE"
            raise inner

        caught = None
        did_throw = False
        returned = None
        try:
            returned = db.transaction(work)
        except BaseException as e:
            did_throw = True
            caught = e

        def raise_caught() -> Any:
            raise caught  # type: ignore[misc]

        outcome = env.attempt(raise_caught) if did_throw else {"ok": True, "value": proj_val(returned)}
        if kind == "mutated-sdk-error":
            same_identity = did_throw and caught is box["expectedInner"]
        else:
            same_identity = did_throw and caught is box["orig"]
        after = env.attempt(lambda: _resource_snapshot(db))
        usable_after = env.attempt(lambda: db.transaction(lambda tx: tx.run("UPDATE resource SET version=version+1 WHERE id=?", [1])["changes"]))
        db.close()
        return {"outcome": outcome, "sameIdentity": same_identity, "after": after, "usableAfter": usable_after}
    finally:
        env.cleanup()


def _r_tx_public_error_getter_passthrough(args: list[Any], ctx: Any) -> Any:
    env = _Env(["SECRET_PASSTHROUGH_SQL"])
    try:
        db = _open_db(":memory:", UNDEFINED, env.trk)
        _init_resource(db)
        own = SQLiteDatabaseError("SQL", "SECRET_PASSTHROUGH_SQL stage")

        class Hostile:
            def __iter__(self):
                raise own
                yield 1

        caught = None
        try:
            db.transaction(lambda tx: tx.run("UPDATE resource SET version=? WHERE id=1", Hostile()))
        except BaseException as e:
            caught = e
        db.close()
        return {"same": caught is own, "proj": proj_err(caught)}
    finally:
        env.cleanup()


class _ProxyTarget:
    pass


class _WrappedOriginError(Exception):
    """Identity-distinct wrapper around a caught error (JS `new Proxy(origin)` analogue for `raise`)."""

    __slots__ = ("target",)

    def __init__(self, target: Any) -> None:
        super().__init__(str(target))
        self.target = target


class _ThenThrower:
    def __init__(self, state: list[int]) -> None:
        self._state = state

    @property
    def then(self) -> Any:
        self._state[0] += 1
        raise RuntimeError("must not read then")


def _r_tx_async_rejections(args: list[Any], ctx: Any) -> Any:
    (variant,) = args
    env = _Env()
    try:
        db = _open_db(":memory:", UNDEFINED, env.trk)
        _init_resource(db)
        state = {"entered": 0, "thenRead": 0}
        then_read_box = [0]

        if variant == "not-function-null":
            work: Any = None
        elif variant == "not-function-num":
            work = 42
        elif variant == "not-function-obj":
            work = {}
        elif variant == "async-fn":
            async def work(tx: Any) -> int:
                state["entered"] += 1
                tx.run("UPDATE resource SET version=99 WHERE id=1", [])
                return 1
        elif variant == "promise-resolve":
            async def resolved() -> int:
                return 123

            def work(tx: Any) -> Any:
                tx.run("UPDATE resource SET version=3 WHERE id=1", [])
                return resolved()
        elif variant == "promise-reject":
            async def rejected() -> int:
                raise _BizError("rejected async", "PRJ")

            def work(tx: Any) -> Any:
                tx.run("UPDATE resource SET version=4 WHERE id=1", [])
                return rejected()
        elif variant == "then-getter-throws":
            def work(tx: Any) -> Any:
                tx.run("UPDATE resource SET version=5 WHERE id=1", [])
                return _ThenThrower(then_read_box)
        elif variant == "then-nonfn-prop":
            def work(tx: Any) -> Any:
                tx.run("UPDATE resource SET version=6 WHERE id=1", [])
                return {"then": 123}
        elif variant == "proxy-empty":
            def work(tx: Any) -> Any:
                tx.run("UPDATE resource SET version=8 WHERE id=1", [])
                target = _ProxyTarget()
                proxy = weakref.proxy(target)
                # Keep target alive in a closure list so proxy stays referable; SDK rejects before touch.
                proxies_keepalive.append(target)
                return proxy
        elif variant == "plain-object":
            def work(tx: Any) -> Any:
                tx.run("UPDATE resource SET version=7 WHERE id=1", [])
                return {"ok": True, "n": 7}
        elif variant == "array-return":
            def work(tx: Any) -> Any:
                tx.run("UPDATE resource SET version=9 WHERE id=1", [])
                return [1, "two", None]
        else:
            raise ValueError(f"unknown async variant {variant}")

        proxies_keepalive: list[Any] = []
        outcome = env.attempt(lambda: db.transaction(work))
        after = env.attempt(lambda: _resource_snapshot(db))
        db.close()
        return {
            "outcome": outcome,
            "entered": state["entered"],
            "thenRead": then_read_box[0],
            "after": after,
        }
    finally:
        env.cleanup()


def _js_bool(b: bool) -> str:
    return "true" if b else "false"


def _r_tx_reentrant_calls(args: list[Any], ctx: Any) -> Any:
    env = _Env()
    try:
        db = _open_db(":memory:", UNDEFINED, env.trk)
        _init_resource(db)
        recorded: list[str] = []

        def body(tx: Any) -> str:
            recorded.append("txActive:" + _js_bool(tx.active))
            r1 = env.attempt(lambda: db.select("SELECT 1", [], 1))
            r2 = env.attempt(lambda: db.transaction(lambda _tx: 0))
            r3 = env.db_close_attempt(db)
            for r in (r1, r2, r3):
                recorded.append("ALLOWED" if r["ok"] else f"{r['err'].get('code')}:{r['err'].get('stage')}")
            wr = tx.run("UPDATE resource SET version=version+1 WHERE id=?", [1])
            recorded.append(f"txRun:{wr['changes']}")
            recorded.append("txActiveEnd:" + _js_bool(tx.active))
            return "committed"

        tx_result = env.attempt(lambda: db.transaction(body))
        snap_after = env.attempt(lambda: _resource_snapshot(db))
        close_from_idle = env.db_close_attempt(db)
        db.close()
        return {"txResult": tx_result, "recorded": recorded, "snapAfter": snap_after, "closeFromIdle": close_from_idle}
    finally:
        env.cleanup()


class _HostileParams:
    def __init__(self, reenter: Callable[[], Any], recorded: list[str]) -> None:
        self._reenter = reenter
        self._recorded = recorded

    def __iter__(self):
        try:
            self._reenter()
            self._recorded.append("ALLOWED")
        except BaseException as error:
            if isinstance(error, SQLiteDatabaseError):
                self._recorded.append(f"{error.code}:{error.stage}")
            else:
                self._recorded.append("OTHER")
        yield 1


def _r_tx_reentrant_param_getter(args: list[Any], ctx: Any) -> Any:
    env = _Env()
    try:
        db = _open_db(":memory:", UNDEFINED, env.trk)
        _init_resource(db)
        recorded: list[str] = []

        def hostile(reenter: Callable[[], Any]) -> _HostileParams:
            return _HostileParams(reenter, recorded)

        def body(tx: Any) -> dict[str, Any]:
            g1 = tx.get("SELECT version FROM resource WHERE id=?", hostile(lambda: tx.run("UPDATE resource SET version=99 WHERE id=1", [])))
            r2 = tx.run("UPDATE resource SET version=1 WHERE id=?", hostile(lambda: tx.get("SELECT version FROM resource WHERE id=?", [1])))
            g3 = tx.get("SELECT version FROM resource WHERE id=?", hostile(lambda: db.select("SELECT 1", [], 1)))
            return {"g1": g1, "r2": r2, "g3": g3}

        tx_outcome = env.attempt(lambda: db.transaction(body))
        outer1 = env.attempt(lambda: db.select("SELECT id FROM resource WHERE id=?", hostile(lambda: db.transaction(lambda tx: tx.run("DELETE FROM resource", []))), 1))
        outer2 = env.attempt(lambda: db.select("SELECT id FROM resource WHERE id=?", hostile(lambda: db.select("SELECT 1", [], 1)), 1))
        outer3 = env.attempt(lambda: db.select("SELECT id FROM resource WHERE id=?", hostile(lambda: db.close()), 1))
        snap = env.attempt(lambda: _resource_snapshot(db))
        db.close()
        return {
            "txOutcome": tx_outcome,
            "recorded": recorded,
            "outerSelects": [outer1, outer2, outer3],
            "snap": snap,
        }
    finally:
        env.cleanup()


def _r_tx_implicit_rollback(args: list[Any], ctx: Any) -> Any:
    env = _Env()
    try:
        db = _open_db(":memory:", UNDEFINED, env.trk)
        _init_resource(db)
        inner_caught: list[Any] = []
        stale_box: list[Any] = []

        def body(tx: Any) -> str:
            stale_box.append(tx)
            tx.run("UPDATE resource SET version=1 WHERE id=1", [])
            try:
                tx.run("INSERT OR ROLLBACK INTO resource VALUES (1, 0, 'duplicate')", [])
                inner_caught.append("unexpected-success")
            except BaseException as e:
                inner_caught.append({
                    "code": getattr(e, "code", None),
                    "stage": getattr(e, "stage", None),
                    "message": str(e) if isinstance(e, SQLiteDatabaseError) else None,
                    "isSqlite": isinstance(e, SQLiteDatabaseError),
                })
            active_after = tx.active
            stale_run = env.attempt(lambda: tx.run("UPDATE resource SET version=99 WHERE id=1", []))
            inner_caught.append({"activeAfter": active_after, "staleRun": stale_run})
            return "callback-returned-normally"

        tx_outcome = env.attempt(lambda: db.transaction(body))
        snap = env.attempt(lambda: _resource_snapshot(db))
        still_usable = env.attempt(lambda: db.transaction(lambda tx: tx.run("UPDATE resource SET version=11 WHERE id=1", [])["changes"]))
        snap_after2 = env.attempt(lambda: _resource_snapshot(db))
        db.close()
        return {
            "txOutcome": tx_outcome,
            "innerCaught": inner_caught,
            "staleActiveAtEnd": stale_box[0].active if stale_box else None,
            "snap": snap,
            "stillUsable": still_usable,
            "snapAfter2": snap_after2,
        }
    finally:
        env.cleanup()


def _r_tx_implicit_rollback_uncaught(args: list[Any], ctx: Any) -> Any:
    env = _Env()
    try:
        db = _open_db(":memory:", UNDEFINED, env.trk)
        _init_resource(db)

        def fail_uncaught(tx: Any) -> str:
            tx.run("UPDATE resource SET version=1 WHERE id=1", [])
            tx.run("INSERT OR ROLLBACK INTO resource VALUES (1, 0, 'duplicate')", [])
            return "unreachable"

        tx_outcome = env.attempt(lambda: db.transaction(fail_uncaught))
        captured = []

        def body2(tx: Any) -> str:
            tx.run("UPDATE resource SET version=1 WHERE id=1", [])
            try:
                tx.run("INSERT OR ROLLBACK INTO resource VALUES (1, 0, 'duplicate')", [])
            except BaseException as e:
                captured.append(e)
                raise
            return "unreachable"

        caught = None
        try:
            db.transaction(body2)
        except BaseException as e:
            caught = e
        snap = env.attempt(lambda: _resource_snapshot(db))
        db.close()
        return {
            "txOutcome": tx_outcome,
            "sameObject": bool(captured) and caught is captured[0],
            "err": proj_err(caught),  # type: ignore[arg-type]
            "snap": snap,
        }
    finally:
        env.cleanup()


def _r_locks_cas(args: list[Any], ctx: Any) -> Any:
    env = _Env()
    try:
        file = env.path("cas.sqlite")
        first = _open_db(file, {"busyTimeoutMs": 0}, env.trk)
        second = _open_db(file, {"busyTimeoutMs": 0}, env.trk)
        _init_resource(first)
        sql = "UPDATE resource SET version=version+1 WHERE id=? AND version=?"
        inner_busy: list[Any] = []

        def first_work(tx: Any) -> int:
            r = tx.run(sql, [1, 0])
            inner_busy.append(env.attempt(lambda: second.transaction(lambda other: other.run(sql, [1, 0]))))
            inner_busy.append(env.attempt(lambda: second.select("SELECT version FROM resource WHERE id=1", [], 1)))
            return r["changes"]

        first_changes = first.transaction(first_work)
        second_changes = second.transaction(lambda tx: tx.run(sql, [1, 0])["changes"])
        v_second = _version_of(second)
        first.close()
        second.close()
        reopened = _open_db(file, {"busyTimeoutMs": 20}, env.trk)
        v_reopened = _version_of(reopened)
        reopened.close()
        return {
            "firstChanges": first_changes,
            "innerBusy": inner_busy,
            "secondChanges": second_changes,
            "vSecond": v_second,
            "vReopened": v_reopened,
        }
    finally:
        env.cleanup()


def _r_locks_commit_busy_reader(args: list[Any], ctx: Any) -> Any:
    env = _Env()
    try:
        file = env.path("commit.sqlite")
        db = _open_db(file, {"busyTimeoutMs": 0}, env.trk)
        _init_resource(db)
        reader = _open_raw(file, env.trk)
        reader.execute("BEGIN")
        cur = reader.execute("SELECT version FROM resource")
        cur.fetchall()
        cur.close()
        blocked = env.attempt(lambda: db.transaction(lambda tx: tx.run("UPDATE resource SET version=1 WHERE id=1", [])))
        version_while_blocked = _version_of(db)
        can_select = env.attempt(lambda: db.select("SELECT version FROM resource WHERE id=1", [], 1))
        reader.execute("ROLLBACK")
        reader.close()
        after_release = env.attempt(lambda: db.transaction(lambda tx: tx.run("UPDATE resource SET version=1 WHERE id=1", [])["changes"]))
        version_after = _version_of(db)
        db.close()
        return {
            "blocked": blocked,
            "versionWhileBlocked": version_while_blocked,
            "canSelectAfterSelfRollback": can_select,
            "afterReaderRelease": after_release,
            "versionAfter": version_after,
        }
    finally:
        env.cleanup()


def _r_locks_begin_busy_timeout(args: list[Any], ctx: Any) -> Any:
    (busy_timeout_ms,) = args
    env = _Env()
    try:
        file = env.path("bt.sqlite")
        holder = _open_db(file, UNDEFINED, env.trk)
        _init_resource(holder)
        waiter = _open_db(file, {"busyTimeoutMs": busy_timeout_ms}, env.trk)
        wait_result = []

        def hold_body(tx: Any) -> str:
            tx.run("UPDATE resource SET version=1 WHERE id=1", [])
            wait_result.append(env.attempt(lambda: waiter.transaction(lambda tx2: tx2.run("UPDATE resource SET version=2 WHERE id=1", []))))
            return "held"

        holder_out = holder.transaction(hold_body)
        after_holder = env.attempt(lambda: waiter.transaction(lambda tx2: tx2.run("UPDATE resource SET version=2 WHERE id=1", [])["changes"]))
        v = _version_of(waiter)
        holder.close()
        waiter.close()
        return {"holderOut": holder_out, "waitResult": wait_result[0], "afterHolderCommit": after_holder, "v": v}
    finally:
        env.cleanup()


# ------------------------------------------------------------------ durable runner


def _read_file_pragmas(raw: sqlite3.Connection) -> dict[str, Any]:
    app_row = raw.execute("PRAGMA application_id").fetchone()
    jm_row = raw.execute("PRAGMA journal_mode").fetchone()
    return {"applicationId": app_row[0], "journalMode": jm_row[0]}


def _r_durable_lifecycle(args: list[Any], ctx: Any) -> Any:
    (variant,) = args
    env = _Env()
    try:
        file = env.path("durable.sqlite")
        out: dict[str, Any] = {}
        attempt = env.attempt

        if variant == "create-and-reopen-file":
            db1 = _open_db(file, dc.durable_connection_options("create-new", 50), env.trk)
            raw_check = _open_raw(file, env.trk)
            out["pragmas1"] = _read_file_pragmas(raw_check)
            raw_check.close()

            def geom_tx(tx: Any) -> str:
                tx.run("CREATE TABLE t (v INTEGER)", [])
                tx.run("INSERT INTO t VALUES (1)", [])
                g = dc.durable_sqlite_geometry(db1)
                return "promise" if inspect.isawaitable(g) else "non-promise"

            out["geometryInTx"] = attempt(lambda: db1.transaction(geom_tx))
            out["geometryValues"] = attempt(lambda: _geom_summary(db1))
            out["lengthOutside"] = attempt(lambda: dc.durable_sqlite_length(db1))
            out["lengthInside"] = attempt(lambda: db1.transaction(lambda tx: dc.durable_sqlite_length(db1)))
            out["busyInside"] = attempt(lambda: db1.transaction(lambda tx: dc.set_durable_busy_timeout(db1, 40)))
            out["geometryOutside"] = attempt(lambda: dc.durable_sqlite_geometry(db1))
            out["setBusy"] = attempt(lambda: _set_busy_msg(db1, 123))
            out["dupRegister"] = attempt(lambda: dc.register_durable_connection(db1, {
                "length": lambda: 1,
                "busy": lambda ms: None,
                "geometry": lambda: {"pageSize": 1, "pageCount": 1},
            }))
            db1.close()
            out["lengthAfterClose"] = attempt(lambda: dc.durable_sqlite_length(db1))
            out["geometryAfterClose"] = attempt(lambda: dc.durable_sqlite_geometry(db1))
            out["busyAfterClose"] = attempt(lambda: _set_busy_msg(db1, 10, ok_text="ok"))
            out["normalOpenOnDurable"] = attempt(lambda: _open_db(file, UNDEFINED, env.trk))
            out["normalRoOpenOnDurable"] = attempt(lambda: _open_db(file, {"readOnly": True}, env.trk))
            db2 = _open_db(file, dc.durable_connection_options("open-known", 30), env.trk)
            out["reopenedSelect"] = attempt(lambda: db2.select("SELECT v FROM t", [], 5))
            db2.close()
            return out

        if variant == "memory-create":
            db = _open_db(":memory:", dc.durable_connection_options("create-new", 10), env.trk)
            g = db.transaction(lambda tx: dc.durable_sqlite_geometry(db))
            out["ok"] = {"pageSizePositive": g["pageSize"] > 0, "pageCountNonNegative": g["pageCount"] >= 0}
            out["journalViaRaw"] = attempt(lambda: db.select("PRAGMA journal_mode", [], 1))
            db.close()
            return out

        if variant == "open-known-wrong-app-id":
            plain = _open_db(file, UNDEFINED, env.trk)
            plain.transaction(lambda tx: tx.run("CREATE TABLE t (x INTEGER)", []))
            plain.close()
            out["openKnown"] = attempt(lambda: _open_db(file, dc.durable_connection_options("open-known", 10), env.trk))
            out["openKnownMemory"] = attempt(lambda: _open_db(":memory:", dc.durable_connection_options("open-known", 10), env.trk))
            return out

        if variant == "create-new-nonempty":
            plain = _open_db(file, UNDEFINED, env.trk)
            plain.transaction(lambda tx: tx.run("CREATE TABLE t (x INTEGER)", []))
            plain.close()
            out["createNewOnTable"] = attempt(lambda: _open_db(file, dc.durable_connection_options("create-new", 10), env.trk))
            raw = _open_raw(file, env.trk)
            raw.execute("DROP TABLE t").close()
            raw.execute(f"PRAGMA application_id={_DURABLE_APP_ID - 1}").close()
            raw.close()
            out["createNewOnNonZeroAppId"] = attempt(lambda: _open_db(file, dc.durable_connection_options("create-new", 10), env.trk))
            raw2 = _open_raw(file, env.trk)

            def raw_exec_create() -> str:
                c = raw2.execute("CREATE TABLE ok (a INTEGER)")
                c.close()
                return "ok"

            out["rawReopenAfterFailures"] = attempt(raw_exec_create)
            raw2.close()
            return out

        if variant == "open-known-non-wal-journal":
            raw = _open_raw(file, env.trk)
            raw.execute(f"PRAGMA application_id={_DURABLE_APP_ID}").close()
            raw.execute("CREATE TABLE t (a INTEGER)").close()
            raw.execute("PRAGMA journal_mode=DELETE").fetchall()
            raw.close()
            out["openKnownNonWal"] = attempt(lambda: _open_db(file, dc.durable_connection_options("open-known", 10), env.trk))
            out["normalOpen"] = attempt(lambda: _open_db(file, UNDEFINED, env.trk))
            return out

        if variant == "normal-app-id-neighbor":
            for app_id in (12345, _DURABLE_APP_ID - 1, _DURABLE_APP_ID + 1):
                f = env.path(f"app-{app_id}.sqlite")
                raw = _open_raw(f, env.trk)
                raw.execute(f"PRAGMA application_id={app_id}").close()
                raw.close()
                db = _open_db(f, UNDEFINED, env.trk)
                out[f"id_{app_id}"] = attempt(lambda d=db: d.select("SELECT 1 AS v", [], 1))
                db.close()
            return out

        if variant == "one-time-options":
            opts = dc.durable_connection_options("create-new", 15)
            # Python frozen mapping is immutable (assigning raises TypeError).
            frozen_ok = True
            try:
                opts["busyTimeoutMs"] = 99
                frozen_ok = False
            except TypeError:
                pass
            db1 = _open_db(":memory:", opts, env.trk)
            db2 = _open_db(":memory:", opts, env.trk)
            out["frozen"] = frozen_ok
            out["db1Length"] = attempt(lambda: dc.durable_sqlite_length(db1))
            out["db2Length"] = attempt(lambda: dc.durable_sqlite_length(db2))
            db1.close()
            db2.close()
            too_big = dc.durable_connection_options("create-new", 0x80000000)
            out["tooBigFirst"] = attempt(lambda: _open_db(":memory:", too_big, env.trk))
            out["tooBigSecondAfterConsume"] = attempt(lambda: _open_db(":memory:", too_big, env.trk))
            bad_path_opts = dc.durable_connection_options("create-new", 10)
            out["badPathConsume1"] = attempt(lambda: _open_db("", bad_path_opts, env.trk))

            def after_consume() -> Any:
                db = _open_db(":memory:", bad_path_opts, env.trk)
                try:
                    return dc.durable_sqlite_length(db)
                except BaseException as e:
                    return proj_err(e)  # type: ignore[arg-type]
                finally:
                    db.close()

            out["afterConsumeNoMarker"] = attempt(after_consume)
            return out

        if variant == "busy-timeout-bounds":
            entries = [
                ("0_number", 0),
                ("-1_number", -1),
                ("1.5_number", 1.5),
                ("NaN_number", float("nan")),
                ("2147483648_number", 0x80000000),
                ("10_string", "10"),
                ("null_object", None),
            ]
            for label, ms in entries:
                db = _open_db(":memory:", dc.durable_connection_options("create-new", 5), env.trk)
                out[f"ms_{label}"] = attempt(lambda d=db, m=ms: (dc.set_durable_busy_timeout(d, m), "set")[1])
                out[f"after_{label}"] = attempt(lambda d=db: d.select("SELECT 1 AS v", [], 1))
                db.close()
            out["durableMaxAllowed"] = attempt(lambda: _open_close_msg(env, ":memory:", dc.durable_connection_options("create-new", 0x7FFFFFFF), "opened-max"))
            out["durableOverMax"] = attempt(lambda: _open_db(":memory:", dc.durable_connection_options("create-new", 0x80000000), env.trk))
            return out

        if variant == "durable-options-clone-loses-marker":
            seed = _open_db(file, dc.durable_connection_options("create-new", 5), env.trk)
            seed.close()
            cloned_opts = dict(dc.durable_connection_options("open-known", 5))
            out["cloneOnDurableFile"] = attempt(lambda: _open_db(file, cloned_opts, env.trk))
            out["cloneOnMemory"] = attempt(lambda: _open_close_msg(env, ":memory:", cloned_opts, "opened"))
            return out

        raise ValueError(f"unknown durable variant {variant}")
    finally:
        env.cleanup()


def _geom_summary(db: SQLiteDatabaseElement) -> dict[str, Any]:
    def body(tx: Any) -> dict[str, Any]:
        g = dc.durable_sqlite_geometry(db)
        return {
            "keys": sorted(g.keys()),
            "pageSizePositive": isinstance(g["pageSize"], int) and g["pageSize"] > 0,
            "pageCountPositive": isinstance(g["pageCount"], int) and g["pageCount"] >= 1,
        }
    return db.transaction(body)


def _set_busy_msg(db: Any, ms: int, ok_text: str = "busy-set") -> str:
    dc.set_durable_busy_timeout(db, ms)
    return ok_text


def _open_close_msg(env: _Env, path: str, options: Any, msg: str) -> str:
    db = _open_db(path, options, env.trk)
    db.close()
    return msg


# ------------------------------------------------------------------ fault injection runners


def _make_driver_error(sqlite_code: int, secrets_msg: str) -> sqlite3.OperationalError:
    err = sqlite3.OperationalError(secrets_msg)
    err.sqlite_errorcode = sqlite_code
    return err


class _FaultyConnProxy:
    """Test-only wrapper around real sqlite3.Connection for control-boundary fault injection."""

    def __init__(self, real: Any, runner: Callable[..., Any] | None) -> None:
        self._real = real
        self._runner = runner

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)

    @property
    def in_transaction(self) -> bool:
        return self._real.in_transaction

    def execute(self, sql: str, *args: Any, **kwargs: Any) -> Any:
        if self._runner is not None:
            return self._runner(self._real, sql, *args, **kwargs)
        return self._real.execute(sql, *args, **kwargs)


def _run_fault(fn: Callable[[_Env], Any]) -> Any:
    env = _Env(["SECRET_"])
    try:
        return fn(env)
    finally:
        env.cleanup()


def _r_fault_classify(args: list[Any], ctx: Any) -> Any:
    (fields,) = args
    fields = fields or {}

    def body(env: _Env) -> dict[str, Any]:
        secrets_msg = f"driver failed at {env.path('SECRET_SENTINEL_PATH')} for SECRET_SQL_B05 (SECRET_TOKEN_B05)"
        file = env.path("fault.sqlite")
        db = _open_db(file, UNDEFINED, env.trk)
        _init_resource(db)
        raw_fields = {
            "sqliteCode": fields.get("sqliteCode"),
            "sqliteExtendedCode": fields.get("sqliteExtendedCode"),
            "errcode": fields.get("errcode"),
        }
        num = next((v for v in (raw_fields["sqliteCode"], raw_fields["sqliteExtendedCode"], raw_fields["errcode"]) if v is not None), -1)

        def runner(real: Any, sql: str, *a: Any, **kw: Any) -> Any:
            if sql == "BEGIN IMMEDIATE":
                raise _make_driver_error(int(num), secrets_msg)
            return real.execute(sql, *a, **kw)

        db._conn = _FaultyConnProxy(db._conn, runner)
        outcome = env.attempt(lambda: db.transaction(lambda tx: tx.run("UPDATE resource SET version=1 WHERE id=1", [])))
        db._conn._runner = None
        usable = env.attempt(lambda: db.transaction(lambda tx: tx.run("UPDATE resource SET version=1 WHERE id=1", [])["changes"]))
        v = _version_of(db)
        db.close()
        return {"outcome": outcome, "usable": usable, "v": v}

    return _run_fault(body)


def _r_fault_commit_unknown(args: list[Any], ctx: Any) -> Any:
    public_error_mode = bool(args[0])

    def body(env: _Env) -> dict[str, Any]:
        secrets_msg = f"driver failed at {env.path('SECRET_SENTINEL_PATH')} for SECRET_SQL_B05 (SECRET_TOKEN_B05)"
        file = env.path("fault.sqlite")
        db = _open_db(file, UNDEFINED, env.trk)
        _init_resource(db)
        counters = {"commit": 0}
        stale_box: list[Any] = []

        def runner(real: Any, sql: str, *a: Any, **kw: Any) -> Any:
            if sql == "COMMIT":
                counters["commit"] += 1
                cur = real.execute(sql)
                try:
                    cur.fetchall()
                finally:
                    cur.close()
                if public_error_mode:
                    nested_cause = _make_driver_error(5, secrets_msg)
                    raise SQLiteDatabaseError("SQL", f"SECRET_COMMIT {env.path('SECRET_SENTINEL_PATH')}", {}, {"cause": nested_cause})
                raise _make_driver_error(10, secrets_msg)
            return real.execute(sql, *a, **kw)

        db._conn = _FaultyConnProxy(db._conn, runner)

        def work(tx: Any) -> Any:
            stale_box.append(tx)
            return tx.run("UPDATE resource SET version=version+1 WHERE id=1", [])["changes"]

        outcome = env.attempt(lambda: db.transaction(work))
        db._conn._runner = None
        after_select = env.attempt(lambda: db.select("SELECT 1", [], 1))
        after_tx = env.attempt(lambda: db.transaction(lambda tx: 0))
        stale = stale_box[0] if stale_box else None
        stale_active = stale.active if stale is not None else None
        stale_run = env.attempt(lambda: stale.run("UPDATE resource SET version=99 WHERE id=1", [])) if stale is not None else None
        stale_get = env.attempt(lambda: stale.get("SELECT 1", [])) if stale is not None else None
        close1 = env.db_close_attempt(db)
        close2 = env.db_close_attempt(db)
        raw = _open_raw(file, env.trk)
        cur = raw.execute("SELECT version FROM resource WHERE id=1")
        disk_version = cur.fetchone()[0]
        cur.close()
        raw.close()
        return {
            "commitCalls": counters["commit"],
            "outcome": outcome,
            "afterSelect": after_select,
            "afterTx": after_tx,
            "staleActive": stale_active,
            "staleRun": stale_run,
            "staleGet": stale_get,
            "close1": close1,
            "close2": close2,
            "diskVersion": disk_version,
        }

    return _run_fault(body)


def _r_fault_rollback_failed(args: list[Any], ctx: Any) -> Any:
    (scenario,) = args

    def body(env: _Env) -> dict[str, Any]:
        sent_path = env.path("SECRET_SENTINEL_PATH")
        secrets_msg = f"driver failed at {sent_path} for SECRET_SQL_B05 (SECRET_TOKEN_B05)"
        file = env.path("fault.sqlite")
        db = _open_db(file, UNDEFINED, env.trk)
        _init_resource(db)
        counters = {"rollback": 0}
        stale_box: list[Any] = []
        rb_code = 0x106 if scenario == "sdk-constraint-locked" else 5

        def runner(real: Any, sql: str, *a: Any, **kw: Any) -> Any:
            if sql == "ROLLBACK":
                counters["rollback"] += 1
                raise _make_driver_error(rb_code, secrets_msg)
            return real.execute(sql, *a, **kw)

        db._conn = _FaultyConnProxy(db._conn, runner)

        def work(tx: Any) -> Any:
            stale_box.append(tx)
            if scenario == "biz":
                tx.run("UPDATE resource SET version=1 WHERE id=1", [])
                raise _BizError(f"business failure at {sent_path} for SECRET_SQL_B05 (SECRET_TOKEN_B05)", "RB_BIZ_SECRET")
            if scenario == "biz-sqlite-pub":
                raise SQLiteDatabaseError(
                    "BUSY", f"SECRET_STAGE {sent_path}", {"primaryCode": "IO"},
                    {"cause": _BizError("nested secret", "NC")},
                )
            tx.run("INSERT INTO resource VALUES (1, 0, 'duplicate')", [])
            return "unreachable"

        outcome = env.attempt(lambda: db.transaction(work))
        db._conn._runner = None
        after_select = env.attempt(lambda: db.select("SELECT 1", [], 1))
        after_tx = env.attempt(lambda: db.transaction(lambda tx: 0))
        stale_active = stale_box[0].active
        stale_run = env.attempt(lambda: stale_box[0].run("UPDATE resource SET version=99 WHERE id=1", []))
        close1 = env.db_close_attempt(db)
        raw = _open_raw(file, env.trk)
        cur = raw.execute("SELECT version FROM resource WHERE id=1")
        disk_version = cur.fetchone()[0]
        cur.close()
        raw.close()
        return {
            "rollbackCalls": counters["rollback"],
            "outcome": outcome,
            "afterSelect": after_select,
            "afterTx": after_tx,
            "staleActive": stale_active,
            "staleRun": stale_run,
            "close1": close1,
            "diskVersion": disk_version,
        }

    return _run_fault(body)


def _r_fault_provenance(args: list[Any], ctx: Any) -> Any:
    (kind,) = args

    def body(env: _Env) -> dict[str, Any]:
        sent_path = env.path("SECRET_SENTINEL_PATH")
        secrets_msg = f"driver failed at {sent_path} for SECRET_SQL_B05 (SECRET_TOKEN_B05)"
        file = env.path("prov.sqlite")
        db = _open_db(file, UNDEFINED, env.trk)
        _init_resource(db)

        def runner(real: Any, sql: str, *a: Any, **kw: Any) -> Any:
            if sql == "ROLLBACK":
                raise _make_driver_error(5, secrets_msg)
            return real.execute(sql, *a, **kw)

        db._conn = _FaultyConnProxy(db._conn, runner)
        identity_box: list[Any] = [None]

        def work(tx: Any) -> Any:
            if kind == "public-ctor-stage":
                raise SQLiteDatabaseError("SQL", f"SECRET_STAGE {sent_path} SECRET_SQL_B05")
            if kind == "public-ctor-code":
                raise SQLiteDatabaseError(f"SECRET_CODE_SECRET_TOKEN_B05", f"SECRET_STAGE {sent_path}")
            if kind == "public-ctor-nested-cause":
                raise SQLiteDatabaseError("SQL", "looks harmless", {}, {"cause": _BizError("SECRET_NESTED SECRET_TOKEN_B05", "NEST")})
            if kind == "forged-proto":
                class Forged(SQLiteDatabaseError):
                    __slots__ = ("_extra",)

                    def __init__(self, msg: str) -> None:
                        Exception.__init__(self, msg)
                raise Forged(f"SECRET_FORGED {sent_path}")
            if kind == "proxy-sdk-origin":
                origin = None
                try:
                    tx.run("INSERT INTO resource VALUES (1, 0, 'duplicate')", [])
                except BaseException as e:
                    origin = e
                raise _WrappedOriginError(origin)
            if kind == "passthrough-in-work":
                own = SQLiteDatabaseError("SQL", f"SECRET_PASSTHROUGH SECRET_SQL_B05")

                class Hostile:
                    def __iter__(self):
                        raise own
                        yield 1

                same_in_run = False
                try:
                    tx.run("UPDATE resource SET version=? WHERE id=1", Hostile())
                except BaseException as e:
                    same_in_run = e is own
                identity_box[0] = same_in_run
                raise own
            if kind == "sdk-origin-mutated":
                origin = None
                try:
                    tx.run("INSERT INTO resource VALUES (1, 0, 'duplicate')", [])
                except BaseException as e:
                    origin = e
                origin.code = "SECRET_CODE_SECRET_TOKEN_B05"  # type: ignore[attr-defined]
                origin.stage = f"SECRET_STAGE {sent_path}"  # type: ignore[attr-defined]
                origin.message = "SECRET_MESSAGE SECRET_SQL_B05"
                origin.__cause__ = _BizError("SECRET_CAUSE_SECRET_TOKEN_B05", "MC")
                origin.primaryCode = "BUSINESS"  # type: ignore[attr-defined]
                raise origin
            raise ValueError(f"unknown provenance kind {kind}")

        outcome = env.attempt(lambda: db.transaction(lambda tx: work(tx)))
        db._conn._runner = None
        after_select = env.attempt(lambda: db.select("SELECT 1", [], 1))
        close1 = env.db_close_attempt(db)
        close2 = env.db_close_attempt(db)
        return {
            "identityNote": identity_box[0],
            "outcome": outcome,
            "afterSelect": after_select,
            "close1": close1,
            "close2": close2,
        }

    return _run_fault(body)


RUNNERS: dict[str, Callable[[list[Any], Any], Any]] = {
    "ctor-open": _r_ctor_open,
    "open-special": _r_open_special,
    "scalar": _r_scalar,
    "literal-select": _r_literal_select,
    "select-limit": _r_select_limit,
    "statement-guard": _r_statement_guard,
    "authorizer": _r_authorizer,
    "param-read-once": _r_param_read_once,
    "fk-default": _r_fk_default,
    "tx-value-returns": _r_tx_value_returns,
    "tx-run-get-shapes": _r_tx_run_get_shapes,
    "tx-active-stale": _r_tx_active_stale,
    "tx-business-throw": _r_tx_business_throw,
    "tx-public-error-passthrough-getter": _r_tx_public_error_getter_passthrough,
    "tx-async-rejections": _r_tx_async_rejections,
    "tx-reentrant-calls": _r_tx_reentrant_calls,
    "tx-reentrant-param-getter": _r_tx_reentrant_param_getter,
    "tx-implicit-rollback": _r_tx_implicit_rollback,
    "tx-implicit-rollback-uncaught": _r_tx_implicit_rollback_uncaught,
    "locks-cas": _r_locks_cas,
    "locks-commit-busy-reader": _r_locks_commit_busy_reader,
    "locks-begin-busy-timeout": _r_locks_begin_busy_timeout,
    "durable-lifecycle": _r_durable_lifecycle,
    "classify": _r_fault_classify,
    "commit-unknown": _r_fault_commit_unknown,
    "rollback-failed": _r_fault_rollback_failed,
    "provenance": _r_fault_provenance,
}


_CASE_KIND_PREFIXES: list[tuple[str, str]] = [
    ("ctor-open", "database/ctor/"),
    ("open-special", "database/open-special/"),
    ("scalar", "database/scalar/"),
    ("literal-select", "database/literal/"),
    ("select-limit", "database/select-limit/"),
    ("statement-guard", "database/guard/"),
    ("authorizer", "database/authz/"),
    ("param-read-once", "database/param-read-once"),
    ("fk-default", "database/fk-default"),
    ("tx-value-returns", "database/tx-return/"),
    ("tx-run-get-shapes", "database/tx-run-get-shapes"),
    ("tx-active-stale", "database/tx-active-stale"),
    ("tx-business-throw", "database/tx-biz/"),
    ("tx-public-error-passthrough-getter", "database/tx-public-error-getter-passthrough"),
    ("tx-async-rejections", "database/tx-async/"),
    ("tx-reentrant-calls", "database/tx-reentrant/calls"),
    ("tx-reentrant-param-getter", "database/tx-reentrant/param-getters"),
    ("tx-implicit-rollback", "database/tx-auto-rollback/caught-inside"),
    ("tx-implicit-rollback-uncaught", "database/tx-auto-rollback/uncaught-path"),
    ("locks-cas", "database/locks/cas-busy"),
    ("locks-commit-busy-reader", "database/locks/commit-busy-reader"),
    ("locks-begin-busy-timeout", "database/locks/begin-busy-timeout-25"),
    ("durable-lifecycle", "database/durable/"),
    ("classify", "database/fault/classify-"),
    ("commit-unknown", "database/fault/commit-unknown"),
    ("rollback-failed", "database/fault/rollback-failed-"),
    ("provenance", "database/fault/provenance-"),
]


def kind_for_case(case: str) -> str:
    """Map a recorded `case` name to its scenario runner; reject unknown or ambiguous names."""
    hits = [kind for kind, prefix in _CASE_KIND_PREFIXES if case.startswith(prefix)]
    if len(hits) != 1:
        raise KeyError(f"expected exactly one kind for {case!r}, got {hits}")
    return hits[0]
