"""B06 直接行为、边界、拒绝、故障注入与资源回收测试（全部用受控 Python 子进程）。"""
from __future__ import annotations

import asyncio
import errno
import json
import os
import signal
import sys
import time
from pathlib import Path

import pytest
from dh_oracle.tagged import UNDEFINED as ORACLE_UNDEFINED
from dh_oracle.tagged import encode as encode_tv

from domain_harness.base import UNDEFINED
from domain_harness.cli import CliElement, CliError
import domain_harness.cli._element as element_mod

from .helpers import (
    FakeSignal,
    process_alive,
    py_argv,
    py_invocation,
    python_exe,
    run_async,
    wait_for_file,
)


def assert_plain_cli_error(exc: BaseException, code: str) -> None:
    assert isinstance(exc, CliError)
    assert isinstance(exc, Exception)
    assert str(exc) == code
    assert getattr(exc, "code", None) == code
    assert getattr(exc, "name", None) == "Error"
    assert vars(exc) == {}, f"unexpected enumerable fields: {vars(exc)!r}"
    assert encode_tv(exc) == {
        "t": "err",
        "v": {"name": "Error", "message": code, "fields": []},
    }


def assert_no_warnings(recwarn: pytest.WarningsChecker) -> None:
    assert list(recwarn.list) == [], f"unexpected warnings: {[str(w.message) for w in recwarn.list]!r}"


@pytest.fixture(autouse=True)
def generous_reap_grace(monkeypatch: pytest.MonkeyPatch):
    """行为用例验证的是「哪条路径给出哪个终止码」，不验证回收宽限时长。

    ``stop(code)`` 是所有终止路径的唯一入口，五个终止路径码都挂同一个 250 ms 回收宽限；
    整机高负载下「进程已终止但退出未在宽限内被观察到」的竞态会抢在终止路径码之前落
    ``CLI_REAP_TIMEOUT``（RV-B06-1 与独立验证均复现过），把时限放宽到 5 秒让路径码断言
    不受环境负载影响。宽限时长本身不在本模块验证：它由参照回放（合同配置 250 ms，附
    有界重试容差）与下方两个专项宽限用例（显式 0.25 s 合同值）覆盖。本 fixture 只作用于
    本模块，不进 conftest.py，参照回放因此保持合同配置。
    """
    monkeypatch.setattr(element_mod, "_REAP_SECONDS", 5.0)


def test_normal_exit_exact_stdout_bytes_and_stderr_not_returned(recwarn: pytest.WarningsChecker) -> None:
    expected_text = "中文🙂\n\t\ufeffend"
    expected_bytes = expected_text.encode("utf-8")
    code = (
        "import sys;sys.stdout.buffer.write(bytes.fromhex(sys.argv[1]));sys.stdout.buffer.flush();"
        "sys.stderr.buffer.write(b'private-stderr-noise');sys.stderr.buffer.flush()"
    )
    file, args = py_invocation(code, [expected_bytes.hex()])

    result = run_async(CliElement(5000).run(file, args))
    assert result == expected_text
    assert result.encode("utf-8") == expected_bytes
    assert_no_warnings(recwarn)


def test_exit_zero_empty_stdout(recwarn: pytest.WarningsChecker) -> None:
    assert run_async(CliElement().run(python_exe(), py_argv("quiet"))) == ""
    assert_no_warnings(recwarn)


@pytest.mark.parametrize("exit_code", [1, 7, 42, 255])
def test_nonzero_exit_codes_are_sanitized_plain_errors(exit_code: int, recwarn: pytest.WarningsChecker) -> None:
    with pytest.raises(CliError) as caught:
        run_async(CliElement().run(python_exe(), py_argv("stderr-exit", ["PRIVATE_STDERR_MARKER", str(exit_code)])))
    assert_plain_cli_error(caught.value, f"CLI_EXIT_{exit_code}")
    assert "PRIVATE_STDERR_MARKER" not in repr(caught.value)
    assert_no_warnings(recwarn)


@pytest.mark.parametrize(
    ("file", "args"),
    [
        ("dh-b06-does-not-exist-exe-91ab", []),
        ("", []),
        (None, []),
        (123, []),
        ("bad\0file", []),
        ("python", ["ok\0bad"]),
        ("python", [123]),
        ("python", [True]),
        ("python", [None]),
        ("python", [b"str-bytes"]),
        ("python", [UNDEFINED]),
        ("python", None),
        ("python", 5),
    ],
)
def test_spawn_and_argv_rejections(file: object, args: object, recwarn: pytest.WarningsChecker) -> None:
    with pytest.raises(CliError) as caught:
        run_async(CliElement().run(file, args))  # type: ignore[arg-type]
    assert_plain_cli_error(caught.value, "CLI_SPAWN")
    assert_no_warnings(recwarn)


