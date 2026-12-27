"""``base-number-to-string`` 参照：ECMA-262 Number::toString 记法阈值的直接 TS 探针（A02-fix）。

验证方覆盖缺口：原 A01 参照的 978 条 ``value/js-probe`` 中，定点记法阈值 ``1e-6 <= |x| < 1e21``
只有 1e-7、1e21 一侧有探针，把定点范围收窄（下界 1e-6→1e-5、上界 1e21→1e20）的变异不会被任何
现有记录抓住。本场景族由薄录制器 ``python/tests/base/ts/record.mjs`` 以 Node 22.23.3 独立双进程
录制到 ``python/tests/base/reference/``，输入是单个 TV ``num``（线上为 IEEE754 十六进制位型，
跨语言位精确），观察是 ECMAScript 语言内建 ``String(v)``；上下界两侧、各自的负值、-0、0、
最小非正规数 5e-324 与 MAX_VALUE 均有探针。手工期望先于录制提交（PROTOCOL §7.3），
由 ``diff_manual`` 与 ``python -m dh_oracle.manifest`` 双重核对。

数字转字符串的公开入口是内部模块 ``domain_harness.base._numbers.js_number_to_string``
（未进入 ``domain_harness.base`` 包导出，与 ``test_js_probes_reference.py`` 的既有写法一致）。
"""
from __future__ import annotations

import inspect
import math
from typing import Callable

import pytest

from testkit import PYTHON_DIR, run_reference
from dh_oracle import decode, diff_manual, load_records, loads_strict
from dh_oracle.manifest import verify_manifest
from domain_harness.base._numbers import js_number_to_string

FAMILY = "base-number-to-string"
REFERENCE_DIR = PYTHON_DIR / "tests" / "base" / "reference"
REFERENCE_PATH = REFERENCE_DIR / "ts-record-a.jsonl"
MANUAL_PATH = REFERENCE_DIR.parent / "manual" / "expectations.json"

NUMBER_RECORDS = [r for r in load_records(REFERENCE_PATH) if r.scenario == FAMILY]

#: 参照全集恰好覆盖这些用例：两条阈值的两侧、负值、-0/0/5e-324/MAX_VALUE。
EXPECTED_CASES = frozenset(
    f"{FAMILY}/{name}"
    for name in (
        "1e-6", "-1e-6", "9.999999e-7", "-9.999999e-7", "1.5e-6", "-1.5e-6",
        "1e-7", "-1e-7", "1e-5", "-1e-5",
        "1e20", "-1e20", "1.5e20", "-1.5e20", "123456789012345680000", "-123456789012345680000",
        "1e21", "-1e21",
        "neg-zero", "zero", "5e-324", "-5e-324",
        "1.7976931348623157e308", "-1.7976931348623157e308",
    )
)


@pytest.mark.parametrize("record", NUMBER_RECORDS, ids=lambda r: r.case)
def test_number_to_string_reference(record) -> None:
    def run(_ctx, args):
        assert len(args) == 1 and record.input[0]["t"] == "num"
        return js_number_to_string(args[0])

    run_reference(record, run)


def test_reference_covers_both_sides_of_both_thresholds() -> None:
    assert len(NUMBER_RECORDS) == 24
    assert {r.case for r in NUMBER_RECORDS} == EXPECTED_CASES
    assert all(r.expected.kind == "return" for r in NUMBER_RECORDS)
    assert all(r.input[0]["t"] == "num" for r in NUMBER_RECORDS)
    values = {r.case: r.expected.value["v"] for r in NUMBER_RECORDS}
    # 下界两侧：1e-6 定点，1e-7 / 9.999999e-7 指数；上界两侧：1e20 定点，1e21 指数。
    assert values[f"{FAMILY}/1e-6"] == "0.000001"
    assert values[f"{FAMILY}/1e-7"] == "1e-7"
    assert values[f"{FAMILY}/9.999999e-7"] == "9.999999e-7"
    assert values[f"{FAMILY}/1e20"] == "100000000000000000000"
    assert values[f"{FAMILY}/1e21"] == "1e+21"
    # -0 与 0 同为 "0"（符号在零处丢弃）；小数与指数两种记法在参照内都出现。
    assert values[f"{FAMILY}/neg-zero"] == values[f"{FAMILY}/zero"] == "0"
    assert any(v.startswith("0.000") for v in values.values())
    assert any("e+" in v for v in values.values())
    assert any("e-" in v for v in values.values())


