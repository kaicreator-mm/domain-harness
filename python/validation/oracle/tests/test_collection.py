"""Static guard: no bare ``conftest`` imports under ``python/validation/**``; oracle helpers keep their exports."""
from __future__ import annotations

from pathlib import Path

import oracle_helpers

TESTS_DIR = Path(__file__).resolve().parent
VALIDATION_DIR = TESTS_DIR.parents[1]

EXPECTED_EXPORTS = (
    "ORACLE_DIR",
    "REPO_ROOT",
    "REFERENCE_DIR",
    "API_TSV_PATH",
    "TS_SRC_DIR",
    "TS_SHA",
    "make_observation_wire",
    "make_record_dict",
    "redigest",
    "compact_line",
)


def test_no_bare_conftest_import_and_helpers_exports():
    offenders = []
    self_path = Path(__file__).resolve()
    for path in sorted(VALIDATION_DIR.rglob("*.py")):
        if path.resolve() == self_path:
            continue
        source = path.read_text(encoding="utf-8")
        offenders.extend(oracle_helpers.find_bare_conftest_imports(source, str(path)))
    assert not offenders, "bare conftest imports found:\n" + "\n".join(offenders)

    helper_path = TESTS_DIR / "oracle_helpers.py"
    assert helper_path.is_file()
    for name in EXPECTED_EXPORTS:
        assert hasattr(oracle_helpers, name), f"oracle_helpers missing export {name}"
