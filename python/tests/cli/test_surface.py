"""B06 公开表面核对：API.tsv 2 项声明、inventory.json 成员/签名与 Python 运行时类型标注。"""
from __future__ import annotations

import inspect
import json
import os
import subprocess
import sys
import typing
from pathlib import Path

import pytest
from dh_oracle.inventory import (
    api_members,
    load_api_tsv,
    load_inventory,
    member_index,
    verify_inventory,
)

import domain_harness.base as base
import domain_harness.cli as cli_module
from domain_harness.cli import CliAbortSignal, CliElement, CliRunOptions

from .helpers import API_TSV_PATH, ORACLE_INVENTORY_PATH, PYTHON_DIR

B06_TS_NAMES = {"CliElement", "CliRunOptions"}


def _b06_rows() -> list[dict[str, str]]:
    return [r for r in load_api_tsv(API_TSV_PATH) if r["task"] == "B06"]


def test_api_tsv_b06_declarations_exact() -> None:
    rows = _b06_rows()
    assert len(rows) == 2
    assert {r["ts"] for r in rows} == B06_TS_NAMES
    assert {r["python"] for r in rows} == B06_TS_NAMES
    by_ts = {r["ts"]: r for r in rows}
    assert by_ts["CliElement"]["kind"] == "class"
    assert by_ts["CliElement"]["python"] == "CliElement"
    assert api_members(by_ts["CliElement"]) == [(None, "run")]
    assert by_ts["CliRunOptions"]["kind"] == "type"
    assert by_ts["CliRunOptions"]["python"] == "CliRunOptions"
    assert api_members(by_ts["CliRunOptions"]) == []

    # Reference inventory itself agrees with frozen API.tsv (all 206 rows, and source line check).
    inv = load_inventory(ORACLE_INVENTORY_PATH)
    assert verify_inventory(inv, load_api_tsv(API_TSV_PATH)) == []


def test_inventory_b06_entries_and_members_match_contract() -> None:
    inv = load_inventory(ORACLE_INVENTORY_PATH)
    by_name = inv.by_name()
    assert B06_TS_NAMES <= set(by_name)

    ce = by_name["CliElement"]
    assert ce["form"] == "class" and ce["access"] == "public"
    assert any("timeoutMs?: number" in s and "maxOutputBytes?: number" in s for s in ce["signatures"])
    ce_members = member_index(ce)
    assert ("instance", "run") in ce_members
    assert ce_members[("instance", "run")]["kind"] == "method"
    assert ce_members[("instance", "run")]["optional"] is False

    cro = by_name["CliRunOptions"]
    assert cro["form"] == "type"
    cro_members = member_index(cro)
    expected_keys = {"stdin", "signal", "maxInputBytes"}
    assert {m["name"] for m in cro["members"] if m["scope"] == "contract"} == expected_keys
    for key in expected_keys:
        member = cro_members[("contract", key)]
        assert member["kind"] == "property"
        assert member["optional"] is True


def test_every_python_name_importable_from_cli_package() -> None:
    for row in _b06_rows():
        target = getattr(cli_module, row["python"], None)
        assert target is not None, f"missing export {row['python']}"
        assert row["python"] in cli_module.__all__


def test_clielement_class_kind_members_and_signatures() -> None:
    assert isinstance(CliElement, type)
    assert callable(CliElement)

    # Constructor signature: snake_case parameters, defaults 10_000 / 65_536, both optional.
    ctor_sig = inspect.signature(CliElement.__init__)
    ctor_params = [p for name, p in ctor_sig.parameters.items() if name != "self"]
    assert [p.name for p in ctor_params] == ["timeout_ms", "max_output_bytes"]
    assert [p.default for p in ctor_params] == [10_000, 65_536]
    assert all(p.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD for p in ctor_params)

    # Public members from API.tsv and inventory exist and are instance methods.
    row = next(r for r in _b06_rows() if r["ts"] == "CliElement")
    declared = [name for _scope, name in api_members(row)]
    assert declared == ["run"]
    for name in declared:
        member = getattr(CliElement, name, None)
        assert member is not None and callable(member)
        assert not isinstance(CliElement.__dict__.get(name), (staticmethod, classmethod))

    run_sig = inspect.signature(CliElement.run)
    run_params = [p for name, p in run_sig.parameters.items() if name != "self"]
    assert [p.name for p in run_params] == ["file", "args", "options"]
    assert run_params[0].default is inspect.Parameter.empty
    assert run_params[1].default is inspect.Parameter.empty
    assert run_params[2].default is base.UNDEFINED  # omitted option sentinel per L2/brief

    hints = typing.get_type_hints(CliElement.run)
    assert hints["file"] is str
    assert hints["return"] is str
    assert typing.get_args(hints["args"]) == (str,)
    option_args = typing.get_args(hints["options"])
    assert CliRunOptions in option_args
    assert base.Undefined in option_args

    # Annotations exist as real runtime objects (not stringified forward refs).
    for key, value in CliElement.run.__annotations__.items():
        assert not isinstance(value, str), f"stringized annotation {key}: {value!r}"

    # Promise<string> maps to an awaitable coroutine returning str (runtime check in behavior tests).
    assert inspect.iscoroutinefunction(CliElement.run)


