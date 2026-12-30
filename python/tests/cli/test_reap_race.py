"""R19 · 用受控的事件顺序覆盖真实子进程，不扩展参照回放容差。"""

import asyncio
import os
import sys

import pytest
from domain_harness.cli import _element as mod

from .helpers import _run_concurrent, python_exe


def test_buffered_output_after_direct_process_exit(monkeypatch):
    # 模拟 Windows 直接子进程在读取缓冲的 stdout/stderr 前已退出、transport 已释放。
    spawn = mod._Execution._spawn

    async def delayed_setup(self):
        await spawn(self)
        assert await asyncio.wait_for(self.proc.wait(), 5) == 0
        await asyncio.sleep(0)

    monkeypatch.setattr(mod, "_is_group_platform", lambda: False)
    monkeypatch.setattr(mod._Execution, "_spawn", delayed_setup)
    result = asyncio.run(_run_concurrent({"timeoutMs": 5000, "maxOutputBytes": 5}))
    assert result[0] == result[2] == {"status": "fulfilled", "value": "abc"}
    assert result[1]["status"] == "rejected"
    assert str(result[1]["reason"]) == "CLI_OUTPUT_LIMIT"


@pytest.mark.skipif(
    sys.platform != "linux" or not hasattr(os, "pidfd_open"), reason="Linux pidfd"
)
def test_grace_probe_leaves_exit_status_for_asyncio():
    def await_zombie(pid):
        import select

        fd = os.pidfd_open(pid)
        try:
            assert select.select([fd], [], [], 5)[0]
            return os.waitid(os.P_PID, pid, os.WEXITED | os.WNOWAIT | os.WNOHANG)
        finally:
            os.close(fd)

    async def check():
        run = mod._Execution(
            file=python_exe(),
            args=[
                "-IBS",
                "-c",
                "import sys;sys.stdin.buffer.read(1);raise SystemExit(7)",
            ],
            input_bytes=b"x",
            signal_obj=None,
            timeout_ms=5000,
            max_output_bytes=5,
            group=True,
        )
        await run._spawn()
        proc = run.proc
        try:
            # 不让出事件循环。若独立 watcher 线程已消费状态，当前平台无法建立此前置条件。
            try:
                proc.stdin.write(b"x")
                info = await_zombie(proc.pid)
            except ChildProcessError:
                pytest.skip("thread watcher already reaped child")
            assert info.si_status == 7 and proc.returncode is None
            run.stopping = "CLI_OUTPUT_LIMIT"
            run._on_grace_timeout()
            with pytest.raises(mod.CliError, match="^CLI_OUTPUT_LIMIT$"):
                await run.done
            assert await asyncio.wait_for(proc.wait(), 5) == 7
        finally:
            proc.stdin.close()
            await asyncio.wait_for(proc.wait(), 5)

    asyncio.run(check())


@pytest.mark.parametrize("wait_result, observed", [(258, False), (0, True)])
def test_windows_exit_code_cache_does_not_replace_handle_wait(
    monkeypatch, wait_result, observed
):
    from types import SimpleNamespace

    def wait(handle, timeout):
        assert (handle, timeout) == (123, 0)
        return wait_result

    monkeypatch.setitem(
        sys.modules,
        "_winapi",
        SimpleNamespace(WaitForSingleObject=wait, WAIT_OBJECT_0=0),
    )
    monkeypatch.setattr(sys, "platform", "win32")
    popen = SimpleNamespace(_handle=123, returncode=1, poll=lambda: 1)
    proc = SimpleNamespace(returncode=None, _transport=SimpleNamespace(_proc=popen))
    assert mod._Execution._exit_observed(proc) is observed
