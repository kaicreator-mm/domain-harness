"""``SQLiteDatabaseElement`` over stdlib ``sqlite3`` (port of ``standard-sqlite.ts:176-380``)."""
from __future__ import annotations

import inspect
import re
import sqlite3
import weakref
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, TypeVar

from domain_harness.base import UNDEFINED, Undefined

from ._durable import (
    DURABLE_APPLICATION_ID,
    forget_durable_connection,
    register_durable_connection,
    take_durable_connection_mode,
)
from ._errors import (
    SQLiteDatabaseError,
    _failure_origin,
    _provider_error,
    _sanitized_primary,
    _sdk_error,
    _terminal_error,
    _trusted_of,
)
from ._types import SQLiteDatabaseOptions, SQLiteScalar, SQLiteTransaction
from ._util import (
    DRIVER_DEFAULT_MAX_LENGTH,
    JS_TRIM_CHARS,
    is_js_bigint,
    is_safe_integer,
    is_undefined,
    to_well_formed,
)

T = TypeVar("T")

_MAX_SAFE = 2**53 - 1
_PARAM_START_CHARS = ("?", ":", "@", "$")
_PARAM_NNN_RE = re.compile(r"\?([0-9]+)")


def _placeholder_count_upper_bound(sql: str) -> int:
    """Sound upper bound of ``sqlite3_bind_parameter_count`` (never under-estimates).

    HYG3b E1 (RV-B05-4): the binding-count recovery used to parse CPython's bind-count
    error text; that wording is not a contract and may change. Instead the true placeholder
    count is discovered behaviorally (pad one NULL, retry), and this lexical bound keeps
    that cheap and over-supplied bindings fast: every parameter token contains exactly one
    ``?``/``:``/``@``/``$`` (even inside string literals / comments / quoted identifiers,
    where counting them only over-counts), and the true count is ``max(largest explicit
    ?NNN index, number of unnamed tokens)``, which is ≤ ``max(max ?NNN, ?-chars +
    :@$-chars)``. Verified against the real SQLite count on a differential corpus (see
    ``test_database_behavior.py``).
    """
    unnamed = sql.count("?") + sum(sql.count(ch) for ch in (":", "@", "$"))
    max_nnn = 0
    for match in _PARAM_NNN_RE.finditer(sql):
        nnn = int(match.group(1))
        if nnn > max_nnn:
            max_nnn = nnn
    return max(max_nnn, unnamed)

_READ_ACTIONS = frozenset({
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION,
    sqlite3.SQLITE_RECURSIVE,
})
_PROHIBITED_WRITE_ACTIONS = frozenset({
    sqlite3.SQLITE_TRANSACTION,
    sqlite3.SQLITE_SAVEPOINT,
    sqlite3.SQLITE_ATTACH,
    sqlite3.SQLITE_DETACH,
    sqlite3.SQLITE_PRAGMA,
})

_MISSING = object()


class _DriverValueError(Exception):
    """Driver-equivalent value/binding failure carrying no SQLite error code (maps to ``SQL`` at mode)."""


class _DurableControl:
    """Per-connection control object registered in ``_durable._CONNECTIONS`` (TS lines 208-227).

    Holds only a weak reference to its element so the module registry never keeps a closed or
    abandoned connection alive.
    """

    __slots__ = ("_ref",)

    def __init__(self, element: "SQLiteDatabaseElement") -> None:
        self._ref = weakref.ref(element)

    def _el(self) -> "SQLiteDatabaseElement":
        el = self._ref()
        if el is None:
            raise Exception("DH_DURABLE_CONNECTION")
        return el

    def length(self) -> int:
        el = self._el()
        el._assert_idle()
        return DRIVER_DEFAULT_MAX_LENGTH

    def geometry(self) -> dict[str, int]:
        el = self._el()
        if el._state != "open" or not el._busy or el._mode != "idle" or not el._conn.in_transaction:
            raise _sdk_error("INACTIVE_TX", "connection")
        el._mode = "control"
        try:
            page_size = _pragma_number(el._conn, "PRAGMA page_size", "page_size")
            page_count = _pragma_number(el._conn, "PRAGMA page_count", "page_count")
            return {"pageSize": page_size, "pageCount": page_count}
        finally:
            el._mode = "idle"

    def busy(self, ms: int) -> None:
        el = self._el()
        el._assert_idle()
        el._mode = "control"
        try:
            _exec_simple(el._conn, "PRAGMA busy_timeout=" + str(ms))
            if _pragma_number(el._conn, "PRAGMA busy_timeout", "timeout") != ms:
                raise _sdk_error("SQL", "connection")
        except Exception as error:
            mapped = _provider_error(error, "connection")
            if mapped is error:
                raise
            raise mapped from None
        finally:
            el._mode = "idle"