def test_spawn_precedence_after_option_preflight(recwarn: pytest.WarningsChecker) -> None:
    with pytest.raises(CliError) as bad_limit:
        run_async(CliElement().run("missing-exe-xyz", [], {"maxInputBytes": 0}))
    assert_plain_cli_error(bad_limit.value, "CLI_INVALID_LIMIT")

    sig = FakeSignal()
    sig.abort()
    with pytest.raises(CliError) as cancelled:
        run_async(CliElement().run("missing-exe-xyz", [], {"signal": sig}))
    assert_plain_cli_error(cancelled.value, "CLI_CANCELLED")
    assert_no_warnings(recwarn)


def test_timeout_reaps_direct_child_with_no_orphan(tmp_path: Path, recwarn: pytest.WarningsChecker) -> None:
    marker = tmp_path / "pid.txt"
    code = "import os,sys,time,pathlib;pathlib.Path(sys.argv[1]).write_text(str(os.getpid()));time.sleep(30)"
    file, args = py_invocation(code, [str(marker)])
    start = time.monotonic()
    with pytest.raises(CliError) as caught:
        run_async(CliElement(timeout_ms=500).run(file, args))
    elapsed = time.monotonic() - start
    assert_plain_cli_error(caught.value, "CLI_TIMEOUT")
    assert elapsed < 4.0
    pid = int(marker.read_text(encoding="utf-8"))
    assert pid > 0 and not process_alive(pid), "timed-out direct child must be reaped before run raises"
    assert_no_warnings(recwarn)


def test_timeout_after_swallowing_stdin(tmp_path: Path, recwarn: pytest.WarningsChecker) -> None:
    marker = tmp_path / "pid.txt"
    code = (
        "import os,sys,time,pathlib;"
        "pathlib.Path(sys.argv[1]).write_text(str(os.getpid()));"
        "d=sys.stdin.buffer.read();sys.stderr.buffer.write(b'read:'+str(len(d)).encode());sys.stderr.buffer.flush();"
        "time.sleep(30)"
    )
    file, args = py_invocation(code, [str(marker)])
    with pytest.raises(CliError) as caught:
        run_async(CliElement(timeout_ms=900).run(file, args, {"stdin": "中文abc"}))
    assert_plain_cli_error(caught.value, "CLI_TIMEOUT")
    assert not process_alive(int(marker.read_text(encoding="utf-8")))
    assert_no_warnings(recwarn)


@pytest.mark.parametrize(
    ("max_out", "argv", "expected_kind", "expected_value"),
    [
        (5, ["abc", "xy", "0"], "ok", "abc"),
        (5, ["abc", "xyz", "0"], "err", "CLI_OUTPUT_LIMIT"),
        (7, ["中🙂"], "ok", "中🙂"),
    ],
)
def test_output_limit_exact_and_over_and_instance_reuse(
    max_out: int, argv: list[str], expected_kind: str, expected_value: str, recwarn: pytest.WarningsChecker
) -> None:
    async def scenario() -> None:
        cli = CliElement(5000, max_out)
        if expected_kind == "ok":
            assert await cli.run(python_exe(), py_argv("both" if len(argv) == 3 else "write-text", argv)) == expected_value
        else:
            with pytest.raises(CliError) as caught:
                await cli.run(python_exe(), py_argv("both" if len(argv) == 3 else "write-hold", argv))
            assert_plain_cli_error(caught.value, expected_value)
        # Same instance remains usable after either outcome.
        assert await cli.run(python_exe(), py_argv("ok")) == "ok"

    run_async(scenario())
    assert_no_warnings(recwarn)


def test_stderr_only_overflow_counts_toward_limit(recwarn: pytest.WarningsChecker) -> None:
    with pytest.raises(CliError) as caught:
        run_async(CliElement(5000, 10).run(python_exe(), py_argv("stderr-overflow-hold", ["11"])))
    assert_plain_cli_error(caught.value, "CLI_OUTPUT_LIMIT")
    assert_no_warnings(recwarn)


