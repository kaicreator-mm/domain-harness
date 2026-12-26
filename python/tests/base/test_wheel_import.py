"""仅安装 wheel 后在空目录离线导入：无网络/子进程/写文件副作用，py.typed 随包，卸载后不可导入。"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import pytest

from conftest import PYTHON_DIR

# 临时产物只写派发指定 _tmp 目录（Linux 等非 Windows 环境回落到系统临时目录下的同名子目录，绝不写仓库树）。
_DISPATCH_TMP = Path("/d/xDev/_tmp/dh-py010-a02")
TMP_PARENT = Path(os.environ.get("DH_A02_TMP_DIR", str(_DISPATCH_TMP if _DISPATCH_TMP.parent.exists() else Path(tempfile.gettempdir()) / "dh-py010-a02")))

AUDIT_IMPORT_SNIPPET = r"""
import os
import sys
from pathlib import Path

violations = []
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND


def _audit_hook(event, args):
    if event.startswith("socket.") or event.startswith("subprocess.") or event in (
        "os.system", "os.exec", "os.execv", "os.execve", "os.execvp", "os.execvpe",
        "os.spawn", "os.spawnl", "os.spawnv", "os.fork", "os.forkpty", "os.posix_spawn",
        "pty.spawn", "os.startfile",
    ):
        violations.append(("network_or_process", event))
        return
    if event == "open":
        path, mode, flags = args[0], args[1], args[2]
        if isinstance(mode, str) and any(ch in mode for ch in ("w", "a", "x", "+")):
            violations.append(("file_write_mode", event, str(path), mode))
            return
        if isinstance(flags, int) and (flags & WRITE_FLAGS):
            violations.append(("file_write_flags", event, str(path), flags))
        return
    if event in (
        "os.remove", "os.unlink", "os.rename", "os.replace", "os.mkdir", "os.rmdir",
        "os.chmod", "os.chown", "os.link", "os.symlink", "os.truncate", "os.utime",
    ):
        violations.append(("fs_mutation", event, str(args[0]) if args else ""))


sys.addaudithook(_audit_hook)
before = sorted(os.listdir(os.getcwd()))

import domain_harness
import domain_harness.base

assert domain_harness.__version__ == "0.1.0"
assert domain_harness.base.utf16_length("\U0001d49c") == 2
assert domain_harness.base.parse_json('{"a":[1,true,null]}', 1024) == {"a": [1.0, True, None]}

pkg_dir = Path(domain_harness.__file__).resolve().parent
assert (pkg_dir / "py.typed").is_file(), f"py.typed missing next to {domain_harness.__file__}"
assert (pkg_dir / "base" / "__init__.py").is_file()

after = sorted(os.listdir(os.getcwd()))
if before != [] or after != []:
    raise AssertionError(f"cwd not empty: before={before} after={after}")
if violations:
    raise AssertionError(f"audit violations ({len(violations)}): {violations[:20]}")
