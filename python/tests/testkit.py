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

from dh_oracle import decode, diff_observation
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


def _root_contract(task: str) -> tuple[set[str], set[str]]:
    """冻结清单是根导出的依据，子包 __all__ 也可包含供兄弟模块使用的名字。"""
    import csv

    api = PYTHON_DIR.parent / "docs" / "implementation" / "python" / "0.1.0" / "API.tsv"
    with api.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    public = {row["python"] for row in rows}
    owned = {row["python"] for row in rows if row["task"] == task}
    assert owned and len(public) == len(rows) == 206
    return public, owned


def assert_task_exports(task: str, submodule: str) -> set[str]:
    """G01 前根包无任务导出；集成后逐项核对 __all__、dir 和实际对象身份。"""
    import importlib
    from types import ModuleType

    import domain_harness as root

    public, owned = _root_contract(task)
    source = importlib.import_module(f"domain_harness.{submodule}")
    integrated = "__all__" in vars(root)
    expected = owned if integrated else set()
    if integrated:
        assert set(root.__all__) == public and len(root.__all__) == len(public)
        assert public <= set(dir(root))
        for name in owned:
            assert getattr(root, name) is getattr(source, name), (submodule, name)
        extras = {n for n in dir(root) if not n.startswith("_")} - public
        for name in extras:
            obj = getattr(root, name)
            assert isinstance(obj, ModuleType) and obj.__name__ == f"domain_harness.{name}", name
    else:
        for name in owned:
            assert not hasattr(root, name), name
    assert set(dir(root)) & owned == expected
    for name in set(vars(source)) - public:
        if not name.startswith("_") and not isinstance(getattr(source, name), ModuleType):
            assert not hasattr(root, name) and name not in dir(root), name
    return expected


def task_export_probe(task: str, submodule: str) -> str:
    """在隔离解释器完成导入快照后执行；只引用已加载的包，无需导入测试依赖。"""
    public, owned = _root_contract(task)
    return (
        "\nimport domain_harness as root\n"
        f"source = root.{submodule}\n"
        f"public, owned = set({sorted(public)!r}), set({sorted(owned)!r})\n"
        "if '__all__' in vars(root):\n"
        "    assert set(root.__all__) == public and len(root.__all__) == len(public)\n"
        "    assert public <= set(dir(root))\n"
        "    assert all(getattr(root, n) is getattr(source, n) for n in owned)\n"
        "else:\n"
        "    assert all(not hasattr(root, n) and n not in dir(root) for n in owned)\n"
        "for n in set(vars(source)) - public:\n"
        "    if not n.startswith('_') and not isinstance(getattr(source, n), type(root)):\n"
        "        assert not hasattr(root, n) and n not in dir(root), n\n"
    )