def test_large_output_parallel_drain_both_streams(recwarn: pytest.WarningsChecker) -> None:
    # Each pipe alone exceeds typical OS pipe buffer; concurrent pump tasks prevent write deadlock.
    # Combined stdout+stderr is 120,000 + 120,000 = 240,000 bytes, below the 250,000 limit.
    out = run_async(CliElement(10000, 250000).run(python_exe(), py_argv("large-both", ["120000", "120000"])))
    assert len(out) == 120000 and out == "a" * 120000
    assert_no_warnings(recwarn)


def test_argv_with_spaces_chinese_and_empty_string_no_shell_side_effect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, recwarn: pytest.WarningsChecker
) -> None:
    monkeypatch.chdir(tmp_path)
    argv = ["a b", "", "中文🙂", "  lead and trail  ", "x; & $y > injected.txt", '"dq"', "'sq'", "*?.py"]
    out = run_async(CliElement().run(python_exe(), py_argv("argv-json", argv)))
    assert out == json.dumps(argv, ensure_ascii=False, separators=(",", ":"))
    assert json.loads(out) == argv
    assert list(tmp_path.iterdir()) == [], "shell=False must not interpret redirection into tmp_path files"

    # Sequence (tuple) is accepted as readonly string[] counterpart.
    out2 = run_async(CliElement().run(python_exe(), tuple(py_argv("argv-json", ["one two", ""]))))
    assert json.loads(out2) == ["one two", ""]
    assert_no_warnings(recwarn)


@pytest.mark.parametrize("options", [UNDEFINED, None, {}, {"stdin": UNDEFINED}, {"stdin": ORACLE_UNDEFINED}, "omit"])
def test_stdin_omitted_or_undefined_gives_devnull_eof(options: object, recwarn: pytest.WarningsChecker) -> None:
    cli = CliElement(5000)
    if options == "omit":
        result = run_async(cli.run(python_exe(), py_argv("echo")))
    else:
        result = run_async(cli.run(python_exe(), py_argv("echo"), options))  # type: ignore[arg-type]
    assert result == ""
    assert_no_warnings(recwarn)


def test_stdin_empty_string_pipe_closes_cleanly(recwarn: pytest.WarningsChecker) -> None:
    assert run_async(CliElement().run(python_exe(), py_argv("echo"), {"stdin": ""})) == ""
    assert_no_warnings(recwarn)


@pytest.mark.parametrize("bad_stdin", [None, 0, False, 123, b"bytes-not-str", ["x"], {"a": 1}])
def test_stdin_non_string_rejected_invalid_input(bad_stdin: object, recwarn: pytest.WarningsChecker) -> None:
    with pytest.raises(CliError) as caught:
        run_async(CliElement().run(python_exe(), py_argv("echo"), {"stdin": bad_stdin}))  # type: ignore[typeddict-item]
    assert_plain_cli_error(caught.value, "CLI_INVALID_INPUT")
    assert_no_warnings(recwarn)


@pytest.mark.parametrize(
    ("value", "limit", "ok"),
    [
        ("中文🙂", 10, True),
        ("中文🙂", 9, False),
        ("\ud800", 3, True),
        ("\ud800", 2, False),
        ("é", 2, True),
        ("é", 1, False),
    ],
)
def test_stdin_utf8_byte_length_boundaries(value: str, limit: int, ok: bool, recwarn: pytest.WarningsChecker) -> None:
    expected = "\ufffd" if value == "\ud800" else value
    if ok:
        assert run_async(
            CliElement(5000).run(python_exe(), py_argv("echo"), {"stdin": value, "maxInputBytes": limit})
        ) == expected
    else:
        with pytest.raises(CliError) as caught:
            run_async(CliElement(5000).run(python_exe(), py_argv("echo"), {"stdin": value, "maxInputBytes": limit}))
        assert_plain_cli_error(caught.value, "CLI_INPUT_LIMIT")
    assert_no_warnings(recwarn)


@pytest.mark.parametrize("bad_limit", [0, -1, 1.5, True, "10", float("nan"), float("inf"), -float("inf"), 2_147_483_648, [], {}])
def test_max_input_bytes_invalid_limits(bad_limit: object, recwarn: pytest.WarningsChecker) -> None:
    with pytest.raises(CliError) as caught:
        run_async(CliElement().run(python_exe(), py_argv("ok"), {"maxInputBytes": bad_limit}))  # type: ignore[typeddict-item]
    assert_plain_cli_error(caught.value, "CLI_INVALID_LIMIT")
    assert_no_warnings(recwarn)


