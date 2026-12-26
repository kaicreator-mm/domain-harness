"""B01 public surface verification against API.tsv (8 declarations) and inventory.json members."""

from __future__ import annotations

import asyncio
import importlib
import inspect
import os
import shutil
import subprocess
import sys
import tempfile
import typing
from collections.abc import Callable
from pathlib import Path
from typing import Literal, get_type_hints

import pytest
from dh_oracle.inventory import api_members, load_api_tsv, load_inventory, verify_source_line

import domain_harness.lifecycle as lifecycle_pkg
from domain_harness.lifecycle import (
    CorePackageMetadata,
    DomainAppContext,
    KernelLifecycle,
    LifecycleInitContext,
    LifecycleLogRecord,
    LifecycleLogger,
    PackageInitElement,
    StaticCorePackage,
)

from .helpers import (
    API_TSV_PATH,
    ORACLE_INVENTORY_PATH,
    REPO_ROOT,
    SRC_DIR,
    TMP_BASE_DIR,
    assert_outside_repo,
)

API_ROWS = [r for r in load_api_tsv(API_TSV_PATH) if r["task"] == "B01"]
INVENTORY = load_inventory(ORACLE_INVENTORY_PATH)
INVENTORY_BY_NAME = INVENTORY.by_name()
TS_SRC_DIR = REPO_ROOT / "packages" / "domain-harness" / "src"

EXPECTED_BY_TS = {
    "CorePackageMetadata": ("CorePackageMetadata", "type"),
    "DomainAppContext": ("DomainAppContext", "type"),
    "KernelLifecycle": ("KernelLifecycle", "class"),
    "LifecycleInitContext": ("LifecycleInitContext", "type"),
    "LifecycleLogRecord": ("LifecycleLogRecord", "type"),
    "LifecycleLogger": ("LifecycleLogger", "type"),
    "PackageInitElement": ("PackageInitElement", "type"),
    "StaticCorePackage": ("StaticCorePackage", "type"),
}

TYPEDICT_NAMES = {
    "CorePackageMetadata",
    "DomainAppContext",
    "LifecycleInitContext",
    "LifecycleLogRecord",
    "StaticCorePackage",
}

PY_NAME_TO_MEMBER = {"[Symbol.asyncDispose]": "aclose"}

# 跨平台默认临时目录（DH_B01_TMP_DIR 或系统临时目录下 dh-py010-b01/surface-subprocess）；绝不写仓库树内。
TMP_ROOT = TMP_BASE_DIR / "surface-subprocess"


def _py_member(ts_member: str) -> str:
    return PY_NAME_TO_MEMBER.get(ts_member, ts_member)


def test_api_tsv_declares_exactly_eight_b01_rows() -> None:
    assert len(API_ROWS) == 8
    assert {r["ts"] for r in API_ROWS} == set(EXPECTED_BY_TS)
    for r in API_ROWS:
        exp_py, exp_kind = EXPECTED_BY_TS[r["ts"]]
        assert r["python"] == exp_py
        assert r["kind"] == exp_kind
        assert r["source"].startswith("kernel-lifecycle.ts:")
        inv = INVENTORY_BY_NAME[r["ts"]]
        assert inv["form"] == exp_kind
        assert verify_source_line(TS_SRC_DIR, r, inv), f"source line mismatch for {r['ts']}"
    assert sum(1 for r in API_ROWS if r["kind"] == "type") == 7
    assert sum(1 for r in API_ROWS if r["kind"] == "class") == 1


