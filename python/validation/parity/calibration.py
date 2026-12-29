"""A01 non-SDK value probes and fake-host scripts, separate from public API evidence."""

import math
import unicodedata
from datetime import datetime, timedelta, timezone

from dh_oracle.tagged import HOLE, INVALID_DATE, UNDEFINED, JsBigInt, TsError
from tests.base.test_js_probes_reference import (
    js_json_stringify,
    js_number_to_string,
    js_object_keys,
    js_string,
)


def probe(operation, x):
    name = operation.removeprefix("js/")
    if name == "not":
        return (
            x is None
            or x is UNDEFINED
            or x == ""
            or x == 0
            or (isinstance(x, float) and math.isnan(x))
        )
    if name == "eq-null":
        return x is None or x is UNDEFINED
    if name == "object-is-neg-zero":
        return x == 0 and math.copysign(1, x) < 0
    if name == "reciprocal":
        return 1 / x if x else math.copysign(math.inf, x)
    if name == "math-trunc":
        return math.copysign(math.trunc(abs(x)), x) if math.isfinite(x) else x
    if name == "number-add-one":
        if isinstance(x, JsBigInt):
            raise TsError(
                "TypeError",
                "Cannot mix BigInt and other types, use explicit conversions",
                {},
            )
        return x + "1" if isinstance(x, str) else x + 1
    if name == "compare-lt-one":
        if isinstance(x, str):
            try:
                x = float(x.strip() or "0")
            except ValueError:
                return False
        return x < 1
    if name == "number-to-bigint":
        if not math.isfinite(x) or x != int(x):
            raise TsError(
                "RangeError",
                f"The number {js_number_to_string(x)} cannot be converted to a BigInt because it is not an integer",
                {},
            )
        return JsBigInt(x)
    if name == "bigint-to-number":
        return float(x)
    if name == "utf16-code-units":
        raw = x.encode("utf-16-le", "surrogatepass")
        return [int.from_bytes(raw[i : i + 2], "little") for i in range(0, len(raw), 2)]
    if name == "to-upper-case":
        return x.upper()
    if name == "normalize-nfc":
        return unicodedata.normalize("NFC", x)
    if name == "array-is-array":
        return isinstance(x, list)
    if name == "array-length":
        return len(x)
    if name == "array-join":
        return js_string(x)
    if name in ("array-spread", "array-from"):
        return [UNDEFINED if v is HOLE else v for v in x]
    if name == "object-entries":
        return [[k, x[k]] for k in js_object_keys(x.keys())]
    if name == "object-has-own-a":
        return "a" in x
    if isinstance(x, TsError):
        if name == "error-name":
            return x.name
        if name == "error-message":
            return x.message
        if name == "error-fields":
            return x.fields
        if name in ("string", "error-to-string"):
            return x.name + (": " + x.message if x.message else "")
        if name == "json-stringify":
            return js_json_stringify(x.fields)
    if isinstance(x, bytes):
        if name == "string":
            return ",".join(map(str, x))
        if name == "json-stringify":
            return js_json_stringify({str(i): v for i, v in enumerate(x)})
    if x is INVALID_DATE or isinstance(x, datetime):
        if name == "date-time":
            return math.nan if x is INVALID_DATE else round(x.timestamp() * 1000)
        if name == "string":
            if x is INVALID_DATE:
                return "Invalid Date"
            # A01's recorder used the Myanmar time zone.
            dt = x.astimezone(timezone(timedelta(minutes=390)))
            return dt.strftime("%a %b %d %Y %H:%M:%S GMT+0630 (Myanmar Time)")
        if x is INVALID_DATE:
            if name == "json-stringify":
                return "null"
            raise TsError("RangeError", "Invalid time value", {})
        iso = x.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        return iso if name == "date-iso" else js_json_stringify(iso)
    raise AssertionError(name)


def run(path, submit):
    from dh_oracle import decode, load_records
    from dh_oracle.doubles import Context
    from dh_oracle.observe import observe
    from oracle.tests.test_doubles_reference import SCRIPTS
    from tests.base.test_js_probes_reference import _is_selected_probe_record

    for r in load_records(path):
        if r.scenario == "doubles":
            callback = SCRIPTS[r.case]
        elif r.scenario == "value/js-probe" and not _is_selected_probe_record(r):
            callback = lambda ctx, args: probe(*args)
        else:
            continue
        args = [decode(a) for a in r.input]
        result = observe(
            lambda ctx, callback=callback, args=args: callback(ctx, args),
            Context(r.doubles),
        )
        submit(r, result)