print("AUDIT_OK " + str(pkg_dir))
"""


def _uv_env() -> dict[str, str]:
    env = dict(os.environ)
    env["UV_NO_PROJECT"] = "1"
    env["UV_PYTHON_DOWNLOADS"] = "never"
    env["UV_OFFLINE"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    # 构建与安装全部走 --no-isolation / --no-index，禁止任何隐式出网。
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
        env.pop(key, None)
    env["NO_PROXY"] = "*"
    return env


def _run(cmd: list[str], cwd: Path, env: dict[str, str], expect_returncode: int = 0) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )
    assert proc.returncode == expect_returncode, (
        f"command failed (rc={proc.returncode}, expected {expect_returncode}): {cmd}\n"
        f"cwd={cwd}\nstdout:\n{proc.stdout[-4000:]}\nstderr:\n{proc.stderr[-4000:]}"
    )
    return proc


@pytest.fixture
def wheel_workspace():
    TMP_PARENT.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="a02-wheel-", dir=str(TMP_PARENT)))
    yield work
    # 测试通过才清理临时目录；失败时保留现场供排查（均位于 _tmp 下，不污染仓库）。
    if work.exists():
        shutil.rmtree(work, ignore_errors=True)


def test_wheel_offline_install_import_audit_and_uninstall(wheel_workspace: Path) -> None:
    uv = shutil.which("uv")
    assert uv is not None, "uv executable must be on PATH"

    dist_dir = wheel_workspace / "dist"
    dist_dir.mkdir()
    # 1. 在 python/ 目录用已装 hatchling 的当前解释器离线构建 wheel（--no-isolation），产物输出到 _tmp。
    _run(
        [sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", str(dist_dir), "."],
        cwd=PYTHON_DIR,
        env=_uv_env(),
    )
    wheels = list(dist_dir.glob("domain_harness-*.whl"))
    assert len(wheels) == 1, f"expected exactly one wheel in {dist_dir}, got {wheels}"
    wheel_path = wheels[0]
    assert wheel_path.name == "domain_harness-0.1.0-py3-none-any.whl"

    with zipfile.ZipFile(wheel_path) as zf:
        names = set(zf.namelist())
    assert "domain_harness/py.typed" in names
    assert "domain_harness/__init__.py" in names
    assert "domain_harness/base/__init__.py" in names
    assert not any(name.startswith("dh_oracle") for name in names), "wheel must not bundle test-only dh_oracle"

    # 2. uv venv 全新隔离环境，离线 --no-index 安装本地 wheel。
    venv_dir = wheel_workspace / "venv"
    _run([uv, "venv", str(venv_dir), "--python", sys.executable], cwd=wheel_workspace, env=_uv_env())
    venv_python = venv_dir / "Scripts" / "python.exe"
    if not venv_python.is_file():
        venv_python = venv_dir / "bin" / "python"
    assert venv_python.is_file()

    _run(
        [uv, "pip", "install", "--python", str(venv_python), "--no-index", "--offline", "--link-mode", "copy", str(wheel_path)],
        cwd=wheel_workspace,
        env=_uv_env(),
    )
    list_proc = _run([uv, "pip", "list", "--python", str(venv_python)], cwd=wheel_workspace, env=_uv_env())
    assert "domain-harness" in list_proc.stdout.lower() or "domain_harness" in list_proc.stdout.lower()

    # 3. 在完全为空的目录执行审计导入；确认包路径位于该全新 venv 而非源码树。
    empty_dir = wheel_workspace / "empty"
    empty_dir.mkdir()
    assert list(empty_dir.iterdir()) == []

    proc = _run(
        [str(venv_python), "-I", "-B", "-c", AUDIT_IMPORT_SNIPPET],
        cwd=empty_dir,
        env=_uv_env(),
    )
    assert list(empty_dir.iterdir()) == [], f"empty dir modified: {list(empty_dir.iterdir())}"
    audit_lines = [line for line in proc.stdout.splitlines() if line.startswith("AUDIT_OK ")]
    assert len(audit_lines) == 1, proc.stdout
    imported_pkg_dir = Path(audit_lines[0][len("AUDIT_OK "):]).resolve()
    assert str(imported_pkg_dir).startswith(str(venv_dir.resolve())), (
        f"imported package {imported_pkg_dir} not from fresh venv {venv_dir}"
    )
    assert (imported_pkg_dir / "py.typed").is_file()

    # 4. 卸载后同目录再次导入必须失败（ModuleNotFoundError）。
    _run([uv, "pip", "uninstall", "--python", str(venv_python), "domain-harness"], cwd=wheel_workspace, env=_uv_env())
    after_list = _run([uv, "pip", "list", "--python", str(venv_python)], cwd=wheel_workspace, env=_uv_env())
    assert "domain-harness" not in after_list.stdout.lower() and "domain_harness" not in after_list.stdout.lower()

    fail_proc = _run(
        [str(venv_python), "-I", "-B", "-c", "import domain_harness, domain_harness.base"],
        cwd=empty_dir,
        env=_uv_env(),
        expect_returncode=1,
    )
    assert "ModuleNotFoundError" in fail_proc.stderr, fail_proc.stderr
    assert list(empty_dir.iterdir()) == []
