"""Shared constants and helpers for ``python/tests/cli`` tests (package-relative imports only)."""
from __future__ import annotations

import asyncio
import os
import shutil
import sys
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

CLI_TESTS_DIR = Path(__file__).resolve().parent
TESTS_DIR = CLI_TESTS_DIR.parent
PYTHON_DIR = TESTS_DIR.parent
REPO_ROOT = PYTHON_DIR.parent

ORACLE_DIR = PYTHON_DIR / "validation" / "oracle"
for _p in (str(PYTHON_DIR / "src"), str(ORACLE_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

REFERENCE_DIR = CLI_TESTS_DIR / "reference"
REFERENCE_PATH = REFERENCE_DIR / "ts-record-a.jsonl"
REFERENCE_B_PATH = REFERENCE_DIR / "ts-record-b.jsonl"
MANIFEST_PATH = REFERENCE_DIR / "manifest.json"
DOUBLES_PATH = CLI_TESTS_DIR / "ts" / "doubles.json"
MANUAL_PATH = CLI_TESTS_DIR / "manual" / "expectations.json"
ORACLE_INVENTORY_PATH = ORACLE_DIR / "reference" / "inventory.json"
API_TSV_PATH = REPO_ROOT / "docs" / "implementation" / "python" / "0.1.0" / "API.tsv"
TS_SRC_DIR = REPO_ROOT / "packages" / "domain-harness" / "src"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
EXPECTED_CASE_COUNT = 81

#: Fixed controlled child scripts executed as ``python_exe() -B -c <script> ...``.
#: User arguments start at ``sys.argv[1]`` (mirroring Node ``process.argv[1]`` for ``node -e``).
#: All stdout/stderr writes go through binary buffers to emit exact UTF-8 bytes on every platform.
PY_SCRIPTS: dict[str, str] = {
    "echo": "import sys;sys.stdout.buffer.write(sys.stdin.buffer.read())",
    "argv-json": 'import json,sys;sys.stdout.write(json.dumps(sys.argv[1:],ensure_ascii=False,separators=(",",":")))',
    "ok": "import sys;sys.stdout.buffer.write(b'ok')",
    "write-text": 'import sys;sys.stdout.buffer.write(sys.argv[1].encode("utf-8"))',
    "quiet": "0",
    "stderr-exit": 'import sys;sys.stderr.buffer.write(sys.argv[1].encode("utf-8"));sys.stderr.buffer.flush();sys.exit(int(sys.argv[2]))',
    "both": 'import sys;sys.stdout.buffer.write(sys.argv[1].encode("utf-8"));sys.stderr.buffer.write(sys.argv[2].encode("utf-8"));sys.stdout.buffer.flush();sys.stderr.buffer.flush();sys.exit(int(sys.argv[3]))',
    "overflow-hold": 'import sys,time;sys.stdout.buffer.write(b"x"*int(sys.argv[1]));sys.stdout.buffer.flush();time.sleep(30)',
    "stderr-overflow-hold": 'import sys,time;sys.stderr.buffer.write(b"e"*int(sys.argv[1]));sys.stderr.buffer.flush();time.sleep(30)',
    "write-hold": 'import sys,time;sys.stdout.buffer.write(sys.argv[1].encode("utf-8"));sys.stdout.buffer.flush();time.sleep(30)',
    "large-both": 'import sys;sys.stdout.buffer.write(b"a"*int(sys.argv[1]));sys.stdout.buffer.flush();sys.stderr.buffer.write(b"b"*int(sys.argv[2]));sys.stderr.buffer.flush()',
    "sleep": "import time;time.sleep(30)",
    "swallow-stdin-timeout": 'import sys,time;d=sys.stdin.buffer.read();sys.stdout.buffer.write(b"got:"+d);sys.stdout.buffer.flush();time.sleep(30)',
    "raw-hex": "import sys;h=sys.argv[1];sys.stdout.buffer.write(bytes.fromhex(h[:len(h)//2*2]));sys.stdout.buffer.flush()",
    "split-utf8": 'import sys,time;sys.stdout.buffer.write(bytes.fromhex(sys.argv[1]));sys.stdout.buffer.flush();time.sleep(0.04);sys.stdout.buffer.write(bytes.fromhex(sys.argv[2]));sys.stdout.buffer.flush()',
    "grandchild-ok": 'import subprocess,sys;subprocess.Popen([sys.executable,"-B","-c","import time;time.sleep(0.4)"],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);sys.stdout.buffer.write(b"ok");sys.stdout.buffer.flush()',
    "active-abort": 'import os,sys,time;f=open(sys.argv[1],"w");f.write(str(os.getpid()));f.close();time.sleep(30)',
}


def python_exe() -> str:
    """Real Python interpreter executable (avoids venv launcher shims so direct child PID equals script PID)."""
    return getattr(sys, "_base_executable", None) or sys.executable


def py_argv(mode: str, extra: list[str] | tuple[str, ...] = ()) -> list[str]:
    """Child ``argv`` after executable path: ``['-B', '-c', script, ...extra]``."""
    return ["-B", "-c", PY_SCRIPTS[mode], *extra]


def py_invocation(script_code: str, extra: list[str] | tuple[str, ...] = ()) -> tuple[str, list[str]]:
    """Full ``(file, args)`` for running an arbitrary controlled Python snippet with bytecode off."""
    return python_exe(), ["-B", "-c", script_code, *extra]


class FakeSignal:
    """In-test implementation of ``CliAbortSignal`` with test controls (abort, listener count)."""

    def __init__(self, *, abort_on_add: bool = False) -> None:
        self.aborted = False
        self._listeners: list[tuple[Callable[[], None], bool]] = []
        self._abort_on_add = abort_on_add
        self.aborted_events = 0

    def add_callback(self, callback: Callable[[], None], once: bool = True) -> None:
        self._listeners.append((callback, once))
        if self.aborted:
            self._notify()
        elif self._abort_on_add:
            self.abort()

    def remove_callback(self, callback: Callable[[], None]) -> None:
        self._listeners = [(cb, once) for cb, once in self._listeners if cb is not callback]

    def abort(self) -> None:
        if not self.aborted:
            self.aborted = True
        self._notify()

    def _notify(self) -> None:
        self.aborted_events += 1
        for cb, once in list(self._listeners):
            if once:
                self._listeners = [(c, o) for c, o in self._listeners if c is not cb]
            cb()

    def listener_count(self) -> int:
        return len(self._listeners)


def run_async(coro: Awaitable[Any], *, flush_seconds: float = 0.02) -> Any:
    """Run an awaitable on a fresh event loop and assert loop hygiene.

    Asserts no event-loop exception-handler records were emitted and no background task was left
    running once the awaited call completed.
    """
    loop = asyncio.new_event_loop()
    errors: list[dict[str, Any]] = []
    loop.set_exception_handler(lambda _lp, ctx: errors.append(ctx))
    try:
        result = loop.run_until_complete(coro)
        leaked = [t for t in asyncio.all_tasks(loop) if not t.done()]
        assert leaked == [], f"background tasks still running after completion: {leaked!r}"
        return result
    finally:
        pending = [t for t in asyncio.all_tasks(loop) if not t.done()]
        for task in pending:
            task.cancel()
        try:
            if pending:
                loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            loop.run_until_complete(asyncio.sleep(flush_seconds))
        finally:
            loop.close()
        assert errors == [], f"event loop exception handler reported errors: {errors!r}"


def process_alive(pid: int) -> bool:
    """Return True if process ``pid`` is currently running (not exited, not a zombie)."""
    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            exit_code = ctypes.c_ulong(0)
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return False
            return exit_code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


async def wait_for_file(path: Path, *, timeout: float = 6.0) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while not path.is_file():
        if loop.time() > deadline:
            raise AssertionError(f"timed out waiting for child marker file {path}")
        await asyncio.sleep(0.01)


def file_and_args_for_spec(spec: dict[str, Any]) -> tuple[str, list[str]]:
    """Python mirror of ``scenarios.mjs`` ``fileAndArgs`` against ``python_exe()``."""
    mode = spec.get("mode", "ok")
    script = PY_SCRIPTS[mode]
    spawn_kind = spec.get("spawn", "node")
    extra = list(spec.get("argv") or [])
    if spawn_kind == "missing":
        return "dh-b06-missing-exec-4c8f19", extra
    if spawn_kind == "empty":
        return "", extra
    if spawn_kind == "nul-file":
        return "bad\0file", extra
    if spawn_kind == "dir":
        return tempfile.gettempdir(), []
    return python_exe(), ["-B", "-c", script, *extra]


def make_cli_for_spec(spec: dict[str, Any]):
    from domain_harness.base import UNDEFINED
    from domain_harness.cli import CliElement

    return CliElement(spec.get("timeoutMs", UNDEFINED), spec.get("maxOutputBytes", UNDEFINED))


def base_options_for_spec(spec: dict[str, Any]) -> dict[str, Any]:
    options: dict[str, Any] = {}
    if "stdin" in spec:
        options["stdin"] = spec["stdin"]
    if "maxInputBytes" in spec:
        options["maxInputBytes"] = spec["maxInputBytes"]
    signal_kind = spec.get("signal")
    if signal_kind == "pre-aborted":
        sig = FakeSignal()
        sig.abort()
        options["signal"] = sig
    elif signal_kind == "null":
        options["signal"] = None
    return options


def call_cli_run(cli, file: str, args: list[str], options: dict[str, Any], spec: dict[str, Any]):
    from domain_harness.base import UNDEFINED

    mode = spec.get("optionsMode")
    if mode == "omit":
        return cli.run(file, args)
    if mode == "null":
        return cli.run(file, args, None)
    if mode == "undefined":
        return cli.run(file, args, UNDEFINED)
    if mode == "non-dict":
        return cli.run(file, args, 5)
    return cli.run(file, args, options)


async def _run_active_abort(spec: dict[str, Any]) -> Any:
    cli = make_cli_for_spec(spec)
    tmp = Path(tempfile.mkdtemp(prefix="dh-b06-abort-"))
    marker = tmp / "pid"
    sig = FakeSignal()
    try:
        pending = asyncio.create_task(
            cli.run(python_exe(), py_argv("active-abort", [str(marker)]), {**base_options_for_spec(spec), "signal": sig})
        )
        try:
            await wait_for_file(marker)
        except BaseException:
            sig.abort()
            try:
                await pending
            except Exception:
                pass
            raise
        sig.abort()
        return await pending
    finally:
        sig.abort()
        shutil.rmtree(tmp, ignore_errors=True)


async def _run_concurrent(spec: dict[str, Any]) -> list[dict[str, Any]]:
    cli = make_cli_for_spec(spec)
    results = await asyncio.gather(
        cli.run(python_exe(), py_argv("both", ["abc", "xy", "0"])),
        cli.run(python_exe(), py_argv("both", ["abc", "xyz", "0"])),
        cli.run(python_exe(), py_argv("both", ["abc", "", "0"])),
        return_exceptions=True,
    )
    return [
        {"status": "fulfilled", "value": item} if isinstance(item, str) else {"status": "rejected", "reason": item}
        for item in results
    ]


async def _run_after_failure(spec: dict[str, Any]) -> dict[str, str]:
    cli = make_cli_for_spec(spec)
    first = ""
    try:
        await cli.run(python_exe(), py_argv("overflow-hold", ["2000"]))
    except Exception as exc:
        first = str(exc)
    ok = await cli.run(python_exe(), py_argv("ok"))
    return {"first": first, "ok": ok}


async def run_candidate_case(case: str, args: list[Any]) -> Any:
    """Python counterpart of ``ts/scenarios.mjs`` ``run(api, args, ctx)`` for a given case name."""
    spec = args[0] if args else {}
    if case == "cli/active-abort":
        return await _run_active_abort(spec)
    if case == "cli/concurrent":
        return await _run_concurrent(spec)
    if case == "cli/after-failure":
        return await _run_after_failure(spec)
    cli = make_cli_for_spec(spec)
    file, argv = file_and_args_for_spec(spec)
    return await call_cli_run(cli, file, argv, base_options_for_spec(spec), spec)
