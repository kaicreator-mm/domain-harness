"""Pytest fixtures for W01 actor tests (reference records, whitelist, fake root context)."""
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


class ActorContext(Context):
    """``dh_oracle.doubles.Context`` extended with family double ``actor-plan`` in the same ``ctx.doubles`` map."""

    def __init__(self, specs: dict[str, dict[str, Any]] | None = None) -> None:
        raw = specs or {}
        builtin_specs = {k: v for k, v in raw.items() if v.get("name") in BUILTIN_DOUBLE_NAMES}
        super().__init__(builtin_specs)
        for role, spec in raw.items():
            if spec.get("name") == "actor-plan":
                self.doubles[role] = type("ActorPlanDouble", (), {"plan": spec["plan"]})()
            elif spec.get("name") not in BUILTIN_DOUBLE_NAMES:
                raise AssertionError(f"Unregistered family double in ActorContext: {spec.get('name')}")


@pytest.fixture(scope="session")
def actor_whitelist() -> dict[str, set[str]]:
    return records.load_doubles_whitelist(WHITELIST_PATH)


@pytest.fixture(scope="session")
def actor_records(actor_whitelist: dict[str, set[str]]) -> list[Any]:
    return records.load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=actor_whitelist)
