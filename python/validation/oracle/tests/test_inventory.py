"""Inventory verification tests against API.tsv and fixed TS source declarations."""
from __future__ import annotations

from dataclasses import replace

from dh_oracle import inventory


def _pick_api_member(api_rows, by_name, scope_kind):
    """Find (row, member_scope, member_name, path_scope_for_verify) from API.tsv members."""
    for row in api_rows:
        name = row["ts"]
        export = by_name.get(name)
        if export is None:
            continue
        members = inventory.member_index(export)
        for scope_filter, member_name in inventory.api_members(row):
            if scope_kind == "static" and scope_filter != "static":
                continue
            if scope_kind == "bare" and scope_filter is not None:
                continue
            if scope_filter == "static":
                found = [(sc, nm) for (sc, nm) in members if sc == "static" and nm == member_name]
            else:
                found = [(sc, nm) for (sc, nm) in members if nm == member_name]
            if len(found) == 1 and sum(1 for m in export["members"] if m["name"] == member_name) == 1:
                sc, nm = found[0]
                verify_scope = "static" if scope_filter == "static" else None
                return row, sc, nm, verify_scope
    raise AssertionError(f"no API.tsv member matching {scope_kind} found")


def test_reference_inventory_matches_api_tsv_and_source(inv_ref, api_rows, ts_src_dir):
    diffs = inventory.verify_inventory(inv_ref, api_rows, ts_src_dir)
    assert diffs == [], [str(d) for d in diffs]


def test_missing_export_paths(fresh_inv, inv_ref, api_rows, ts_src_dir):
    victim = sorted(r["name"] for r in fresh_inv.exports if r["form"] != "type")[0]
    fresh_inv = replace(fresh_inv, exports=[e for e in fresh_inv.exports if e["name"] != victim])
    expected_path = f"/inventory/exports/{victim}"
    verify_diffs = inventory.verify_inventory(fresh_inv, api_rows, ts_src_dir)
    assert any(d.path == expected_path and d.kind == "missing" for d in verify_diffs)
    member_diffs = inventory.diff_inventory(inv_ref, fresh_inv)
    assert [(d.path, d.kind) for d in member_diffs] == [(expected_path, "missing")]


def test_missing_member_paths_and_static_scope(fresh_inv, inv_ref, api_rows, ts_src_dir):
    by_name = fresh_inv.by_name()
    # 1. bare member from API.tsv -> /inventory/exports/<name>/members/<member> in verify_inventory
    row, sc, nm, _ = _pick_api_member(api_rows, by_name, "bare")
    target = row["ts"]
    for exp in fresh_inv.exports:
        if exp["name"] == target:
            exp["members"] = [m for m in exp["members"] if m["name"] != nm]
    expected_verify = f"/inventory/exports/{target}/members/{nm}"
    vd = inventory.verify_inventory(fresh_inv, api_rows, ts_src_dir)
    assert any(d.path == expected_verify and d.kind == "missing" for d in vd), expected_verify

    # diff_inventory (member_index keyed by scope) locates exact <scope>:<member>
    member_diffs = inventory.diff_inventory(inv_ref, fresh_inv)
    assert [(d.path, d.kind) for d in member_diffs] == [
        (f"/inventory/exports/{target}/members/{sc}:{nm}", "missing")]

    # 2. static-scoped member from API.tsv -> /inventory/exports/<name>/members/static:<member>
    row2, sc2, nm2, vscope2 = _pick_api_member(api_rows, by_name, "static")
    assert vscope2 == "static" and sc2 == "static"
    target2 = row2["ts"]
    fresh_inv = replace(fresh_inv, exports=[
        {**e, "members": [m for m in e["members"] if not (m["scope"] == "static" and m["name"] == nm2)]}
        if e["name"] == target2 else e for e in fresh_inv.exports
    ])
    expected_static_verify = f"/inventory/exports/{target2}/members/static:{nm2}"
    vd2 = inventory.verify_inventory(fresh_inv, api_rows, ts_src_dir)
    assert any(d.path == expected_static_verify and d.kind == "missing" for d in vd2), expected_static_verify
    member_diffs2 = inventory.diff_inventory(inv_ref, fresh_inv)
    assert (f"/inventory/exports/{target2}/members/static:{nm2}", "missing") in [
        (d.path, d.kind) for d in member_diffs2]


def test_form_mismatch_paths(fresh_inv, inv_ref, api_rows, ts_src_dir):
    victim = next(r for r in fresh_inv.exports if r["form"] == "class")
    name = victim["name"]
    victim["form"] = "function"
    vd = inventory.verify_inventory(fresh_inv, api_rows, ts_src_dir)
    assert any(d.path == f"/inventory/exports/{name}/form" and d.kind == "unequal" for d in vd)
    md = inventory.diff_inventory(inv_ref, fresh_inv)
    assert [(d.path, d.kind) for d in md] == [(f"/inventory/exports/{name}/form", "unequal")]


def test_count_mismatch_values_path(fresh_inv, api_rows, ts_src_dir):
    victim = next(r["name"] for r in fresh_inv.exports if r["form"] != "type")
    fresh_inv = replace(fresh_inv, exports=[e for e in fresh_inv.exports if e["name"] != victim])
    vd = inventory.verify_inventory(fresh_inv, api_rows, ts_src_dir)
    count_diffs = [d for d in vd if d.path == "/inventory/count/values"]
    assert len(count_diffs) == 1 and count_diffs[0].kind == "unequal"
    assert count_diffs[0].expected == inventory.EXPECTED_VALUES and count_diffs[0].actual == inventory.EXPECTED_VALUES - 1

    # types count too
    fresh_inv2 = replace(fresh_inv)
    type_victim = next(r["name"] for r in fresh_inv2.exports if r["form"] == "type")
    fresh_inv2 = replace(fresh_inv2, exports=[e for e in fresh_inv2.exports if e["name"] != type_victim])
    vd2 = inventory.verify_inventory(fresh_inv2, api_rows, ts_src_dir)
    assert any(d.path == "/inventory/count/types" and d.kind == "unequal" for d in vd2)


def test_diff_inventory_member_fields_and_render(inv_ref, fresh_inv):
    # member signature change located at /inventory/exports/<name>/members/<scope>:<member>/signature
    target = next(e for e in fresh_inv.exports if e["members"])
    m0 = target["members"][0]
    m0["signature"] = m0["signature"] + " /* changed */"
    diffs = inventory.diff_inventory(inv_ref, fresh_inv)
    prefix = f"/inventory/exports/{target['name']}/members/{m0['scope']}:{m0['name']}"
    assert any(d.path.startswith(prefix) for d in diffs)
    assert all(d.path.startswith(f"/inventory/exports/{target['name']}") for d in diffs)
    rendered = inventory.render_inventory(inv_ref, names=[target["name"]])
    assert target["name"] in rendered and len(rendered.splitlines()) >= 2
