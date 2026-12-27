"""Internal value helpers for ``domain_harness.database`` (not part of the 9-name surface)."""
from __future__ import annotations

from domain_harness.base import UNDEFINED, is_safe_integer, to_well_formed

#: SQLite default ``SQLITE_LIMIT_LENGTH`` exposed by the TS driver as ``db.limits.length``
#: (``@photostructure/sqlite`` / ``node:sqlite`` default 1_000_000_000; stdlib ``sqlite3`` has no
#: ``sqlite3_limit`` binding, so the unmodified default limit is reported).
DRIVER_DEFAULT_MAX_LENGTH = 1_000_000_000

MAX_SAFE_INTEGER = 2**53 - 1

#: ECMAScript ``String.prototype.trim`` whitespace code points (exact JS WhiteSpace + LineTerminator
#: set, unlike Python ``str.strip`` which also strips ``\x1c``-``\x1f`` and omits ``\ufeff``).
JS_TRIM_CHARS = (
    "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000\ufeff"
)


def is_undefined(value: object) -> bool:
    """Recognize ``base.UNDEFINED`` and oracle-decoded ``dh_oracle.tagged.UNDEFINED`` without importing oracle."""
    if value is UNDEFINED:
        return True
    cls = type(value)
    if cls.__name__ == "_Singleton" and getattr(cls, "__module__", "") == "dh_oracle.tagged":
        return object.__getattribute__(value, "_name") == "UNDEFINED"
    return False


def is_js_bigint(value: object) -> bool:
    """JS ``typeof value === 'bigint'`` analogue: ``JsBigInt`` instances (an ``int`` subclass).

    Checked structurally via MRO class name so production never imports test-only ``dh_oracle``.
    """
    if not isinstance(value, int) or isinstance(value, bool):
        return False
    return any(getattr(c, "__name__", None) == "JsBigInt" for c in type(value).__mro__)


__all__ = [
    "DRIVER_DEFAULT_MAX_LENGTH",
    "JS_TRIM_CHARS",
    "MAX_SAFE_INTEGER",
    "is_safe_integer",
    "is_undefined",
    "is_js_bigint",
    "to_well_formed",
]
