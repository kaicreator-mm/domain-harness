"""B02 TS 参照逐条对照测试：1,855 条双录参照 + 手工期望 + A01 json-stringify 校准。"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import pytest
from dh_oracle import decode, diff_manual, diff_observation, load_records, tagged
from dh_oracle.doubles import Context
from dh_oracle.observe import observe

from domain_harness.base._json import js_object_keys
from domain_harness.base._numbers import js_number_to_string
from domain_harness.base._utf import json_quote
from domain_harness.files import read_json, read_yaml, write_json, write_yaml

from . import helpers
from .helpers import REFERENCE_A_PATH, REFERENCE_B_PATH, MANIFEST_PATH, check_record

RECORDS = helpers.load_reference("a")
EXPECTED_FAMILIES = {
    "files-read-json",
    "files-read-yaml",
    "files-write-json",
    "files-write-yaml",
    "files-special-write-json",
    "files-special-write-yaml",
    "files-generated-read-json",
    "files-generated-read-yaml",
    "files-generated-write-json",
    "files-generated-write-yaml",
    "files-roundtrip",
    "files-readers",
}


@pytest.mark.parametrize("record", RECORDS, ids=lambda r: r.case)
def test_ts_reference_observation_zero_diff(record) -> None:
    check_record(record)


def test_dual_recordings_byte_identical_and_manifest_valid() -> None:
    a_bytes = REFERENCE_A_PATH.read_bytes()
    b_bytes = REFERENCE_B_PATH.read_bytes()
    assert a_bytes == b_bytes, "a/b 两次独立进程录制必须逐字节相同"
    assert b"\r\n" not in a_bytes, "参照协议要求 LF 精确字节"
    assert a_bytes.endswith(b"\n") and not a_bytes.endswith(b"\n\n")
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["protocol"] == "dh-oracle/manifest/v1"
    assert manifest["ts_sha"] == "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
    assert manifest["equal"] is True
    assert manifest["manual_mismatch"] == [], "全部手工期望必须与 TS 观察一致（manual_mismatch 为空）"
    assert manifest["manual_total"] == sum(1 for r in RECORDS if r.manual is not None)
    for label, raw in (("a", a_bytes), ("b", b_bytes)):
        info = manifest["records"][label]
        assert hashlib.sha256(raw).hexdigest() == info["sha256"]
        assert info["cases"] == len(RECORDS)
        assert info["file"] == f"ts-record-{label}.jsonl"


def test_reference_counts_and_outcome_coverage() -> None:
    assert len(RECORDS) == 1869
    assert len({r.case for r in RECORDS}) == len(RECORDS)
    assert {r.scenario for r in RECORDS} == EXPECTED_FAMILIES
    for r in RECORDS:
        assert r.ts_sha == "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
        assert r.doubles == {}, "B02 场景不引入新替身，doubles 应为空对象"
        assert r.expected.kind == "return"

    kind_counts = {"SUCCEEDED": 0, "FAILED": 0, "UNKNOWN": 0}
    fail_codes: set[str] = set()
    unknown_codes: set[str] = set()
    for r in RECORDS:
        val_tv = r.expected.value
        if val_tv["t"] == "obj":
            fields = dict(val_tv["v"])
            if "kind" not in fields or fields["kind"].get("t") != "str":
                continue  # 复合返回对象（roundtrip 包装）另有结构，不计入单结果三态统计
            k = fields["kind"]["v"]
            if k in kind_counts:
                kind_counts[k] += 1
                if k == "FAILED":
                    fail_codes.add(dict(fields["failure"]["v"])["code"]["v"])
                if k == "UNKNOWN":
                    unknown_codes.add(dict(fields["unknownReason"]["v"])["code"]["v"])
    # 三态判别联合全部出现，且 FAILED 的两种 code 都非空覆盖
    assert kind_counts["SUCCEEDED"] > 500
    assert kind_counts["FAILED"] > 100
    assert kind_counts["UNKNOWN"] > 10
    assert fail_codes == {"DH_STD_FILE_SIZE", "DH_STD_FILE_INVALID"}
    assert unknown_codes == {"DH_STD_FILE_INPUT"}


def test_special_and_write_yaml_scenario_counts() -> None:
    special_j = [r for r in RECORDS if r.scenario == "files-special-write-json"]
    special_y = [r for r in RECORDS if r.scenario == "files-special-write-yaml"]
    assert len(special_j) == len(special_y) == len(helpers.FILE_SPECIALS)
    assert {r.input[0]["v"] for r in special_j} == set(helpers.FILE_SPECIALS)
    write_yaml_strings = [
        r for r in RECORDS
        if r.scenario == "files-write-yaml" and r.case.startswith("files/write-yaml/str-")
    ]
    assert len(write_yaml_strings) >= 60
    # 确认 write_yaml 参照里确实包含空列表/中文/null 等关键文本（expected.value 为外层 obj TV，内层含 value TV）
    def _inner_value_str(r):
        pairs = dict(r.expected.value["v"])
        v_tv = pairs["value"]
        return v_tv["v"] if v_tv["t"] == "str" else None

    assert any(_inner_value_str(r) == "中文\n" for r in write_yaml_strings)
    # 空列表 [] 与 null 值（非字符串）的 YAML 输出：分别为 '[]\n' 与 'null\n'
    wy_all = [r for r in RECORDS if r.scenario == "files-write-yaml"]
    assert any(r.input[0]["t"] == "null" and _inner_value_str(r) == "null\n" for r in wy_all)
    assert any(r.input[0]["t"] == "arr" and r.input[0]["v"]["n"] == 0 and _inner_value_str(r) == "[]\n" for r in wy_all)


def test_manual_expectations_committed_and_match_ts() -> None:
    with_manual = [r for r in RECORDS if r.manual is not None]
    assert len(with_manual) >= 30
    for r in with_manual:
        assert "note" in r.manual and "standard-files.ts" in r.manual["note"]
        assert diff_manual(r.manual, r.expected) == [], f"manual mismatch on {r.case}"


def test_reference_b_loads_and_subset_drives_cleanly() -> None:
    recs_b = helpers.load_reference("b")
    assert len(recs_b) == len(RECORDS)
    for r in recs_b[::100]:
        check_record(r)


# ---------------------------------------------------------------- A01 json-stringify 校准


def _json_value_domain_tv(tv: dict) -> bool:
    """纯线码结构判定（不调用任何候选代码）：该值是否属于 StandardJsonValue 域。"""
    t = tv["t"]
    if t in ("null", "bool", "str"):
        return True
    if t == "num":
        return math.isfinite(decode(tv))
    if t == "arr":
        items = tv["v"]["items"]
        if len(items) != tv["v"]["n"]:
            return False  # 稀疏空洞在 snapshot 下为 Sparse array -> INVALID
        return all(_json_value_domain_tv(e[1]) for e in items)
    if t == "obj":
        return all(
            k not in ("__proto__", "constructor", "prototype") and _json_value_domain_tv(v)
            for k, v in tv["v"]
        )
    return False


def _calibration_records() -> list:
    whitelist = helpers.load_doubles_whitelist()
    a01 = load_records(helpers.REPO_ROOT / "python/validation/oracle/reference/ts-record-a.jsonl", whitelist=whitelist)
    probes = [
        r for r in a01
        if r.scenario == "value/js-probe" and r.case.startswith("value/js-probe/json-stringify/")
        and r.input[0]["v"] == "js/json-stringify"
    ]
    assert len(probes) == 88
    # 在 StandardJsonValue 域内的 50 条（其余 38 条为 NaN/Infinity、undefined/空洞、bytes/date/err/bigint，
    # JS JSON.stringify 对它们有特殊转换，而 B02 snapshot 按契约拒绝或转换不同，已由 B02 自身 1,705 条参照覆盖）。
    selected = [
        r for r in probes
        if r.expected.kind == "return" and r.expected.value["t"] == "str" and _json_value_domain_tv(r.input[1])
    ]
    assert len(selected) == 50
    return selected


CALIBRATION_RECORDS = _calibration_records()


def _compact_json_stringify(safe) -> str:
    """测试侧紧凑 ``JSON.stringify`` 投影（用生产同源原语校准数字格式、转义与键序）。"""
    if safe is None:
        return "null"
    if type(safe) is bool:
        return "true" if safe else "false"
    if isinstance(safe, float):
        return js_number_to_string(safe)
    if isinstance(safe, str):
        return json_quote(safe)
    if isinstance(safe, list):
        return "[" + ",".join(_compact_json_stringify(x) for x in safe) + "]"
    keys = js_object_keys(list(safe.keys()))
    return "{" + ",".join(json_quote(k) + ":" + _compact_json_stringify(safe[k]) for k in keys) + "}"


@pytest.mark.parametrize("record", CALIBRATION_RECORDS, ids=lambda r: r.case.rsplit("/", 1)[-1])
def test_a01_json_stringify_number_escape_keyorder_calibration(record) -> None:
    from domain_harness.files._snapshot import snapshot

    value = decode(record.input[1], "/input/1")
    safe = snapshot(value)
    compact = _compact_json_stringify(safe)
    assert compact == record.expected.value["v"]
    # 同时确认 write_json 对这些值均成功
    w = write_json(value)
    assert w["kind"] == "SUCCEEDED"


def test_reference_checks_detect_wrong_implementations() -> None:
    # 负例自检：占位固定返回、全部失败、全部 UNKNOWN 三类错误实现都被参照比较器识别为非零差异
    bad_candidates = [
        lambda _args: {"kind": "SUCCEEDED", "value": None},
        lambda _args: dict(FAIL_INVALID_TEMPLATE),
        lambda _args: {"kind": "UNKNOWN", "unknownReason": {"code": "DH_STD_FILE_INPUT", "message": "Invalid file input"}},
    ]
    cases = [
        "files/read-json/null", "files/read-yaml/dup-plain-key", "files/write-json/undef",
        "files/read-json/nonstring-undef", "files/write-yaml/str-060",
    ]
    by_case = {r.case: r for r in RECORDS}
    probe_records = [by_case[c] for c in cases]
    for bad in bad_candidates:
        detected = 0
        for r in probe_records:
            args = [decode(tv) for tv in r.input]
            obs = observe(lambda _ctx, b=bad, a=args: b(a), Context(r.doubles))
            if diff_observation(r.expected, obs, "/actual") != []:
                detected += 1
        assert detected >= 3


FAIL_INVALID_TEMPLATE = {
    "kind": "FAILED",
    "failure": {"code": "DH_STD_FILE_INVALID", "message": "Invalid or unsafe file value"},
}