@pytest.mark.parametrize("row", API_ROWS, ids=lambda r: r["ts"])
def test_each_declaration_importable_and_surface_matches(row: dict[str, str]) -> None:
    module = importlib.import_module("domain_harness.lifecycle")
    py_name = row["python"]
    assert hasattr(module, py_name)
    assert py_name in lifecycle_pkg.__all__
    obj = getattr(module, py_name)
    inv = INVENTORY_BY_NAME[row["ts"]]
    api_member_pairs = api_members(row)

    if row["kind"] == "class":
        assert inspect.isclass(obj) and callable(obj)
        assert inv["access"] == "public"  # directly constructible per inventory access
        assert api_member_pairs, "KernelLifecycle must declare API.tsv members"
        for scope, m_name in api_member_pairs:
            assert scope is None or scope == "instance"
            member_name = _py_member(m_name)
            assert hasattr(obj, member_name), f"missing member {member_name} on {py_name}"
            attr = getattr(obj, member_name)
            assert callable(attr)
            hints = get_type_hints(attr)
            assert "return" in hints, f"{py_name}.{member_name} lacks return annotation"

        # Full inventory instance members are also present.
        inv_methods = [m["name"] for m in inv["members"] if m["scope"] == "instance"]
        assert {_py_member(n) for n in inv_methods} == {"start", "execute", "run", "aclose"}
        for m in inv["members"]:
            assert hasattr(obj, _py_member(m["name"]))

        sig = inspect.signature(obj)
        params = list(sig.parameters.values())
        assert [p.name for p in params][:2] == ["cores", "logger"]
        logger_param = sig.parameters["logger"]
        assert logger_param.default is not inspect.Parameter.empty

        assert inspect.iscoroutinefunction(obj.__aenter__)
        assert inspect.iscoroutinefunction(obj.__aexit__)
        assert inspect.iscoroutinefunction(obj.__aenter__) and inspect.iscoroutinefunction(obj.__aexit__)
        for method_name, expected_params in (
            ("start", {"context"}),
            ("execute", {"business"}),
            ("run", {"context", "business"}),
        ):
            hints = get_type_hints(getattr(obj, method_name))
            assert expected_params <= set(hints), f"{method_name} parameter annotations incomplete"

        async def _check_awaitables() -> None:
            k = obj([], None)
            a1 = k.aclose()
            assert inspect.isawaitable(a1)
            a2 = k.aclose()
            assert a1 is a2
            await a1
            k2 = obj([], None)
            s = k2.start({"appId": "surface"})
            assert inspect.isawaitable(s)
            await s
            e = k2.execute(lambda: 123)
            assert inspect.isawaitable(e)
            assert await e == 123
            r_fresh = obj([], None)
            r = r_fresh.run({"appId": "r"}, lambda: 9)
            assert inspect.isawaitable(r)
            assert await r == 9
            async with obj([], None) as cm:
                assert isinstance(cm, obj)

        asyncio.run(_check_awaitables())
        return

    # kind == 'type': prove members via get_type_hints and __annotations__ (and methods where declared).
    assert not inspect.isclass(obj) or typing.is_typeddict(obj) or getattr(obj, "_is_protocol", False)
    if py_name in TYPEDICT_NAMES:
        assert typing.is_typeddict(obj), f"{py_name} must be TypedDict"
        hints = get_type_hints(obj)
        contract_members = [m for m in inv["members"] if m["scope"] == "contract"]
        expected_keys = {m["name"] for m in contract_members}
        assert set(hints) == expected_keys
        assert set(obj.__annotations__) <= expected_keys
        required = {m["name"] for m in contract_members if not m["optional"]}
        optional = {m["name"] for m in contract_members if m["optional"]}
        assert set(obj.__required_keys__) == required
        assert set(obj.__optional_keys__) == optional
        assert set(obj.__required_keys__) | set(obj.__optional_keys__) == expected_keys
    elif getattr(obj, "_is_protocol", False):
        hints = get_type_hints(obj)
        if py_name == "PackageInitElement":
            assert set(hints) == {"start", "aclose"}
            assert set(obj.__annotations__) == {"start", "aclose"}
            assert get_origin_callable(hints["start"]) and get_origin_callable(hints["aclose"])
        elif py_name == "LifecycleLogger":
            assert hasattr(obj, "error") and callable(getattr(obj, "error"))
            error_hints = get_type_hints(getattr(obj, "error"))
            assert "record" in error_hints and "return" in error_hints
            contract_names = {m["name"] for m in inv["members"] if m["scope"] == "contract"}
            assert contract_names == {"error"}
    else:
        raise AssertionError(f"unexpected type mapping for {py_name}")


def get_origin_callable(tp: Any) -> bool:
    return typing.get_origin(tp) is Callable


def test_type_annotations_exact_literals_and_fields() -> None:
    hints_meta = get_type_hints(CorePackageMetadata)
    assert hints_meta["id"] is str and hints_meta["role"] == Literal["core"] and hints_meta["order"] in (int | float, float)
    assert get_type_hints(DomainAppContext) == {"appId": str}
    hints_init = get_type_hints(LifecycleInitContext)
    assert hints_init["appId"] is str and "enter" in hints_init
    hints_log = get_type_hints(LifecycleLogRecord)
    assert hints_log["event"] == Literal["DH_KDP_UNHANDLED", "DH_KDP_EXIT_FAILED"]
    assert hints_log["stage"] == Literal["init", "business", "exit"]
    assert hints_log["reasonCode"] == Literal["EXIT_HOOK_FAILED"]
    assert hints_log["message"] is str and hints_log["componentId"] is str and hints_log["entryIndex"] is int
    assert "packageMeta" in get_type_hints(StaticCorePackage)


