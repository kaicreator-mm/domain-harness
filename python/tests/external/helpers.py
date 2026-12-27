"""Shared path constants for N01 external-workflow tests (no conftest import)."""
from pathlib import Path

EXTERNAL_TESTS_DIR = Path(__file__).resolve().parent
TESTS_DIR = EXTERNAL_TESTS_DIR.parent
PYTHON_DIR = TESTS_DIR.parent
REPO_ROOT = PYTHON_DIR.parent
ORACLE_DIR = PYTHON_DIR / "validation" / "oracle"
API_TSV_PATH = REPO_ROOT / "docs" / "implementation" / "python" / "0.1.0" / "API.tsv"
INVENTORY_PATH = ORACLE_DIR / "reference" / "inventory.json"

REFERENCE_DIR = EXTERNAL_TESTS_DIR / "reference"
EXTERNAL_REFERENCE_A = REFERENCE_DIR / "ts-record-a.jsonl"
EXTERNAL_REFERENCE_B = REFERENCE_DIR / "ts-record-b.jsonl"
EXTERNAL_MANIFEST_PATH = REFERENCE_DIR / "manifest.json"
EXTERNAL_DOUBLES_PATH = EXTERNAL_TESTS_DIR / "ts" / "doubles.json"
EXTERNAL_MANUAL_PATH = EXTERNAL_TESTS_DIR / "manual" / "expectations.json"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
