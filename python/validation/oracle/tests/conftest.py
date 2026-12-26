"""Shared fixtures for oracle pytest suite. Never mutates tracked reference files."""
from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

# 成为包后 pytest 不再把本目录放进 sys.path，裸名 oracle_helpers 导入需要显式保证。
_TESTS_DIR = Path(__file__).resolve().parent
if str(_TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(_TESTS_DIR))

from dh_oracle import inventory, records
from oracle_helpers import API_TSV_PATH, ORACLE_DIR, REFERENCE_DIR, TS_SRC_DIR


@pytest.fixture(scope="session")
def oracle_dir() -> Path:
    return ORACLE_DIR


@pytest.fixture(scope="session")
def reference_dir() -> Path:
    return REFERENCE_DIR


@pytest.fixture(scope="session")
def api_tsv_path() -> Path:
    return API_TSV_PATH


@pytest.fixture(scope="session")
def ts_src_dir() -> Path:
    return TS_SRC_DIR


@pytest.fixture(scope="session")
def whitelist() -> dict[str, set[str]]:
    return records.load_doubles_whitelist(ORACLE_DIR / "scenarios" / "doubles.json")


@pytest.fixture(scope="session")
def records_a(whitelist) -> list[records.Record]:
    return records.load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=whitelist)


@pytest.fixture(scope="session")
def inv_ref() -> inventory.Inventory:
    return inventory.load_inventory(REFERENCE_DIR / "inventory.json")


@pytest.fixture(scope="session")
def api_rows() -> list[dict[str, str]]:
    return inventory.load_api_tsv(API_TSV_PATH)


@pytest.fixture
def fresh_inv(inv_ref):
    """Function-scoped deep copy so tests can mutate member dicts freely."""
    return inventory.Inventory(inv_ref.ts_sha, inv_ref.source, copy.deepcopy(inv_ref.exports))
