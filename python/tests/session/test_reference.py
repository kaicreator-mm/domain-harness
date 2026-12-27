"""Replay recorded TS reference records (``reference/ts-record-a.jsonl``) against the Python candidate."""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from dh_oracle import compare, decode, diff_manual, diff_observation, manifest, records
from dh_oracle.observe import observe

from . import _driver
from .conftest import REFERENCE_DIR, WHITELIST_PATH, SessionContext

TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
EXPECTED_CASES = 190  # 180 + 8 HYG2 control cases + 2 HYG2-A1 maxWallMs cases

_WHITELIST = records.load_doubles_whitelist(WHITELIST_PATH)
RECORDS_A = records.load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=_WHITELIST)
RECORDS_B = records.load_records(REFERENCE_DIR / "ts-record-b.jsonl", whitelist=_WHITELIST)


@pytest.mark.parametrize("record", RECORDS_A, ids=lambda r: r.case)
def test_ts_reference_replay(record: Any) -> None:
    args = [decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    ctx = SessionContext(record.doubles)
    observation = observe(
        lambda c: asyncio.wait_for(_driver.run_scenario(c, args), timeout=30.0),
        ctx,
    )
    diffs = diff_observation(record.expected, observation, "/actual")
    assert diffs == [], f"{record.case}: {compare.summarize(diffs)}"


def test_reference_counts_sha_and_unique_cases() -> None:
    assert len(RECORDS_A) == EXPECTED_CASES
    assert len(RECORDS_B) == EXPECTED_CASES
    assert len({r.case for r in RECORDS_A}) == EXPECTED_CASES
    assert all(r.ts_sha == TS_SHA for r in RECORDS_A)
    assert {r.scenario for r in RECORDS_A} == {
        "session-route", "session-recognition", "session-context",
        "session-resource", "session-node", "session-runtime", "session-model",
    }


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


def test_gitattributes_protects_reference_bytes() -> None:
    attrs = (Path(__file__).resolve().parent / ".gitattributes").read_text(encoding="utf-8")
    assert "reference/*.jsonl -text" in attrs
    assert "reference/*.json -text" in attrs
    assert "manual/expectations.json -text" in attrs


def test_original_input_round_trip_through_tagged_wire() -> None:
    """原始输入按线码往返：解码后的实参再编码回线码与记录逐字节一致。"""
    for record in RECORDS_A:
        for i, tv in enumerate(record.input):
            decoded = decode(tv, f"/input/{i}")
            from dh_oracle.tagged import encode

            re_encoded = encode(decoded, f"/input/{i}")
            assert re_encoded == tv, f"{record.case} input {i} round trip"