def test_max_input_bytes_default_65536_boundary(recwarn: pytest.WarningsChecker) -> None:
    ok_text = "x" * 65_536
    assert run_async(CliElement(8000).run(python_exe(), py_argv("echo"), {"stdin": ok_text, "maxInputBytes": None})) == ok_text  # type: ignore[typeddict-item]
    with pytest.raises(CliError) as caught:
        run_async(CliElement(8000).run(python_exe(), py_argv("echo"), {"stdin": ok_text + "x"}))
    assert_plain_cli_error(caught.value, "CLI_INPUT_LIMIT")
    assert_no_warnings(recwarn)


@pytest.mark.parametrize("bad_t", [0, -0.0, -2, 1.25, True, None, "5", float("nan"), float("inf"), 2_147_483_648])
def test_constructor_timeout_limits(bad_t: object, recwarn: pytest.WarningsChecker) -> None:
    with pytest.raises(CliError) as caught:
        CliElement(bad_t)  # type: ignore[arg-type]
    assert_plain_cli_error(caught.value, "CLI_INVALID_LIMIT")
    assert_no_warnings(recwarn)


@pytest.mark.parametrize("bad_m", [0, -3, 0.5, False, None, float("nan"), 2_147_483_648])
def test_constructor_max_output_limits(bad_m: object, recwarn: pytest.WarningsChecker) -> None:
    with pytest.raises(CliError) as caught:
        CliElement(1000, bad_m)  # type: ignore[arg-type]
    assert_plain_cli_error(caught.value, "CLI_INVALID_LIMIT")
    assert_no_warnings(recwarn)


def test_pre_abort_and_input_limit_do_not_spawn_process(tmp_path: Path, recwarn: pytest.WarningsChecker) -> None:
    marker = tmp_path / "should-not-exist.txt"
    code = "import sys,pathlib;pathlib.Path(sys.argv[1]).write_text('spawned');print('hi')"
    file, args = py_invocation(code, [str(marker)])

    sig = FakeSignal()
    sig.abort()
    with pytest.raises(CliError) as c1:
        run_async(CliElement().run(file, args, {"signal": sig}))
    assert_plain_cli_error(c1.value, "CLI_CANCELLED")

    with pytest.raises(CliError) as c2:
        run_async(CliElement().run(file, args, {"stdin": "é", "maxInputBytes": 1}))
    assert_plain_cli_error(c2.value, "CLI_INPUT_LIMIT")

    assert not marker.exists(), "pre-spawn rejections must never start the child executable"
    assert list(tmp_path.iterdir()) == []
    assert_no_warnings(recwarn)


def test_active_abort_protocol_signal_cancels_and_reaps(tmp_path: Path, recwarn: pytest.WarningsChecker) -> None:
    marker = tmp_path / "pid.txt"
    file, args = py_invocation(
        "import os,sys,time,pathlib;pathlib.Path(sys.argv[1]).write_text(str(os.getpid()));time.sleep(30)",
        [str(marker)],
    )
    sig = FakeSignal()

    async def scenario() -> None:
        pending = asyncio.create_task(CliElement(timeout_ms=9000).run(file, args, {"signal": sig}))
        await wait_for_file(marker)
        pid = int(marker.read_text(encoding="utf-8"))
        assert process_alive(pid), "child must be running before active abort"
        sig.abort()
        with pytest.raises(CliError) as caught:
            await pending
        assert_plain_cli_error(caught.value, "CLI_CANCELLED")
        assert sig.listener_count() == 0, "abort listener must be removed on settle"
        assert not process_alive(pid), "aborted direct child must be reaped before run raises"

    run_async(scenario())
    assert_no_warnings(recwarn)


def test_abort_during_callback_registration_race(recwarn: pytest.WarningsChecker) -> None:
    sig = FakeSignal(abort_on_add=True)
    assert not sig.aborted
    with pytest.raises(CliError) as caught:
        run_async(CliElement(8000).run(python_exe(), py_argv("sleep"), {"signal": sig}))
    assert_plain_cli_error(caught.value, "CLI_CANCELLED")
    assert sig.listener_count() == 0
    assert_no_warnings(recwarn)


