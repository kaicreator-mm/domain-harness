"""B05 acceptance & robustness tests on real sqlite3 temporary databases (Issue #1963).

Covers L3 acceptance (空值/字节/大整数/写后抛错/异步回调/锁冲突/关闭后访问/回滚未留写入/双失败两种原因),
L2 §4 stop conditions (两进程抢占、崩溃重启回滚、无陈旧结果、句柄与注册表无泄漏), trusted provenance,
and typing assertions. All databases are `:memory:` or under `tmp_path`; subprocess tests use `tmp_path`.
"""
from __future__ import annotations

import gc
import math
import os
import sqlite3
import subprocess
import sys
import time
import typing
from pathlib import Path
from typing import Any, assert_type

import pytest

from domain_harness.base import UNDEFINED
from domain_harness.database import (
    SQLiteDatabaseElement,
    SQLiteDatabaseError,
    SQLiteErrorCode,
    SQLiteFailureOrigin,
    SQLiteNonThenable,
    SQLiteScalar,
    SQLiteTransaction,
)
from domain_harness.database import _durable as dc
from domain_harness.database import _errors as err_mod

DB_TESTS_DIR = Path(__file__).resolve().parent
SRC_DIR = DB_TESTS_DIR.parents[1] / "src"


def _err_of(fn, code: str | None = None, stage: str | None = None) -> SQLiteDatabaseError:
    with pytest.raises(SQLiteDatabaseError) as exc_info:
        fn()
    err = exc_info.value
    if code is not None:
        assert err.code == code, f"expected code {code}, got {err.code} ({err})"
    if stage is not None:
        assert err.stage == stage, f"expected stage {stage}, got {err.stage}"
    assert err.name == "SQLiteDatabaseError"
    assert str(err) == f"DH_STD_SQLITE_{err.code} ({err.stage})"
    assert err.message == str(err)
    assert type(err.code) is str and type(err.stage) is str
    return err


class _CursorSpy:
    def __init__(self, real: sqlite3.Cursor) -> None:
        self._real = real
        self.close_called = False

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)

    def close(self) -> None:
        self.close_called = True
        self._real.close()


class _CursorAuditConn:
    """Test-side proxy counting cursor creation and explicit `.close()` calls."""

    def __init__(self, real: Any) -> None:
        self._real = real
        self.spies: list[_CursorSpy] = []
        self.close_calls = 0

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)

    @property
    def in_transaction(self) -> bool:
        return self._real.in_transaction

    def execute(self, sql: str, *args: Any, **kwargs: Any) -> _CursorSpy:
        raw_cur = self._real.execute(sql, *args, **kwargs)
        spy = _CursorSpy(raw_cur)
        self.spies.append(spy)
        return spy

    def close(self) -> None:
        self.close_calls += 1
        self._real.close()


def test_scalar_null_bytes_bigint_and_fresh_rows(tmp_path: Path) -> None:
    file = tmp_path / "values.sqlite"
    db = SQLiteDatabaseElement(str(file))
    try:
        db.transaction(lambda tx: tx.run("CREATE TABLE t (k TEXT PRIMARY KEY, b BLOB, n INTEGER, r REAL, s TEXT)", []))

        def write(tx: SQLiteTransaction) -> None:
            assert tx.active is True
            r1 = tx.run("INSERT INTO t VALUES (?, ?, ?, ?, ?)", ["a", b"\x00\xff\x01", 42, -0.0, None])
            assert r1 == {"changes": 1}
            r2 = tx.run("INSERT INTO t VALUES (?, ?, ?, ?, ?)", ["maxsafe", b"", 9007199254740991, 1.5, "ok"])
            assert r2["changes"] == 1

        ret = db.transaction(write)
        assert ret is None

        rows = db.select("SELECT k, b, n, r, s, typeof(n) AS nt FROM t ORDER BY k", [], 10)
        assert len(rows) == 2
        assert rows[0] == {"k": "a", "b": b"\x00\xff\x01", "n": 42, "r": -0.0, "s": None, "nt": "integer"}
        assert type(rows[0]["b"]) is bytes
        assert rows[1]["n"] == 9007199254740991 and type(rows[1]["n"]) is int
        # -0.0 sign bit preserved on direct SELECT (SQLite table record format stores integral REAL 0.0;
        # TS reference literal/scalar cases already pin SELECT -0.0 sign bit):
        assert math.copysign(1.0, db.select("SELECT ? AS r", [-0.0], 1)[0]["r"]) < 0
        assert math.copysign(1.0, db.select("SELECT -0.0 AS r", [], 1)[0]["r"]) < 0

        # Mutating returned rows never aliases DB state or later result lists.
        rows[0]["b"] = b"mutated"
        rows.reverse()
        again = db.select("SELECT k, b, n, r, s, typeof(n) AS nt FROM t ORDER BY k", [], 10)
        assert again[0]["b"] == b"\x00\xff\x01" and again[0]["k"] == "a"

        # `tx.get` with zero rows returns undefined sentinel, never None; row with NULL returns dict.
        got_missing = db.transaction(lambda tx: tx.get("SELECT * FROM t WHERE k = ?", ["missing"]))
        assert got_missing is UNDEFINED
        got_null_s = db.transaction(lambda tx: tx.get("SELECT s FROM t WHERE k = ?", ["a"]))
        assert got_null_s == {"s": None}
    finally:
        db.close()


