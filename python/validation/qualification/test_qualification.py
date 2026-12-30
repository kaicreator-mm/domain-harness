"""V03. Verify retained proof and exercise a new consumer on this host."""

import gzip
import hashlib
import json
import os
import re
import sys
from pathlib import Path

import pytest

from .platform_check import (
    MATRIX,
    SOURCE,
    STEPS,
    WHEEL,
    WHL,
    exercise,
    identity,
    require,
    sha,
)

V01 = "0f933ae1fcee785be2e248efe2e1bfe3d55708cf"
V02 = "0f933ae1fcee785be2e248efe2e1bfe3d55708cf"
# Pinned accepted output, not regenerated from a candidate under test.
PARITY = "42f78210beae00ec759df14baa0f8c0c8a57de0f6a9e62430e65f0307fb7e788"
STUDIO = "f3a1070f14d19a28178dbd12bc971d5cf2c634b425589c168910a7ce2746280e"


def reports(kit):
    root = kit / "parity"
    manifest = root / "manifest.json"
    studio = kit / "studio.json"
    require(sha(manifest) == PARITY and sha(studio) == STUDIO, "verification reports")
    m = json.loads(manifest.read_bytes())
    s = json.loads(studio.read_bytes())
    for item in (m, s):
        require(
            item["source"] == SOURCE and item["wheel"] == WHEEL, "source and binary"
        )
    for name, digest in m["files"].items():
        require(sha(root / name) == digest, name)
    b = json.loads((root / "behavior.json").read_bytes())
    require(
        b["observed"] == b["records"] == 6268
        and not any(b[k] for k in ("missing", "failures", "untested")),
        "coverage",
    )
    with gzip.open(root / "observations.jsonl.gz") as stream:
        require(
            hashlib.file_digest(stream, "sha256").hexdigest()
            == "efdc01c34f1a6e91085ed53d90ae0f7e5358e7277837726fd753f4496103fad3",
            "trace",
        )
    types = json.loads((root / "types.json").read_bytes())
    require(
        len(types) == 157
        and all(
            t[k]["pass"] is True
            for t in types.values()
            for k in ("positive", "negative")
        ),
        "types",
    )
    require(
        s["expected"]["ts"] == b["ts"]
        and len(s["actual"]) == 8
        and s["expected"]["cases"] == s["actual"],
        "studio",
    )
    return {"V01": V01, "V02": V02, "parity": PARITY, "studio": STUDIO}


def approved(rows):
    actual = {r["key"]: r for r in rows}
    require(
        hashlib.sha256(json.dumps(actual, sort_keys=True).encode()).hexdigest()
        == "14162b646e9f7e691428c29dfc0a7f7955cde73032b96ad146b63e0745fd9b39",
        "platform proof changed",
    )


def gate(rows, pins):
    require(len(rows) == 4 and {r["key"] for r in rows} == MATRIX, "incomplete matrix")
    for row in rows:
        require(all(row[k] == v for k, v in pins.items()), "candidate")
        minor = row["key"].split("-")[1]
        require(
            re.fullmatch(re.escape(minor) + r"\.\d+", row["python"]) and row["arch"],
            "runtime",
        )
        require(len(row["checks"]) == len(STEPS), "incomplete steps")
        for step, (label, digest, output, state) in zip(
            STEPS, row["checks"], strict=True
        ):
            require(
                label == step
                and output == "DOMAIN_HARNESS_CONSUMER_OK"
                and state == "UNINSTALLED",
                "step",
            )
            require(
                re.fullmatch("[0-9a-f]{64}", digest)
                and (step == "rebuild" or digest == WHEEL),
                "installed wheel",
            )


@pytest.fixture(scope="module")
def kit():
    return Path(os.environ["DH_QUALIFICATION_KIT"]).resolve()


def test_matrix(kit, tmp_path):
    pins = identity(kit)
    verified = reports(kit)
    rows = [
        json.loads((kit / (name + ".json")).read_bytes()) for name in sorted(MATRIX)
    ]
    gate(rows, pins)
    approved(rows)
    active = exercise(kit, tmp_path, sys.executable)
    gate([active if x["key"] == active["key"] else x for x in rows], pins)
    print(
        json.dumps(
            {**pins, **verified, "platforms": sorted(MATRIX), "retested": active["key"]}
        )
    )


def test_wrong_binary(tmp_path):
    (tmp_path / WHL).write_bytes(b"changed")
    with pytest.raises(ValueError):
        identity(tmp_path)


def test_missing_reports(tmp_path):
    with pytest.raises(FileNotFoundError):
        reports(tmp_path)


@pytest.mark.parametrize(
    "change", ["skip", "duplicate", "wrong-wheel", "missing-step", "failed-uninstall"]
)
def test_incomplete(kit, change):
    rows = [
        json.loads((kit / (name + ".json")).read_bytes()) for name in sorted(MATRIX)
    ]
    if change == "skip":
        rows.pop()
    elif change == "duplicate":
        rows[1] = rows[0]
    elif change == "wrong-wheel":
        rows[0]["wheel"] = "f" * 64
    elif change == "missing-step":
        rows[1]["checks"].pop()
    else:
        rows[3]["checks"][2][-1] = "SKIPPED"
    with pytest.raises(ValueError):
        gate(rows, identity(kit))


def test_changed_platform_receipt(kit):
    rows = [
        json.loads((kit / (name + ".json")).read_bytes()) for name in sorted(MATRIX)
    ]
    rows[0]["checks"][2][1] = "0" * 64
    with pytest.raises(ValueError):
        approved(rows)