def _exec_simple(conn: Any, sql: str) -> None:
    """Execute internal control SQL to completion and close its cursor handle."""
    cur = conn.execute(sql)
    try:
        cur.fetchall()
    finally:
        cur.close()


def _pragma_number(conn: Any, sql: str, key: str) -> int:
    cur = conn.execute(sql)
    try:
        row = cur.fetchone()
        names = [d[0] for d in cur.description] if cur.description is not None else []
        row_dict = dict(zip(names, row)) if row is not None else {}
        n = row_dict.get(key, UNDEFINED)
    finally:
        cur.close()
    if isinstance(n, bool) or not isinstance(n, (int, float)) or not is_safe_integer(n):
        raise _sdk_error("SQL", "connection")
    return int(n)


def _initialize_durable_connection(conn: Any, path: str, mode: str) -> None:
    app_id = _pragma_number(conn, "PRAGMA application_id", "application_id")
    if mode == "create-new":
        cur = conn.execute("SELECT count(*) AS n FROM sqlite_schema")
        try:
            row = cur.fetchone()
            names = [d[0] for d in cur.description] if cur.description is not None else []
            count = dict(zip(names, row)).get("n") if row is not None else None
        finally:
            cur.close()
        if app_id != 0 or count != 0:
            raise _sdk_error("AUTH", "open")
        _exec_simple(conn, "PRAGMA application_id=" + str(DURABLE_APPLICATION_ID))
        if path != ":memory:":
            _exec_simple(conn, "PRAGMA journal_mode=WAL")
    elif app_id != DURABLE_APPLICATION_ID:
        raise _sdk_error("AUTH", "open")

    _exec_simple(conn, "PRAGMA synchronous=FULL")
    _exec_simple(conn, "PRAGMA temp_store=MEMORY")
    if (
        _pragma_number(conn, "PRAGMA application_id", "application_id") != DURABLE_APPLICATION_ID
        or _pragma_number(conn, "PRAGMA foreign_keys", "foreign_keys") != 1
        or _pragma_number(conn, "PRAGMA synchronous", "synchronous") != 2
        or _pragma_number(conn, "PRAGMA temp_store", "temp_store") != 2
    ):
        raise _sdk_error("SQL", "open")

    cur = conn.execute("PRAGMA journal_mode")
    try:
        row = cur.fetchone()
        names = [d[0] for d in cur.description] if cur.description is not None else []
        journal_mode = dict(zip(names, row)).get("journal_mode") if row is not None else None
    finally:
        cur.close()
    expected = "memory" if path == ":memory:" else "wal"
    if journal_mode != expected:
        raise _sdk_error("AUTH", "open")


def _connect_sqlite(path: str, read_only: bool, busy_timeout_ms: int) -> sqlite3.Connection:
    timeout_s = float(busy_timeout_ms) / 1000.0
    well_path = to_well_formed(path)
    if path == ":memory:":
        target = "file::memory:?mode=ro" if read_only else ":memory:"
        uri = read_only
    else:
        if read_only:
            target = Path(well_path).absolute().as_uri() + "?mode=ro"
            uri = True
        else:
            target = well_path
            uri = False
    # isolation_level=None disables Python sqlite3 implicit transactions; only SDK BEGIN IMMEDIATE /
    # COMMIT / ROLLBACK drive transactions. Python defaults foreign_keys OFF, so enable explicitly
    # before the authorizer is installed to match the TS driver's default (foreign_keys == 1).
    # cached_statements=0 disables CPython's prepared-statement cache: cached reuse skips prepare-time
    # authorizer checks (a statement prepared in control/write mode could otherwise run later in read
    # mode without authorizer), and TS prepares + closes a fresh StatementSync per call anyway.
    conn = sqlite3.connect(
        target, timeout=timeout_s, isolation_level=None, uri=uri, cached_statements=0
    )
    try:
        conn.text_factory = lambda b: b.decode("utf-8", errors="replace")
        _exec_simple(conn, "PRAGMA foreign_keys=ON")
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        raise
    return conn


