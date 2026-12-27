"""W01 actor reference integrity: manifest families cross-check against the records.

HYG3b G (CTRL-OBS-15): the actor reference has ``reference/manifest.json`` with a
``families`` histogram, but no test read it - a family counter drift (or moving cases
between families with the total unchanged) could not fail any test (the HYG2 Validation
injection (p) slipped through exactly this way). Same scope as
``python/tests/session/test_reference_integrity.py`` and
``python/tests/http/test_reference_files.py::test_manifest_families_equal_record_histogram``,
with two built-in negative examples.
"""
from __future__ import annotations

import json
from typing import Any

from dh_oracle import load_records, records

from .conftest import REFERENCE_DIR, WHITELIST_PATH

_MANIFEST_PATH = REFERENCE_DIR / "manifest.json"
_RECORDS_A_PATH = REFERENCE_DIR / "ts-record-a.jsonl"
_RECORDS_B_PATH = REFERENCE_DIR / "ts-record-b.jsonl"


def _whitelist() -> dict[str, set[str]]:
    return records.load_doubles_whitelist(WHITELIST_PATH)


def _family_histogram(recs: list[Any]) -> dict[str, int]:
    out: dict[str, int] = {}
    for record in recs:
        out[record.scenario] = out.get(record.scenario, 0) + 1
    return out


def _cross_check(manifest: dict[str, Any], hist_a: dict[str, int], hist_b: dict[str, int], total_a: int, total_b: int) -> None:
    """manifest 的 ``families`` 必须与 a / b 两份记录按 ``record.scenario`` 统计的族直方图
    逐项一致，且各项之和等于记录条数（CTRL-OBS-15 的注入面：族计数被改、两族互挪都不得
    静默通过）。"""
    families = manifest.get("families")
    assert isinstance(families, dict), "manifest.families must be a JSON object"
    assert families == hist_a, f"manifest={families} records-a={hist_a}"
    assert families == hist_b, f"manifest={families} records-b={hist_b}"
    assert sum(families.values()) == total_a == total_b, (
        f"sum={sum(families.values())} a={total_a} b={total_b}"
    )


def test_manifest_families_equal_record_histogram_for_a_and_b() -> None:
    manifest = json.loads(_MANIFEST_PATH.read_text(encoding="utf-8"))
    wl = _whitelist()
    recs_a = load_records(_RECORDS_A_PATH, whitelist=wl)
    recs_b = load_records(_RECORDS_B_PATH, whitelist=wl)
    _cross_check(manifest, _family_histogram(recs_a), _family_histogram(recs_b), len(recs_a), len(recs_b))


def test_negative_family_count_minus_one_fails_cross_check() -> None:
    """负例自证 1：某族计数 -1（75 → 74）必须失败。"""
    manifest = json.loads(_MANIFEST_PATH.read_text(encoding="utf-8"))
    wl = _whitelist()
    recs_a = load_records(_RECORDS_A_PATH, whitelist=wl)
    recs_b = load_records(_RECORDS_B_PATH, whitelist=wl)
    mutated = dict(manifest)
    mutated["families"] = dict(manifest["families"])
    key = sorted(mutated["families"])[0]
    mutated["families"][key] -= 1
    try:
        _cross_check(mutated, _family_histogram(recs_a), _family_histogram(recs_b), len(recs_a), len(recs_b))
    except AssertionError:
        return
    raise AssertionError("family count -1 in manifest must fail the families cross check")


def test_negative_total_preserving_family_rename_fails_cross_check() -> None:
    """负例自证 2：总数不变、把族键改名（actor → actorx）必须失败——本模块只有单一族，
    「两族互挪（总数不变）」的等价注入是改族键（挪归属）。"""
    manifest = json.loads(_MANIFEST_PATH.read_text(encoding="utf-8"))
    wl = _whitelist()
    recs_a = load_records(_RECORDS_A_PATH, whitelist=wl)
    recs_b = load_records(_RECORDS_B_PATH, whitelist=wl)
    key = sorted(manifest["families"])[0]
    mutated = dict(manifest)
    mutated["families"] = {("actorx" if k == key else k): v for k, v in manifest["families"].items()}
    assert sum(mutated["families"].values()) == sum(manifest["families"].values())
    try:
        _cross_check(mutated, _family_histogram(recs_a), _family_histogram(recs_b), len(recs_a), len(recs_b))
    except AssertionError:
        return
    raise AssertionError("total-preserving family rename must fail the families cross check")
