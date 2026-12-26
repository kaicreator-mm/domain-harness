"""Python 测试共用的常量与辅助函数。

pytest 默认把每个不在包里的 ``conftest.py`` 都以同一个模块名 ``conftest`` 导入，
后导入的 conftest 会覆盖 ``sys.modules["conftest"]``。因此测试模块里写
``from conftest import X`` 在多棵测试树（如 ``python/tests/`` 与
``python/validation/oracle/tests/``）一起收集时不可靠：拿到的是最后加载的那个
conftest，可能缺少所需名字而触发 ``ImportError``。

共享的路径常量与辅助函数统一放在本模块（普通模块名 ``testkit``），不再放在 conftest 里，
测试与 fixture 都从这里导入。``sys.dont_write_bytecode = True`` 仍由 ``conftest.py`` 最先设置。
"""
import sys
from pathlib import Path
from typing import Any, Callable

TESTS_DIR = Path(__file__).resolve().parent
PYTHON_DIR = TESTS_DIR.parent
SRC_DIR = PYTHON_DIR / "src"
VALIDATION_DIR = PYTHON_DIR / "validation"
ORACLE_DIR = VALIDATION_DIR / "oracle"
REFERENCE_PATH = ORACLE_DIR / "reference" / "ts-record-a.jsonl"
DOUBLES_PATH = ORACLE_DIR / "scenarios" / "doubles.json"

# Put src layout and oracle library on sys.path without requiring an editable install.
# ``python/validation`` is added per A02 convention; ``python/validation/oracle`` holds ``dh_oracle``.
for _path in (SRC_DIR, VALIDATION_DIR, ORACLE_DIR, TESTS_DIR):
    _s = str(_path)
    if _s not in sys.path:
        sys.path.insert(0, _s)

from dh_oracle import decode, diff_observation, load_records
from dh_oracle.doubles import Context
from dh_oracle.observe import observe


def run_reference(record: Any, run: Callable[[Context, list[Any]], Any]) -> Any:
    """Drive a Python candidate from one TS reference record and assert zero observation diffs.

    Pipeline (mirrors ``python/validation/oracle/tests/test_doubles_reference.py``):
    1. ``dh_oracle.decode`` restores every positional input in ``record.input``.
    2. ``dh_oracle.doubles.Context(record.doubles)`` builds whitelisted doubles.
    3. ``dh_oracle.observe.observe`` runs ``run(ctx, args)`` and captures return/throw + traces.
    4. ``dh_oracle.diff_observation(record.expected, observation, "/actual")`` must be ``[]``.
    """
    args = [decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    ctx = Context(record.doubles)
    observation = observe(lambda run_ctx: run(run_ctx, args), ctx)
    diffs = diff_observation(record.expected, observation, "/actual")
    assert diffs == [], f"{record.case}: observation diffs = {diffs!r}"
    return observation
