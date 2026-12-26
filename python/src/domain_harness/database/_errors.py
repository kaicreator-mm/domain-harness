"""``SQLiteDatabaseError`` and private trusted-error provenance (B05 / Issue #1963).

Port of ``standard-sqlite.ts:58-72, 114-170``:
- ``name == 'SQLiteDatabaseError'``, ``str(err) == 'DH_STD_SQLITE_' + code + ' (' + stage + ')'``.
- Own enumerable-equivalent fields (``__dict__`` keys) in insertion order: ``code``, ``stage``, and only
  when present and not ``undefined`` in ``details``: ``primaryCode``, then ``rollbackCode``.
- ``cause`` (``options['cause']``) is stored in ``__cause__`` (non-enumerable, never in ``__dict__``), and
  internal SDK errors are raised ``from None`` so raw driver/business errors never leak into ``__cause__``
  or ``__dict__``. ``name`` is a class attribute (non-enumerable like standard ``Error.prototype.name``).
- Trusted metadata lives in a module-private identity registry keyed by ``id(error)`` with ``weakref``
  cleanup (never ``__eq__``/``__hash__``, never instance attributes). Only ``_sdk_error`` and
  ``_terminal_error`` register immutable ``(code, stage)`` snapshots at creation time. Publicly constructed
  instances (including subclasses or attribute-mutated SDK errors that are not SDK-created) have no
  registry entry and therefore yield ``failureOrigin == 'BUSINESS'`` and sanitized ``SQL``/``callback`` cause.
"""
from __future__ import annotations

import weakref
from collections.abc import Mapping
from typing import Any

from domain_harness.base import UNDEFINED, Undefined

from ._types import SQLiteErrorCode, SQLiteFailureOrigin, SQLiteTerminalFailureDetails
from ._util import is_undefined

_SQLITE_PRIMARY_TO_CODE: dict[int, str] = {
    5: "BUSY",
    6: "LOCKED",
    8: "READONLY",
    19: "CONSTRAINT",
    10: "IO",
    14: "OPEN",
    23: "AUTH",
}

# id(error) -> (weakref.ref(error), (code, stage)); identity-based so custom __eq__ cannot alias entries.
_TRUSTED: dict[int, tuple[Any, tuple[str, str]]] = {}


def _register_trusted(error: "SQLiteDatabaseError", code: str, stage: str) -> None:
    key = id(error)

    def _drop(_ref: Any, k: int = key) -> None:
        _TRUSTED.pop(k, None)

    _TRUSTED[key] = (weakref.ref(error, _drop), (code, stage))


def _trusted_of(error: Any) -> tuple[str, str] | None:
    try:
        entry = _TRUSTED.get(id(error))
    except Exception:
        return None
    if entry is None or entry[0]() is not error:
        return None
    return entry[1]


def _js_text(value: Any) -> str:
    """Small JS ``String`` analogue used only for message concatenation on untyped public input."""
    if value is None or is_undefined(value):
        return "null" if value is None else "undefined"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return value
    if isinstance(value, float) and value.is_integer() and value == value:
        return str(int(value))
    return str(value)


class SQLiteDatabaseError(Exception):
    """Sanitized database error: ``code`` and ``stage`` plus optional terminal failure details."""

    name = "SQLiteDatabaseError"

    code: SQLiteErrorCode
    stage: str
    primaryCode: SQLiteFailureOrigin
    rollbackCode: SQLiteErrorCode

    def __init__(
        self,
        code: SQLiteErrorCode,
        stage: str,
        details: SQLiteTerminalFailureDetails | Undefined = UNDEFINED,
        options: Mapping[str, Any] | Undefined = UNDEFINED,
    ) -> None:
        super().__init__("DH_STD_SQLITE_" + _js_text(code) + " (" + _js_text(stage) + ")")
        self.code = code
        self.stage = stage

        # TS parameter default `details = {}` applies only to `undefined`; explicit `null` throws TypeError.
        if is_undefined(details):
            det: Any = {}
        elif details is None:
            raise TypeError("SQLiteDatabaseError details must not be None (null)")
        elif isinstance(details, Mapping):
            det = details
        else:
            det = {}

        primary = det.get("primaryCode", UNDEFINED)
        rollback = det.get("rollbackCode", UNDEFINED)
        if not is_undefined(primary):
            self.primaryCode = primary
        if not is_undefined(rollback):
            self.rollbackCode = rollback

        if isinstance(options, Mapping) and "cause" in options:
            cause = options["cause"]
            self.__cause__ = None if (cause is None or is_undefined(cause)) else cause
            self.__suppress_context__ = True

    def __str__(self) -> str:
        return self.args[0] if self.args and isinstance(self.args[0], str) else super().__str__()

    @property
    def message(self) -> str:
        """JS ``Error.message`` read/write view backed by ``args[0]`` (never in ``__dict__``)."""
        return str(self)

    @message.setter
    def message(self, value: str) -> None:
        self.args = (value,)


def _sdk_error(code: SQLiteErrorCode, stage: str) -> SQLiteDatabaseError:
    """Internal factory: creates and registers a trusted ``(code, stage)`` snapshot."""
    err = SQLiteDatabaseError(code, stage)
    _register_trusted(err, code, stage)
    return err


def _terminal_error(
    code: SQLiteErrorCode,
    details: SQLiteTerminalFailureDetails,
    cause: SQLiteDatabaseError,
) -> SQLiteDatabaseError:
    """Internal terminal error factory: ``cause`` is always a sanitized SDK-internal error."""
    err = SQLiteDatabaseError(code, "transaction", details, {"cause": cause})
    _register_trusted(err, code, "transaction")
    return err


def _provider_error(error: BaseException, stage: str) -> SQLiteDatabaseError:
    """Classify a driver/callback exception into a sanitized SDK error (``standard-sqlite.ts:143-154``).

    ``SQLiteDatabaseError`` instances pass through unchanged (without becoming trusted). Driver errors use
    ``sqlite_errorcode & 255``; non-SQLite-code errors default to ``OPEN`` at stage ``open`` and ``SQL``
    otherwise. No message, path, SQL text, or bound parameter value is copied.
    """
    if isinstance(error, SQLiteDatabaseError):
        return error
    number = getattr(error, "sqlite_errorcode", None)
    if isinstance(number, int) and not isinstance(number, bool):
        primary = number & 0xFF
    else:
        primary = -1
    code = _SQLITE_PRIMARY_TO_CODE.get(primary)
    if code is None:
        code = "OPEN" if stage == "open" else "SQL"
    return _sdk_error(code, stage)


def _failure_origin(error: BaseException) -> SQLiteFailureOrigin:
    trusted = _trusted_of(error)
    return trusted[0] if trusted is not None else "BUSINESS"


def _sanitized_primary(error: BaseException) -> SQLiteDatabaseError:
    trusted = _trusted_of(error)
    code = trusted[0] if trusted is not None else "SQL"
    stage = trusted[1] if trusted is not None else "callback"
    return _sdk_error(code, stage)


__all__ = ["SQLiteDatabaseError"]
