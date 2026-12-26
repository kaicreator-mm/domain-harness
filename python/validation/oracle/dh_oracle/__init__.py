"""dh_oracle — reference behaviour and comparator for the DomainHarness Python port (task A01).

Public entry points (see PROTOCOL.md for the normative contract):

- ``tagged``    tagged value protocol v1: encode/decode (UNDEFINED / HOLE / JsBigInt), strict JSON, canonical digests
- ``records``   strict JSONL reference-record loader and observation model
- ``compare``   field-located differences (values, events, effects, cost, clock, ids, authz)
- ``inventory`` TS public-surface inventory vs API.tsv, and reference-vs-candidate diffs
"""
from . import compare, inventory, records, tagged
from .compare import Diff, diff_manual, diff_observation, diff_tagged, summarize
from .inventory import diff_inventory
from .records import Observation, Record, load_records, parse_jsonl, parse_record
from .tagged import (HOLE, INVALID_DATE, NAN_BITS, PROTOCOL, UNDEFINED, JsBigInt, ProtocolError, TsError,
                     canonical_json, decode, digest_of, encode, loads_strict, pack_double,
                     sha256_hex, unpack_double, utf16_length, utf16_units)

__all__ = [
    "HOLE", "INVALID_DATE", "JsBigInt", "NAN_BITS", "PROTOCOL", "UNDEFINED", "Diff", "Observation", "ProtocolError",
    "Record", "TsError", "canonical_json", "compare", "decode", "digest_of", "diff_inventory",
    "diff_manual", "diff_observation", "diff_tagged", "encode", "inventory", "load_records",
    "pack_double", "parse_jsonl", "parse_record", "records", "sha256_hex", "summarize", "tagged",
    "unpack_double", "utf16_length", "utf16_units",
]
