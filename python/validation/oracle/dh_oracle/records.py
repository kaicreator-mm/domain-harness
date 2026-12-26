"""Reference records (JSONL) — strict loader, observation model and digest. See ../PROTOCOL.md."""
from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import tagged
from .tagged import ProtocolError

RECORD_PROTOCOL = "dh-oracle/record/v1"
SHA40 = re.compile(r"^[0-9a-f]{40}$")
KINDS = ("return", "throw")
OBSERVATION_KEYS = ("kind", "value", "events", "effects", "cost", "clock", "ids", "authz")
RECORD_KEYS = ("protocol", "case", "scenario", "doubles", "input", "env", "ts_sha", "expected",
               "manual", "digest")
MANUAL_KEYS = ("note", *OBSERVATION_KEYS)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _need_str(node: Any, path: str) -> str:
    if not isinstance(node, str):
        raise ProtocolError("BAD_RECORD", path, f"expected string, got {type(node).__name__}")
    return node


def _need_list(node: Any, path: str) -> list[Any]:
    if not isinstance(node, list):
        raise ProtocolError("BAD_RECORD", path, f"expected list, got {type(node).__name__}")
    return node


@dataclass(frozen=True)
class Observation:
    """One observed execution: what came back, what was logged, what touched the outside world."""

    kind: str                                   # "return" | "throw"
    value: dict[str, Any]                       # tagged wire value (return value or thrown error)
    events: list[tuple[int, str, dict[str, Any]]] = field(default_factory=list)  # (seq, name, payload)
    effects: list[tuple[str, int]] = field(default_factory=list)                # (name, count)
    cost: dict[str, int] = field(default_factory=dict)                          # calls / units …
    clock: list[int] = field(default_factory=list)                              # fake-clock ticks consumed
    ids: list[str] = field(default_factory=list)                                # fake ids handed out
    authz: list[tuple[str, bool]] = field(default_factory=list)                 # (scope, allowed)

    def to_wire(self) -> dict[str, Any]:
        """A detached wire copy: mutating it never aliases the observation it came from."""
        return {
            "kind": self.kind,
            "value": copy.deepcopy(self.value),
            "events": [[seq, name, copy.deepcopy(payload)] for seq, name, payload in self.events],
            "effects": [[name, count] for name, count in self.effects],
            "cost": dict(self.cost),
            "clock": list(self.clock),
            "ids": list(self.ids),
            "authz": [[scope, allowed] for scope, allowed in self.authz],
        }


def _cost_pairs(node: Any, path: str) -> dict[str, int]:
    if not isinstance(node, dict):
        raise ProtocolError("BAD_RECORD", path, "cost must be an object")
    for key, value in node.items():
        if not (isinstance(key, str) and key.isascii() and _is_int(value) and 0 <= value <= 2**53 - 1):
            raise ProtocolError("BAD_RECORD", f"{path}/{key}", "cost entries must be non-negative safe ints")
    return dict(node)


