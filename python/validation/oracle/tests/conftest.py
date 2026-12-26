"""Shared fixtures for oracle pytest suite. Never mutates tracked reference files."""
from __future__ import annotations

import copy
from pathlib import Path

import pytest

from dh_oracle import inventory, records, tagged

ORACLE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[4]
REFERENCE_DIR = ORACLE_DIR / "reference"
API_TSV_PATH = REPO_ROOT / "docs" / "implementation" / "python" / "0.1.0" / "API.tsv"
TS_SRC_DIR = REPO_ROOT / "packages" / "domain-harness" / "src"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"


def make_observation_wire(**overrides) -> dict:
    base = {
        "kind": "return",
        "value": {"t": "num", "v": "3ff0000000000000"},
        "events": [],
        "effects": [],
        "cost": {},
        "clock": [],
        "ids": [],
        "authz": [],
    }
    base.update(overrides)
    return base


def make_record_dict(case: str = "test/sample", **overrides) -> dict:
    core = {
        "protocol": "dh-oracle/record/v1",
        "case": case,
        "scenario": "value/js-probe",
        "doubles": {},
        "input": [{"t": "str", "v": "1"}],
        "env": {"node": "v22.23.3", "platform": "win32", "arch": "x64"},
        "ts_sha": TS_SHA,
        "expected": make_observation_wire(),
        "manual": {"note": "synthetic fixture derived from test setup", "kind": "return",
                   "value": {"t": "num", "v": "3ff0000000000000"}},
    }
    core.update(overrides)
    core["digest"] = redigest(core)
    return core


def redigest(node: dict) -> str:
    return tagged.digest_of({
        "case": node["case"], "scenario": node["scenario"], "doubles": node["doubles"],
        "input": node["input"], "expected": node["expected"], "manual": node["manual"],
    })


def compact_line(node: dict) -> str:
    import json
    return json.dumps(node, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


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