def test_duplicate_column_names_last_column_wins() -> None:
    """RV-B05-r3-2（#1986）：重名列的行里**后者覆盖前者**（与 JS 对象逐键赋值语义一致，README §3）。

    TS 驱动把每行按列序赋进一个普通对象，同名键后值覆盖前值且不报错；Python 端口必须保持
    同一覆盖行为（首个键的插入位置 + 最后一个键的值），不得抛错、丢弃或改序。
    """
    db = SQLiteDatabaseElement(":memory:")
    try:
        rows = db.select("SELECT 1 AS c, 'x' AS c", [], 10)
        assert rows == [{"c": "x"}], "duplicate column: later column value must overwrite the former"
        rows = db.select("SELECT 'first' AS v, 'second' AS v, 3 AS w", [], 10)
        assert rows == [{"v": "second", "w": 3}], "first occurrence position kept, last value wins"
        # 事务路径（tx.run / tx.get）共享同一行构造，覆盖行为一致。
        got = db.transaction(lambda tx: tx.get("SELECT 10 AS n, 20 AS n", []))
        assert got == {"n": 20}, "duplicate column in tx.get must also let the later column win"
    finally:
        db.close()


@pytest.mark.parametrize("label,sql,expect_ok", [
    ("max-safe", "SELECT 9007199254740991 AS v", True),
    ("two-p53", "SELECT 9007199254740992 AS v", False),
    ("int64max", "SELECT 9223372036854775807 AS v", False),
    ("int64min", "SELECT -9223372036854775808 AS v", False),
    ("real-two-p53", "SELECT 9223372036854775807.0 AS v", True),
])
def test_big_integer_boundaries_from_source(sql: str, expect_ok: bool, label: str) -> None:
    # standard-sqlite.ts:286-296 + driver RangeError -> providerError 'SQL'/'read'
    db = SQLiteDatabaseElement(":memory:")
    try:
        if expect_ok:
            rows = db.select(sql, [], 1)
            assert len(rows) == 1 and isinstance(rows[0]["v"], (int, float))
        else:
            err = _err_of(lambda: db.select(sql, [], 1), "SQL", "read")
            assert err.message == "DH_STD_SQLITE_SQL (read)" and not hasattr(err, "primaryCode")
        # Connection remains usable after row conversion failure (cursor closed, mode idle).
        assert db.select("SELECT 7 AS v", [], 1) == [{"v": 7}]
    finally:
        db.close()


def test_write_then_throw_rolls_back_and_rethrows_business_identity(tmp_path: Path) -> None:
    file = tmp_path / "biz.sqlite"
    db = SQLiteDatabaseElement(str(file))
    try:
        db.transaction(lambda tx: tx.run("CREATE TABLE t (id INTEGER PRIMARY KEY, v INTEGER)", []))
        db.transaction(lambda tx: tx.run("INSERT INTO t VALUES (1, 10)", []))
        original = ValueError("business rollback request with SECRET detail")
        original.__cause__ = KeyError("pre-existing business cause")
        original_cause = original.__cause__

        def work(tx: SQLiteTransaction) -> None:
            tx.run("UPDATE t SET v=999 WHERE id=1", [])
            tx.run("INSERT INTO t VALUES (2, 20)", [])
            raise original

        with pytest.raises(ValueError) as exc_info:
            db.transaction(work)
        assert exc_info.value is original
        assert original.__cause__ is original_cause  # business error's own cause chain untouched
        assert "version" not in vars(original)

        # Not a single uncommitted write survived, and connection stays usable:
        assert db.select("SELECT id, v FROM t ORDER BY id", [], 5) == [{"id": 1, "v": 10}]
    finally:
        db.close()

    # Independent disk read-back after close: no leftover writes on reopen.
    raw = sqlite3.connect(str(file))
    try:
        assert raw.execute("SELECT id, v FROM t ORDER BY id").fetchall() == [(1, 10)]
    finally:
        raw.close()