def _bind_param(value: Any) -> Any:
    """Bind parameter conversion mirroring ``@photostructure/sqlite`` binding semantics."""
    if value is None or is_undefined(value):
        if value is None:
            return None
        # JS `undefined` binding fails in driver (`ERR_INVALID_ARG_TYPE`, no sqliteCode -> SQL).
        raise _DriverValueError("Provided value cannot be bound to SQLite parameter")
    if isinstance(value, bool):
        return 1 if value else 0
    if is_js_bigint(value):
        iv = int(value)
        if iv < -(2**63) or iv > 2**63 - 1:
            raise _DriverValueError("BigInt value is too large to bind.")
        return iv
    if isinstance(value, (int, float)):
        # JS `number` binds via sqlite3_bind_double (REAL), verified by `typeof(?)` == 'real'.
        try:
            return float(value)
        except OverflowError:
            return float("inf") if value > 0 else float("-inf")
    if isinstance(value, str):
        return to_well_formed(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value)
    raise _DriverValueError("Provided value cannot be bound to SQLite parameter")


def _convert_out_value(value: Any) -> Any:
    """Convert a driver column value read for rows (`select` / `tx.get`)."""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        # `@photostructure/sqlite` returns INTEGER as JS number and throws RangeError (no sqliteCode)
        # outside the safe-integer range `[-(2^53-1), 2^53-1]`; SDK classifies that as SQL/read.
        if value < -_MAX_SAFE or value > _MAX_SAFE:
            raise _DriverValueError("Value is too large to be represented as a JavaScript number")
        return value
    return value


class _BorrowedTransaction:
    """Concrete borrowed transaction handle passed to ``transaction(work)`` (TS lines 313-328)."""

    __slots__ = ("_owner", "_state")

    def __init__(self, owner: "SQLiteDatabaseElement", state: dict[str, bool]) -> None:
        self._owner = owner
        self._state = state

    def _is_active(self) -> bool:
        return self._state["active"] and self._owner._conn.in_transaction

    def _ensure_active(self) -> None:
        if not self._is_active():
            raise _sdk_error("INACTIVE_TX", "transaction")

    @property
    def active(self) -> bool:
        return self._is_active()

    def run(self, sql: str, parameters: Any) -> dict[str, int]:
        self._ensure_active()

        def use(cur: Any) -> dict[str, int]:
            # Drain RETURNING/SELECT rows to completion like driver Statement.run (columns are
            # discarded without row-value conversion, matching TS `.run()` on large RETURNING ints).
            while cur.fetchone() is not None:
                pass
            return _read_changes(self._owner._conn)

        return self._owner._statement("write", sql, parameters, use)

    def get(self, sql: str, parameters: Any) -> Any:
        self._ensure_active()
        return self._owner._statement("read", sql, parameters, _use_get)


def _read_changes(conn: Any) -> dict[str, int]:
    ccur = conn.execute("SELECT changes() AS changes")
    try:
        row = ccur.fetchone()
        count = row[0] if row is not None else None
    finally:
        ccur.close()
    if not is_safe_integer(count) or count < 0:
        raise _sdk_error("SQL", "changes")
    return {"changes": count}


def _use_get(cur: Any) -> Any:
    row = cur.fetchone()
    if row is None:
        return UNDEFINED
    names = [d[0] for d in cur.description] if cur.description is not None else []
    return {names[i]: _convert_out_value(row[i]) for i in range(len(names))}