def test_asyncio_event_signal_support_and_cleanup(tmp_path: Path, recwarn: pytest.WarningsChecker) -> None:
    pre = asyncio.Event()
    pre.set()
    with pytest.raises(CliError) as caught:
        run_async(CliElement().run(python_exe(), py_argv("sleep"), {"signal": pre}))
    assert_plain_cli_error(caught.value, "CLI_CANCELLED")

    marker = tmp_path / "event-pid.txt"
    file, args = py_invocation(
        "import os,sys,time,pathlib;pathlib.Path(sys.argv[1]).write_text(str(os.getpid()));time.sleep(30)",
        [str(marker)],
    )

    async def scenario() -> None:
        ev = asyncio.Event()
        pending = asyncio.create_task(CliElement(9000).run(file, args, {"signal": ev}))
        await wait_for_file(marker)
        ev.set()
        with pytest.raises(CliError) as c2:
            await pending
        assert_plain_cli_error(c2.value, "CLI_CANCELLED")
        assert not process_alive(int(marker.read_text(encoding="utf-8")))

    run_async(scenario())
    assert_no_warnings(recwarn)


def test_shared_signal_listener_released_across_runs_and_first_stop_wins(recwarn: pytest.WarningsChecker) -> None:
    async def scenario() -> None:
        sig = FakeSignal()
        assert await CliElement(timeout_ms=5000).run(python_exe(), py_argv("ok"), {"signal": sig}) == "ok"
        assert sig.listener_count() == 0
        with pytest.raises(CliError) as c1:
            await CliElement(timeout_ms=200).run(python_exe(), py_argv("sleep"), {"signal": sig})
        assert_plain_cli_error(c1.value, "CLI_TIMEOUT")
        assert sig.listener_count() == 0, "timeout settle must remove abort listener"
        sig.abort()  # late abort after settle must be inert
        assert sig.listener_count() == 0
        assert await CliElement(timeout_ms=5000).run(python_exe(), py_argv("ok")) == "ok"

    run_async(scenario())
    assert_no_warnings(recwarn)


def test_stdin_write_failure_maps_to_cli_stdin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, recwarn: pytest.WarningsChecker
) -> None:
    marker = tmp_path / "stdin-closed-pid.txt"
    # Child writes its pid marker first, then closes stdin and keeps running (no exit/timeout race).
    code = (
        "import os,sys,time,pathlib;"
        "pathlib.Path(sys.argv[1]).write_text(str(os.getpid()));"
        "os.close(0);time.sleep(25)"
    )
    file, args = py_invocation(code, [str(marker)])
    procs: list[asyncio.subprocess.Process] = []
    real_spawn = asyncio.create_subprocess_exec

    async def wrapped_spawn(*sp_args, **sp_kwargs):
        proc = await real_spawn(*sp_args, **sp_kwargs)
        procs.append(proc)
        return proc

    monkeypatch.setattr(asyncio, "create_subprocess_exec", wrapped_spawn)
    big_input = "x" * (4 * 1024 * 1024)
    start = time.monotonic()
    with pytest.raises(CliError) as caught:
        run_async(CliElement(timeout_ms=8000).run(file, args, {"stdin": big_input, "maxInputBytes": 8 * 1024 * 1024}))
    elapsed = time.monotonic() - start
    assert_plain_cli_error(caught.value, "CLI_STDIN")
    assert elapsed < 5.0
    pid = int(marker.read_text(encoding="utf-8"))
    assert procs[0].returncode is not None and not process_alive(pid)
    assert_no_warnings(recwarn)


class _FailingStreamReader:
    """Wraps a real StreamReader, failing its reads with a marker OSError (mirrors s05 stream fault)."""

    def __init__(self, inner: asyncio.StreamReader, marker: str) -> None:
        self._inner = inner
        self._marker = marker

    async def read(self, n: int = -1) -> bytes:
        raise OSError(self._marker)

    def __getattr__(self, name: str):
        return getattr(self._inner, name)


@pytest.mark.parametrize("which_stream", ["stdout", "stderr"])
def test_stream_fault_maps_to_cli_stream_and_reaps_child(
    which_stream: str, monkeypatch: pytest.MonkeyPatch, recwarn: pytest.WarningsChecker
) -> None:
    file, args = python_exe(), py_argv("sleep")
    procs: list[asyncio.subprocess.Process] = []
    real_spawn = asyncio.create_subprocess_exec

    async def wrapped_spawn(*sp_args, **sp_kwargs):
        proc = await real_spawn(*sp_args, **sp_kwargs)
        procs.append(proc)
        if which_stream == "stdout":
            proc.stdout = _FailingStreamReader(proc.stdout, "PRIVATE_STREAM_MARKER")  # type: ignore[assignment]
        else:
            proc.stderr = _FailingStreamReader(proc.stderr, "PRIVATE_STREAM_MARKER")  # type: ignore[assignment]
        return proc

    with monkeypatch.context() as m:
        m.setattr(asyncio, "create_subprocess_exec", wrapped_spawn)
        with pytest.raises(CliError) as caught:
            run_async(CliElement(timeout_ms=6000).run(file, args))

    assert_plain_cli_error(caught.value, "CLI_STREAM")
    assert "PRIVATE_STREAM_MARKER" not in repr(caught.value)
    assert len(procs) == 1 and procs[0].returncode is not None, "spawned process must be reaped on stream failure"
    assert procs[0].pid is not None and not process_alive(procs[0].pid)
    assert_no_warnings(recwarn)


