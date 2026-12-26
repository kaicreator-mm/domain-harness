"""Static guard: oracle test modules must not import shared helpers from ``conftest`` by bare name."""
from __future__ import annotations

import re
from pathlib import Path

import oracle_helpers

TESTS_DIR = Path(__file__).resolve().parent

# 拼接构造模式，避免守卫源码自身被正则命中；同时排除守卫文件自身。
BARE_CONFTEST_IMPORT = re.compile(
    r"^\s*(?:from\s+" + "conftest" + r"\s+import\b|import\s+" + "conftest" + r"(?:\s|$))",
    re.MULTILINE,
)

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
    for path in sorted(TESTS_DIR.glob("*.py")):
        if path.name == "test_collection.py":
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if BARE_CONFTEST_IMPORT.match(line):
                offenders.append(f"{path.name}:{lineno}: {line.strip()}")
    assert not offenders, "bare conftest imports found:\n" + "\n".join(offenders)

    helper_path = TESTS_DIR / "oracle_helpers.py"
    assert helper_path.is_file()
    for name in EXPECTED_EXPORTS:
        assert hasattr(oracle_helpers, name), f"oracle_helpers missing export {name}"
