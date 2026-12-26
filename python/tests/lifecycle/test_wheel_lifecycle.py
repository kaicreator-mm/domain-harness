"""Build the wheel offline (no isolation, no network) and verify B01 modules ship and run standalone."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from .helpers import PYTHON_DIR, SRC_DIR, TMP_BASE_DIR, assert_outside_repo

# 跨平台默认临时目录（DH_B01_TMP_DIR 或系统临时目录下 dh-py010-b01/wheel-tests）；绝不写仓库树内。
TMP_WHEEL_PARENT = TMP_BASE_DIR / "wheel-tests"

WHEEL_SNIPPET = r"""
import asyncio
import sys
from pathlib import Path

site = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(site))

import domain_harness.lifecycle as lc

assert Path(lc.__file__).resolve().is_relative_to(site), lc.__file__
assert len(lc.__all__) == 8

calls = []


class E:
    def __init__(self, tag):
        self.tag = tag

    def start(self, ctx):
        calls.append("s:" + self.tag)

    async def aclose(self):
        calls.append("x:" + self.tag)


async def main():
    k = lc.KernelLifecycle([
        {"packageMeta": {"id": "b", "role": "core", "order": 2}, "Init": lambda: E("b")},
        {"packageMeta": {"id": "a", "role": "core", "order": 1}, "Init": lambda: E("a")},
    ])
    r = await k.run({"appId": "wheel"}, lambda: 123)
    assert r == 123
    await k.aclose()
    assert k.aclose() is k.aclose()
    assert calls == ["s:a", "s:b", "x:b", "x:a"], calls


asyncio.run(main())
print("WHEEL_LIFECYCLE_OK")
"""


def _clean_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["NO_PROXY"] = "*"
    env["UV_OFFLINE"] = "1"
    env["UV_NO_PROJECT"] = "1"
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
        env.pop(key, None)
    return env


def test_wheel_ships_lifecycle_modules_and_runs_without_source_tree(recwarn) -> None:
    assert_outside_repo(TMP_WHEEL_PARENT)
    TMP_WHEEL_PARENT.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="b01-whl-", dir=str(TMP_WHEEL_PARENT)))
    try:
        dist_dir = work / "dist"
        dist_dir.mkdir()
        build = subprocess.run(
            [sys.executable, "-B", "-m", "build", "--wheel", "--no-isolation", "--outdir", str(dist_dir), "."],
            cwd=str(PYTHON_DIR),
            env=_clean_env(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
        assert build.returncode == 0, f"wheel build failed:\n{build.stdout[-3000:]}\n{build.stderr[-3000:]}"
        wheels = list(dist_dir.glob("domain_harness-*.whl"))
        assert len(wheels) == 1

        with zipfile.ZipFile(wheels[0]) as zf:
            names = set(zf.namelist())
            assert "domain_harness/lifecycle/__init__.py" in names
            assert "domain_harness/lifecycle/_kernel.py" in names
            assert "domain_harness/lifecycle/_types.py" in names
            assert "domain_harness/py.typed" in names
            assert not any(n.startswith("dh_oracle") or "tests/" in n for n in names)
            zf.extractall(work / "site")

        run_dir = work / "cwd"
        run_dir.mkdir()
        proc = subprocess.run(
            [sys.executable, "-I", "-B", "-c", WHEEL_SNIPPET, str(work / "site")],
            cwd=str(run_dir),
            env=_clean_env(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
        assert proc.stderr == ""
        assert proc.stdout.strip() == "WHEEL_LIFECYCLE_OK"
        assert list(run_dir.iterdir()) == []
        assert list(SRC_DIR.glob("*.egg-info")) == []
        assert list(recwarn) == []
    finally:
        shutil.rmtree(work, ignore_errors=True)