@pytest.mark.parametrize(
    ("fault", "expected_error"),
    [("none", None), ("esrch", None), ("eperm", "CLI_CLEANUP_FAILED"), ("eio", "CLI_CLEANUP_FAILED")],
)
def test_group_exit0_cleanup_and_esrch_only_tolerance(
    fault: str, expected_error: str | None, monkeypatch: pytest.MonkeyPatch, recwarn: pytest.WarningsChecker
) -> None:
    procs: list[asyncio.subprocess.Process] = []
    killpg_calls: list[tuple[int, int]] = []
    real_spawn = asyncio.create_subprocess_exec

    async def wrapped_spawn(*sp_args, **sp_kwargs):
        proc = await real_spawn(*sp_args, **sp_kwargs)
        procs.append(proc)
        return proc

    def fake_killpg(pgid: int, sig: int) -> None:
        killpg_calls.append((pgid, sig))
        if fault == "esrch":
            raise OSError(errno.ESRCH, "group already gone")
        if fault == "eperm":
            raise PermissionError(errno.EPERM, "PRIVATE_PERMISSION_MARKER")
        if fault == "eio":
            raise OSError(errno.EIO, "io failure on killpg")

    with monkeypatch.context() as m:
        m.setattr(element_mod, "_is_group_platform", lambda: True)
        m.setattr(os, "killpg", fake_killpg, raising=False)
        m.setattr(asyncio, "create_subprocess_exec", wrapped_spawn)
        if expected_error is None:
            result = run_async(CliElement(5000).run(python_exe(), py_argv("write-text", ["done"])))
            assert result == "done"
        else:
            with pytest.raises(CliError) as caught:
                run_async(CliElement(5000).run(python_exe(), py_argv("write-text", ["done"])))
            assert_plain_cli_error(caught.value, expected_error)
            assert "PRIVATE_PERMISSION_MARKER" not in str(caught.value)

    assert len(procs) == 1 and procs[0].pid is not None
    assert procs[0].returncode == 0, "direct child exited 0 and must be reaped"
    assert killpg_calls and all(c == (procs[0].pid, element_mod._SIGKILL) for c in killpg_calls)
    assert_no_warnings(recwarn)


def test_non_group_cleanup_failed_when_kill_raises_then_process_exits_in_grace(
    monkeypatch: pytest.MonkeyPatch, recwarn: pytest.WarningsChecker
) -> None:
    # 本用例专门验证宽限行为，显式钉住 250 ms 合同值（用例内 setattr 晚于 autouse fixture 生效，覆盖其 5.0）。
    monkeypatch.setattr(element_mod, "_REAP_SECONDS", 0.25)
    procs: list[asyncio.subprocess.Process] = []
    real_spawn = asyncio.create_subprocess_exec
    real_kill = asyncio.subprocess.Process.kill

    async def wrapped_spawn(*sp_args, **sp_kwargs):
        proc = await real_spawn(*sp_args, **sp_kwargs)
        procs.append(proc)
        return proc

    def flaky_kill(self: asyncio.subprocess.Process) -> None:
        loop = asyncio.get_running_loop()
        # First call fails with EPERM; a delayed real kill lands well inside the 250 ms reap grace.
        loop.call_later(0.05, lambda: real_kill(self) if self.returncode is None else None)
        raise PermissionError(errno.EPERM, "injected kill EPERM")

    with monkeypatch.context() as m:
        m.setattr(element_mod, "_is_group_platform", lambda: False)
        m.setattr(asyncio, "create_subprocess_exec", wrapped_spawn)
        m.setattr(asyncio.subprocess.Process, "kill", flaky_kill)
        with pytest.raises(CliError) as caught:
            run_async(CliElement(timeout_ms=40).run(python_exe(), py_argv("sleep")))

    assert_plain_cli_error(caught.value, "CLI_CLEANUP_FAILED")
    assert len(procs) == 1 and procs[0].returncode is not None and not process_alive(procs[0].pid)
    assert_no_warnings(recwarn)