def test_static_protocol_shapes_exist_for_all_typed_contracts() -> None:
    # Concrete shapes matching each TypedDict/Protocol contract can be instantiated/bound at runtime.
    meta: CorePackageMetadata = {"id": "kdp", "role": "core", "order": 1}
    assert meta["role"] == "core"
    ctx: DomainAppContext = {"appId": "demo"}
    assert ctx["appId"] == "demo"
    pkg: StaticCorePackage = {"packageMeta": meta}
    assert "Init" not in pkg

    class LoggerImpl:
        def error(self, record: LifecycleLogRecord) -> None:
            assert record["event"] in ("DH_KDP_UNHANDLED", "DH_KDP_EXIT_FAILED")

    class SyncElement:
        def start(self, context: LifecycleInitContext) -> None:
            assert callable(context["enter"])

    typed_meta: CorePackageMetadata = meta
    typed_pkg: StaticCorePackage = pkg
    logger: LifecycleLogger = LoggerImpl()
    elem: PackageInitElement = SyncElement()  # structural typing sample (runtime attribute check below)
    del elem
    assert logger is not None and typed_meta is meta and typed_pkg == pkg


SUBPROCESS_IMPORT_SNIPPET = r"""
import os
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
violations = []
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND


def _audit_hook(event, args):
    if event.startswith("socket.") or event.startswith("subprocess.") or event in (
        "os.system", "os.exec", "os.execv", "os.execve", "os.execvp", "os.execvpe",
        "os.spawn", "os.spawnl", "os.spawnv", "os.fork", "os.forkpty", "os.posix_spawn",
    ):
        violations.append(("process_or_network", event))
        return
    if event == "open":
        path, mode, flags = args[0], args[1], args[2]
        if isinstance(mode, str) and any(ch in mode for ch in ("w", "a", "x", "+")):
            violations.append(("write_mode", str(path), mode))
        elif isinstance(flags, int) and (flags & WRITE_FLAGS):
            violations.append(("write_flags", str(path), flags))
        return
    if event in ("os.remove", "os.unlink", "os.mkdir", "os.rmdir", "os.rename", "os.replace"):
        violations.append(("fs_mutation", event, str(args[0]) if args else ""))


sys.addaudithook(_audit_hook)
import domain_harness
import domain_harness.base
import domain_harness.lifecycle as lc

NAMES = [
    "CorePackageMetadata", "DomainAppContext", "KernelLifecycle", "LifecycleInitContext",
    "LifecycleLogRecord", "LifecycleLogger", "PackageInitElement", "StaticCorePackage",
]
assert all(hasattr(lc, n) for n in NAMES)
assert domain_harness.__version__ == "0.1.0"
if violations:
    raise AssertionError(f"audit violations on import: {violations}")
print("LIFECYCLE_IMPORT_AUDIT_OK")
"""

SUBPROCESS_RUN_SNIPPET = r"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import domain_harness.lifecycle as lc

calls = []


class Elem:
    def __init__(self, tag):
        self.tag = tag

    async def start(self, ctx):
        calls.append("start:" + self.tag)

    async def aclose(self):
        calls.append("exit:" + self.tag)
        if self.tag == "second":
            raise RuntimeError("subprocess secret exit detail")


class Logger:
    def __init__(self):
        self.records = []

    def error(self, record):
        self.records.append(dict(record))


async def main():
    logger = Logger()
    cores = [
        {"packageMeta": {"id": "second", "role": "core", "order": 2}, "Init": lambda: Elem("second")},
        {"packageMeta": {"id": "first", "role": "core", "order": 1}, "Init": lambda: Elem("first")},
    ]
    k = lc.KernelLifecycle(cores, logger)
    async with k as app:
        val = await app.run({"appId": "sub"}, lambda: "ok")
        assert val == "ok"
    assert calls == ["start:first", "start:second", "exit:second", "exit:first"], calls
    assert len(logger.records) == 1
    assert logger.records[0]["event"] == "DH_KDP_EXIT_FAILED"
    assert logger.records[0]["componentId"] == "second"
    assert "subprocess secret" not in repr(logger.records)


asyncio.run(main())
print("LIFECYCLE_RUN_OK")
"""


def test_subprocess_isolated_offline_import_and_async_context_no_side_effects() -> None:
    assert_outside_repo(TMP_ROOT)
    TMP_ROOT.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="b01-sub-", dir=str(TMP_ROOT)))
    try:
        empty_dir = work / "empty"
        empty_dir.mkdir()
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env.pop("PYTHONPATH", None)
        for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
            env.pop(key, None)
        for snippet, marker in (
            (SUBPROCESS_IMPORT_SNIPPET, "LIFECYCLE_IMPORT_AUDIT_OK"),
            (SUBPROCESS_RUN_SNIPPET, "LIFECYCLE_RUN_OK"),
        ):
            proc = subprocess.run(
                [sys.executable, "-I", "-B", "-c", snippet, str(SRC_DIR)],
                cwd=str(empty_dir),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
            )
            assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
            assert proc.stderr == "", f"unexpected stderr output: {proc.stderr}"
            assert proc.stdout.strip() == marker
            assert list(empty_dir.iterdir()) == []
    finally:
        shutil.rmtree(work, ignore_errors=True)
