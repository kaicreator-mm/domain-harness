"""Pytest configuration for DomainHarness Python tests (sys.path, cache hygiene, oracle helpers). 共享辅助函数见 testkit。"""
import sys
sys.dont_write_bytecode = True

from pathlib import Path
from typing import Any, Callable

import pytest

_TESTS_DIR = Path(__file__).resolve().parent
if str(_TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(_TESTS_DIR))

from testkit import DOUBLES_PATH, REFERENCE_PATH, run_reference
from dh_oracle import load_records, records
from dh_oracle.doubles import Context


@pytest.fixture(scope="session")
def oracle_records(request: pytest.FixtureRequest) -> list[Any]:
    """Load A01 TS reference records (``ts-record-a.jsonl``) with the registered doubles whitelist.

    By default returns all records; parametrize indirectly (``params=["model-json"]``) or filter
    the returned list by ``record.scenario`` to select a scenario family.
    """
    whitelist = records.load_doubles_whitelist(DOUBLES_PATH)
    all_records = load_records(REFERENCE_PATH, whitelist=whitelist)
    scenario = getattr(request, "param", None)
    if scenario is None:
        return all_records
    if isinstance(scenario, (list, tuple, set, frozenset)):
        wanted = set(scenario)
        return [r for r in all_records if r.scenario in wanted]
    return [r for r in all_records if r.scenario == scenario]


@pytest.fixture
def reference_runner() -> Callable[[Any, Callable[[Context, list[Any]], Any]], Any]:
    """Fixture form of :func:`run_reference`."""
    return run_reference
