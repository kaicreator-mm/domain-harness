"""A02 packaging skeleton and test-driving convention smoke tests."""
from __future__ import annotations

import ast
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

import domain_harness
import domain_harness.base
from dh_oracle import inventory
from testkit import PYTHON_DIR, run_reference

PYPROJECT_PATH = PYTHON_DIR / "pyproject.toml"
API_TSV_PATH = PYTHON_DIR.parent / "docs" / "implementation" / "python" / "0.1.0" / "API.tsv"


def test_root_version_and_minimal_surface() -> None:
    assert domain_harness.__version__ == "0.1.0"
    package_dir = Path(domain_harness.__file__).resolve().parent
    public = [name for name in dir(domain_harness) if not name.startswith("_")]
    # Importing a submodule binds its name as an attribute on the package (``base``, ``database``, ...):
    # those are subpackage directories, not capability exports, and more of them appear as tasks integrate.
    subpackages = {p.name for p in package_dir.iterdir() if p.is_dir() and (p / "__init__.py").is_file()}
    root_names = {row["python"] for row in inventory.load_api_tsv(API_TSV_PATH)}
    assert set(public) <= subpackages | root_names, sorted(set(public) - subpackages - root_names)
    # What a fresh interpreter sees comes from the root ``__init__`` alone: before G01 assembles the public
    # surface that is nothing, afterwards only API.tsv root names — never an internal capability.
    fresh = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            "import sys; sys.path.insert(0, sys.argv[1]); import domain_harness; "
            "print(sorted(n for n in dir(domain_harness) if not n.startswith('_')))",
            str(package_dir.parent),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert [n for n in ast.literal_eval(fresh.stdout) if n not in root_names] == []
    for capability in ("parse_json", "parseJson", "snapshot_json", "snapshotJson", "UNDEFINED"):
        assert not hasattr(domain_harness, capability)


def test_base_submodule_importable_and_py_typed_present() -> None:
    assert domain_harness.base.__doc__
    assert (Path(domain_harness.__file__).resolve().parent / "py.typed").is_file()


def test_pyproject_metadata_and_packaging_config() -> None:
    with PYPROJECT_PATH.open("rb") as fh:
        data = tomllib.load(fh)
    project = data["project"]
    assert project["name"] == "domain-harness"
    assert project["version"] == "0.1.0"
    assert project["requires-python"] == ">=3.12"
    # L2 §1: A02 registers exactly one runtime dependency after locking the compatible version and
    # platform artifacts (PyYAML 6.0.5, see src/domain_harness/base/README.md); B02 configures the
    # restricted loader on top of it. Nothing else may ever appear.
    assert project["dependencies"] == ["PyYAML==6.0.5"], project["dependencies"]
    assert {"pytest>=8", "build>=1.2", "hatchling>=1.27"} <= set(project["optional-dependencies"]["dev"])
    assert data["build-system"]["build-backend"] == "hatchling.build"
    assert data["tool"]["hatch"]["build"]["targets"]["wheel"]["packages"] == ["src/domain_harness"]
    assert "no:cacheprovider" in data["tool"]["pytest"]["ini_options"]["addopts"]


@pytest.mark.parametrize("oracle_records", ["doubles"], indirect=True)
def test_conftest_oracle_records_and_run_reference(oracle_records) -> None:
    assert len(oracle_records) == 10
    record = next(r for r in oracle_records if r.case == "doubles/fake-clock")

    def script(ctx, args):
        count = int(args[0])
        return [ctx.doubles["clock"].now() for _ in range(count)]

    run_reference(record, script)
