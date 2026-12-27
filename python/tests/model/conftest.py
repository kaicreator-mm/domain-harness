"""Pytest fixtures for M01 model tests (reference records, whitelist, fake-uuid double)."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
PYTHON_DIR = HERE.parent.parent
for _p in (str(PYTHON_DIR / "src"), str(PYTHON_DIR / "validation"), str(PYTHON_DIR / "validation" / "oracle")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from dh_oracle import records
from dh_oracle.doubles import Context


from ._driver import FakeUuidDouble

REFERENCE_DIR = HERE / "reference"
WHITELIST_PATH = HERE / "ts" / "doubles.json"
MANUAL_PATH = HERE / "manual" / "expectations.json"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
EXPECTED_CASES = 255
MANUAL_CASES = 253
BUILT_IN_DOUBLE_NAMES = frozenset({
    "fake-clock", "fake-ids", "recording-log", "effect-counter", "cost-meter", "authz-table", "fault-at",
})


class ModelContext(Context):
    """``dh_oracle.doubles.Context`` extended with the family double ``fake-uuid``."""

    def __init__(self, specs: dict[str, dict[str, Any]] | None = None) -> None:
        raw = specs or {}
        builtin_specs = {k: v for k, v in raw.items() if v.get("name") in BUILT_IN_DOUBLE_NAMES}
        super().__init__(builtin_specs)
        for role, spec in raw.items():
            name = spec.get("name")
            if name == "fake-uuid":
                self.doubles[role] = FakeUuidDouble(spec, self)  # allow 守卫由 driver 按用例注入
            elif name not in BUILT_IN_DOUBLE_NAMES:
                raise AssertionError(f"Unregistered family double in ModelContext: {name}")


@pytest.fixture(scope="session")
def model_whitelist() -> dict[str, set[str]]:
    return records.load_doubles_whitelist(WHITELIST_PATH)


@pytest.fixture(scope="session")
def model_records(model_whitelist: dict[str, set[str]]) -> list[Any]:
    return records.load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=model_whitelist)
