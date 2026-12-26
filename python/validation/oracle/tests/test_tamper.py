"""Tamper-evidence tests against real reference records and real inventory.

Every tamper must produce non-empty diffs whose paths match the exact location of the tamper.
Diffs are computed unfiltered by ``compare`` / ``inventory`` and checked by exact path sets.
"""
from __future__ import annotations

import copy

import pytest

from dh_oracle import compare, inventory, observe, records, tagged

from oracle_helpers import ORACLE_DIR, REFERENCE_DIR


def _load_real():
    wl = records.load_doubles_whitelist(ORACLE_DIR / "scenarios" / "doubles.json")
    return records.load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=wl)


def _spread(seq, n=5):
    if len(seq) <= n:
        return list(seq)
    return [seq[round(i * (len(seq) - 1) / (n - 1))] for i in range(n)]


_REAL = _load_real()
_INV = inventory.load_inventory(REFERENCE_DIR / "inventory.json")

_THROW_ERR_CASES = _spread(sorted(r.case for r in _REAL
                                  if r.expected.kind == "throw" and r.expected.value["t"] == "err"), 6)
_NUM_ARR_CASES = _spread(sorted(
    r.case for r in _REAL
    if r.expected.kind == "return" and r.expected.value["t"] == "arr"
    and any(item_tv["t"] == "num" for _idx, item_tv in r.expected.value["v"]["items"])), 6)
_BY_CASE = {r.case: r for r in _REAL}
_EXPORT_NAMES = _spread(sorted(r["name"] for r in _INV.exports), 5)

_STATIC_MEMBERS = [(e["name"], m["scope"], m["name"]) for e in _INV.exports for m in e["members"]
                   if m["scope"] == "static"]
_OTHER_MEMBERS = [(e["name"], m["scope"], m["name"]) for e in _INV.exports for m in e["members"]
                  if m["scope"] != "static"]
_MEMBER_CASES = _spread(_STATIC_MEMBERS, 2) + _spread(_OTHER_MEMBERS, 4)


@pytest.mark.parametrize("case_name", _THROW_ERR_CASES)
def test_tamper_error_code_located_at_message(case_name):
    r = _BY_CASE[case_name]
    t = copy.deepcopy(r.expected.to_wire())
    old_msg = t["value"]["v"]["message"]
    t["value"]["v"]["message"] = old_msg + "_TAMPERED"
    tampered = records.observation_from_wire(t, "/tampered")
    diffs = compare.diff_observation(r.expected, tampered)
    assert len(diffs) > 0
    assert [(d.path, d.kind) for d in diffs] == [("/value/v/message", "unequal")]


@pytest.mark.parametrize("case_name", _THROW_ERR_CASES)
def test_tamper_error_downgraded_to_return_located_at_value_tag(case_name):
    r = _BY_CASE[case_name]
    t = copy.deepcopy(r.expected.to_wire())
    t["kind"] = "return"
    t["value"] = tagged.encode("ok")
    tampered = records.observation_from_wire(t, "/tampered")

    diffs = compare.diff_observation(r.expected, tampered)
    assert len(diffs) > 0
    assert {d.path for d in diffs} == {"/kind", "/value/t"}
    value_tag_diffs = [d for d in diffs if d.path == "/value/t"]
    assert len(value_tag_diffs) == 1 and value_tag_diffs[0].kind == "tag"

    # pure value-level comparison isolates exactly /value/t
    v_diffs = compare.diff_tagged(r.expected.value, tampered.value, "/value")
    assert [(d.path, d.kind) for d in v_diffs] == [("/value/t", "tag")]

    # candidate observation comparator uses /actual prefix
    obs_diffs = observe.compare_case(r, tampered)
    assert {d.path for d in obs_diffs} == {"/actual/kind", "/actual/value/t"}


@pytest.mark.parametrize("case_name", _spread(sorted(r.case for r in _REAL), 6))
def test_tamper_duplicate_effect_located_at_actual_1(case_name):
    r = _BY_CASE[case_name]
    # Tamper on a real record: duplicate an external effect entry at index 1.
    base = copy.deepcopy(r.expected.to_wire())
    base["effects"] = [["exit", 1]]
    actual = copy.deepcopy(r.expected.to_wire())
    actual["effects"] = [["exit", 1], ["exit", 1]]
    expected_obs = records.observation_from_wire(base, "/base")
    actual_obs = records.observation_from_wire(actual, "/actual-obs")

    diffs = compare.diff_observation(expected_obs, actual_obs)
    assert len(diffs) > 0
    assert [(d.path, d.kind) for d in diffs] == [("/effects/actual/1", "duplicate")]

    # Also starting from the unmodified real record's observation: duplicate reported at exact path.
    raw_diffs = compare.diff_observation(r.expected, actual_obs)
    assert any(d.path == "/effects/actual/1" and d.kind == "duplicate" for d in raw_diffs)
    assert all(d.path.startswith("/effects/") for d in raw_diffs)


@pytest.mark.parametrize("case_name", _NUM_ARR_CASES)
def test_tamper_state_value_located_at_items_index(case_name):
    r = _BY_CASE[case_name]
    items = r.expected.value["v"]["items"]
    idx, item_tv = next((idx, tv) for idx, tv in items if tv["t"] == "num")
    t = copy.deepcopy(r.expected.to_wire())
    new_items = []
    for i, tv in t["value"]["v"]["items"]:
        if i == idx:
            new_items.append([i, tagged.encode(tagged.decode(tv) + 1.0)])
        else:
            new_items.append([i, tv])
    t["value"]["v"]["items"] = new_items
    tampered = records.observation_from_wire(t, "/tampered")

    diffs = compare.diff_observation(r.expected, tampered)
    assert len(diffs) > 0
    assert [(d.path, d.kind) for d in diffs] == [(f"/value/v/items/{idx}/v", "unequal")]


@pytest.mark.parametrize("name", _EXPORT_NAMES)
def test_tamper_missing_export_inventory_paths(name):
    tampered = inventory.Inventory(_INV.ts_sha, _INV.source,
                                   [e for e in copy.deepcopy(_INV.exports) if e["name"] != name])
    d_diffs = inventory.diff_inventory(_INV, tampered)
    assert len(d_diffs) == 1 and d_diffs[0].path == f"/inventory/exports/{name}"


@pytest.mark.parametrize("exp_name,scope,member", _MEMBER_CASES)
def test_tamper_missing_member_inventory_paths(exp_name, scope, member):
    new_exports = copy.deepcopy(_INV.exports)
    for e in new_exports:
        if e["name"] == exp_name:
            e["members"] = [m for m in e["members"]
                            if not (m["scope"] == scope and m["name"] == member)]
    tampered = inventory.Inventory(_INV.ts_sha, _INV.source, new_exports)
    d_diffs = inventory.diff_inventory(_INV, tampered)
    expected_path = f"/inventory/exports/{exp_name}/members/{scope}:{member}"
    assert len(d_diffs) == 1 and d_diffs[0].path == expected_path and d_diffs[0].kind == "missing"
