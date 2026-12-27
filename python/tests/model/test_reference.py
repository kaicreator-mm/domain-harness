"""Replay recorded TS reference records (``reference/ts-record-a.jsonl``) against the Python candidate."""
from __future__ import annotations

import asyncio
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from dh_oracle import compare, decode, diff_manual, diff_observation, manifest, records
from dh_oracle.observe import observe

from . import _driver
from .conftest import ModelContext, REFERENCE_DIR, TS_SHA, WHITELIST_PATH

EXPECTED_CASES = 304
MANUAL_CASES = 304

_WHITELIST = records.load_doubles_whitelist(WHITELIST_PATH)
RECORDS_A = records.load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=_WHITELIST)
RECORDS_B = records.load_records(REFERENCE_DIR / "ts-record-b.jsonl", whitelist=_WHITELIST)


@pytest.mark.parametrize("record", RECORDS_A, ids=lambda r: r.case)
def test_ts_reference_replay(record: Any) -> None:
    args = [decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    ctx = ModelContext(record.doubles)
    observation = observe(
        lambda run_ctx: asyncio.wait_for(_driver.run_scenario(run_ctx, record.case, args), timeout=60.0),
        ctx,
    )
    diffs = diff_observation(record.expected, observation, "/actual")
    assert diffs == [], f"{record.case}: {compare.summarize(diffs)}"


def test_reference_counts_sha_scenarios_and_unique_cases() -> None:
    assert len(RECORDS_A) == EXPECTED_CASES
    assert len(RECORDS_B) == EXPECTED_CASES
    assert len({r.case for r in RECORDS_A}) == EXPECTED_CASES
    assert all(r.ts_sha == TS_SHA for r in RECORDS_A)
    counts = Counter(r.scenario for r in RECORDS_A)
    assert counts == {
        "model-profile": 73,
        "model-wire-openai": 72,
        "model-wire-anthropic": 31,
        "model-capabilities": 12,
        "model-limits": 13,
        "model-usage": 17,
        "model-plan": 6,
        "model-run": 33,
        "model-endpoint-host": 27,
        "model-endpoint-path": 20,
    }


def test_reference_a_and_b_byte_identical_and_lf_only() -> None:
    raw_a = (REFERENCE_DIR / "ts-record-a.jsonl").read_bytes()
    raw_b = (REFERENCE_DIR / "ts-record-b.jsonl").read_bytes()
    assert raw_a == raw_b
    assert b"\r" not in raw_a and raw_a.endswith(b"\n")


def test_manifest_double_recording_and_manual_expectations_all_hold() -> None:
    checked = manifest.verify_manifest(REFERENCE_DIR, whitelist=_WHITELIST)
    assert checked["equal"] is True
    assert checked["manual_total"] == MANUAL_CASES
    assert checked["manual_mismatch"] == []
    for record in RECORDS_A:
        if record.manual is not None:
            assert diff_manual(record.manual, record.expected) == [], f"{record.case} manual mismatch"


def test_reference_terminal_categories_are_fully_covered() -> None:
    """终态类别全覆盖：每个必需类别都有归属明确的用例（且不属于它的对照例也在场）。"""
    kinds = {r.expected.kind for r in RECORDS_A}
    assert kinds == {"return", "throw"}
    by_case = {r.case: r.expected for r in RECORDS_A}

    def threw(case: str) -> bool:
        return by_case[case].kind == "throw"

    # 线协议两侧各族的成败对照
    assert threw("model-wire-openai/text-baseline") is False
    assert threw("model-wire-openai/continue-without-assistant") is True
    assert threw("model-wire-anthropic/text-baseline") is False
    assert threw("model-wire-anthropic/foreign-turn-wrong-prefix") is True
    # 能力门：声明了禁用能力不得外发（请求前拒绝），对照的成功例也在场
    assert threw("model-capabilities/tools-declared-unsupported-openai") is True
    assert threw("model-capabilities/strict-json-with-tools-supported") is False
    # 限额：字节/结构/输出三向拒绝与各自的边界成功例
    assert threw("model-limits/request-bytes-wire-final-over") is True
    assert threw("model-limits/structure-256-tools-ok") is False
    assert threw("model-limits/structure-257-tools") is True
    # 用量：缺失字段的处置（unavailable 而非失败）与不一致总量
    assert threw("model-usage/anthropic-full-cache") is False
    assert threw("model-usage/openai-total-mismatch") is True
    assert threw("model-usage/openai-empty-object") is False
    # 运行族：取消/超时/停止/未验证都不落 COMPLETE，成功与重试对照也在场
    # （运行族的观察一律是 return：六态 FAILED 是返回值的一部分，不是异常通道。）
    for case in (
        "model-run/openai-text-ok",
        "model-run/openai-tool-continue",
        "model-run/rate-429-then-retry-ok",
        "model-run/anthropic-usage-missing",
        "model-run/no-tool-auto-execution",
        "model-run/openai-truncated-finish",
        "model-run/openai-refusal",
        "model-run/openai-connection-destroy",
        "model-run/http-404",
        "model-run/cred-throws",
        "model-run/request-key-invalid",
        "model-run/foreign-epoch-continue",
    ):
        assert by_case[case].kind == "return", case
    # 失败通道的 reason 携带稳定码；COMPLETE 的 turn 值结构化在场。
    assert by_case["model-run/openai-truncated-finish"].value["t"] == "obj"


def test_original_input_round_trip_through_tagged_wire() -> None:
    """原始输入按线码往返：解码后的实参再编码回线码与记录逐字节一致。"""
    from dh_oracle.tagged import encode

    for record in RECORDS_A:
        for i, tv in enumerate(record.input):
            decoded = decode(tv, f"/input/{i}")
            re_encoded = encode(decoded, f"/input/{i}")
            assert re_encoded == tv, f"{record.case} input {i} round trip"


def test_gitattributes_protects_reference_bytes() -> None:
    attrs = (Path(__file__).resolve().parent / ".gitattributes").read_text(encoding="utf-8")
    assert "reference/*.jsonl -text" in attrs
    assert "reference/*.json -text" in attrs
    assert "manual/expectations.json -text" in attrs
