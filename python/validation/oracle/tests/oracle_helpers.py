"""Oracle 测试共用的常量与辅助函数。

不能把本模块的内容放回 ``conftest.py`` 再按裸名 ``from conftest import ...`` 导入：
pytest 默认的 prepend 导入模式下，每个不在包里的 ``conftest.py`` 都以同一个模块名
``conftest`` 进入 ``sys.modules``（后加载的 conftest 会覆盖先前的同名模块）。因此当
``python/validation/oracle/`` 与 ``python/tests/`` 放在同一次 pytest 调用中收集时，
测试模块里的 ``from conftest import ...`` 拿到的是最后加载的那个 conftest（例如
``python/tests/conftest.py``），从而触发 ``ImportError``。

本模块以普通模块名 ``oracle_helpers`` 提供共享常量与辅助函数，与任何 conftest 解耦，
保证 oracle 单独运行或与整个 ``python/`` 套件一次收集时都能稳定导入。
"""
from __future__ import annotations

import ast
from pathlib import Path

from dh_oracle import tagged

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


def find_bare_conftest_imports(source: str, path_label: str) -> list[str]:
    """Return ``path:line`` offenders for absolute ``conftest`` imports (AST-based).

    Package-relative ``from .conftest import ...`` (``level > 0``) is allowed; files that
    fail to parse are reported as offenders.
    """
    try:
        tree = ast.parse(source, filename=path_label)
    except (SyntaxError, ValueError) as exc:
        return [f"{path_label}: unparseable Python source: {exc}"]
    offenders = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "conftest" or alias.name.startswith("conftest."):
                    offenders.append(f"{path_label}:{node.lineno}: import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level == 0 and (module == "conftest" or module.startswith("conftest.")):
                names = ", ".join(alias.name for alias in node.names)
                offenders.append(f"{path_label}:{node.lineno}: from {module} import {names}")
    return offenders


def compact_line(node: dict) -> str:
    import json
    return json.dumps(node, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