def test_async_callback_never_enters_and_coroutine_return_is_closed(tmp_path: Path) -> None:
    db = SQLiteDatabaseElement(":memory:")
    entered = []
    try:
        db.transaction(lambda tx: tx.run("CREATE TABLE t (v INTEGER)", []))
        db.transaction(lambda tx: tx.run("INSERT INTO t VALUES (0)", []))

        async def async_work(tx: SQLiteTransaction) -> int:
            entered.append("entered")
            tx.run("INSERT INTO t VALUES (99)", [])
            return 99

        _err_of(lambda: db.transaction(async_work), "ASYNC_TX", "callback")
        assert entered == []

        seen_coros = []

        async def pending_result() -> int:
            return 123

        def sync_returning_coro(tx: SQLiteTransaction) -> Any:
            tx.run("INSERT INTO t VALUES (5)", [])
            c = pending_result()
            seen_coros.append(c)
            return c

        _err_of(lambda: db.transaction(sync_returning_coro), "ASYNC_TX", "callback")
        assert len(seen_coros) == 1
        assert seen_coros[0].cr_frame is None  # coroutine explicitly closed by SDK (frame released)
        assert db.select("SELECT v FROM t ORDER BY v", [], 5) == [{"v": 0}]

        # Also callable non-function objects that are not functions and invalid parameters:
        for bad_work in (None, 123, "abc", {"x": 1}):
            _err_of(lambda: db.transaction(bad_work), "ASYNC_TX", "callback")  # type: ignore[arg-type]
    finally:
        db.close()
    gc.collect()


def test_close_failure_poisoned_then_recover_and_close_passthrough() -> None:
    # Manual expectation from standard-sqlite.ts:372-379:
    # close() -> try { db.close(); forget; state='closed' } catch (e) { state='poisoned'; throw providerError(e, 'close') }
    db = SQLiteDatabaseElement(":memory:")

    class CloseFailOnce:
        def __init__(self, real: Any) -> None:
            self._real = real
            self.calls = 0

        def __getattr__(self, name: str) -> Any:
            return getattr(self._real, name)

        @property
        def in_transaction(self) -> bool:
            return self._real.in_transaction

        def close(self) -> None:
            self.calls += 1
            if self.calls == 1:
                e = sqlite3.OperationalError("simulated close IO failure with SECRET detail")
                e.sqlite_errorcode = 10
                raise e
            self._real.close()

    proxy = CloseFailOnce(db._conn)
    db._conn = proxy

    e = _err_of(lambda: db.close(), "IO", "close")
    assert e.message == "DH_STD_SQLITE_IO (close)" and "SECRET" not in e.message
    assert proxy.calls == 1
    # Poisoned connection refuses operations as CLOSED/connection before close completes.
    _err_of(lambda: db.select("SELECT 1", [], 1), "CLOSED", "connection")
    _err_of(lambda: db.transaction(lambda tx: 1), "CLOSED", "connection")
    # Second close retries underlying close and succeeds (state -> closed), third close is no-op.
    assert db.close() is None
    assert proxy.calls == 2
    assert db.close() is None
    assert proxy.calls == 2

    # `providerError` passthrough branch on close when close raises SQLiteDatabaseError itself:
    db2 = SQLiteDatabaseElement(":memory:")
    custom = SQLiteDatabaseError("BUSY", "custom-close-stage")

    class CloseRaiseSDK:
        def __init__(self, real: Any) -> None:
            self._real = real

        def __getattr__(self, name: str) -> Any:
            return getattr(self._real, name)

        def close(self) -> None:
            raise custom

    real2 = db2._conn
    db2._conn = CloseRaiseSDK(real2)
    caught = None
    try:
        db2.close()
    except SQLiteDatabaseError as exc:
        caught = exc
    assert caught is custom and db2._state == "poisoned"
    db2._conn = real2
    db2.close()


