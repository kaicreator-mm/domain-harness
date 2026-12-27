"""B02 测试辅助：TS 参照加载、特殊输入等价构造、生成输入构造与逐条观察对照驱动。"""
from __future__ import annotations

import inspect
import re
from pathlib import Path
from typing import Any, Callable

from dh_oracle import decode, diff_observation, load_records, records
from dh_oracle.doubles import Context
from dh_oracle.observe import observe

from domain_harness.files import (
    JsonReader,
    YamlReader,
    read_json,
    read_yaml,
    write_json,
    write_yaml,
)

FILES_TEST_DIR = Path(__file__).resolve().parent
REFERENCE_DIR = FILES_TEST_DIR / "reference"
REFERENCE_A_PATH = REFERENCE_DIR / "ts-record-a.jsonl"
REFERENCE_B_PATH = REFERENCE_DIR / "ts-record-b.jsonl"
MANIFEST_PATH = REFERENCE_DIR / "manifest.json"
DOUBLES_PATH = FILES_TEST_DIR / "ts" / "doubles.json"
REPO_ROOT = Path(__file__).resolve().parents[3]
API_TSV_PATH = REPO_ROOT / "docs" / "implementation" / "python" / "0.1.0" / "API.tsv"
INVENTORY_JSON_PATH = REPO_ROOT / "python" / "validation" / "oracle" / "reference" / "inventory.json"
TS_SRC_DIR = REPO_ROOT / "packages" / "domain-harness" / "src"


def load_doubles_whitelist() -> dict[str, set[str]]:
    return records.load_doubles_whitelist(DOUBLES_PATH)


def load_reference(label: str = "a") -> list[Any]:
    path = REFERENCE_A_PATH if label == "a" else REFERENCE_B_PATH
    return load_records(path, whitelist=load_doubles_whitelist())


class _NonDictStandIn:
    """非 dict/list 普通对象，对应 JS 中无自有可枚举普通对象形态的输入（Map/boxed/Proxy/非规范数组等）。"""

    def __init__(self, label: str) -> None:
        self.label = label


def _promise_coroutine():
    async def _resolved():
        return True
    return _resolved()


def _cyclic_dict() -> dict:
    d: dict[str, Any] = {}
    d["self"] = d
    return d


def _cyclic_list() -> list:
    a: list[Any] = [1]
    a.append(a)
    return a


def _shared_dag_array() -> list:
    sh = {"v": 1}
    return [sh, sh]


def _shared_dag_obj() -> dict:
    sh = {"v": 1}
    return {"x": sh, "y": sh}


#: 与 ``ts/scenarios.mjs`` ``SPECIALS`` 一一对应的 Python 输入构造器。
#: 说明：对 TS 中不可线码化的对象（函数、Promise、Map、Set、Symbol、Proxy、getter、非规范数组等），
#: Python 侧构造触发相同 ``snapshot`` 分类与非泄漏行为的新实例；对具有自有可枚举字符串键的普通投影
#: （``frozen-object``/``non-enumerable``/``class-instance`` 等）给出相同的键值数据投影。
FILE_SPECIALS: dict[str, Callable[[], Any]] = {
    "function": lambda: (lambda: True),                        # JS function -> Not a JsonValue / Python callable -> INVALID
    "promise": _promise_coroutine,                             # JS Promise 对象 -> INVALID；Python 协程用完关闭，避免未 await 警告
    "map": lambda: _NonDictStandIn("map"),                      # JS Map -> Not a plain object；非 dict/list -> INVALID
    "set": lambda: {1, 2},                                     # JS Set -> INVALID；Python set -> INVALID
    "symbol": lambda: object(),                                # JS symbol -> INVALID；非 JSON 对象 -> INVALID
    "regexp": lambda: re.compile("a"),                         # JS RegExp -> INVALID；Python re.Pattern -> INVALID
    "cyclic-object": _cyclic_dict,                             # 自引用 dict -> 环检测 INVALID
    "cyclic-array": _cyclic_list,                              # 自引用 list -> 环检测 INVALID
    "shared-dag-array": _shared_dag_array,                     # 非环共享引用 -> 两端均允许 SUCCEEDED
    "shared-dag-obj": _shared_dag_obj,
    "getter-throws": lambda: _NonDictStandIn("getter-throws"), # TS 读取 getter 抛错 -> INVALID 且不泄露 marker；Python 拒绝非 dict 且不读属性
    "proxy-throws": lambda: _NonDictStandIn("proxy-throws"),   # TS Proxy ownKeys 抛错 -> INVALID 不泄露；Python 不触碰 __getattr__
    "frozen-object": lambda: {"a": 1},                         # Object.freeze({a:1}) 的自有可枚举投影 {'a':1}
    "non-enumerable": lambda: {"a": 1},                        # 非枚举键在 Object.entries 中被跳过 -> {'a':1}
    "symbol-key": lambda: {"a": 2},                            # Symbol 键被 Object.entries 跳过 -> {'a':2}
    "inherited-prop": lambda: {"own": "ok"},                   # 继承键被跳过 -> {'own':'ok'}
    "boxed-number": lambda: _NonDictStandIn("boxed-number"),   # Object(1) toString 为 [object Number] -> INVALID；非 dict -> INVALID
    "class-instance": lambda: {"a": 1},                        # JS class 实例的自有可枚举字符串键数据为 {'a':1} -> 两端 SUCCEEDED {a:1}
    "noncanonical-array": lambda: _NonDictStandIn("noncanonical-array"),  # 带额外属性的数组被 Noncanonical array 拒绝 -> INVALID
    "null-proto": lambda: {"a": 1},                            # 原型为 null 的对象 toString 为 [object Object] -> {'a':1}
}


