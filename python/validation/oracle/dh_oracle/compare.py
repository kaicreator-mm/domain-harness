"""Comparator: located differences between expected and actual. See ../PROTOCOL.md.

Every difference is reported as a ``Diff`` whose ``path`` points at the exact field
(JSON-pointer style, e.g. ``/expected/value/v/fields/code/v``). A comparison with no diffs means
the two observations agree on every recorded field; nothing is approximated or ignored.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from .records import Observation, dumps_compact

MAX_SHOW = 160


@dataclass(frozen=True)
class Diff:
    path: str
    kind: str            # tag | missing | extra | unequal | duplicate
    expected: Any
    actual: Any

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        return f"{self.kind} {self.path}: expected={self.expected!r} actual={self.actual!r}"


def show(value: Any) -> Any:
    """Compact, bounded rendering of a wire value for diff output."""
    if value is None or isinstance(value, (bool, int, str)):
        text = repr(value)
    else:
        text = dumps_compact(value)
    return text if len(text) <= MAX_SHOW else text[: MAX_SHOW - 1] + "…"


def diff_tagged(expected: dict[str, Any], actual: dict[str, Any], path: str) -> list[Diff]:
    """Compare two tagged wire values. Objects compare by key (order-insensitive); arrays by index."""
    tag_e, tag_a = expected["t"], actual["t"]
    if tag_e != tag_a:
        return [Diff(path + "/t", "tag", tag_e, tag_a)]
    ve, va = expected["v"], actual["v"]
    if tag_e in ("undef", "null", "bool", "num", "int", "str", "bytes", "date"):
        return [] if ve == va else [Diff(path + "/v", "unequal", show(ve), show(va))]
    if tag_e == "arr":
        out: list[Diff] = []
        if ve["n"] != va["n"]:
            out.append(Diff(path + "/v/n", "unequal", ve["n"], va["n"]))
        expected_items = {index: item for index, item in ve["items"]}
        actual_items = {index: item for index, item in va["items"]}
        for index in sorted(set(expected_items) | set(actual_items)):
            item_path = f"{path}/v/items/{index}"
            if index not in actual_items:
                out.append(Diff(item_path, "missing", show(expected_items[index]), None))
            elif index not in expected_items:
                out.append(Diff(item_path, "extra", None, show(actual_items[index])))
            else:
                # `/v/items/<i>` names the element's tagged value; leaf diffs extend it with `/v`.
                out += diff_tagged(expected_items[index], actual_items[index], item_path)
        return out
    if tag_e == "obj":
        return diff_pairs(ve, va, path + "/v")
    # err
    out = []
    if ve["name"] != va["name"]:
        out.append(Diff(path + "/v/name", "unequal", ve["name"], va["name"]))
    if ve["message"] != va["message"]:
        out.append(Diff(path + "/v/message", "unequal", show(ve["message"]), show(va["message"])))
    out += diff_pairs(ve["fields"], va["fields"], path + "/v/fields")
    return out


def diff_pairs(expected: list, actual: list, path: str) -> list[Diff]:
    expected_map = {key: value for key, value in expected}
    actual_map = {key: value for key, value in actual}
    out: list[Diff] = []
    for position, (key, _value) in enumerate(expected):
        if sum(1 for k, _v in expected if k == key) > 1:
            out.append(Diff(f"{path}/{position}", "duplicate", key, None))
    for position, (key, _value) in enumerate(actual):
        if sum(1 for k, _v in actual if k == key) > 1:
            out.append(Diff(f"{path}/{position}", "duplicate", None, key))
    for key in sorted(set(expected_map) | set(actual_map)):
        key_path = f"{path}/{key.replace('~', '~0').replace('/', '~1')}"
        if key not in actual_map:
            out.append(Diff(key_path, "missing", show(expected_map[key]), None))
        elif key not in expected_map:
            out.append(Diff(key_path, "extra", None, show(actual_map[key])))
        else:
            # `/v/<key>` names the property's tagged value; leaf diffs extend it with `/v`.
            out += diff_tagged(expected_map[key], actual_map[key], key_path)
    return out


def diff_effects(expected: list[tuple[str, int]], actual: list[tuple[str, int]], path: str) -> list[Diff]:
    out: list[Diff] = []
    for side, items in (("expected", expected), ("actual", actual)):
        names = [name for name, _count in items]
        for position, name in enumerate(names):
            if names.index(name) != position:
                out.append(Diff(f"{path}/{side}/{position}", "duplicate", name if side == "expected" else None,
                                name if side == "actual" else None))
    expected_map, actual_map = dict(expected), dict(actual)
    for name in sorted(set(expected_map) | set(actual_map)):
        if name not in actual_map:
            out.append(Diff(f"{path}/{name}", "missing", expected_map[name], None))
        elif name not in expected_map:
            out.append(Diff(f"{path}/{name}", "extra", None, actual_map[name]))
        elif expected_map[name] != actual_map[name]:
            out.append(Diff(f"{path}/{name}", "unequal", expected_map[name], actual_map[name]))
    return out


def diff_events(expected: list[tuple[int, str, dict]], actual: list[tuple[int, str, dict]], path: str) -> list[Diff]:
    out: list[Diff] = []
    for index in range(max(len(expected), len(actual))):
        if index >= len(actual):
            out.append(Diff(f"{path}/{index}", "missing", expected[index][1], None))
        elif index >= len(expected):
            out.append(Diff(f"{path}/{index}", "extra", None, actual[index][1]))
        else:
            if expected[index][1] != actual[index][1]:
                out.append(Diff(f"{path}/{index}/name", "unequal", expected[index][1], actual[index][1]))
            out += diff_tagged(expected[index][2], actual[index][2], f"{path}/{index}/payload")
    return out


def diff_scalar_list(expected: list, actual: list, path: str) -> list[Diff]:
    out: list[Diff] = []
    for index in range(max(len(expected), len(actual))):
        if index >= len(actual):
            out.append(Diff(f"{path}/{index}", "missing", expected[index], None))
        elif index >= len(expected):
            out.append(Diff(f"{path}/{index}", "extra", None, actual[index]))
        elif expected[index] != actual[index]:
            out.append(Diff(f"{path}/{index}", "unequal", expected[index], actual[index]))
    return out


def diff_cost(expected: dict[str, int], actual: dict[str, int], path: str) -> list[Diff]:
    out: list[Diff] = []
    for key in sorted(set(expected) | set(actual)):
        if key not in actual:
            out.append(Diff(f"{path}/{key}", "missing", expected[key], None))
        elif key not in expected:
            out.append(Diff(f"{path}/{key}", "extra", None, actual[key]))
        elif expected[key] != actual[key]:
            out.append(Diff(f"{path}/{key}", "unequal", expected[key], actual[key]))
    return out


def diff_authz(expected: list[tuple[str, bool]], actual: list[tuple[str, bool]], path: str) -> list[Diff]:
    expected_map, actual_map = dict(expected), dict(actual)
    out: list[Diff] = []
    for scope in sorted(set(expected_map) | set(actual_map)):
        if scope not in actual_map:
            out.append(Diff(f"{path}/{scope}", "missing", expected_map[scope], None))
        elif scope not in expected_map:
            out.append(Diff(f"{path}/{scope}", "extra", None, actual_map[scope]))
        elif expected_map[scope] is not actual_map[scope]:
            out.append(Diff(f"{path}/{scope}", "unequal", expected_map[scope], actual_map[scope]))
    return out


_PARTS = {
    "events": lambda e, a, p: diff_events(e.events, a.events, p + "/events"),
    "effects": lambda e, a, p: diff_effects(e.effects, a.effects, p + "/effects"),
    "cost": lambda e, a, p: diff_cost(e.cost, a.cost, p + "/cost"),
    "clock": lambda e, a, p: diff_scalar_list(e.clock, a.clock, p + "/clock"),
    "ids": lambda e, a, p: diff_scalar_list(e.ids, a.ids, p + "/ids"),
    "authz": lambda e, a, p: diff_authz(e.authz, a.authz, p + "/authz"),
}


def diff_observation(expected: Observation, actual: Observation, path: str = "") -> list[Diff]:
    """Full comparison. ``path`` prefixes every reported location (e.g. ``/actual``)."""
    out: list[Diff] = []
    if expected.kind != actual.kind:
        out.append(Diff(path + "/kind", "unequal", expected.kind, actual.kind))
    out += diff_tagged(expected.value, actual.value, path + "/value")
    for key, fn in _PARTS.items():
        out += fn(expected, actual, path)
    return out


def diff_manual(manual: dict[str, Any], expected: Observation) -> list[Diff]:
    """Hand expectation against the TS reference. Only the keys present in ``manual`` are checked,
    so an expectation may pin exactly the fields it was written to prove."""
    out: list[Diff] = []
    path = "/expected"
    if "kind" in manual and manual["kind"] != expected.kind:
        out.append(Diff(path + "/kind", "unequal", manual["kind"], expected.kind))
    if manual.get("value") is not None:
        out += diff_tagged(manual["value"], expected.value, path + "/value")
    for key, fn in _PARTS.items():
        if key in manual:
            out += fn(observation_from_partial(manual), expected, path)
    return out


def observation_from_partial(manual: dict[str, Any]) -> Observation:
    from .records import observation_from_wire  # local import to avoid a cycle at import time

    return observation_from_wire({k: v for k, v in manual.items() if k != "note"}, "/manual", partial=True)


def summarize(diffs: Iterable[Diff]) -> str:
    items = list(diffs)
    if not items:
        return "no differences"
    shown = "; ".join(str(d) for d in items[:20])
    return shown + (f"; … +{len(items) - 20} more" if len(items) > 20 else "")