def test_close_cursor_handles_explicitly_closed_on_all_paths(tmp_path: Path) -> None:
    db = SQLiteDatabaseElement(str(tmp_path / "handles.sqlite"))
    audit = _CursorAuditConn(db._conn)
    db._conn = audit
    try:
        db.transaction(lambda tx: tx.run("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT UNIQUE)", []))
        db.transaction(lambda tx: tx.run("INSERT INTO t VALUES (?, ?)", [1, "a"]))

        # Successful paths:
        for _ in range(5):
            db.select("SELECT id, v FROM t", [], 5)
            db.transaction(lambda tx: (tx.run("UPDATE t SET v=?", ["a"]), tx.get("SELECT v FROM t", [])))

        # Failure paths inside statement lifecycle:
        failure_calls = [
            lambda: db.select("SELECT id FROM t", [], 0),  # LIMIT (0 rows allowed, 1 exists)
            lambda: db.select("SELECT FROM WHERE", [], 5),  # syntax error
            lambda: db.select("PRAGMA user_version", [], 5),  # AUTH denial
            lambda: db.select("SELECT * FROM t", "not-a-list-of-bindings?", 5),  # extra bindings / spread
            lambda: db.select("SELECT 'a\0b'", [], 5),  # NUL in SQL literal
            lambda: db.select("SELECT ? AS v", ["a\0b"], 5),  # NUL in param
            lambda: db.transaction(lambda tx: tx.run("INSERT INTO t VALUES (1, 'a')", [])),  # CONSTRAINT
            lambda: db.transaction(lambda tx: tx.get("UPDATE t SET v='x' RETURNING id", [])),  # AUTH in tx.get
            lambda: db.select("-- comment only", [], 5),
        ]
        for fn in failure_calls:
            with pytest.raises(SQLiteDatabaseError):
                fn()

        assert len(audit.spies) >= 25, f"expected rich cursor exercise, got {len(audit.spies)}"
        unclosed = [i for i, s in enumerate(audit.spies) if not s.close_called]
        assert unclosed == [], f"{len(unclosed)} cursors never received explicit close()"
        # Underlying C cursors are actually closed too:
        for s in audit.spies:
            with pytest.raises(sqlite3.ProgrammingError):
                s.fetchone()
        assert db._conn.in_transaction is False
        db.close()
        assert audit.close_calls == 1
        with pytest.raises(sqlite3.ProgrammingError):
            db._conn.execute("SELECT 1")
    finally:
        db.close()


def test_rollback_failure_dual_codes_sanitized_cause_and_poisoned_durable_controls() -> None:
    # Real constraint failure + injected ROLLBACK failure on a durable connection:
    db = SQLiteDatabaseElement(":memory:", dc.durable_connection_options("create-new", 5))
    real_conn = db._conn
    stale_box: list[Any] = []

    class RollbackFailConn:
        def __init__(self, real: Any) -> None:
            self._real = real

        def __getattr__(self, name: str) -> Any:
            return getattr(self._real, name)

        @property
        def in_transaction(self) -> bool:
            return self._real.in_transaction

        def execute(self, sql: str, *args: Any, **kwargs: Any) -> Any:
            if sql == "ROLLBACK":
                err = sqlite3.OperationalError("injected rollback failure SECRET_TOKEN")
                err.sqlite_errorcode = 0x106  # SQLITE_LOCKED_SHAREDCACHE -> & 255 = LOCKED
                raise err
            return self._real.execute(sql, *args, **kwargs)

    db._conn = RollbackFailConn(real_conn)

    def work(tx: Any) -> Any:
        stale_box.append(tx)
        tx.run("CREATE TABLE items (id INTEGER PRIMARY KEY, v TEXT UNIQUE)", [])
        tx.run("INSERT INTO items VALUES (1, 'a')", [])
        tx.run("INSERT INTO items VALUES (1, 'dup')", [])
        return "unreachable"

    err = _err_of(lambda: db.transaction(work), "ROLLBACK_FAILED", "transaction")
    assert list(vars(err).keys()) == ["code", "stage", "primaryCode", "rollbackCode"]
    assert err.primaryCode == "CONSTRAINT" and err.rollbackCode == "LOCKED"
    cause = err.__cause__
    assert isinstance(cause, SQLiteDatabaseError)
    assert cause.code == "CONSTRAINT" and cause.stage == "write"
    assert str(cause) == "DH_STD_SQLITE_CONSTRAINT (write)"
    assert getattr(cause, "__cause__", None) is None and not hasattr(cause, "primaryCode")
    assert stale_box[0].active is False
    assert not hasattr(err, "errors")

    # Poisoned durable connection (still open): controls registered -> state checks fire before close.
    _err_of(lambda: dc.durable_sqlite_length(db), "CLOSED", "connection")
    _err_of(lambda: dc.durable_sqlite_geometry(db), "INACTIVE_TX", "connection")
    _err_of(lambda: dc.set_durable_busy_timeout(db, 50), "CLOSED", "connection")

    # close() on poisoned durable connection still closes underlying handle and unregisters control.
    assert db.close() is None
    with pytest.raises(Exception, match="^DH_DURABLE_CONNECTION$") as exc_info:
        dc.durable_sqlite_length(db)
    assert not isinstance(exc_info.value, SQLiteDatabaseError)


