"""Reference self-integrity: strict load, live-manual cross-check and its four negative proofs."""
from __future__ import annotations

import json
from typing import Any

from dh_oracle import compare, diff_manual, manifest, records
from dh_oracle.tagged import canonical_json, loads_strict

from .conftest import MANUAL_PATH, REFERENCE_DIR, WHITELIST_PATH

EXPECTED_CASES = 304
MANUAL_CASES = 304


def _whitelist() -> dict[str, set[str]]:
    return records.load_doubles_whitelist(WHITELIST_PATH)


def _loaded() -> list[Any]:
    return records.load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=_whitelist())


def _check_live_against_embedded(live: dict[str, Any], embedded_by_case: dict[str, Any], manual_total: int) -> list[str]:
    """活文件 ↔ 记录内嵌 manual 的精确核对；返回失败清单（空 = 通过）。

    抽成纯函数以便四种负例自证：任何一处被改动都必须在本函数暴露。
    """
    failures: list[str] = []
    if set(live) != set(embedded_by_case):
        failures.append(
            "key set mismatch"
            f"; extra={sorted(set(live) - set(embedded_by_case))}"
            f", missing={sorted(set(embedded_by_case) - set(live))}"
        )
    if len(live) != manual_total:
        failures.append(f"live entry count {len(live)} != manual_total {manual_total}")
    for case in sorted(set(live) & set(embedded_by_case)):
        if live[case] != embedded_by_case[case]:
            failures.append(f"{case}: live manual entry differs from the embedded manual")
        elif canonical_json(live[case]) != canonical_json(embedded_by_case[case]):
            failures.append(f"{case}: live manual entry is not canonically identical to the embedded manual")
    return failures


def test_reference_strict_load_families_and_unique_cases() -> None:
    loaded = _loaded()
    assert len(loaded) == EXPECTED_CASES
    assert len({r.case for r in loaded}) == EXPECTED_CASES
    assert {r.scenario for r in loaded} == {
        "model-profile", "model-wire-openai", "model-wire-anthropic", "model-capabilities",
        "model-limits", "model-usage", "model-plan", "model-run", "model-endpoint-host",
        "model-endpoint-path",
    }


def test_records_embed_exact_manual_and_fixed_ts_sha() -> None:
    loaded = _loaded()
    checked = manifest.verify_manifest(REFERENCE_DIR, whitelist=_whitelist())
    assert checked["equal"] is True
    assert checked["manual_total"] == MANUAL_CASES
    assert checked["manual_mismatch"] == []
    assert all(r.ts_sha == "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5" for r in loaded)
    for record in loaded:
        if record.manual is not None:
            assert set(record.manual) <= {"note", "kind", "value", "events", "effects", "cost", "clock", "ids", "authz"}


def test_live_manual_file_equals_embedded_manual_exactly() -> None:
    """活文件 ↔ 记录内嵌 ``manual`` 的精确交叉核对：事后改动活文件任何条目都会在此暴露。

    ``reference/`` 中内嵌的 ``manual`` 受 record ``digest`` 保护，但活文件
    ``manual/expectations.json`` 只在本测试与它逐条比对后才同样受保护。
    """
    loaded = _loaded()
    checked = manifest.verify_manifest(REFERENCE_DIR, whitelist=_whitelist())
    live = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    assert isinstance(live, dict), "manual expectations file must be a JSON object"
    embedded_by_case = {r.case: r.manual for r in loaded if r.manual is not None}
    failures = _check_live_against_embedded(live, embedded_by_case, checked["manual_total"])
    assert failures == []

    # 用 diff_manual 逐条重算的不符清单 == manifest 的 manual_mismatch
    recomputed = [
        {"case": record.case, "diffs": [str(d) for d in diff_manual(record.manual, record.expected)]}
        for record in loaded
        if record.manual is not None and diff_manual(record.manual, record.expected)
    ]
    assert recomputed == checked["manual_mismatch"]


def test_negative_mutation_of_value_is_detected() -> None:
    loaded = _loaded()
    embedded = {r.case: r.manual for r in loaded if r.manual is not None}
    live = json.loads(json.dumps(embedded))
    case = sorted(live)[0]
    live[case]["value"] = {"t": "str", "v": "tampered"}
    assert _check_live_against_embedded(live, embedded, len(embedded)) != []


def test_negative_mutation_of_note_is_detected() -> None:
    loaded = _loaded()
    embedded = {r.case: r.manual for r in loaded if r.manual is not None}
    live = json.loads(json.dumps(embedded))
    case = sorted(live)[0]
    live[case]["note"] = live[case].get("note", "") + " tampered"
    assert _check_live_against_embedded(live, embedded, len(embedded)) != []


def test_negative_missing_top_level_key_is_detected() -> None:
    loaded = _loaded()
    embedded = {r.case: r.manual for r in loaded if r.manual is not None}
    live = json.loads(json.dumps(embedded))
    live.pop(sorted(live)[0])
    assert _check_live_against_embedded(live, embedded, len(embedded)) != []


def test_negative_extra_top_level_key_is_detected() -> None:
    loaded = _loaded()
    embedded = {r.case: r.manual for r in loaded if r.manual is not None}
    live = json.loads(json.dumps(embedded))
    live["model-run/invented-case"] = {"note": "invented", "kind": "throw"}
    assert _check_live_against_embedded(live, embedded, len(embedded)) != []


def test_manual_notes_carry_source_line_references() -> None:
    """每条 note 都引用 TS 源码行号（推导依据可独立审核）。"""
    import re

    manual = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    line_ref = re.compile(r"[A-Za-z0-9/_.-]+\.(?:ts|mjs):\d+")
    missing = [case for case, entry in manual.items() if line_ref.search(entry.get("note", "")) is None]
    assert missing == []


def test_correction_annotations_reference_first_recording() -> None:
    """修正过的条目带 CORRECTION 注记；未修正条目不带。"""
    manual = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    corrected = [case for case, entry in manual.items() if "CORRECTION:" in entry.get("note", "")]
    assert len(corrected) == 45
    assert all(case.startswith(("model-wire-openai/", "model-wire-anthropic/", "model-capabilities/", "model-limits/", "model-plan/", "model-run/")) for case in corrected)


def test_records_parse_strictly_without_canonical_drift() -> None:
    raw = (REFERENCE_DIR / "ts-record-a.jsonl").read_bytes().decode("utf-8")
    for line in raw.split("\n"):
        if line:
            loads_strict(line, "/line")