def observation_from_wire(node: Any, path: str, *, partial: bool = False) -> Observation:
    """Validate an observation object. ``partial`` allows missing keys (manual expectations)."""
    if not isinstance(node, dict):
        raise ProtocolError("BAD_RECORD", path, "observation must be an object")
    unknown = set(node) - set(OBSERVATION_KEYS)
    if unknown:
        raise ProtocolError("BAD_RECORD", path, f"unknown observation keys {sorted(unknown)}")
    if not partial and set(node) != set(OBSERVATION_KEYS):
        raise ProtocolError("BAD_RECORD", path, f"observation must have exactly {OBSERVATION_KEYS}")
    get = node.get
    kind = get("kind", "return")
    if kind not in KINDS:
        raise ProtocolError("BAD_RECORD", path + "/kind", repr(kind))
    value = get("value")
    if value is not None:
        tagged.decode(value, path + "/value")          # strict validation; wire form is kept
    else:
        value = {"t": "null", "v": None}
    events: list[tuple[int, str, dict[str, Any]]] = []
    for position, entry in enumerate(_need_list(get("events", []), path + "/events")):
        entry_path = f"{path}/events/{position}"
        if not (isinstance(entry, list) and len(entry) == 3):
            raise ProtocolError("BAD_RECORD", entry_path, "event must be [seq, name, payload]")
        if not (_is_int(entry[0]) and entry[0] == position):
            raise ProtocolError("BAD_RECORD", entry_path, "event seq must equal its position")
        tagged.decode(entry[2], entry_path + "/2")
        events.append((entry[0], _need_str(entry[1], entry_path + "/1"), entry[2]))
    effects: list[tuple[str, int]] = []
    for position, entry in enumerate(_need_list(get("effects", []), path + "/effects")):
        entry_path = f"{path}/effects/{position}"
        if not (isinstance(entry, list) and len(entry) == 2):
            raise ProtocolError("BAD_RECORD", entry_path, "effect must be [name, count]")
        if not (_is_int(entry[1]) and 0 <= entry[1] <= 2**53 - 1):
            raise ProtocolError("BAD_RECORD", entry_path + "/1", "effect count must be a non-negative safe int")
        effects.append((_need_str(entry[0], entry_path + "/0"), entry[1]))
    cost = _cost_pairs(get("cost", {}), path + "/cost")
    clock: list[int] = []
    for position, tick in enumerate(_need_list(get("clock", []), path + "/clock")):
        if not (_is_int(tick) and abs(tick) <= 2**53 - 1):
            raise ProtocolError("BAD_RECORD", f"{path}/clock/{position}", repr(tick))
        clock.append(tick)
    ids = [_need_str(item, f"{path}/ids/{position}")
           for position, item in enumerate(_need_list(get("ids", []), path + "/ids"))]
    authz: list[tuple[str, bool]] = []
    for position, entry in enumerate(_need_list(get("authz", []), path + "/authz")):
        entry_path = f"{path}/authz/{position}"
        if not (isinstance(entry, list) and len(entry) == 2 and isinstance(entry[1], bool)):
            raise ProtocolError("BAD_RECORD", entry_path, "authz entry must be [scope, allowed]")
        authz.append((_need_str(entry[0], entry_path + "/0"), entry[1]))
    return Observation(kind, value, events, effects, cost, clock, ids, authz)


@dataclass(frozen=True)
class Record:
    case: str
    scenario: str
    doubles: dict[str, Any]
    input: list[dict[str, Any]]      # normalized: positional arguments, one tagged value each
    env: dict[str, Any]
    ts_sha: str
    expected: Observation
    manual: dict[str, Any] | None
    digest: str
    line: int
    raw_input: Any = None            # wire form of ``input`` (single tagged value or list); digest input

    def digest_payload(self) -> dict[str, Any]:
        return {"case": self.case, "scenario": self.scenario, "doubles": self.doubles,
                "input": self.raw_input if self.raw_input is not None else self.input,
                "expected": self.expected.to_wire(), "manual": self.manual}


def load_doubles_whitelist(path: str | Path) -> dict[str, set[str]]:
    """Registered test doubles: name -> allowed parameter keys (besides ``name``)."""
    data = tagged.loads_strict(Path(path).read_text(encoding="utf-8"), "/doubles")
    if not isinstance(data, dict) or set(data) != {"doubles"} or not isinstance(data["doubles"], list):
        raise ProtocolError("BAD_WHITELIST", "/doubles", "expected {\"doubles\": [...]}")
    whitelist: dict[str, set[str]] = {}
    for position, entry in enumerate(data["doubles"]):
        entry_path = f"/doubles/{position}"
        if not (isinstance(entry, dict) and set(entry) == {"name", "params"}
                and isinstance(entry["params"], list)):
            raise ProtocolError("BAD_WHITELIST", entry_path, "expected {name, params}")
        name = _need_str(entry["name"], entry_path + "/name")
        if name in whitelist:
            raise ProtocolError("BAD_WHITELIST", entry_path + "/name", f"duplicate {name}")
        whitelist[name] = {_need_str(p, entry_path + "/params") for p in entry["params"]}
    return whitelist


def _validate_doubles(node: Any, path: str, whitelist: dict[str, set[str]] | None) -> dict[str, Any]:
    if not isinstance(node, dict):
        raise ProtocolError("BAD_RECORD", path, "doubles must be an object")
    for role, spec in node.items():
        role_path = f"{path}/{role}"
        if not (isinstance(spec, dict) and isinstance(spec.get("name"), str)):
            raise ProtocolError("BAD_RECORD", role_path, "double spec must be {name, ...params}")
        name = spec["name"]
        if whitelist is not None and name not in whitelist:
            raise ProtocolError("UNREGISTERED_DOUBLE", role_path + "/name", name)
        allowed = {"name", *whitelist[name]} if whitelist is not None else set(spec)
        extra = set(spec) - allowed
        if extra:
            raise ProtocolError("BAD_RECORD", role_path, f"unknown params {sorted(extra)} for {name}")
        tagged.canonical_json({k: v for k, v in spec.items()})   # doubles must be digestible
    return node


