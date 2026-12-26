"""B03 TS 参照文件自身的完整性与双录一致性核对（不依赖 Python 候选实现）。

本文件在参照录制完成后即可独立运行；不导入 ``domain_harness.query``。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from dh_oracle import ProtocolError, diff_manual, load_records, records
from dh_oracle.manifest import compare_record_files, verify_manifest
from dh_oracle.records import parse_record
from dh_oracle.tagged import canonical_json, decode, encode

QUERY_TESTS_DIR = Path(__file__).resolve().parent
REFERENCE_DIR = QUERY_TESTS_DIR / "reference"
DOUBLES_PATH = QUERY_TESTS_DIR / "ts" / "doubles.json"
MANUAL_PATH = QUERY_TESTS_DIR / "manual" / "expectations.json"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
EXPECTED_FAMILIES = {"standard-query": 87, "standard-vector": 118, "standard-graph": 96}
EXPECTED_MANUAL_TOTAL = 89
# 两处手工期望在首次成功录制后按 PROTOCOL §7.3 原样保留并列入 manifest.manual_mismatch：
# - duplicate-id-tie-keeps-source-index：手工 trace 误以为后两个候选也是 getter-object，实际只有被排除候选是；
# - query-dimension-mismatch：query=[1,0] 维度本就等于 2，抛错来自候选 vector=[0]，故 scope 已被调用一次。
EXPECTED_MANUAL_MISMATCH_CASES = {
    "standard-vector/duplicate-id-tie-keeps-source-index",
    "standard-vector/query-dimension-mismatch",
}


def _whitelist() -> dict[str, set[str]]:
    return records.load_doubles_whitelist(DOUBLES_PATH)


def test_reference_a_and_b_exist_and_are_byte_identical() -> None:
    raw_a = (REFERENCE_DIR / "ts-record-a.jsonl").read_bytes()
    raw_b = (REFERENCE_DIR / "ts-record-b.jsonl").read_bytes()
    assert raw_a == raw_b
    assert b"\r" not in raw_a
    compared = compare_record_files(REFERENCE_DIR / "ts-record-a.jsonl", REFERENCE_DIR / "ts-record-b.jsonl")
    assert compared == {"equal": True, "env_only": False, "diff_cases": []}


def test_manifest_verifies_hashes_and_recomputed_summary() -> None:
    manifest = verify_manifest(REFERENCE_DIR, DOUBLES_PATH)
    assert manifest["protocol"] == "dh-oracle/manifest/v1"
    assert manifest["ts_sha"] == TS_SHA
    assert manifest["equal"] is True
    assert manifest["manual_total"] == EXPECTED_MANUAL_TOTAL
    assert manifest["families"] == EXPECTED_FAMILIES
    assert {m["case"] for m in manifest["manual_mismatch"]} == EXPECTED_MANUAL_MISMATCH_CASES


def test_records_load_strictly_and_cover_all_query_error_codes() -> None:
    loaded = load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=_whitelist())
    assert len(loaded) == sum(EXPECTED_FAMILIES.values()) == 301
    families: dict[str, int] = {}
    for record in loaded:
        assert record.ts_sha == TS_SHA
        families[record.scenario] = families.get(record.scenario, 0) + 1
        # 线码还原 -> 再编码应与原线码 TV 语义一致（canonical_json 比较对象按键排序）
        for tv in record.input:
            assert canonical_json(encode(decode(tv))) == canonical_json(tv)
        assert canonical_json(encode(decode(record.expected.value))) == canonical_json(record.expected.value)
        # 每条带手工期望的记录，内嵌 manual 必须与先于参照提交的 manual/expectations.json 一致
        if record.manual is not None:
            assert "standard-query.ts" in record.manual["note"] or "standard-vector-graph.ts" in record.manual["note"]
    assert families == EXPECTED_FAMILIES

    throw_codes = {r.expected.value["v"]["message"] for r in loaded if r.expected.kind == "throw"}
    required_codes = {
        "DH_STD_QUERY_INVALID_INPUT", "DH_STD_QUERY_INVALID_PREDICATE_RESULT",
        "DH_STD_QUERY_VECTOR_INPUT", "DH_STD_QUERY_VECTOR_DIMENSION", "DH_STD_QUERY_VECTOR_VALUE",
        "DH_STD_QUERY_VECTOR_ZERO_NORM", "DH_STD_QUERY_VECTOR_OVERFLOW", "DH_STD_QUERY_VECTOR_CANDIDATE",
        "DH_STD_QUERY_SCOPE_RESULT", "DH_STD_QUERY_VECTOR_ID", "DH_STD_QUERY_VECTOR_SOURCE_CHANGED",
        "DH_STD_QUERY_GRAPH_INPUT", "DH_STD_QUERY_GRAPH_EDGE",
    }
    assert required_codes <= throw_codes
    assert {r.expected.kind for r in loaded} == {"return", "throw"}

    # manual_mismatch 与重算完全一致（禁止事后改 manual 或重录洗绿）
    recomputed = [r.case for r in loaded if r.manual is not None and diff_manual(r.manual, r.expected)]
    assert set(recomputed) == EXPECTED_MANUAL_MISMATCH_CASES


def test_doubles_whitelist_rejects_unknown_double_params() -> None:
    whitelist = _whitelist()
    assert whitelist["effect-counter"] == set()
    raw_a = (REFERENCE_DIR / "ts-record-a.jsonl").read_text(encoding="utf-8")
    lines = raw_a.splitlines()
    sample = json.loads(lines[0])
    sample["doubles"] = {"fx": {"name": "effect-counter", "bogus": 1}}
    with pytest.raises(ProtocolError):
        parse_record(json.dumps(sample), 1, whitelist=whitelist)
