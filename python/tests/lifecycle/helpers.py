"""Shared paths and TS-reference driver for B01 lifecycle tests.

Self-contained path constants (this baseline predates ``testkit.py``) and an explicit
``decode -> Context -> observe -> diff_observation`` pipeline driving ``KernelLifecycle``.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import tempfile
from pathlib import Path
from typing import Any

from dh_oracle import decode, diff_manual, diff_observation, load_records, records
from dh_oracle.compare import summarize
from dh_oracle.doubles import Context
from dh_oracle.observe import observe
from dh_oracle.tagged import TsError

from domain_harness.lifecycle import LifecycleClosingError

from .scenario_scripts import SCRIPTS

LIFECYCLE_TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[3]
PYTHON_DIR = REPO_ROOT / "python"
SRC_DIR = PYTHON_DIR / "src"
API_TSV_PATH = REPO_ROOT / "docs" / "implementation" / "python" / "0.1.0" / "API.tsv"
ORACLE_DIR = PYTHON_DIR / "validation" / "oracle"
ORACLE_INVENTORY_PATH = ORACLE_DIR / "reference" / "inventory.json"
REFERENCE_DIR = LIFECYCLE_TESTS_DIR / "reference"
REFERENCE_A_PATH = REFERENCE_DIR / "ts-record-a.jsonl"
REFERENCE_B_PATH = REFERENCE_DIR / "ts-record-b.jsonl"
MANIFEST_PATH = REFERENCE_DIR / "manifest.json"
DOUBLES_PATH = LIFECYCLE_TESTS_DIR / "ts" / "doubles.json"
MANUAL_PATH = LIFECYCLE_TESTS_DIR / "manual" / "expectations.json"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
SCENARIO_NAME = "lifecycle"
EXPECTED_RECORD_COUNT = 38  # 36 + 2 HYG2 null-shape cases (init null / logger null)

# 跨平台默认临时目录（系统临时目录下 dh-py010-b01，可用 DH_B01_TMP_DIR 覆盖）；绝不写仓库树内。
TMP_BASE_DIR = Path(os.environ.get("DH_B01_TMP_DIR") or str(Path(tempfile.gettempdir()) / "dh-py010-b01"))


def assert_outside_repo(path: Path) -> Path:
    """生命周期测试的临时产物必须位于仓库树之外；把 ``DH_B01_TMP_DIR`` 指向仓库内时直接失败。"""
    resolved = path.resolve()
    assert resolved != REPO_ROOT and REPO_ROOT not in resolved.parents, (
        f"lifecycle 测试临时产物必须位于仓库树之外（仓库根 {REPO_ROOT}，当前路径 {resolved}）；"
        "请勿把 DH_B01_TMP_DIR 指向仓库目录。"
    )
    return resolved

_LOG_BRIDGE_FIELDS = ("name",)


def load_whitelist() -> dict[str, set[str]]:
    return records.load_doubles_whitelist(DOUBLES_PATH)


def load_reference_records(path: Path = REFERENCE_A_PATH):
    return load_records(path, whitelist=load_whitelist())


def bridge_closing_error(exc: LifecycleClosingError) -> TsError:
    """Mirror TS ``LifecycleClosingError`` TV encoding (own enumerable ``name`` in TS fields).

    TS assigns ``this.name = 'LifecycleClosingError'`` which creates an own enumerable property,
    so ``tagged.mjs`` emits ``name`` both in the envelope and in ``fields``; Python's
    ``tagged.encode`` omits ``name`` from normal exception ``vars``. Wrapping in ``TsError`` at the
    oracle boundary preserves the recorded TS wire value byte-for-byte without touching records.
    """
    fields = {key: getattr(exc, key) for key in _LOG_BRIDGE_FIELDS}
    return TsError(exc.name, str(exc), fields)


async def run_async_scenario(case: str, ctx: Context, args: list[Any], timeout: float = 15.0) -> Any:
    script = SCRIPTS[case]
    try:
        return await asyncio.wait_for(script(ctx, args), timeout=timeout)
    except LifecycleClosingError as exc:
        raise bridge_closing_error(exc) from None


def run_reference_record(record: Any, *, check_manual: bool = True) -> tuple[Any, Context]:
    """Four-step oracle pipeline: decode -> Context -> observe -> diff_observation (plus manual)."""
    args = [decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    ctx = Context(record.doubles)
    observation = observe(lambda run_ctx: run_async_scenario(record.case, run_ctx, args), ctx)
    diffs = list(diff_observation(record.expected, observation, "/actual"))
    if check_manual and record.manual is not None:
        diffs.extend(diff_manual(record.manual, observation))
    assert diffs == [], (
        f"{record.case}: observation diffs:\n  "
        + "\n  ".join(str(d) for d in diffs[:20])
        + f"\ninput={record.input!r}\nsummary={summarize(diffs)}"
    )
    return observation, ctx


class CollectingLogger:
    """Plain host logger collecting detached shallow copies of every lifecycle log record."""

    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []

    def error(self, record: dict[str, Any]) -> None:
        self.records.append(dict(record))


@contextlib.contextmanager
def loop_error_recorder():
    """Capture event-loop ``call_exception_handler`` reports (e.g. unretrieved task exceptions)."""
    loop = asyncio.get_running_loop()
    previous = loop.get_exception_handler()
    captured: list[dict[str, Any]] = []

    def handler(_loop: asyncio.AbstractEventLoop, context: dict[str, Any]) -> None:
        captured.append(dict(context))

    loop.set_exception_handler(handler)
    try:
        yield captured
    finally:
        loop.set_exception_handler(previous)
