"""Pytest fixtures for W02 session tests (reference records, whitelist, plan double context)."""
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

from ._driver import BUILTIN_DOUBLE_NAMES

REFERENCE_DIR = HERE / "reference"
WHITELIST_PATH = HERE / "ts" / "doubles.json"
MANUAL_PATH = HERE / "manual" / "expectations.json"


class SessionContext(Context):
    """``dh_oracle.doubles.Context`` extended with the family double ``session-plan``."""

    def __init__(self, specs: dict[str, dict[str, Any]] | None = None) -> None:
        raw = specs or {}
        builtin_specs = {k: v for k, v in raw.items() if v.get("name") in BUILTIN_DOUBLE_NAMES}
        super().__init__(builtin_specs)
        for role, spec in raw.items():
            name = spec.get("name")
            if name == "session-plan":
                self.doubles[role] = type("SessionPlanDouble", (), {"plan": spec["plan"]})()
            elif name not in BUILTIN_DOUBLE_NAMES:
                raise AssertionError(f"Unregistered family double in SessionContext: {name}")


@pytest.fixture(scope="session")
def session_whitelist() -> dict[str, set[str]]:
    return records.load_doubles_whitelist(WHITELIST_PATH)


@pytest.fixture(scope="session")
def session_records(session_whitelist: dict[str, set[str]]) -> list[Any]:
    return records.load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=session_whitelist)
