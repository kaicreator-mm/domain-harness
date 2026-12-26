"""Tagged value (TV) protocol v1 — Python side. Normative text: ../PROTOCOL.md.

Every JS/Python value crossing the comparison boundary is encoded as ``{"t": TAG, "v": PAYLOAD}``.
The encoder is fail-closed: a value outside the closed tag set raises ``ProtocolError``
instead of being approximated. Decoding validates the same closed set, so an unknown tag,
a malformed payload or a duplicate object key is rejected rather than guessed.
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import re
import struct
from datetime import datetime, timedelta, timezone
from typing import Any

PROTOCOL = "dh-oracle/tagged/v1"
#: bigint payload: decimal text, no leading zeros, no ``-0``; ASCII digits only (mirrors tagged.mjs).
_INT_TEXT = re.compile(r"^-?(0|[1-9][0-9]*)$")
#: date payload: epoch milliseconds as decimal text (may be negative for pre-1970 instants).
_MS_TEXT = re.compile(r"^-?(0|[1-9][0-9]*)$")
#: JS TimeClip limit: |ms| beyond this is an invalid Date (NaN) on the JS side.
MAX_TIME_CLIP_MS = 8_640_000_000_000_000
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
#: Canonical quiet NaN bit pattern. NaN sign/payload carry no API semantics and differ by
#: CPU architecture, so both ends canonicalize NaN at encode time. ±0 and ±Infinity stay distinct.
NAN_BITS = "7ff8000000000000"
MAX_DEPTH = 256


class ProtocolError(ValueError):
    """Raised for any value or wire text outside the protocol. ``code`` names the rule."""

    def __init__(self, code: str, path: str, detail: str = "") -> None:
        super().__init__(f"{code} at {path}" + (f": {detail}" if detail else ""))
        self.code = code
        self.path = path
        self.detail = detail


class JsBigInt(int):
    """JS ``bigint``: arbitrary-precision integer, wire tag ``int``. A plain Python ``int`` encodes
    as JS ``number`` and must be exactly representable as binary64; wrap in ``JsBigInt`` to carry a
    value that the TS side holds as ``bigint``."""

    __slots__ = ()


class _Singleton:
    __slots__ = ("_name",)

    def __init__(self, name: str) -> None:
        self._name = name

    def __repr__(self) -> str:  # pragma: no cover - cosmetic
        return self._name


#: JS ``undefined``: a key may be present with this value; distinct from a missing key and from None.
UNDEFINED = _Singleton("UNDEFINED")
#: An array hole: index below ``n`` absent from ``items``. Never produced by SDK results.
HOLE = _Singleton("HOLE")
#: JS invalid Date (``getTime()`` is NaN).
INVALID_DATE = _Singleton("INVALID_DATE")

TAGS = frozenset({"undef", "null", "bool", "num", "int", "str", "bytes", "arr", "obj", "date", "err"})


class TsError(Exception):
    """Decoded ``err`` value. ``name``/``message`` mirror the JS Error; ``fields`` are its own
    enumerable string-keyed properties (``code``, ``stage`` …) in wire order."""

    __slots__ = ("name", "message", "fields")

    def __init__(self, name: str, message: str, fields: dict[str, Any]) -> None:
        super().__init__(message)
        self.name = name
        self.message = message
        self.fields = fields

    def __repr__(self) -> str:  # pragma: no cover - cosmetic
        return f"TsError({self.name!r}, {self.message!r}, {list(self.fields)})"

    def __eq__(self, other: object) -> bool:
        return (isinstance(other, TsError) and self.name == other.name
                and self.message == other.message and dict(self.fields) == dict(other.fields))

    def __hash__(self) -> int:  # pragma: no cover - cosmetic
        return hash((self.name, self.message))


# ---------------------------------------------------------------- scalar helpers

def pack_double(value: float, path: str = "/") -> str:
    """IEEE754 binary64 bits as 16 lowercase hex digits (big endian). NaN is canonicalized."""
    if not isinstance(value, float):
        raise ProtocolError("NOT_A_FLOAT", path)
    if math.isnan(value):
        return NAN_BITS
    return struct.pack(">d", value).hex()


def unpack_double(bits: str, path: str = "/") -> float:
    if not (isinstance(bits, str) and len(bits) == 16
            and all(c in "0123456789abcdef" for c in bits)):
        raise ProtocolError("BAD_NUM_PAYLOAD", path, repr(bits))
    return struct.unpack(">d", bytes.fromhex(bits))[0]


def utf16_units(text: str) -> list[int]:
    """The string as UTF-16 code units; lone surrogates are preserved (JS string semantics)."""
    raw = text.encode("utf-16-le", "surrogatepass")
    return [raw[i] | (raw[i + 1] << 8) for i in range(0, len(raw), 2)]


def from_utf16_units(units: list[int]) -> str:
    raw = bytearray()
    for unit in units:
        if not (isinstance(unit, int) and 0 <= unit <= 0xFFFF):
            raise ValueError(f"bad UTF-16 unit {unit!r}")
        raw += bytes((unit & 0xFF, unit >> 8))
    return bytes(raw).decode("utf-16-le", "surrogatepass")


def utf16_length(text: str) -> int:
    """JS ``String.length``: number of UTF-16 code units, not code points."""
    return len(utf16_units(text))


def _exact_double(value: int, path: str) -> float:
    try:
        as_float = float(value)
    except OverflowError:
        as_float = math.inf if value > 0 else -math.inf
    if math.isinf(as_float) or as_float != value:
        raise ProtocolError("NOT_A_JS_NUMBER", path,
                            f"int {value} is not exactly representable as binary64")
    return as_float


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


# ---------------------------------------------------------------- encode (Python -> wire)

def encode(value: Any, path: str = "/", depth: int = 0) -> dict[str, Any]:
    """Python value -> tagged wire object. Raises ``ProtocolError`` for unsupported values."""
    if depth > MAX_DEPTH:
        raise ProtocolError("DEPTH_EXCEEDED", path)
    path = path.rstrip("/")          # the root "/" yields child paths like /v/items/0/v, never //v
    if value is UNDEFINED:
        return {"t": "undef", "v": None}
    if value is INVALID_DATE:
        return {"t": "date", "v": None}
    if value is None:
        return {"t": "null", "v": None}
    if isinstance(value, bool):
        return {"t": "bool", "v": value}
    if isinstance(value, float):
        return {"t": "num", "v": pack_double(value, path)}
    if isinstance(value, JsBigInt):
        return {"t": "int", "v": str(int(value))}
    if isinstance(value, int):
        return {"t": "num", "v": pack_double(_exact_double(value, path), path)}
    if isinstance(value, str):
        return {"t": "str", "v": value}
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {"t": "bytes", "v": base64.b64encode(bytes(value)).decode("ascii")}
    if isinstance(value, (list, tuple)):
        items = []
        for index, item in enumerate(value):
            if item is HOLE:
                continue
            items.append([index, encode(item, f"{path}/v/items/{index}/v", depth + 1)])
        return {"t": "arr", "v": {"n": len(value), "items": items}}
    if isinstance(value, dict):
        pairs = []
        for key, item in value.items():
            if not isinstance(key, str):
                raise ProtocolError("NON_STRING_KEY", path, repr(key))
            pairs.append([key, encode(item, f"{path}/v/{json_pointer_token(key)}/v", depth + 1)])
        return {"t": "obj", "v": pairs}
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise ProtocolError("NAIVE_DATETIME", path)
        ms = value.timestamp() * 1000
        if not ms.is_integer():
            raise ProtocolError("SUB_MILLISECOND_DATE", path)
        return {"t": "date", "v": str(int(round(ms, 6)))}
    if isinstance(value, BaseException):
        return _encode_error(value, path, depth)
    raise ProtocolError("UNSUPPORTED_VALUE", path, type(value).__name__)


def _encode_error(exc: BaseException, path: str, depth: int) -> dict[str, Any]:
    # JS Error.name / Error.message are non-enumerable: they travel in the envelope, never as fields.
    # A Python exception declares the TS-visible name via a ``name`` attribute; otherwise its class
    # name is used. Own instance attributes are the JS own-enumerable properties.
    if isinstance(exc, TsError):
        pairs: list[tuple[str, Any]] = list(exc.fields.items())
    else:
        pairs = [(key, item) for key, item in vars(exc).items() if key != "name"]
    fields = [[key, encode(item, f"{path}/v/fields/{json_pointer_token(key)}/v", depth + 1)]
              for key, item in pairs]
    name = getattr(exc, "name", None)
    return {"t": "err", "v": {"name": name if isinstance(name, str) else type(exc).__name__,
                              "message": str(exc), "fields": fields}}


# ---------------------------------------------------------------- decode (wire -> Python)

def _need_wire(tv: Any, path: str) -> tuple[str, Any]:
    if not isinstance(tv, dict):
        raise ProtocolError("NOT_A_TAGGED_VALUE", path, type(tv).__name__)
    keys = list(tv)
    if keys != ["t", "v"]:
        raise ProtocolError("BAD_TAGGED_SHAPE", path, repr(keys))
    tag = tv["t"]
    if tag not in TAGS:
        raise ProtocolError("UNKNOWN_TAG", path + "/t", repr(tag))
    return tag, tv["v"]


def _check_payload_leaf(payload: Any, tag: str, path: str) -> None:
    if payload is not None:
        raise ProtocolError("BAD_PAYLOAD", path + "/v", f"{tag} payload must be null")


def _str(payload: Any, path: str) -> str:
    if not isinstance(payload, str):
        raise ProtocolError("BAD_PAYLOAD", path, repr(payload))
    return payload


def decode(tv: Any, path: str = "/", depth: int = 0) -> Any:
    """Tagged wire object -> Python value. Strict: rejects unknown tags, malformed payloads,
    duplicate object keys, unsorted/duplicate array indexes and excessive depth."""
    if depth > MAX_DEPTH:
        raise ProtocolError("DEPTH_EXCEEDED", path)
    path = path.rstrip("/")          # the root "/" yields leaf paths like /v, never //v
    tag, payload = _need_wire(tv, path)
    if tag == "undef":
        _check_payload_leaf(payload, tag, path)
        return UNDEFINED
    if tag == "null":
        _check_payload_leaf(payload, tag, path)
        return None
    if tag == "bool":
        if not isinstance(payload, bool):
            raise ProtocolError("BAD_PAYLOAD", path + "/v", repr(payload))
        return payload
    if tag == "num":
        return unpack_double(payload, path + "/v")
    if tag == "int":
        text = _str(payload, path + "/v")
        if not _INT_TEXT.match(text) or text == "-0":
            raise ProtocolError("BAD_PAYLOAD", path + "/v", repr(text))
        return JsBigInt(text)
    if tag == "str":
        return _str(payload, path + "/v")
    if tag == "bytes":
        text = _str(payload, path + "/v")
        try:
            raw = base64.b64decode(text, validate=True)
        except Exception as exc:  # noqa: BLE001 - narrowed to ProtocolError below
            raise ProtocolError("BAD_PAYLOAD", path + "/v", str(exc)) from None
        # Canonical form only: the wire must be what the encoder would emit (same rule as tagged.mjs).
        if base64.b64encode(raw).decode("ascii") != text:
            raise ProtocolError("BAD_PAYLOAD", path + "/v", "non-canonical base64")
        return raw
    if tag == "arr":
        return _decode_array(payload, path, depth)
    if tag == "obj":
        return _decode_pairs(payload, path, depth)
    if tag == "date":
        if payload is None:
            return INVALID_DATE
        text = _str(payload, path + "/v")
        if not _MS_TEXT.match(text) or text == "-0":
            raise ProtocolError("BAD_PAYLOAD", path + "/v", repr(text))
        ms = int(text)
        if abs(ms) > MAX_TIME_CLIP_MS:
            return INVALID_DATE          # same outcome as JS new Date(ms) beyond TimeClip
        try:
            # Arithmetic, not fromtimestamp(): the C library behind it refuses far-future values on Windows.
            return _EPOCH + timedelta(milliseconds=ms)
        except (OverflowError, OSError, ValueError) as exc:
            # Inside the JS range but outside Python's datetime (year > 9999): fail closed, located.
            raise ProtocolError("DATE_OUT_OF_RANGE", path + "/v", f"{ms} ms: {exc}") from None
    # tag == "err"
    if not isinstance(payload, dict) or list(payload) != ["name", "message", "fields"]:
        raise ProtocolError("BAD_PAYLOAD", path + "/v", repr(payload))
    fields = _decode_pairs(payload["fields"], path + "/v/fields", depth)
    return TsError(_str(payload["name"], path + "/v/name"),
                   _str(payload["message"], path + "/v/message"), fields)


def _decode_array(payload: Any, path: str, depth: int) -> list[Any]:
    if not isinstance(payload, dict) or list(payload) != ["n", "items"]:
        raise ProtocolError("BAD_PAYLOAD", path + "/v", repr(payload))
    count = payload["n"]
    if not (_is_int(count) and 0 <= count <= 2**53 - 1):
        raise ProtocolError("BAD_PAYLOAD", path + "/v/n", repr(count))
    if not isinstance(payload["items"], list):
        raise ProtocolError("BAD_PAYLOAD", path + "/v/items", repr(payload["items"]))
    result: list[Any] = [HOLE] * count
    previous = -1
    for position, entry in enumerate(payload["items"]):
        item_path = f"{path}/v/items/{position}"
        if not (isinstance(entry, list) and len(entry) == 2):
            raise ProtocolError("BAD_PAYLOAD", item_path, repr(entry))
        index = entry[0]
        if not (_is_int(index) and 0 <= index < count):
            raise ProtocolError("BAD_INDEX", item_path, repr(index))
        if index <= previous:
            raise ProtocolError("UNSORTED_INDEX", item_path, f"{index} after {previous}")
        previous = index
        result[index] = decode(entry[1], item_path + "/v", depth + 1)
    return result


def _decode_pairs(payload: Any, path: str, depth: int) -> dict[str, Any]:
    if not isinstance(payload, list):
        raise ProtocolError("BAD_PAYLOAD", path + "/v", repr(payload))
    result: dict[str, Any] = {}
    for position, entry in enumerate(payload):
        item_path = f"{path}/v/{position}"
        if not (isinstance(entry, list) and len(entry) == 2):
            raise ProtocolError("BAD_PAYLOAD", item_path, repr(entry))
        key = _str(entry[0], item_path)
        if key in result:
            raise ProtocolError("DUPLICATE_KEY", item_path, repr(key))
        result[key] = decode(entry[1], item_path + "/v", depth + 1)
    return result


def restore(value: Any, path: str = "/") -> Any:
    """decode(encode(value)): identity for every protocol-representable Python value."""
    return decode(encode(value, path), path)


# ---------------------------------------------------------------- strict JSON text

class _RejectedConstant(ValueError):
    """Internal: a NaN/Infinity literal in JSON text. Kept distinct from duplicate-key errors."""


def _reject_constant(name: str) -> Any:
    raise _RejectedConstant(f"non-finite JSON literal {name}")


def _pairs_no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key!r}")
        result[key] = value
    return result


def loads_strict(text: str, path: str = "/") -> Any:
    """``json.loads`` that rejects duplicate keys and NaN/Infinity literals."""
    try:
        return json.loads(text, object_pairs_hook=_pairs_no_duplicates,
                          parse_constant=_reject_constant)
    except json.JSONDecodeError as exc:
        raise ProtocolError("BAD_JSON", path, str(exc)) from None
    except _RejectedConstant as exc:
        raise ProtocolError("NON_FINITE_LITERAL", path, str(exc)) from None
    except ValueError as exc:
        raise ProtocolError("DUPLICATE_KEY", path, str(exc)) from None


def json_pointer_token(token: str) -> str:
    return token.replace("~", "~0").replace("/", "~1")


def canonical_json(value: Any) -> str:
    """Canonical text for digests. Restricted domain: objects with string keys, arrays, strings,
    booleans, null and integers within the JS safe range. No floats — doubles travel as hex."""
    def check(node: Any, path: str) -> None:
        if node is None or isinstance(node, (str, bool)):
            return
        if _is_int(node):
            if abs(node) > 2**53 - 1:
                raise ProtocolError("UNSAFE_INT", path, str(node))
            return
        if isinstance(node, list):
            for index, item in enumerate(node):
                check(item, f"{path}/{index}")
            return
        if isinstance(node, dict):
            for key, item in node.items():
                if not isinstance(key, str) or not all(0x20 <= ord(ch) <= 0x7E for ch in key):
                    raise ProtocolError("NON_ASCII_KEY", path, repr(key))
                check(item, f"{path}/{json_pointer_token(key)}")
            return
        raise ProtocolError("UNSANITIZABLE", path, type(node).__name__)

    check(value, "/")
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False)


def sha256_hex(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("ascii")
    return hashlib.sha256(data).hexdigest()


def digest_of(value: Any) -> str:
    return sha256_hex(canonical_json(value))
