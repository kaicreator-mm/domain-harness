"""AC10. Install only the sealed G01 binaries and run in an empty host."""

import hashlib
import json
import os
import shutil
import subprocess
import venv
from pathlib import Path

import pytest

G01 = "e2b6a1d4171a4ca49e4b30f99a1eb840ee3122ed"
WHEEL = "9332518d7a36b6826f3f48f0ab29284051c213096a491a2784a25c7fd7394b28"
HERE = Path(__file__).resolve().parent
REFERENCE = HERE / "reference.json"


def canonical(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":"))


def require_wheel(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != WHEEL:
        raise ValueError("wrong G01 wheel")


def check(name, case):
    """Independent domain assertions derived from R6.md, in addition to strict trace comparison."""
    domain, sdk, effects = (case[k] for k in ("domain", "sdk", "effects"))
    if name == "R01":
        assert domain == {"drafts": ["A-B"], "authorized": False}
        assert sdk["evidence"] == "missing" and sdk["status"] == "COMPLETE"
        assert sdk["submissions"] == [
            {"accepted": True},
            {"accepted": False, "code": "ALREADY_SETTLED"},
        ]
        assert effects["executions"] == 0
    elif name == "R02":
        assert domain["revision"] == 8 and domain["seed"] == 0 and domain["hidden"]
        assert domain["plans"] == [
            hashlib.sha256(canonical(["P", 0, t]).encode()).hexdigest()
            for t in ["T1", "T1", "T2"]
        ]
        assert sdk["cas"] == [1, 0] and effects["writes"] == 1
    elif name == "R03":
        common = ["C0", "C25"]
        assert [row["eligible"] for row in domain] == [
            [],
            common,
            common,
            common,
            common + ["C50"],
        ]
        assert [min(row["ab"], row["ba"]) for row in domain] == [
            799,
            800,
            1599,
            1600,
            1600,
        ]
        assert [r["degraded"] for r in domain] == [False, False, False, True, False]
        assert (
            sdk == [["resolved", "resolved", "COMPLETE"]] * 5
            and effects["training"] == 0
        )
    elif name == "R04":
        assert [r["case"] for r in domain] == [
            "success",
            "policy-skip",
            "wait",
            "cancel",
            "failure",
            "resource",
            "no-reason",
        ]
        assert [r["case"] for r in domain if r["C_select"]] == [
            "success",
            "policy-skip",
        ]
        assert [r["case"] for r in domain if r["E1"]] == ["success"]
        assert sdk == ["COMPLETE"] * 7
        receipts = effects["skipReceipts"]
        assert [r["stage"] for r in receipts] == ["D1", "D2"]
        assert (
            all(r["reason"] == "retain-J" for r in receipts)
            and len({r["receipt"] for r in receipts}) == 2
        )
    elif name == "R05":
        assert [r["status"] for r in domain] == ["COMPLETE", "UNKNOWN"]
        assert [r["receipt"] for r in domain] == ["receipt:k1", None]
        assert all(r["attempts"] == 2 and r["priorVisible"] for r in domain)
        assert [r["published"] for r in sdk] == [True, False]
        assert all(
            r["sameRun"] and r["initial"] == "UNKNOWN" and r["retry"] == "CREATED"
            for r in sdk
        )
        assert [r["observation"] for r in sdk] == ["committed", "PROVIDER_UNKNOWN"]
        assert [(r["dispatches"], r["reads"]) for r in effects] == [(1, 3), (1, 2)]
    elif name == "R06":
        assert domain == ["WARM_START", "EXACT_RESUME"]
        assert (
            sdk
            == [
                {
                    "readOnly": True,
                    "due": 1,
                    "consumedOnce": True,
                    "race": ["REVISION_CONFLICT", "SUCCEEDED"],
                }
            ]
            * 2
        )
        assert effects == [{"resumed": 1, "verified": 1}] * 2
    elif name == "R07":
        assert [r["case"] for r in domain if r["eligible"]] == ["valid"]
        assert [r["phase"] for r in sdk] == [
            "SUCCEEDED",
            "TIMED_OUT",
            "REJECTED",
            "REJECTED",
            "CANCELLED",
        ]
        assert sdk[3]["decision"] == ["UNKNOWN"]
        assert effects == {
            "inferences": ["valid", "invalid", "late"],
            "dispatch": ["valid"],
        }
    elif name == "R08":
        assert [r["comparable"] for r in domain] == [False, False, True, True, True]
        assert [r["choice"] for r in domain] == ["J"] * 4 + ["candidate"]
        assert sdk["projections"] == ["accepted", "SCOPE_DENIED"]
        assert effects == {
            "facts": ["missing", "denominator", "flat", "negative", "positive"],
            "suggestions": ["positive"],
            "automatic": 0,
        }
    else:
        raise AssertionError(name)


@pytest.fixture(scope="session")
def traces(tmp_path_factory):
    app = tmp_path_factory.mktemp("studio")
    wheel = Path(os.environ["DH_WHEEL"]).absolute()
    require_wheel(wheel)
    deps = Path(os.environ["DH_WHEELHOUSE"]).absolute()
    venv.create(app / "env", with_pip=True)
    py = app / "env" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    env = {
        key: os.environ[key]
        for key in ("SystemRoot", "WINDIR", "LANG")
        if key in os.environ
    }
    env.update(
        PATH=str(py.parent), HOME=str(app), TMPDIR=str(app), TEMP=str(app), TMP=str(app)
    )

    def run(*args):
        return subprocess.run(
            [str(py), "-I", "-B", *map(str, args)],
            cwd=app,
            env=env,
            capture_output=True,
            text=True,
            check=True,
            timeout=120,
        ).stdout

    run(
        "-m",
        "pip",
        "--isolated",
        "install",
        "--no-index",
        "--find-links",
        deps,
        "--require-hashes",
        "-r",
        HERE.parents[1] / "examples/runtime.lock",
    )
    run("-m", "pip", "--isolated", "install", "--no-index", "--no-deps", wheel)
    run("-c", "import domain_harness as d,sys;assert d.__file__.startswith(sys.prefix)")
    expected = json.loads(REFERENCE.read_bytes())
    assert expected["ts"] == "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
    data = {}
    for name in ("host.py", "jobs.py"):
        shutil.copyfile(HERE / name, app / name)
        batch = json.loads(run(name))
        assert not set(data) & batch.keys()
        data.update(batch)
    assert set(data) == set(expected["cases"]) == {f"R{i:02d}" for i in range(1, 9)}
    if out := os.environ.get("DH_STUDIO_REPORT"):
        Path(out).write_text(
            canonical(
                {"source": G01, "wheel": WHEEL, "expected": expected, "actual": data}
            ),
            encoding="utf8",
        )
    return expected["cases"], data


@pytest.mark.parametrize("name", [f"R{i:02d}" for i in range(1, 9)])
def test_r6(name, traces):
    expected, actual = traces
    check(name, expected[name])
    check(name, actual[name])
    assert canonical(expected[name]) == canonical(actual[name])


def test_bad_wheel(tmp_path):
    p = tmp_path / "wrong.whl"
    p.write_bytes(b"wrong")
    with pytest.raises(ValueError):
        require_wheel(p)
