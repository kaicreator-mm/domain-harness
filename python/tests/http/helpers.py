"""Shared path constants and small helpers for B07 HTTP tests (no conftest import)."""
from pathlib import Path

HTTP_TESTS_DIR = Path(__file__).resolve().parent
TESTS_DIR = HTTP_TESTS_DIR.parent
PYTHON_DIR = TESTS_DIR.parent
REPO_ROOT = PYTHON_DIR.parent
ORACLE_DIR = PYTHON_DIR / "validation" / "oracle"
API_TSV_PATH = REPO_ROOT / "docs" / "implementation" / "python" / "0.1.0" / "API.tsv"
INVENTORY_PATH = ORACLE_DIR / "reference" / "inventory.json"
ORACLE_REFERENCE_PATH = ORACLE_DIR / "reference" / "ts-record-a.jsonl"
ORACLE_DOUBLES_PATH = ORACLE_DIR / "scenarios" / "doubles.json"

REFERENCE_DIR = HTTP_TESTS_DIR / "reference"
HTTP_REFERENCE_A = REFERENCE_DIR / "ts-record-a.jsonl"
HTTP_REFERENCE_B = REFERENCE_DIR / "ts-record-b.jsonl"
HTTP_MANIFEST_PATH = REFERENCE_DIR / "manifest.json"
HTTP_DOUBLES_PATH = HTTP_TESTS_DIR / "ts" / "doubles.json"
HTTP_MANUAL_PATH = HTTP_TESTS_DIR / "manual" / "expectations.json"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
