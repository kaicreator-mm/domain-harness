"""B02 静态类型样例：供 mypy/pyright 静态检查，同时可在运行时安全执行（``assert_type`` 为运行时恒等返回）。"""
from __future__ import annotations

from typing import assert_type

from domain_harness.files import (
    JsonReader,
    StandardFileOutcome,
    StandardJsonValue,
    YamlReader,
    read_json,
    read_yaml,
    write_json,
    write_yaml,
)


def build_value_sample() -> StandardJsonValue:
    v: StandardJsonValue = {"名称": "样例", "items": [1, 1.5, True, None, ["嵌套"]], "空": []}
    return v


def narrow_outcome_sample(out: StandardFileOutcome[StandardJsonValue]) -> StandardJsonValue | str:
    if out["kind"] == "SUCCEEDED":
        val = out["value"]
        assert_type(val, StandardJsonValue)
        return val
    if out["kind"] == "UNKNOWN":
        reason = out["unknownReason"]
        code: str = reason["code"]
        msg: str = reason["message"]
        return code + ":" + msg
    failure = out["failure"]
    code2: str = failure["code"]
    return code2


def check_callable_types() -> dict[str, object]:
    # 函数与返回类型样例
    rj = read_json('{"a":[1,null]}')
    ry = read_yaml("a: [1, null]\n")
    assert_type(rj, StandardFileOutcome[StandardJsonValue])
    assert_type(ry, StandardFileOutcome[StandardJsonValue])

    wj = write_json(build_value_sample())
    wy = write_yaml(None)
    assert_type(wj, StandardFileOutcome[str])
    assert_type(wy, StandardFileOutcome[str])

    jr: JsonReader = JsonReader()
    yr: YamlReader = YamlReader()
    assert_type(jr, JsonReader)
    assert_type(yr, YamlReader)

    jrr = jr.read("[]")
    jrw = jr.write([])
    yrr = yr.read("[]\n")
    yrw = yr.write("中文")
    assert_type(jrr, StandardFileOutcome[StandardJsonValue])
    assert_type(jrw, StandardFileOutcome[str])
    assert_type(yrr, StandardFileOutcome[StandardJsonValue])
    assert_type(yrw, StandardFileOutcome[str])

    narrowed_j = narrow_outcome_sample(rj)
    narrowed_w = narrow_outcome_sample(write_json("中文"))
    assert_type(narrowed_j, StandardJsonValue | str)
    assert_type(narrowed_w, StandardJsonValue | str)

    return {
        "rj": rj,
        "ry": ry,
        "wj": wj,
        "wy": wy,
        "jrr": jrr,
        "jrw": jrw,
        "yrr": yrr,
        "yrw": yrw,
        "narrowed_j": narrowed_j,
        "narrowed_w": narrowed_w,
    }
