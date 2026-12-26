"""B04 测试自有的路径常量、参照加载器、特殊值构造与四步驱动器。

本基线尚无后续 PR 引入的共享测试辅助模块，按派发要求路径常量与 ``run_reference`` 四步流水线
都在这里自有实现；测试模块导入本模块一律使用 ``from .helpers import ...`` 相对导入。
"""
from __future__ import annotations

import inspect
import sys
from pathlib import Path
from typing import Any, Callable

EXPR_TEST_DIR = Path(__file__).resolve().parent
PYTHON_DIR = EXPR_TEST_DIR.parent.parent
REPO_ROOT = PYTHON_DIR.parent
SRC_DIR = PYTHON_DIR / "src"
ORACLE_DIR = PYTHON_DIR / "validation" / "oracle"

# 确保直接导入本辅助模块时也能找到 domain_harness 与 dh_oracle（不修改上级测试配置）。
for _p in (str(SRC_DIR), str(ORACLE_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from dh_oracle import decode, diff_observation, load_records, records, specials  # noqa: E402
from dh_oracle.doubles import Context  # noqa: E402
from dh_oracle.observe import observe  # noqa: E402

from domain_harness.expression import BoundedExpressionElement  # noqa: E402

REFERENCE_PATH = ORACLE_DIR / "reference" / "ts-record-a.jsonl"
DOUBLES_PATH = ORACLE_DIR / "scenarios" / "doubles.json"
INVENTORY_PATH = ORACLE_DIR / "reference" / "inventory.json"
API_TSV_PATH = REPO_ROOT / "docs" / "implementation" / "python" / "0.1.0" / "API.tsv"
TS_SOURCE_PATH = REPO_ROOT / "packages" / "domain-harness" / "src" / "standard-expression.ts"

OWN_REFERENCE_DIR = EXPR_TEST_DIR / "reference"
OWN_REFERENCE_A = OWN_REFERENCE_DIR / "ts-record-a.jsonl"
OWN_REFERENCE_B = OWN_REFERENCE_DIR / "ts-record-b.jsonl"
OWN_MANIFEST_PATH = OWN_REFERENCE_DIR / "manifest.json"
OWN_DOUBLES_PATH = EXPR_TEST_DIR / "ts" / "doubles.json"
MANUAL_PATH = EXPR_TEST_DIR / "manual" / "expectations.json"
TS_SRC_DIR = REPO_ROOT / "packages" / "domain-harness" / "src"

TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"

INVALID = "EXPRESSION_INVALID"
LIMIT = "EXPRESSION_LIMIT"
INPUT = "EXPRESSION_INPUT"
EVAL = "EXPRESSION_EVALUATION"

#: ``ts/scenarios.mjs`` 中 ``EXTRA_OPTIONS`` 三个非线码构造在 Python 侧的等价输入。
#: 依据 ``limitsOf`` 只看原型与 6 个自有键描述符（不看键枚举性、不读其他键值）的性质：
#: - ``null`` 原型普通对象与 ``Object.prototype`` 原型普通对象都对应 Python 普通 ``dict``；
#: - 非枚举自有数据属性 ``maxOperations: 0`` 在 ``getOwnPropertyDescriptor`` 下与普通字典项等价；
#: - ``JSON.parse`` 产生的自有 ``__proto__`` 数据键在 Python ``dict`` 中只是普通字符串键，不改变原型。
EXTRA_OPTION_BUILDERS: dict[str, Callable[[], Any]] = {
    "null-proto-options": lambda: {"maxOperations": 1},
    "non-enum-limit-zero": lambda: {"maxOperations": 0},
    "own-proto-key-options": lambda: {"__proto__": {"maxOperations": 0}, "maxOperations": 1},
}

SPECIAL_POSITIONS = frozenset({"ast", "input", "options"})


def is_special_record(record: Any) -> bool:
    """结构判定非线码特殊参数用例（兼容 A01 ``expression/special-*`` 与本任务 ``expression-b04/special-*``）。"""
    if len(record.input) != 2:
        return False
    t0, t1 = record.input[0], record.input[1]
    if not isinstance(t0, dict) or not isinstance(t1, dict):
        return False
    if t0.get("t") != "str" or t1.get("t") != "str":
        return False
    name, where = t0.get("v"), t1.get("v")
    known = name in specials.SPECIALS or name in EXTRA_OPTION_BUILDERS
    return isinstance(name, str) and known and isinstance(where, str) and where in SPECIAL_POSITIONS


def build_named_special(name: str) -> Any:
    if name in EXTRA_OPTION_BUILDERS:
        return EXTRA_OPTION_BUILDERS[name]()
    return specials.build(name)


def close_if_coroutine(value: Any) -> None:
    """关闭未 await 的协程替身，避免解释器报告未等待协程警告（与 A02 ``test_model_json_reference`` 一致）。"""
    if inspect.iscoroutine(value):
        value.close()


def run_special_args(args: list[Any], element: BoundedExpressionElement | None = None) -> Any:
    name, where = args[0], args[1]
    el = element if element is not None else BoundedExpressionElement()
    value = build_named_special(name)
    try:
        if where == "ast":
            return el.evaluate(value, "{}")
        if where == "input":
            return el.evaluate('{"op":"literal","value":true}', value)
        return el.evaluate('{"op":"literal","value":true}', "{}", value)
    finally:
        close_if_coroutine(value)


def project_error_shape(element: BoundedExpressionElement, a: Any, i: Any, o: Any) -> dict[str, Any]:
    """与 ``ts/scenarios.mjs`` ``errShape`` 的 ``run`` 完全对应的返回投影。

    - ``ownKeys``：实例自有可枚举属性（Python ``vars(exc)`` 去掉类属性名 ``name`` 的防御性过滤；
      ``ExpressionError`` 的实例字典恒为空，与 TS ``Object.keys(err) == []`` 对应）。
    - ``protoIsTypeError``：直接原型为 ``TypeError.prototype`` 的 Python 对应——立即基类恰为 ``TypeError``
      （``ExpressionError`` 直接继承 ``TypeError`` 且 ``__base__ is TypeError``）。
    """
    try:
        value = element.evaluate(a, i, o)
        return {"threw": False, "value": value}
    except Exception as err:  # noqa: BLE001 - 测试投影需捕获候选抛出的任意 Exception 并与 TS 错误投影对照
        return {
            "threw": True,
            "name": getattr(err, "name", type(err).__name__),
            "message": str(err),
            "ownKeys": [k for k in vars(err) if k != "name"],
            "isTypeError": isinstance(err, TypeError),
            "protoIsTypeError": type(err).__base__ is TypeError,
        }


def run_multi_call_script(script: Any, element: BoundedExpressionElement | None = None) -> list[dict[str, Any]]:
    el = element if element is not None else BoundedExpressionElement()
    out: list[dict[str, Any]] = []
    for a, i, o in script:
        try:
            out.append({"ok": True, "value": el.evaluate(a, i, o)})
        except Exception as err:  # noqa: BLE001 - 与 TS multiCall 的 try/catch 投影对应
            out.append({"ok": False, "name": getattr(err, "name", type(err).__name__), "message": str(err)})
    return out


def call_candidate(record: Any, args: list[Any], element: BoundedExpressionElement | None = None) -> Any:
    """按用例结构把 ``record`` 的解码参数调用到 Python 候选上（TS ``run`` 的镜像）。"""
    el = element if element is not None else BoundedExpressionElement()
    case = record.case
    if case.startswith("expression-b04/err-shape-"):
        return project_error_shape(el, args[0], args[1], args[2])
    if case.startswith("expression-b04/multi-call-"):
        return run_multi_call_script(args[0], el)
    if is_special_record(record):
        return run_special_args(args, el)
    if len(args) == 2:
        return el.evaluate(args[0], args[1])
    assert len(args) == 3, f"unexpected positional arg count {len(args)} for {case}"
    return el.evaluate(args[0], args[1], args[2])


def run_reference(record: Any, run: Callable[[Context, list[Any]], Any]) -> Any:
    """自有四步参照驱动器（与 ``python/validation/oracle/tests/test_doubles_reference.py`` 同一流水线）：

    1. ``dh_oracle.decode`` 还原 ``record.input`` 中的每个位置参数；
    2. ``Context(record.doubles)`` 构造白名单替身；
    3. ``dh_oracle.observe.observe`` 执行 ``run(ctx, args)`` 并捕获返回/异常与轨迹快照；
    4. ``dh_oracle.diff_observation(record.expected, observation, '/actual')`` 必须为空列表。
    """
    args = [decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    ctx = Context(record.doubles)
    observation = observe(lambda run_ctx: run(run_ctx, args), ctx)
    diffs = diff_observation(record.expected, observation, "/actual")
    assert diffs == [], f"{record.case}: observation diffs = {diffs!r}; input = {record.input!r}"[:4000]
    return observation


def run_candidate_record(record: Any) -> Any:
    """用默认候选调用 ``call_candidate`` 驱动一条记录并断言观察与 TS 零差异（含零副作用轨迹）。"""
    obs = run_reference(record, lambda _ctx, args: call_candidate(record, args))
    assert obs.events == [] and obs.effects == [] and obs.cost == {}
    assert obs.clock == [] and obs.ids == [] and obs.authz == []
    return obs


def load_a01_expression_records() -> list[Any]:
    whitelist = records.load_doubles_whitelist(DOUBLES_PATH)
    loaded = load_records(REFERENCE_PATH, whitelist=whitelist)
    return [r for r in loaded if r.scenario == "expression"]


def load_own_records(label: str = "a") -> list[Any]:
    whitelist = records.load_doubles_whitelist(OWN_DOUBLES_PATH)
    return load_records(OWN_REFERENCE_DIR / f"ts-record-{label}.jsonl", whitelist=whitelist)


def default_tmp_base() -> Path:
    """临时目录根：Windows 本环境固定在 ``D:/xDev/_tmp/dh-py010-b04``（可由 ``DH_B04_TMP_DIR`` 覆盖）。"""
    import os

    override = os.environ.get("DH_B04_TMP_DIR")
    if override:
        return Path(override)
    win_tmp = Path("D:/xDev/_tmp/dh-py010-b04")
    if win_tmp.parent.is_dir():
        return win_tmp
    import tempfile

    return Path(tempfile.gettempdir()) / "dh-py010-b04"
