"""仅安装 wheel 后在空目录离线导入：无网络/子进程/写文件副作用，py.typed 随包，卸载后不可导入。

wheel 携带 L2 §1 登记的唯一运行依赖 ``PyYAML==6.0.5``（元数据按 PEP 503 规范化为小写
``pyyaml==6.0.5``）：安装用 ``--no-deps``（仍 ``--no-index --offline``），并断言 METADATA 恰有
这一行运行依赖、全新 venv 里 ``import yaml`` 抛 ModuleNotFoundError——PyYAML 是外部声明依赖，
未被 vendoring 进 wheel，也未被静默带入。完整的"带依赖解析安装"需要锁定的 wheelhouse，
由 G01 / V01–V03 验证，本测试不做。"""
from __future__ import annotations

import importlib
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import pytest

from testkit import PYTHON_DIR

# 跨平台默认临时目录（系统临时目录下 dh-py010-a02，可用 DH_A02_TMP_DIR 覆盖）；绝不写仓库树内。
REPO_ROOT = PYTHON_DIR.resolve().parent
TMP_PARENT = Path(os.environ.get("DH_A02_TMP_DIR") or str(Path(tempfile.gettempdir()) / "dh-py010-a02"))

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


def _ensure_dev_build_tools() -> None:
    """显式检查 ``build`` 与 ``hatchling`` 可导入；缺失即失败并提示安装 ``.[dev]``（测试不会以任何方式跳过）。"""
    missing: list[str] = []
    for module_name in ("build", "hatchling"):
        try:
            importlib.import_module(module_name)
        except ImportError:
            missing.append(module_name)
    if missing:
        pytest.fail(
            f"test_wheel_import 缺少可导入的构建模块 {missing}（当前解释器 {sys.executable}）。"
            "验证环境需要安装 .[dev] extra（含 pytest>=8、build>=1.2、hatchling>=1.27）：例如在 python/ 目录执行 "
            "`python -m pip install -e \".[dev]\"`，或在工位根目录执行 "
            "`python -m pip install \"./python[dev]\"`（也可 uv pip install 对应参数）后重跑 "
            "`python -m pytest -q python/tests/base/`。本测试在依赖缺失时显式失败，不会以任何方式跳过。",
            pytrace=False,
        )


def _assert_outside_repo(path: Path) -> Path:
    resolved = path.resolve()
    assert resolved != REPO_ROOT and REPO_ROOT not in resolved.parents, (
        f"wheel 测试临时产物必须位于仓库树之外（仓库根 {REPO_ROOT}，当前路径 {resolved}）；"
        "请勿把 DH_A02_TMP_DIR 指向仓库目录。"
    )
    return resolved


@pytest.fixture
def wheel_workspace():
    tmp_parent = _assert_outside_repo(TMP_PARENT)
    tmp_parent.mkdir(parents=True, exist_ok=True)
    work = _assert_outside_repo(Path(tempfile.mkdtemp(prefix="a02-wheel-", dir=str(tmp_parent))))
    yield work
    # 测试通过才清理临时目录；失败时保留现场供排查（均在仓库外的临时目录下）。
    if work.exists():
        shutil.rmtree(work, ignore_errors=True)


def test_wheel_offline_install_import_audit_and_uninstall(wheel_workspace: Path) -> None:
    # 显式依赖检查先于任何 python -m build 调用（在测试体内失败记为 FAILED 而非 fixture ERROR）。
    _ensure_dev_build_tools()
    uv = shutil.which("uv")
    assert uv is not None, "uv executable must be on PATH"

    dist_dir = wheel_workspace / "dist"
    dist_dir.mkdir()
    # 1. 在 python/ 目录用当前解释器已装的 build+hatchling 离线构建 wheel（--no-isolation），产物输出到临时目录。
    _run(
        [sys.executable, "-B", "-m", "build", "--wheel", "--no-isolation", "--outdir", str(dist_dir), "."],
        cwd=PYTHON_DIR,
        env=_uv_env(),
    )
    wheels = list(dist_dir.glob("domain_harness-*.whl"))
    assert len(wheels) == 1, f"expected exactly one wheel in {dist_dir}, got {wheels}"
    wheel_path = wheels[0]
    assert wheel_path.name == "domain_harness-0.1.0-py3-none-any.whl"

    with zipfile.ZipFile(wheel_path) as zf:
        names = set(zf.namelist())
        metadata_name = next(name for name in zf.namelist() if name.endswith(".dist-info/METADATA"))
        metadata_text = zf.read(metadata_name).decode("utf-8")
    assert "domain_harness/py.typed" in names
    assert "domain_harness/__init__.py" in names
    assert "domain_harness/base/__init__.py" in names
    assert not any(name.startswith("dh_oracle") for name in names), "wheel must not bundle test-only dh_oracle"

    # 1b. L2 §1 登记的唯一运行依赖必须如实进入 wheel 元数据（恰一行；hatchling 按 PEP 503
    # 把 PyYAML 规范化为小写 pyyaml==6.0.5），dev extra 三项照旧。
    requires_dist = [line for line in metadata_text.splitlines() if line.startswith("Requires-Dist:")]
    base_requires = [line for line in requires_dist if "extra ==" not in line]
    assert base_requires == ["Requires-Dist: pyyaml==6.0.5"], base_requires
    assert {line for line in requires_dist if "extra ==" in line} == {
        "Requires-Dist: build>=1.2; extra == 'dev'",
        "Requires-Dist: hatchling>=1.27; extra == 'dev'",
        "Requires-Dist: pytest>=8; extra == 'dev'",
    }

    # 2. uv venv 全新隔离环境，离线 --no-index --no-deps 安装本地 wheel（解析 PyYAML 的
    #    完整安装由 G01 / V01–V03 用锁定的 wheelhouse 验证，不属本测试）。
    venv_dir = wheel_workspace / "venv"
    _run([uv, "venv", str(venv_dir), "--python", sys.executable], cwd=wheel_workspace, env=_uv_env())
    venv_python = venv_dir / "Scripts" / "python.exe"
    if not venv_python.is_file():
        venv_python = venv_dir / "bin" / "python"
    assert venv_python.is_file()

    _run(
        [uv, "pip", "install", "--python", str(venv_python), "--no-deps", "--no-index", "--offline", "--link-mode", "copy", str(wheel_path)],
        cwd=wheel_workspace,
        env=_uv_env(),
    )
    list_proc = _run([uv, "pip", "list", "--python", str(venv_python)], cwd=wheel_workspace, env=_uv_env())
    assert "domain-harness" in list_proc.stdout.lower() or "domain_harness" in list_proc.stdout.lower()
    # 运行依赖只是声明：全新 venv 里只有本 wheel，PyYAML 未被静默带入，import yaml 必须失败。
    assert "pyyaml" not in list_proc.stdout.lower(), list_proc.stdout
    yaml_fail = _run(
        [str(venv_python), "-I", "-B", "-c", "import yaml"],
        cwd=wheel_workspace,
        env=_uv_env(),
        expect_returncode=1,
    )
    assert "ModuleNotFoundError" in yaml_fail.stderr, yaml_fail.stderr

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
