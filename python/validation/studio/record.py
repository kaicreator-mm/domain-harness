"""Record the TS baseline only. No Python SDK is loaded by this command."""

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

TS = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
HERE = Path(__file__).resolve().parent


def record(root):
    build = json.loads((root / "ts-reference-build.json").read_text())
    assert build["sha"] == TS
    entry = (root / "packages/domain-harness/dist/index.js").resolve(strict=True)
    data = {}
    for name in ("host", "jobs"):
        with tempfile.TemporaryDirectory() as d:
            proc = subprocess.run(
                ["node", str(HERE / (name + ".mjs")), str(entry)],
                cwd=d,
                env={
                    "TMPDIR": d,
                    "TEMP": d,
                    "TMP": d,
                    "PATH": __import__("os").environ["PATH"],
                },
                check=True,
                capture_output=True,
                timeout=100,
            )
            data.update(json.loads(proc.stdout))
    assert len(data) == 8
    return {
        "ts": TS,
        "index_sha256": hashlib.sha256(entry.read_bytes()).hexdigest(),
        "cases": data,
    }


if __name__ == "__main__":
    print(json.dumps(record(Path(sys.argv[1])), indent=2, sort_keys=True))