def parse_record(text: str, line: int, *, whitelist: dict[str, set[str]] | None = None,
                 seen_cases: set[str] | None = None) -> Record:
    path = f"/line/{line}"
    node = tagged.loads_strict(text, path)
    if not isinstance(node, dict) or set(node) != set(RECORD_KEYS):
        raise ProtocolError("BAD_RECORD", path, f"record keys must be exactly {RECORD_KEYS}")
    if node["protocol"] != RECORD_PROTOCOL:
        raise ProtocolError("BAD_RECORD", path + "/protocol", repr(node["protocol"]))
    case = _need_str(node["case"], path + "/case")
    if not case or case != case.strip() or any(ch.isspace() for ch in case):
        raise ProtocolError("BAD_RECORD", path + "/case", repr(case))
    if seen_cases is None:
        seen_cases = set()
    if case in seen_cases:
        raise ProtocolError("DUPLICATE_CASE", path + "/case", case)
    seen_cases.add(case)
    scenario = _need_str(node["scenario"], path + "/scenario")
    doubles = _validate_doubles(node["doubles"], path + "/doubles", whitelist)
    raw_input = node["input"]
    inputs = raw_input if isinstance(raw_input, list) else [raw_input]
    if not isinstance(raw_input, (list, dict)):
        raise ProtocolError("BAD_RECORD", path + "/input", "input must be a tagged value or a list of them")
    for position, item in enumerate(inputs):
        tagged.decode(item, f"{path}/input/{position}" if isinstance(raw_input, list) else path + "/input")
    env = node["env"]
    if not isinstance(env, dict):
        raise ProtocolError("BAD_RECORD", path + "/env", "env must be an object")
    for key, value in env.items():
        if not (isinstance(key, str) and key.isascii() and isinstance(value, (str, int, bool)) and not isinstance(value, float)):
            raise ProtocolError("BAD_RECORD", f"{path}/env/{key}", "env values are ASCII-keyed str/int/bool")
    ts_sha = _need_str(node["ts_sha"], path + "/ts_sha")
    if not SHA40.match(ts_sha):
        raise ProtocolError("BAD_RECORD", path + "/ts_sha", ts_sha)
    expected = observation_from_wire(node["expected"], path + "/expected")
    manual_node = node["manual"]
    manual: dict[str, Any] | None = None
    if manual_node is not None:
        if not isinstance(manual_node, dict) or not manual_node:
            raise ProtocolError("BAD_RECORD", path + "/manual", "manual must be null or a non-empty object")
        unknown = set(manual_node) - set(MANUAL_KEYS)
        if unknown:
            raise ProtocolError("BAD_RECORD", path + "/manual", f"unknown manual keys {sorted(unknown)}")
        observation_from_wire({k: v for k, v in manual_node.items() if k != "note"},
                              path + "/manual", partial=True)
        manual = manual_node
    digest = _need_str(node["digest"], path + "/digest")
    record = Record(case, scenario, doubles, inputs, env, ts_sha, expected, manual, digest, line, raw_input)
    actual_digest = tagged.digest_of(record.digest_payload())
    if actual_digest != digest:
        raise ProtocolError("DIGEST_MISMATCH", path + "/digest", f"recorded {digest} recomputed {actual_digest}")
    return record


def parse_jsonl(text: str, *, whitelist: dict[str, set[str]] | None = None) -> list[Record]:
    """Parse a whole JSONL document. Every structural deviation is located to line and field."""
    if "\r" in text:
        raise ProtocolError("BAD_JSONL", "/", "CR is not allowed; records are LF-terminated")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    records: list[Record] = []
    seen: set[str] = set()
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            raise ProtocolError("BAD_JSONL", f"/line/{number}", "blank line")
        records.append(parse_record(line, number, whitelist=whitelist, seen_cases=seen))
    return records


def load_records(path: str | Path, *, whitelist: dict[str, set[str]] | None = None) -> list[Record]:
    return parse_jsonl(Path(path).read_bytes().decode("utf-8"), whitelist=whitelist)


def manual_mismatches(record: Record, diff_manual) -> list[Any]:
    """Convenience for callers: manual expectations that the TS reference does not meet."""
    if record.manual is None:
        return []
    return diff_manual(record.manual, record.expected)


def dumps_compact(node: Any) -> str:
    return json.dumps(node, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