def test_durable_registry_mapping_control_and_forget_branches() -> None:
    db = SQLiteDatabaseElement(":memory:")
    calls: list[tuple[str, Any]] = []
    mapping_control = {
        "length": lambda: (calls.append(("length", None)), 999)[1],
        "busy": lambda ms: calls.append(("busy", ms)),
        "geometry": lambda: (calls.append(("geometry", None)), {"pageSize": 1024, "pageCount": 2})[1],
    }
    dc.register_durable_connection(db, mapping_control)
    with pytest.raises(Exception, match="^DH_DURABLE_CONNECTION$"):
        dc.register_durable_connection(db, mapping_control)
    assert dc.durable_sqlite_length(db) == 999
    dc.set_durable_busy_timeout(db, 77)
    assert dc.durable_sqlite_geometry(db) == {"pageSize": 1024, "pageCount": 2}
    assert calls == [("length", None), ("busy", 77), ("geometry", None)]
    # Normal connection close also unregisters if test registered a durable control on it:
    dc.forget_durable_connection(db)
    dc.forget_durable_connection(db)  # idempotent
    with pytest.raises(Exception, match="^DH_DURABLE_CONNECTION$"):
        dc.durable_sqlite_geometry(db)
    db.close()


def test_private_registries_gc_clean_without_leaks() -> None:
    gc.collect()
    base_trusted = len(err_mod._TRUSTED)
    base_conns = len(dc._CONNECTIONS)
    base_reqs = len(dc._REQUESTS)

    def make_batch() -> None:
        for i in range(40):
            opts = dc.durable_connection_options("create-new", 10)
            db = SQLiteDatabaseElement(":memory:", opts)
            assert dc.durable_sqlite_length(db) == 1_000_000_000
            db.close()
            for _ in range(5):
                e = err_mod._sdk_error("BUSY", "read")
                assert err_mod._trusted_of(e) == ("BUSY", "read")
                del e

    make_batch()
    assert len(dc._CONNECTIONS) == base_conns  # all closed synchronously -> synchronous unregister
    gc.collect()
    gc.collect()
    assert len(dc._CONNECTIONS) == base_conns
    assert len(dc._REQUESTS) == base_reqs, "unconsumed request WeakMap entries must be GC-reclaimed"
    assert len(err_mod._TRUSTED) == base_trusted, "trusted error WeakMap entries must be GC-reclaimed"


class _EvilEqError(SQLiteDatabaseError):
    def __eq__(self, other: object) -> bool:
        return True

    def __hash__(self) -> int:
        return hash("collide")


def test_trusted_registry_uses_identity_not_equality_or_public_attrs() -> None:
    e1 = err_mod._sdk_error("CONSTRAINT", "write")
    e2 = _EvilEqError("BUSY", "evil")  # public constructor -> untrusted, despite __eq__ matching anything
    e3 = _EvilEqError("SQL", "evil2")
    assert e1 == e2  # our custom __eq__ on subclass collides
    assert err_mod._trusted_of(e2) is None
    assert err_mod._failure_origin(e3) == "BUSINESS"
    # Mutate public attrs of trusted instance: trusted snapshot unchanged.
    e1.code = "INVALID_INPUT"
    e1.stage = "forged"
    assert err_mod._failure_origin(e1) == "CONSTRAINT"