def test_clielement_call_returns_awaitable_of_str(recwarn: pytest.WarningsChecker) -> None:
    import asyncio

    async def _check() -> None:
        coro = CliElement().run("dh-b06-definitely-missing-surface-exe-7c21", [])
        assert inspect.isawaitable(coro)
        try:
            await coro
        except Exception as exc:
            assert str(exc) == "CLI_SPAWN"
        else:
            raise AssertionError("expected missing executable to reject")

    asyncio.run(_check())
    assert [w for w in recwarn.list if issubclass(w.category, RuntimeWarning)] == []


def test_clirunoptions_type_kind_fields_optional_and_typed() -> None:
    assert typing.is_typeddict(CliRunOptions)
    assert not typing.is_typeddict(CliElement)

    keys = {"stdin", "signal", "maxInputBytes"}
    hints = typing.get_type_hints(CliRunOptions)
    assert set(hints) == keys
    assert hints["stdin"] is str
    assert hints["maxInputBytes"] is int
    assert hints["signal"] is CliAbortSignal

    # Every inventory contract member is present and optional.
    inv = load_inventory(ORACLE_INVENTORY_PATH).by_name()["CliRunOptions"]
    for member in inv["members"]:
        if member["scope"] == "contract":
            assert member["name"] in hints
            assert member["optional"] is True
    assert CliRunOptions.__required_keys__ == frozenset()
    assert set(CliRunOptions.__optional_keys__) == keys

    assert CliRunOptions.__annotations__["stdin"] is str
    for key, value in CliRunOptions.__annotations__.items():
        assert not isinstance(value, str), f"stringized TypedDict annotation {key}"

    # At runtime a TypedDict value is an ordinary dict; minimal partial shapes are valid.
    opts: CliRunOptions = {"maxInputBytes": 16}
    assert isinstance(opts, dict) and opts == {"maxInputBytes": 16}
    opts2: CliRunOptions = {}
    assert opts2 == {}


def test_abort_signal_protocol_and_documented_interface() -> None:
    assert isinstance(CliAbortSignal, type)  # Protocol class
    # 协议类判定用 issubclass：对类对象用 isinstance(…, Protocol) 恒为 False。
    assert issubclass(CliAbortSignal, typing.Protocol)
    assert CliAbortSignal.__annotations__["aborted"] is bool
    # 协议成员全集没有跨版本的公开等价物：属性成员改查 get_type_hints 的键，
    # 方法成员由下方对 add_callback / remove_callback 的 callable 检查覆盖，
    # 两者合起来表达同一断言意图（aborted 是协议成员）。
    assert "aborted" in typing.get_type_hints(CliAbortSignal)
    assert callable(getattr(CliAbortSignal, "add_callback", None))
    assert callable(getattr(CliAbortSignal, "remove_callback", None))
    cb_sig = inspect.signature(CliAbortSignal.add_callback)
    assert "once" in cb_sig.parameters and cb_sig.parameters["once"].default is True

    doc = cli_module.__doc__ or ""
    for token in ("aborted", "add_callback", "remove_callback", "asyncio.Event"):
        assert token in doc, f"module docstring must document signal interface token {token!r}"


def test_importing_cli_submodule_does_not_touch_root_public_surface(tmp_path: Path) -> None:
    """导入 ``domain_harness.cli`` 只在根包绑定 ``cli`` 属性，不重导出任何 B06 公开名字。

    断言不依赖「当前有哪些兄弟模块」：同一 pytest 进程里，其它测试导入的兄弟子模块会把
    各自属性挂到根包对象上，写死根包公开面名单会随集成进度失效；因此重导出检查只针对
    B06 自己的公开名字，「只绑定子模块属性」改用干净子解释器做导入前后快照——pytest
    进程里 ``domain_harness.cli`` 早已被导入，进程内再导入不会重新绑定任何属性，断言会空转。
    """
    import domain_harness

    public = [n for n in dir(domain_harness) if not n.startswith("_")]
    for name in ("CliElement", "CliRunOptions", "CliError", "CliAbortSignal"):
        assert name not in public, f"root package must not re-export {name}"

    src_dir = PYTHON_DIR / "src"
    probe = (
        "import json, sys\n"
        "import domain_harness\n"
        "before = set(dir(domain_harness))\n"
        "all_before = getattr(domain_harness, '__all__', None)\n"
        "import domain_harness.cli\n"
        "after = set(dir(domain_harness))\n"
        "all_after = getattr(domain_harness, '__all__', None)\n"
        "names = {'CliElement', 'CliRunOptions', 'CliError', 'CliAbortSignal'}\n"
        "print(json.dumps({'new': sorted(after - before),"
        " 'b06_before': sorted(before & names),"
        " 'b06_after': sorted(after & names),"
        " 'all_before': all_before, 'all_after': all_after}, sort_keys=True))\n"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = str(src_dir)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", "-c", probe],
        cwd=str(tmp_path), env=env, capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    # 干净解释器里兄弟能力模块从未被导入；导入 cli 新增的根包属性只能是 cli 本身及其
    # 树内依赖 base（cli/__init__ 导入 domain_harness.base），任何其它属性都属越界。
    assert set(payload["new"]) <= {"base", "cli"}, f"unexpected root attributes: {payload['new']!r}"
    assert payload["b06_before"] == [] and payload["b06_after"] == []
    assert payload["all_before"] == payload["all_after"]
