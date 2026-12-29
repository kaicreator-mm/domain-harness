"""AC09. Drive the immutable test corpus with a clean binary install."""

import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
G01 = "e2b6a1d4171a4ca49e4b30f99a1eb840ee3122ed"
WHEEL = "9332518d7a36b6826f3f48f0ab29284051c213096a491a2784a25c7fd7394b28"
API = Path("docs/implementation/python/0.1.0/API.tsv")


def fingerprint(root):
    digest = hashlib.sha256()
    for path in sorted(p.relative_to(root) for p in root.rglob("*") if p.is_file()):
        digest.update(
            path.as_posix().encode()
            + b"\0"
            + hashlib.sha256((root / path).read_bytes()).digest()
        )
    return digest.hexdigest()


def test_installed(tmp_path):
    wheel = Path(os.environ["DH_WHEEL"]).resolve()
    deps = Path(os.environ["DH_WHEELHOUSE"]).resolve()
    assert hashlib.sha256(wheel.read_bytes()).hexdigest() == WHEEL
    base = tmp_path / "data"
    for rel in ["python/tests", "python/validation/oracle"]:
        shutil.copytree(
            ROOT / rel,
            base / rel,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"),
        )
    (base / API).parent.mkdir(parents=True)
    for rel in [API, "python/pyproject.toml"]:
        shutil.copyfile(ROOT / rel, base / rel)
    assert (
        fingerprint(base)
        == "0378f8e83e8be85a3cd48b4c1a430c442e7293a757e332a7e918e75939c9b6cf"
    )
    report = Path(os.environ.get("DH_PARITY_REPORT", tmp_path / "reports")).resolve()
    report.mkdir(exist_ok=False)
    venv.create(tmp_path / "env", with_pip=True)
    py = tmp_path / "env" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    def run(*cmd):
        subprocess.run(
            list(map(str, cmd)),
            cwd=tmp_path,
            env={
                k: v
                for k, v in os.environ.items()
                if k
                not in ("PYTHONPATH", "PYTHONHOME", "PYTEST_ADDOPTS", "PYTEST_PLUGINS")
            }
            | {"PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"},
            check=True,
            timeout=2400,
        )

    pip = [py, "-I", "-m", "pip", "--isolated", "install", "--no-index", "--no-deps"]
    run(
        *pip,
        "--require-hashes",
        "--find-links",
        deps,
        "-r",
        ROOT / "python/examples/runtime.lock",
    )
    run(*pip, wheel)
    site = subprocess.check_output(
        [py, "-I", "-c", "import sysconfig;print(sysconfig.get_path('purelib'))"],
        text=True,
    ).strip()
    run(
        sys.executable,
        "-PB",
        HERE / "type_probe.py",
        py,
        base / API,
        report / "types.json",
    )
    run(sys.executable, "-PB", HERE / "replay.py", base, site, report)
    behavior = json.loads((report / "behavior.json").read_bytes())
    assert behavior["records"] == behavior["observed"] == 6268
    assert not any(behavior[k] for k in ("missing", "untested", "failures"))
    with gzip.open(report / "observations.jsonl.gz") as stream:
        assert len({(r["case"], r["digest"]) for r in map(json.loads, stream)}) == 6268
    receipt = {
        "source": G01,
        "wheel": WHEEL,
        "files": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in report.iterdir()
        },
    }
    (report / "manifest.json").write_text(json.dumps(receipt, indent=2))


@pytest.mark.parametrize("field", ["value", "cost", "events", "authz", "effects"])
def test_mutation(field, monkeypatch):
    from dataclasses import replace

    monkeypatch.syspath_prepend(str(ROOT / "python/validation/oracle"))
    from dh_oracle import diff_observation, encode
    from dh_oracle.records import Observation

    expected = Observation(
        "return",
        encode({"status": "COMPLETE"}),
        events=[(0, "start", encode(0)), (1, "end", encode(1))],
        effects=[("write", 1)],
        cost={"calls": 1},
        authz=[("read", True)],
    )
    changes = {
        "value": encode({"status": "FAILED"}),
        "cost": {"calls": 2},
        "events": expected.events[::-1],
        "authz": [("admin", True)],
        "effects": [("write", 2)],
    }
    assert diff_observation(expected, replace(expected, **{field: changes[field]}))