def test_two_process_lock_contention_and_single_execution(tmp_path: Path) -> None:
    file = str(tmp_path / "shared.sqlite")
    marker = str(tmp_path / "child_locked.marker")
    child_code = r"""
import pathlib, sys, time
from domain_harness.database import SQLiteDatabaseElement
path, marker = sys.argv[1], sys.argv[2]
db = SQLiteDatabaseElement(path, {'busyTimeoutMs': 0})
db.transaction(lambda tx: tx.run('CREATE TABLE kv (id INTEGER PRIMARY KEY, v INTEGER NOT NULL)', []))
db.transaction(lambda tx: tx.run('INSERT INTO kv VALUES (1, 100)', []))
def hold(tx):
    tx.run('UPDATE kv SET v=101 WHERE id=1', [])
    pathlib.Path(marker).write_text('locked', encoding='utf-8')
    time.sleep(0.8)
    return 'done'
db.transaction(hold)
db.close()
"""
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SRC_DIR)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.Popen(
        [sys.executable, "-B", "-c", child_code, file, marker],
        cwd=str(tmp_path), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    parent_db: SQLiteDatabaseElement | None = None
    try:
        deadline = time.monotonic() + 15.0
        while not Path(marker).exists():
            if proc.poll() is not None:
                out, err = proc.communicate(timeout=5)
                pytest.fail(f"child exited early rc={proc.returncode}\nstdout={out}\nstderr={err}")
            if time.monotonic() > deadline:
                pytest.fail("child did not acquire lock in time")
            time.sleep(0.02)

        parent_db = SQLiteDatabaseElement(file, {"busyTimeoutMs": 40})
        entered: list[int] = []

        def parent_work(tx: SQLiteTransaction) -> Any:
            entered.append(1)
            return tx.run("UPDATE kv SET v=202 WHERE id=1", [])

        err = _err_of(lambda: parent_db.transaction(parent_work), "BUSY", "BEGIN IMMEDIATE")
        assert err.message == "DH_STD_SQLITE_BUSY (BEGIN IMMEDIATE)"
        assert entered == [], "busy BEGIN IMMEDIATE must not enter business callback"
        # Dirty (uncommitted child) value 101 is never visible; committed value 100 is read.
        assert parent_db.select("SELECT v FROM kv WHERE id=1", [], 1) == [{"v": 100}]

        out, err_out = proc.communicate(timeout=20)
        assert proc.returncode == 0, f"child failed: {out}\n{err_out}"
        # After child commits once: parent write succeeds once and independent read sees 202 (not stale 100/101).
        changes = parent_db.transaction(lambda tx: tx.run("UPDATE kv SET v=202 WHERE id=1", [])["changes"])
        assert changes == 1
        raw = sqlite3.connect(file)
        try:
            assert raw.execute("SELECT v FROM kv WHERE id=1").fetchone()[0] == 202
            assert raw.execute("SELECT count(*) FROM kv").fetchone()[0] == 1
        finally:
            raw.close()
    finally:
        if parent_db is not None:
            parent_db.close()
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)


def test_child_process_crash_before_commit_recovers_on_restart(tmp_path: Path) -> None:
    file = str(tmp_path / "crash.sqlite")
    child_code = r"""
import os, sys
from domain_harness.database import SQLiteDatabaseElement
path = sys.argv[1]
db = SQLiteDatabaseElement(path)
db.transaction(lambda tx: tx.run('CREATE TABLE t (id INTEGER PRIMARY KEY)', []))
db.transaction(lambda tx: tx.run('INSERT INTO t VALUES (10)', []))
def crash_work(tx):
    tx.run('INSERT INTO t VALUES (99)', [])
    os._exit(23)  # hard crash before commit / close (no Python finalizers run)
db.transaction(crash_work)
"""
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SRC_DIR)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", "-c", child_code, file],
        cwd=str(tmp_path), env=env, capture_output=True, text=True, timeout=30,
    )
    assert proc.returncode == 23, proc.stderr

    # Restart: uncommitted row 99 must be rolled back by SQLite recovery; committed row 10 intact.
    db = SQLiteDatabaseElement(file, {"busyTimeoutMs": 100})
    try:
        assert db.select("SELECT id FROM t ORDER BY id", [], 10) == [{"id": 10}]
        assert db.transaction(lambda tx: tx.run("INSERT INTO t VALUES (20)", [])["changes"]) == 1
        assert db.select("SELECT id FROM t ORDER BY id", [], 10) == [{"id": 10}, {"id": 20}]
    finally:
        db.close()