def build_file_special(name: str) -> Any:
    if name not in FILE_SPECIALS:
        raise KeyError(f"unregistered file special: {name!r}")
    return FILE_SPECIALS[name]()


def materialize_py(spec: dict[str, Any]) -> Any:
    """``ts/scenarios.mjs`` ``materialize`` 的 Python 等价实现（线码数字 decode 为 float，下标显式 int()）。"""
    kind = spec["kind"]
    if kind == "repeat-char":
        return spec["ch"] * int(spec["n"])
    if kind == "json-deep-array":
        leaf = spec["leaf"] if spec.get("leaf") is not None else "0"
        return "[" * int(spec["depth"]) + leaf + "]" * int(spec["depth"])
    if kind == "json-deep-object":
        return '{"a":' * int(spec["depth"]) + "1" + "}" * int(spec["depth"])
    if kind == "yaml-deep-flow":
        return "[" * int(spec["depth"]) + "0" + "]" * int(spec["depth"])
    if kind == "yaml-deep-seq":
        return "- " * int(spec["depth"]) + "x"
    if kind == "json-spaces-number":
        num = spec["num"] if spec.get("num") is not None else "1"
        return " " * int(spec["spaces"]) + num
    if kind == "json-single-key-null":
        return '{"' + "k" * int(spec["keyLen"]) + '":null}'
    if kind == "write-deep-arr":
        v: Any = None
        for _ in range(int(spec["depth"])):
            v = [v]
        return v
    if kind == "write-deep-obj":
        v = None
        for _ in range(int(spec["depth"])):
            v = {"child": v}
        return v
    if kind == "write-array-len":
        return [(i if spec.get("fill") == "index" else None) for i in range(int(spec["n"]))]
    if kind == "json-array-of-zero":
        return "[" + ",".join("0" for _ in range(int(spec["n"]))) + "]"
    if kind == "json-source-of-bytes":
        return " " * (int(spec["nBytes"]) - 1) + "1"
    if kind == "yaml-source-of-bytes":
        return "#" + "a" * (int(spec["nBytes"]) - 3) + "\n1\n"
    if kind == "json-cjk-string-chars":
        return '"' + "中" * int(spec["chars"]) + '"'
    if kind == "yaml-cjk-comment-chars":
        return "# " + "中" * int(spec["chars"]) + "\n1\n"
    raise ValueError(f"unknown materialize kind: {kind!r}")


def run_reader_case(case: str, args: list[Any]) -> Any:
    if case == "files/readers/json-reuse-two-resources":
        r = JsonReader()
        return [r.read(args[0]), r.read(args[1])]
    if case == "files/readers/yaml-reuse-two-resources":
        r = YamlReader()
        return [r.read(args[0]), r.read(args[1])]
    if case == "files/readers/workflow-composition-readers":
        jr, yr = JsonReader(), YamlReader()
        return [jr.read(args[0]), jr.read(args[1]), yr.read(args[2]), yr.read(args[3])]
    op, a = args[0], args[1]
    if op == "json.read":
        return JsonReader().read(a)
    if op == "json.write":
        return JsonReader().write(a)
    if op == "yaml.read":
        return YamlReader().read(a)
    if op == "yaml.write":
        return YamlReader().write(a)
    raise ValueError(f"unknown reader op: {op!r}")


def run_candidate(record: Any, args: list[Any]) -> Any:
    fam = record.scenario
    if fam == "files-read-json":
        return read_json(args[0])
    if fam == "files-read-yaml":
        return read_yaml(args[0])
    if fam == "files-write-json":
        return write_json(args[0])
    if fam == "files-write-yaml":
        return write_yaml(args[0])
    if fam in ("files-special-write-json", "files-special-write-yaml"):
        val = build_file_special(args[0])
        try:
            return write_json(val) if fam.endswith("write-json") else write_yaml(val)
        finally:
            if inspect.iscoroutine(val):
                val.close()
    if fam == "files-generated-read-json":
        return read_json(materialize_py(args[0]))
    if fam == "files-generated-read-yaml":
        return read_yaml(materialize_py(args[0]))
    if fam == "files-generated-write-json":
        return write_json(materialize_py(args[0]))
    if fam == "files-generated-write-yaml":
        return write_yaml(materialize_py(args[0]))
    if fam == "files-roundtrip":
        fmt, v = args[0], args[1]
        if record.case.startswith("files/roundtrip/text-"):
            if fmt == "json":
                r1 = read_json(v)
                w = write_json(r1["value"]) if r1["kind"] == "SUCCEEDED" else None
                r2 = read_json(w["value"]) if (w and w["kind"] == "SUCCEEDED") else None
            else:
                r1 = read_yaml(v)
                w = write_yaml(r1["value"]) if r1["kind"] == "SUCCEEDED" else None
                r2 = read_yaml(w["value"]) if (w and w["kind"] == "SUCCEEDED") else None
            return {"read1": r1, "write": w, "read2": r2}
        w = write_json(v) if fmt == "json" else write_yaml(v)
        rd = (read_json(w["value"]) if fmt == "json" else read_yaml(w["value"])) if w["kind"] == "SUCCEEDED" else None
        return {"write": w, "read": rd}
    if fam == "files-readers":
        return run_reader_case(record.case, args)
    raise ValueError(f"unknown reference scenario: {fam!r}")


def check_record(record: Any) -> Any:
    """按 brief §5 协议逐条驱动候选并断言 ``diff_observation`` 为零差异。"""
    args = [decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    ctx = Context(record.doubles)
    obs = observe(lambda _c: run_candidate(record, args), ctx)
    diffs = diff_observation(record.expected, obs, "/actual")
    assert diffs == [], f"{record.case}: observation diffs = {diffs!r}"
    return obs
