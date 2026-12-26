"""A02 packaging skeleton and test-driving convention smoke tests."""
from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

import domain_harness
import domain_harness.base
from conftest import PYTHON_DIR, run_reference

PYPROJECT_PATH = PYTHON_DIR / "pyproject.toml"


def test_root_version_and_minimal_surface() -> None:
    assert domain_harness.__version__ == "0.1.0"
    public = [name for name in dir(domain_harness) if not name.startswith("_")]
    # Importing the internal submodule binds attribute ``base`` on the package; no capability is exported.
    assert set(public) <= {"base"}
    for capability in ("parse_json", "parseJson", "snapshot_json", "snapshotJson", "UNDEFINED", "ModelElement"):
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
    assert project["dependencies"] == []
    assert project["optional-dependencies"]["dev"] == ["pytest>=8", "build>=1.2", "hatchling>=1.27"]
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