class SQLiteDatabaseElement:
    """普通 Standard Element；业务实例显式拥有连接，KDP 不创建全局数据库。"""

    def __init__(self, path: str, options: SQLiteDatabaseOptions | Mapping[str, Any] | Undefined = UNDEFINED) -> None:
        self._state: str = "open"
        self._busy: bool = False
        self._mode: str = "idle"
        self._authz_calls: int = 0
        self._conn: Any = None

        durable_mode = take_durable_connection_mode(options)
        if is_undefined(options):
            read_only: Any = False
            busy_timeout_ms: Any = 0
        elif options is None:
            # JS `const { readOnly = false } = null` throws raw TypeError outside try (not SDK error).
            raise TypeError("Cannot destructure options of None (null)")
        elif isinstance(options, Mapping):
            read_only = options.get("readOnly", UNDEFINED)
            busy_timeout_ms = options.get("busyTimeoutMs", UNDEFINED)
            if is_undefined(read_only):
                read_only = False
            if is_undefined(busy_timeout_ms):
                busy_timeout_ms = 0
        else:
            read_only = False
            busy_timeout_ms = 0

        max_busy = 0x7FFFFFFF if durable_mode is not None else 60_000
        if (
            not isinstance(path, str)
            or len(path) == 0
            or not isinstance(read_only, bool)
            or not is_safe_integer(busy_timeout_ms)
            or busy_timeout_ms < 0
            or busy_timeout_ms > max_busy
        ):
            raise _sdk_error("INVALID_INPUT", "open")

        conn: Any = None
        try:
            conn = _connect_sqlite(path, read_only, busy_timeout_ms)
            self._conn = conn
            if durable_mode is not None:
                _initialize_durable_connection(conn, path, durable_mode)
            elif _pragma_number(conn, "PRAGMA application_id", "application_id") == DURABLE_APPLICATION_ID:
                raise _sdk_error("AUTH", "open")
            conn.set_authorizer(self._authorizer)
            if durable_mode is not None:
                register_durable_connection(self, _DurableControl(self))
        except Exception as error:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
            forget_durable_connection(self)
            self._conn = None
            mapped = _provider_error(error, "open")
            if mapped is error:
                raise
            raise mapped from None
        except BaseException:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
            forget_durable_connection(self)
            self._conn = None
            raise

    def _authorizer(self, action: int, _arg1: Any, _arg2: Any, _dbname: Any, _source: Any) -> int:
        self._authz_calls += 1
        mode = self._mode
        if mode == "control":
            return sqlite3.SQLITE_OK
        if mode == "read":
            return sqlite3.SQLITE_OK if action in _READ_ACTIONS else sqlite3.SQLITE_DENY
        if mode == "write":
            return sqlite3.SQLITE_DENY if action in _PROHIBITED_WRITE_ACTIONS else sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    def _assert_idle(self) -> None:
        if self._state != "open":
            raise _sdk_error("CLOSED", "connection")
        if self._busy:
            raise _sdk_error("REENTRANT", "connection")

    def _control(self, sql: str) -> None:
        self._mode = "control"
        try:
            _exec_simple(self._conn, sql)
        except Exception as error:
            mapped = _provider_error(error, sql)
            if mapped is error:
                raise
            raise mapped from None
        finally:
            self._mode = "idle"

    def _statement(
        self,
        mode: str,
        sql: str,
        parameters: Any,
        use: Callable[[Any], Any],
    ) -> Any:
        if self._mode != "idle":
            raise _sdk_error("REENTRANT", "statement")
        if (
            not isinstance(sql, str)
            or len(sql) == 0
            or sql.strip(JS_TRIM_CHARS) == ""
            or ";" in sql
            or "\x00" in sql
        ):
            raise _sdk_error("INVALID_INPUT", "statement")
        self._mode = mode
        cur: Any = None
        try:
            # Parameters are read once (`[...parameters]`); subsequent binding uses the checked values.
            if isinstance(parameters, Mapping):
                # JS plain objects are not iterable (`[...{...}]` throws TypeError -> providerError -> SQL).
                raise _DriverValueError("parameters is not iterable")
            values = list(parameters)
            for value in values:
                if isinstance(value, str) and "\x00" in value:
                    raise _sdk_error("INVALID_INPUT", "statement")
            bound = tuple(_bind_param(v) for v in values)
            well_sql = to_well_formed(sql)
            authz_before = self._authz_calls
            cur = self._execute_prepared(self._conn, well_sql, bound, authz_before, mode)
            result = use(cur)
            cur.close()
            cur = None
            return result
        except Exception as error:
            if cur is not None:
                try:
                    cur.close()
                except Exception:
                    pass
            mapped = _provider_error(error, mode)
            if mapped is error:
                raise
            raise mapped from None
        finally:
            self._mode = "idle"

    def _pad_missing_bindings(self, conn: Any, sql: str, bound: tuple[Any, ...]) -> Any | None:
        """Retry ``conn.execute`` with one more trailing NULL until the bind count is exact.

        Returns the successful cursor, or ``None`` when no pad within the sound ceiling
        succeeds (over-supplied bindings, or a future CPython failure this recovery does not
        understand); the caller re-raises the original exception in that case. Each failed
        probe aborts at bind time, before ``sqlite3_step`` — probing has no partial side
        effects (and with the E1 lexical ceiling it never scans past the statement's own
        parameter budget).
        """
        limit = conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER)
        ceiling = min(limit, _placeholder_count_upper_bound(sql))
        for total in range(len(bound) + 1, ceiling + 1):
            try:
                return conn.execute(sql, bound + (None,) * (total - len(bound)))
            except sqlite3.ProgrammingError:
                continue
        return None

    def _execute_prepared(self, conn: Any, sql: str, bound: tuple[Any, ...], authz_before: int, mode: str) -> Any:
        try:
            cur = conn.execute(sql, bound)
        except sqlite3.ProgrammingError as exc:
            if self._authz_calls == authz_before:
                # Zero statements compiled (comment-only SQL): driver prepare rejects it before binding.
                raise _sdk_error("SQL", mode) from None
            # CPython binds missing positional parameters strictly; SQLite initializes unbound
            # parameters to NULL (and the TS driver relies on that — node:sqlite probe: missing
            # positional/named/numbered parameters all read NULL, only extra bindings fail).
            # HYG3b E1 (RV-B05-4): the recovery probes for the real placeholder count instead
            # of parsing the CPython error message (not a contract; wording may change).
            if getattr(exc, "sqlite_errorcode", None) is None:
                padded = self._pad_missing_bindings(conn, sql, bound)
                if padded is not None:
                    return padded
            raise
        if self._authz_calls == authz_before:
            try:
                cur.close()
            except Exception:
                pass
            raise _sdk_error("SQL", mode) from None
        return cur

    def select(
        self,
        sql: str,
        parameters: list[SQLiteScalar],
        limit: int,
    ) -> list[dict[str, Any]]:
        """只读固定 SQL；多于 limit 行时拒绝，不把部分结果冒称完整。"""
        self._assert_idle()
        if not is_safe_integer(limit) or limit < 0:
            raise _sdk_error("INVALID_INPUT", "select")
        self._busy = True
        try:
            def use_rows(cur: Any) -> list[dict[str, Any]]:
                names = [d[0] for d in cur.description] if cur.description is not None else []
                rows: list[dict[str, Any]] = []
                while True:
                    row = cur.fetchone()
                    if row is None:
                        return rows
                    if len(rows) >= limit:
                        raise _sdk_error("LIMIT", "select")
                    rows.append({names[i]: _convert_out_value(row[i]) for i in range(len(names))})

            return self._statement("read", sql, parameters, use_rows)
        finally:
            self._busy = False

    def transaction(self, work: Callable[[SQLiteTransaction], T]) -> T:
        """同步事务；业务自己选择表、版本字段和参数化条件更新。"""
        self._assert_idle()
        if not callable(work) or inspect.iscoroutinefunction(work):
            raise _sdk_error("ASYNC_TX", "callback")
        self._busy = True
        state = {"active": False, "began": False, "committing": False}
        tx = _BorrowedTransaction(self, state)
        try:
            self._control("BEGIN IMMEDIATE")
            state["began"] = True
            state["active"] = True
            result = work(tx)
            state["active"] = False

            if inspect.isawaitable(result):
                if inspect.iscoroutine(result):
                    result.close()  # release unawaited coroutine frame cleanly (no unawaited warning)
                raise _sdk_error("ASYNC_TX", "callback")
            if type(result) in (weakref.ProxyType, weakref.CallableProxyType):
                raise _sdk_error("ASYNC_TX", "callback")
            if result is not None and (
                (isinstance(result, Mapping) and "then" in result)
                or inspect.getattr_static(result, "then", _MISSING) is not _MISSING
            ):
                # Static lookup never invokes a `then` property getter (matches JS `'then' in result`);
                # Python mappings represent JS plain objects where `then` is a key.
                raise _sdk_error("ASYNC_TX", "callback")

            if not self._conn.in_transaction:
                raise _sdk_error("INACTIVE_TX", "transaction")
            state["committing"] = True
            self._control("COMMIT")
            return result
        except Exception as error:
            state["active"] = False
            primary_details: dict[str, Any] = {"primaryCode": _failure_origin(error)}
            terminal: SQLiteDatabaseError | None = None
            terminal_cause: SQLiteDatabaseError | None = None
            if self._conn.in_transaction:
                rollback_code: str | None = None
                try:
                    self._control("ROLLBACK")
                except Exception as rollback_error:
                    rb_mapped = _provider_error(rollback_error, "ROLLBACK")
                    trusted = _trusted_of(rb_mapped)
                    rollback_code = trusted[0] if trusted is not None else "SQL"
                if rollback_code is not None:
                    self._state = "poisoned"
                    details = {**primary_details, "rollbackCode": rollback_code}
                    terminal_cause = _sanitized_primary(error)
                    terminal = _terminal_error("ROLLBACK_FAILED", details, terminal_cause)
            elif state["began"] and state["committing"]:
                self._state = "poisoned"
                terminal_cause = _sanitized_primary(error)
                terminal = _terminal_error("COMMIT_UNKNOWN", primary_details, terminal_cause)
            if terminal is not None:
                raise terminal from terminal_cause
            raise error
        finally:
            state["active"] = False
            self._busy = False

    def close(self) -> None:
        if self._state == "closed":
            return
        if self._busy:
            raise _sdk_error("REENTRANT", "close")
        try:
            self._conn.close()
            forget_durable_connection(self)
            self._state = "closed"
        except Exception as error:
            self._state = "poisoned"
            mapped = _provider_error(error, "close")
            if mapped is error:
                raise
            raise mapped from None


__all__ = ["SQLiteDatabaseElement"]
