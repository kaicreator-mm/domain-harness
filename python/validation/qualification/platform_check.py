"""Exercise the sealed SDK in fresh environments. No pytest in consumers."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SOURCE = "683efa95c36df90d4da753157153dbb5861e3b78"
WHEEL = "18bcb111ba0c0dff86e7cf597ffbeb331c6505f4cd90e9c53e02a66cba0cf8e5"
SDIST = "30386905ea283d48e854b661ebd3314d26949e4e3310fa4b5b4c98ba79349565"
WHL = "domain_harness-0.1.0-py3-none-any.whl"
SRC = "domain_harness-0.1.0.tar.gz"
EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
STEPS = ["install", "relocate", "rebuild", "restore"]
MATRIX = {
    f"{osname}-{minor}" for osname in ("Linux", "Windows") for minor in ("3.12", "3.13")
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(value, what):
    if not value:
        raise ValueError(what)


def identity(inputs):
    require(
        sha(inputs / WHL) == WHEEL and sha(inputs / SRC) == SDIST, "candidate SHA256"
    )
    return {
        "source": SOURCE,
        "wheel": WHEEL,
        "sdist": SDIST,
        "probe": sha(Path(__file__)),
    }


def exercise(inputs, root, target):
    info = identity(inputs)
    kit = root / "kit"
    kit.mkdir()
    for p in [
        *inputs.glob("*.whl"),
        inputs / SRC,
        EXAMPLES / "consumer.py",
        EXAMPLES / "runtime.lock",
        EXAMPLES / "build.lock",
    ]:
        shutil.copyfile(p, kit / p.name)
    backup = root / "backup"
    backup.mkdir()
    shutil.copyfile(kit / WHL, backup / WHL)
    data = backup / "original"
    data.write_bytes(b"pre-install host data")
    before = sha(data)
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() in {"SYSTEMROOT", "WINDIR", "LANG", "SYSTEMDRIVE", "COMSPEC"}
    }
    env.update(
        HOME=str(root),
        USERPROFILE=str(root),
        TEMP=str(root),
        TMP=str(root),
        TMPDIR=str(root),
        PATH=str(root),
    )

    def run(*args):
        proc = subprocess.run(
            list(map(str, args)),
            env=env,
            cwd=root,
            text=True,
            stdout=subprocess.PIPE,
            timeout=180,
            check=True,
        )
        return proc.stdout.strip()

    def fresh(name):
        home = root / name
        run(target, "-I", "-m", "venv", "--without-pip", home)
        return home / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    def pip(py, action, *args):
        return run(
            sys.executable,
            "-I",
            "-m",
            "pip",
            "--isolated",
            "--disable-pip-version-check",
            "--no-cache-dir",
            "--python",
            py,
            action,
            *args,
        )

    def locked(py, lock):
        pip(
            py,
            "install",
            "--no-index",
            "--only-binary=:all:",
            "--find-links",
            kit,
            "--require-hashes",
            "-r",
            kit / lock,
        )

    platform = json.loads(
        run(
            target,
            "-I",
            "-c",
            "import platform,json;print(json.dumps([platform.system(),platform.python_version(),platform.python_implementation(),platform.machine()]))",
        )
    )
    system, version, implementation, machine = platform
    key = system + "-" + version.rsplit(".", 1)[0]
    require(key in MATRIX and implementation == "CPython", "platform")
    receipts = []
    for step in STEPS:
        if step == "relocate":
            kit = Path(shutil.move(kit, root / "moved kit"))
        identity(kit)
        artifact = kit / WHL
        if step == "rebuild":
            build = fresh("builder")
            locked(build, "build.lock")
            pip(
                build,
                "wheel",
                "--no-index",
                "--no-build-isolation",
                "--no-deps",
                "--wheel-dir",
                root / "rebuilt",
                kit / SRC,
            )
            artifact = root / "rebuilt" / WHL
        if step == "restore":
            artifact = backup / WHL
        if step != "rebuild":
            require(sha(artifact) == WHEEL, "backup or relocated wheel")
        py = fresh(step)
        locked(py, "runtime.lock")
        pip(py, "install", "--no-index", "--no-deps", artifact)
        pip(py, "check")
        run(
            py,
            "-I",
            "-c",
            """import sys,shutil,importlib.metadata as md,domain_harness as sdk
from pathlib import Path
assert Path(sdk.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
assert sorted(d.metadata['Name'].lower() for d in md.distributions())==['domain-harness','pyyaml']
assert not shutil.which('node') and md.version('domain-harness')=='0.1.0'
""",
        )
        result = run(py, "-I", kit / "consumer.py")
        require(result == "DOMAIN_HARNESS_CONSUMER_OK", "consumer")
        pip(py, "uninstall", "-y", "domain-harness")
        run(
            py,
            "-I",
            "-c",
            """import importlib.metadata as md
try:
    import domain_harness
except ModuleNotFoundError as exc:
    assert exc.name=='domain_harness'
else:
    raise AssertionError('still importable')
assert all(d.metadata['Name'].lower()!='domain-harness' for d in md.distributions())
""",
        )
        require(sha(data) == before, "backup changed")
        receipts.append([step, sha(artifact), result, "UNINSTALLED"])
    return {**info, "key": key, "python": version, "arch": machine, "checks": receipts}


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        row = exercise(
            Path(sys.argv[1]).resolve(),
            Path(tmp),
            sys.argv[2] if len(sys.argv) > 2 else sys.executable,
        )
        print("V03_RESULT " + json.dumps(row, sort_keys=True))