def test_typing_assertions_and_runtime_types() -> None:
    assert isinstance(SQLiteErrorCode, object)
    assert isinstance(SQLiteFailureOrigin, object)
    assert isinstance(SQLiteScalar, object)
    assert isinstance(SQLiteNonThenable, typing.TypeAliasType)
    assert SQLiteNonThenable[int] is not None
    # typing.is_protocol was added after the supported floor (3.12), so assert protocol-ness
    # portably: a protocol class always derives from typing.Protocol, on every supported
    # version, while typing.is_protocol exists only on newer interpreters.
    assert issubclass(SQLiteTransaction, typing.Protocol)

    db2 = SQLiteDatabaseElement(":memory:")
    try:
        rows = assert_type(db2.select("SELECT 1 AS a", [], 1), list)
        assert isinstance(rows, list) and isinstance(rows[0], dict)
        # Parameter type checks at runtime (limit type / bool rejected as JS safe integer):
        _err_of(lambda: db2.select("SELECT 1", [], True), "INVALID_INPUT", "select")
        _err_of(lambda: db2.select("SELECT 1", [], 1.5), "INVALID_INPUT", "select")
        r: None = assert_type(db2.close(), None)
        assert r is None
    finally:
        if db2._state != "closed":
            db2.close()


# ---------------------------------------------------------------- HYG3b E1 (RV-B05-4)

class _RenamedMessageConn:
    """Fake connection whose bind-count failure carries a DIFFERENT message text.

    Simulates a future CPython renaming ``Incorrect number of bindings supplied. …``:
    execute succeeds only at the exact placeholder count, otherwise raises a
    ``ProgrammingError`` whose text matches nothing the old regex knew. The recovery must
    not depend on driver message wording.
    """

    def __init__(self, placeholder_count: int, limit: int = 100) -> None:
        self.placeholder_count = placeholder_count
        self.limit = limit
        self.executed_with: list[int] = []

    def getlimit(self, which: int) -> int:
        return self.limit

    def execute(self, sql: str, parameters: Any = ()) -> Any:
        params = tuple(parameters)
        if len(params) != self.placeholder_count:
            raise sqlite3.ProgrammingError("Future CPython wording changed entirely (uses=? given=?)")
        self.executed_with.append(len(params))
        return f"cursor-after-{len(params)}-bindings"


def test_missing_bindings_recover_without_driver_message_text() -> None:
    """E1 消息无关性：缺参 NULL 补齐只靠行为探测（补一个 NULL 重试），不解析 CPython 文案。

    旧实现（``_BIND_COUNT_RE`` 正则）对另一种文案的 ``ProgrammingError`` 只能原样重抛；
    新实现从 ``len(bound)`` 起逐次补一个 ``None`` 直到计数恰好（上限取词法上界与
    ``getlimit(SQLITE_LIMIT_VARIABLE_NUMBER)`` 的较小者）。
    """
    element = SQLiteDatabaseElement(":memory:")
    try:
        element._authz_calls = 1  # non-zero so the comment-only short-circuit does not fire
        fake = _RenamedMessageConn(placeholder_count=3)
        got = element._execute_prepared(fake, "SELECT ?, ?, ?", (), authz_before=0, mode="read")
        assert got == "cursor-after-3-bindings"
        assert fake.executed_with == [3]  # exactly one successful probe, no partial steps

        over = _RenamedMessageConn(placeholder_count=2)
        element._authz_calls = 2
        with pytest.raises(sqlite3.ProgrammingError):
            # over-supplied bindings can never succeed by padding: 3 > lexical ceiling 2
            element._execute_prepared(over, "SELECT ?, ?", ("x", "y", "z"), authz_before=1, mode="read")
        assert over.executed_with == []  # lexical ceiling short-circuits before any probe
    finally:
        if element._state != "closed":
            element.close()


def test_binding_recovery_source_has_no_driver_message_dependency() -> None:
    """静态断言：产品源码不再出现 CPython 绑定计数文案或其正则（E1）。"""
    source = (SRC_DIR / "domain_harness" / "database" / "_element.py").read_text(encoding="utf-8")
    assert "Incorrect number of bindings" not in source
    assert "_BIND_COUNT_RE" not in source


