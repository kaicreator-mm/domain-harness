"""Pytest configuration for DomainHarness Python tests (sys.path, cache hygiene, oracle helpers)."""
import sys
sys.dont_write_bytecode = True

from pathlib import Path
from typing import Any, Callable

import pytest

TESTS_DIR = Path(__file__).resolve().parent
PYTHON_DIR = TESTS_DIR.parent
SRC_DIR = PYTHON_DIR / "src"
VALIDATION_DIR = PYTHON_DIR / "validation"
ORACLE_DIR = VALIDATION_DIR / "oracle"
REFERENCE_PATH = ORACLE_DIR / "reference" / "ts-record-a.jsonl"
DOUBLES_PATH = ORACLE_DIR / "scenarios" / "doubles.json"

# Put src layout and oracle library on sys.path without requiring an editable install.
# ``python/validation`` is added per A02 convention; ``python/validation/oracle`` holds ``dh_oracle``.
for _path in (SRC_DIR, VALIDATION_DIR, ORACLE_DIR, TESTS_DIR):
    _s = str(_path)
    if _s not in sys.path:
        sys.path.insert(0, _s)

from dh_oracle import decode, diff_observation, load_records, records
from dh_oracle.doubles import Context
from dh_oracle.observe import observe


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


def run_reference(record: Any, run: Callable[[Context, list[Any]], Any]) -> Any:
    """Drive a Python candidate from one TS reference record and assert zero observation diffs.

    Pipeline (mirrors ``python/validation/oracle/tests/test_doubles_reference.py``):
    1. ``dh_oracle.decode`` restores every positional input in ``record.input``.
    2. ``dh_oracle.doubles.Context(record.doubles)`` builds whitelisted doubles.
    3. ``dh_oracle.observe.observe`` runs ``run(ctx, args)`` and captures return/throw + traces.
    4. ``dh_oracle.diff_observation(record.expected, observation, "/actual")`` must be ``[]``.
    """
    args = [decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    ctx = Context(record.doubles)
    observation = observe(lambda run_ctx: run(run_ctx, args), ctx)
    diffs = diff_observation(record.expected, observation, "/actual")
    assert diffs == [], f"{record.case}: observation diffs = {diffs!r}"
    return observation


@pytest.fixture
def reference_runner() -> Callable[[Any, Callable[[Context, list[Any]], Any]], Any]:
    """Fixture form of :func:`run_reference`."""
    return run_reference