def test_manual_expectations_and_manifest_summary_agree() -> None:
    # verify_manifest 重算 a/b sha256、双录逐字节一致与 summary 字段；不一致即抛 ProtocolError。
    manifest = verify_manifest(REFERENCE_DIR)
    assert manifest["equal"] is True
    with_manual = [r for r in NUMBER_RECORDS if r.manual is not None]
    assert len(with_manual) == len(NUMBER_RECORDS), "every reference record must carry its manual expectation"
    assert manifest["manual_total"] == len(with_manual)
    # PROTOCOL §7.3：与 TS 观察不符的手工期望保留原样并列入 manual_mismatch；本测试复核
    # manifest 清单与逐条 diff_manual 重算一致，且每条不符期望的 note 带有 CORRECTION: 记录。
    mismatched = {r.case for r in with_manual if diff_manual(r.manual, r.expected)}
    listed = {entry["case"] for entry in manifest["manual_mismatch"]}
    assert mismatched == listed
    by_case = {r.case: r for r in with_manual}
    for entry in manifest["manual_mismatch"]:
        assert "CORRECTION:" in by_case[entry["case"]].manual["note"]


def test_live_expectations_file_matches_reference_embedded_manual() -> None:
    """活文件 ``manual/expectations.json`` ↔ 参照内嵌 ``manual`` 在 pytest 时的交叉核对。

    套件其余比对都作用于录制时冻结进 ``reference/ts-record-a.jsonl`` 的内嵌 ``manual`` 副本，
    活文件在提交后被改动无人察觉。本测试（A02FIX negative-tamper (e) 的控制点，写法同 A01
    ``validation/oracle/tests/test_reference.py`` 的活文件核对）断言：活文件与内嵌副本逐字段
    相等、键集合恰好为带 ``manual`` 的 case 集合、条数等于 ``manual_total``、``diff_manual``
    逐条重算的不符清单等于 ``manual_mismatch``。改 ``value``、改 ``note``、删键、加多余键
    四类篡改都会在此失败。
    """
    live = loads_strict(MANUAL_PATH.read_text(encoding="utf-8"))
    embedded = {r.case: r.manual for r in NUMBER_RECORDS if r.manual is not None}
    none_manual = {r.case for r in NUMBER_RECORDS if r.manual is None}
    # 活文件键集合 == 参照里带 manual 的 case 集合：既无多余键，也无缺失键；
    # manual 为 None 的记录在活文件里没有对应键。
    assert set(live) == set(embedded)
    assert not (set(live) & none_manual)
    # 每条记录的内嵌 manual 与活文件同 case 条目结构完全相等（含 note/kind/value 全部键）。
    for case, manual in embedded.items():
        assert manual == live[case], case
    # 活文件条数 == manifest.json 的 manual_total；diff_manual 对每条记录 manual 与 TS expected
    # 重算的不符清单 == manifest.json 的 manual_mismatch（本参照当前应为空清单）。
    manifest = verify_manifest(REFERENCE_DIR)
    assert len(live) == manifest["manual_total"] == len(embedded)
    recomputed = [
        {"case": r.case, "diffs": [str(d) for d in diff_manual(r.manual, r.expected)]}
        for r in NUMBER_RECORDS
        if r.manual is not None
    ]
    assert manifest["manual_mismatch"] == [entry for entry in recomputed if entry["diffs"]] == []


def _mutated_to_string(replacements: list[tuple[str, str, int]]) -> Callable[[float], str]:
    """取 ``js_number_to_string`` 函数源码，按给定文本替换变异后在隔离命名空间里 exec。

    全程只在内存里进行，不改任何源码文件；变异后的函数与真实实现共享 ``math`` 这一个全局依赖。
    """
    source = inspect.getsource(js_number_to_string)
    for old, new, count in replacements:
        assert source.count(old) == count, (old, source.count(old), count)
        source = source.replace(old, new)
    namespace: dict[str, object] = {"math": math}
    exec(compile(source, "<js_number_to_string mutation>", "exec"), namespace)  # 受控测试变异,非生产代码
    return namespace["js_number_to_string"]


def _reference_catches(mutated: Callable[[float], str]) -> set[str]:
    """返回参照集中被变异实现改写结果的用例名（抛错同样算被抓住）。"""
    caught = set()
    for record in NUMBER_RECORDS:
        value = decode(record.input[0])
        try:
            actual = mutated(value)
        except Exception:
            caught.add(record.case)
            continue
        if record.expected.value["v"] != actual:
            caught.add(record.case)
    return caught


def test_reference_catches_narrowed_threshold_mutations() -> None:
    """参照敏感性自检：把实现的定点记法下界 1e-6 收窄为 1e-5、上界 1e21 收窄为 1e20，
    两支变异都必须被新参照抓住，且恰好抓住阈值上的用例（而非无关用例）。"""
    caught_lower = _reference_catches(_mutated_to_string([("-6 < n <= 0", "-5 < n <= 0", 1)]))
    caught_upper = _reference_catches(_mutated_to_string([("n <= 21", "n <= 20", 2)]))
    assert caught_lower == {
        f"{FAMILY}/1e-6", f"{FAMILY}/-1e-6", f"{FAMILY}/1.5e-6", f"{FAMILY}/-1.5e-6",
    }
    assert caught_upper == {
        f"{FAMILY}/1e20", f"{FAMILY}/-1e20", f"{FAMILY}/1.5e20", f"{FAMILY}/-1.5e20",
        f"{FAMILY}/123456789012345680000", f"{FAMILY}/-123456789012345680000",
    }