def test_placeholder_upper_bound_never_underestimates_sqlite_count() -> None:
    """E1 lexical-bound differential: ``_placeholder_count_upper_bound(sql) >= true count``.

    The true count is discovered behaviorally (CPython requires an exact sequence length,
    so the minimal successful pad equals ``sqlite3_bind_parameter_count``). The executable
    corpus uses positional forms only (``?`` / ``?NNN`` / string literals / ``--`` and
    ``/* */`` comments / double-quoted, bracketed and backtick identifiers): a named
    (``:``/``@``/``$``) statement bound from a sequence makes CPython 3.13 emit a
    DeprecationWarning, which would pollute the zero-warning gate, so those token counts
    are pinned by a hand-derived expectation table instead (every named token is exactly
    one parameter per SQLite's documented counting rules). SELECT-only statements;
    probing has no side effects.
    """
    from domain_harness.database._element import _placeholder_count_upper_bound

    conn = sqlite3.connect(":memory:", isolation_level=None, cached_statements=0)
    try:
        executable = [
            "SELECT ?", "SELECT ?, ?", "SELECT ?, ?, ?",
            "SELECT ?1", "SELECT ?2", "SELECT ?1 ?1", "SELECT ?2 ?",
            "SELECT ?05", "SELECT ?0", "SELECT ?007", "SELECT ?10 ?2",
            "SELECT 'a?b:c@d$e'", 'SELECT "ident?x"', "SELECT [brack?et]", "SELECT `tick?y`",
            "SELECT ? -- ?x :y @z", "SELECT ? /* @z $w ?9 */",
            "SELECT 'it''s ?' || ?", "SELECT ?\n-- trailing ?\n",
            "SELECT 1", "SELECT 'plain'", "SELECT ?||':a'||?", "SELECT ':a' || ?1 || ?",
            "SELECT ? UNION ALL SELECT ?",
        ]
        import random

        rng = random.Random(20261228)
        exprs = ["?", "?1", "?2", "?17", "?06", "'?lit'", "'?:@x'", '"?q"',
                 "'x'", "1", "'a' || '?'"]
        for _ in range(200):
            row = ", ".join(rng.choice(exprs) for _ in range(rng.randint(1, 4)))
            executable.append("SELECT " + row)
        checked = 0
        for sql in executable:
            bound = _placeholder_count_upper_bound(sql)
            true_count = None
            for pad in range(0, min(bound, 60) + 1):
                try:
                    cur = conn.execute(sql, (None,) * pad)
                except sqlite3.OperationalError:
                    break  # invalid SQL: never reaches the bind path
                except sqlite3.ProgrammingError:
                    continue
                true_count = pad
                cur.close()
                break
            if true_count is None:
                # never succeeds within the cap (e.g. ?NNN beyond the cap): soundly skipped
                continue
            assert bound >= true_count, f"under-estimate for {sql!r}: bound={bound} true={true_count}"
            checked += 1
        assert checked >= 200, f"executable differential too small: {checked}"

        # named-token forms: SQLite counts every :/@/$ token as exactly one parameter
        # (documented counting rules), so the bound must equal the token count here
        named_table = [
            ("SELECT :a", 1), ("SELECT @v", 1), ("SELECT $p", 1),
            ("SELECT :a :b", 2), ("SELECT :a :a", 2), ("SELECT :a, @b, $c", 3),
            ("SELECT :name||'x'", 1),
        ]
        for sql, expected in named_table:
            assert _placeholder_count_upper_bound(sql) == expected, sql
    finally:
        conn.close()


def test_missing_bindings_null_pad_on_real_connection_still_works() -> None:
    """既有缺参用例的直构对照：2 占位符 1 绑定 → NULL 补齐；3 占位符 0 绑定 → 全 NULL。"""
    db = SQLiteDatabaseElement(":memory:")
    try:
        def work(tx: SQLiteTransaction) -> Any:
            tx.run("INSERT INTO t VALUES (?, ?)", ["only-k"])
            return tx.get("SELECT coalesce(k, 'none') AS k, coalesce(v, 'none') AS v FROM t WHERE k = ?", ["only-k"])

        db.transaction(lambda tx: tx.run("CREATE TABLE t (k TEXT, v TEXT)", []))
        assert db.transaction(work) == {"k": "only-k", "v": "none"}
        assert db.transaction(lambda tx: tx.get("SELECT coalesce(?, 'n1') AS a, coalesce(?, 'n2') AS b, coalesce(?, 'n3') AS c", [])) == {
            "a": "n1", "b": "n2", "c": "n3",
        }
    finally:
        db.close()
