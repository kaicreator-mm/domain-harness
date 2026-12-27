"""Replay recorded TS reference records (``reference/ts-record-a.jsonl``) against the Python candidate."""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from dh_oracle import (
    canonical_json,
    compare,
    decode,
    diff_manual,
    diff_observation,
    load_records,
    loads_strict,
    manifest,
    records,
)
from dh_oracle.observe import observe

from . import _driver
from .conftest import MANUAL_PATH, REFERENCE_DIR, WHITELIST_PATH, ActorContext

TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
EXPECTED_CASES = 75

_WHITELIST = records.load_doubles_whitelist(WHITELIST_PATH)
RECORDS_A = load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=_WHITELIST)
RECORDS_B = load_records(REFERENCE_DIR / "ts-record-b.jsonl", whitelist=_WHITELIST)


@pytest.mark.parametrize("record", RECORDS_A, ids=lambda r: r.case)
def test_ts_reference_replay(record: Any) -> None:
    args = [decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    ctx = ActorContext(record.doubles)
    observation = observe(
        lambda c: asyncio.wait_for(_driver.run_scenario(c, args), timeout=20.0),
        ctx,
    )
    diffs = diff_observation(record.expected, observation, "/actual")
    assert diffs == [], f"{record.case}: {compare.summarize(diffs)}"


def test_reference_counts_sha_and_unique_cases() -> None:
    assert len(RECORDS_A) == EXPECTED_CASES
    assert len(RECORDS_B) == EXPECTED_CASES
    assert len({r.case for r in RECORDS_A}) == EXPECTED_CASES
    assert all(r.ts_sha == TS_SHA for r in RECORDS_A)
    assert all(r.scenario == "actor" for r in RECORDS_A)


def test_reference_a_and_b_byte_identical_and_lf_only() -> None:
    raw_a = (REFERENCE_DIR / "ts-record-a.jsonl").read_bytes()
    raw_b = (REFERENCE_DIR / "ts-record-b.jsonl").read_bytes()
    assert raw_a == raw_b
    assert b"\r" not in raw_a and raw_a.endswith(b"\n")


def test_manifest_and_manual_expectations_all_hold() -> None:
    checked = manifest.verify_manifest(REFERENCE_DIR, whitelist=_WHITELIST)
    assert checked["equal"] is True
    assert checked["manual_total"] == EXPECTED_CASES
    assert checked["manual_mismatch"] == []
    for record in RECORDS_A:
        assert record.manual is not None
        assert diff_manual(record.manual, record.expected) == [], f"{record.case} manual mismatch"


def test_live_manual_file_equals_embedded_manual_exactly() -> None:
    """活文件 ``manual/expectations.json`` ↔ 记录内嵌 ``manual`` 的精确交叉核对（同 I01 做法）。

    ``reference/`` 中内嵌的 ``manual`` 受 record ``digest`` 保护，但活文件只在本测试与它逐条
    比对后才同样受保护：事后改动活文件任何条目（值、note、增删键）都会在此暴露。
    """
    checked = manifest.verify_manifest(REFERENCE_DIR, whitelist=_WHITELIST)
    live = loads_strict(MANUAL_PATH.read_bytes().decode("utf-8"), "/manual/expectations.json")
    assert isinstance(live, dict), "manual expectations file must be a JSON object"
    embedded_by_case = {r.case: r.manual for r in RECORDS_A if r.manual is not None}
    without_manual = {r.case for r in RECORDS_A if r.manual is None}
    # 顶层键集合不多不少：活文件键恰为参照里带 manual 的 case 集合
    assert set(live) == set(embedded_by_case), (
        "live manual keys must equal the recorded manual cases exactly"
        f"; extra={sorted(set(live) - set(embedded_by_case))}"
        f", missing={sorted(set(embedded_by_case) - set(live))}"
    )
    # manual 为 None 的记录在活文件里没有对应键
    assert not set(live) & without_manual, "records without embedded manual must have no live entry"
    # 活文件条数 == manifest 的 manual_total
    assert len(live) == checked["manual_total"] == EXPECTED_CASES, (
        "live manual entry count must equal manifest manual_total"
    )
    # 逐条结构完全相等：含 note 在内的全部键与取值（含类型）逐位一致
    for case in sorted(embedded_by_case):
        assert live[case] == embedded_by_case[case], (
            f"{case}: live manual entry differs from the embedded manual"
        )
        assert canonical_json(live[case]) == canonical_json(embedded_by_case[case]), (
            f"{case}: live manual entry is not canonically identical to the embedded manual"
        )
    # diff_manual 重算的不符清单 == manifest 的 manual_mismatch
    recomputed = [
        {"case": record.case, "diffs": [str(d) for d in diff_manual(record.manual, record.expected)]}
        for record in RECORDS_A
        if record.manual is not None and diff_manual(record.manual, record.expected)
    ]
    assert recomputed == checked["manual_mismatch"], (
        "recomputed manual mismatch list must equal manifest manual_mismatch"
    )


def test_gitattributes_protects_reference_bytes() -> None:
    attrs = (Path(__file__).resolve().parent / ".gitattributes").read_text(encoding="utf-8")
    assert "reference/*.jsonl -text" in attrs
    assert "reference/*.json -text" in attrs
    assert "manual/expectations.json -text" in attrs