def test_reap_timeout_when_kill_does_not_reap_and_then_real_cleanup(
    monkeypatch: pytest.MonkeyPatch, recwarn: pytest.WarningsChecker
) -> None:
    # 本用例专门验证宽限行为，显式钉住 250 ms 合同值（用例内 setattr 晚于 autouse fixture 生效，覆盖其 5.0）。
    monkeypatch.setattr(element_mod, "_REAP_SECONDS", 0.25)
    procs: list[asyncio.subprocess.Process] = []
    real_spawn = asyncio.create_subprocess_exec
    real_kill = asyncio.subprocess.Process.kill

    async def wrapped_spawn(*sp_args, **sp_kwargs):
        proc = await real_spawn(*sp_args, **sp_kwargs)
        procs.append(proc)
        return proc

    async def scenario() -> None:
        with monkeypatch.context() as m:
            m.setattr(element_mod, "_is_group_platform", lambda: False)
            m.setattr(asyncio, "create_subprocess_exec", wrapped_spawn)
            # Injected no-op kill (mirrors s05 'reap' test): child never exits during the 250 ms grace.
            m.setattr(asyncio.subprocess.Process, "kill", lambda self: None)
            with pytest.raises(CliError) as caught:
                await CliElement(timeout_ms=50).run(python_exe(), py_argv("sleep"))

        # Fault mock has been restored on context exit; now genuinely kill and reap the real child.
        assert_plain_cli_error(caught.value, "CLI_REAP_TIMEOUT")
        proc = procs[0]
        try:
            assert proc.returncode is None, "reap timeout means exit has not yet been observed at rejection"
        finally:
            real_kill(proc)
            await asyncio.wait_for(proc.wait(), timeout=5.0)
        assert proc.returncode is not None and not process_alive(proc.pid)

    run_async(scenario())
    assert_no_warnings(recwarn)


def test_group_terminate_uses_killpg_on_child_pid_sigkill(monkeypatch: pytest.MonkeyPatch) -> None:
    # PID 在创建进程时就已确定，不依赖子解释器在 400 ms 之内完成启动和写文件。
    file, args = py_invocation("import time;time.sleep(25)", [])
    spawn = asyncio.create_subprocess_exec
    children: list[asyncio.subprocess.Process] = []

    async def capture(*argv, **kwargs):
        child = await spawn(*argv, **kwargs)
        children.append(child)
        return child

    calls: list[tuple[int, int]] = []

    def fake_killpg(pgid: int, sig: int) -> None:
        calls.append((pgid, sig))
        os.kill(pgid, sig)  # real signal to that group/pid so child actually terminates

    with monkeypatch.context() as m:
        m.setattr(element_mod, "_is_group_platform", lambda: True)
        m.setattr(os, "killpg", fake_killpg, raising=False)
        m.setattr(asyncio, "create_subprocess_exec", capture)
        with pytest.raises(CliError) as caught:
            run_async(CliElement(timeout_ms=400).run(file, args))

    assert_plain_cli_error(caught.value, "CLI_TIMEOUT")
    assert len(children) == 1 and children[0].returncode is not None
    child_pid = children[0].pid
    assert (child_pid, element_mod._SIGKILL) in calls, f"expected killpg({child_pid}, SIGKILL), got {calls!r}"
    assert not process_alive(child_pid)


def test_external_asyncio_task_cancellation_reaps_child(tmp_path: Path, recwarn: pytest.WarningsChecker) -> None:
    marker = tmp_path / "cancel-task-pid.txt"
    file, args = py_invocation(
        "import os,sys,time,pathlib;pathlib.Path(sys.argv[1]).write_text(str(os.getpid()));time.sleep(30)",
        [str(marker)],
    )

    async def scenario() -> None:
        task = asyncio.create_task(CliElement(9000).run(file, args))
        await wait_for_file(marker)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not process_alive(int(marker.read_text(encoding="utf-8")))

    run_async(scenario())
    assert_no_warnings(recwarn)


def test_signal_exit_code_vs_exit_code_platform_semantics(recwarn: pytest.WarningsChecker) -> None:
    if sys.platform != "win32":
        code = "import os,signal;os.kill(os.getpid(), signal.SIGKILL)"
        with pytest.raises(CliError) as caught:
            run_async(CliElement(5000).run(python_exe(), ["-B", "-c", code]))
        assert_plain_cli_error(caught.value, "CLI_EXIT_SIGNAL")
    else:
        # Windows reports a numeric exit code rather than POSIX signal termination.
        code = "import sys;sys.exit(15)"
        with pytest.raises(CliError) as caught:
            run_async(CliElement(5000).run(python_exe(), ["-B", "-c", code]))
        assert_plain_cli_error(caught.value, "CLI_EXIT_15")
    assert_no_warnings(recwarn)


def test_grandchild_scope_linux_group_vs_non_linux_direct_child(tmp_path: Path, recwarn: pytest.WarningsChecker) -> None:
    ready = tmp_path / "ready"
    late = tmp_path / "late"
    if sys.platform == "linux":
        code = (
            "import subprocess,sys,time,pathlib;"
            f"ready=pathlib.Path({str(ready)!r});late=pathlib.Path({str(late)!r});"
            "grand='import sys,time,pathlib;pathlib.Path(sys.argv[1]).write_text(\"ready\");time.sleep(1.2);pathlib.Path(sys.argv[2]).write_text(\"survived\")';"
            "subprocess.Popen([sys.executable,'-B','-c',grand,str(ready),str(late)]);"
            "d=time.time()+5\n"
            "while not ready.exists() and time.time()<d: time.sleep(0.01)\n"
            "sys.stdout.buffer.write(b'ok');sys.stdout.buffer.flush()"
        )
        assert run_async(CliElement(8000).run(python_exe(), ["-B", "-c", code])) == "ok"
        assert ready.read_text(encoding="utf-8") == "ready"
        run_async(asyncio.sleep(1.5))
        assert not late.exists(), "Linux process group cleanup must kill same-group descendant on exit 0"
    else:
        # Non-Linux contract: only the direct child is managed; unref'd devnull grandchild exits on its own.
        code = (
            "import subprocess,sys;"
            "subprocess.Popen([sys.executable,'-B','-c','import time;time.sleep(0.2)'],"
            "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);"
            "sys.stdout.buffer.write(b'ok')"
        )
        assert run_async(CliElement(8000).run(python_exe(), ["-B", "-c", code])) == "ok"
        run_async(asyncio.sleep(0.3))
        assert list(tmp_path.iterdir()) == []
    assert_no_warnings(recwarn)


def test_concurrent_independent_calls_do_not_cross_contaminate(recwarn: pytest.WarningsChecker) -> None:
    async def scenario() -> None:
        cli = CliElement(6000, 5)
        results = await asyncio.gather(
            cli.run(python_exe(), py_argv("write-text", ["abc"])),
            cli.run(python_exe(), py_argv("stderr-exit", ["e", "9"])),
            cli.run(python_exe(), py_argv("both", ["abc", "xyz", "0"])),
            cli.run(python_exe(), py_argv("write-text", ["xy"])),
            return_exceptions=True,
        )
        assert results[0] == "abc"
        assert_plain_cli_error(results[1], "CLI_EXIT_9")
        assert_plain_cli_error(results[2], "CLI_OUTPUT_LIMIT")
        assert results[3] == "xy"

    run_async(scenario())
    assert_no_warnings(recwarn)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux 进程组合同")
def test_nonzero_leader_does_not_wait_for_inherited_stderr(tmp_path: Path, recwarn: pytest.WarningsChecker) -> None:
    """非零前台退出也要先清组，继承 stderr 的后代不能凭管道存活。"""
    ready = tmp_path / "grandchild-ready"
    late = tmp_path / "grandchild-survived"
    grand = (
        "import pathlib,sys,time;"
        "pathlib.Path(sys.argv[1]).write_text('ready');"
        "time.sleep(1.2);pathlib.Path(sys.argv[2]).write_text('survived')"
    )
    code = (
        "import pathlib,subprocess,sys,time;"
        "ready=pathlib.Path(sys.argv[1]);"
        "subprocess.Popen([sys.executable,'-B','-c',sys.argv[3],*sys.argv[1:3]],"
        "stdout=subprocess.DEVNULL);"
        "deadline=time.monotonic()+5\n"
        "while not ready.exists() and time.monotonic()<deadline: time.sleep(0.01)\n"
        "sys.exit(7)"
    )
    with pytest.raises(CliError) as caught:
        run_async(CliElement(8000).run(python_exe(), ["-B", "-c", code, str(ready), str(late), grand]))
    assert_plain_cli_error(caught.value, "CLI_EXIT_7")
    assert ready.read_text(encoding="utf-8") == "ready"
    run_async(asyncio.sleep(1.5))
    assert not late.exists()
    assert_no_warnings(recwarn)
