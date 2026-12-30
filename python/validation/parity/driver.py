"""Run frozen TS record drivers in an isolated installed consumer."""

import csv
import gzip
import inspect
import json
import platform
import re
import sys
import tempfile
from pathlib import Path

import pytest

base, installed, report = map(Path, sys.argv[1:4])
ts = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
site = str(installed.resolve())
sys.path[:0] = [
    site,
    str(base / "python"),
    str(base / "python/validation/oracle"),
    str(base / "python/validation"),
]
import dh_oracle
import domain_harness as sdk
from dh_oracle import compare

assert sys.flags.optimize == 0
assert Path(sdk.__file__).resolve().is_relative_to(installed)
assert not (base / "python/src").exists()
refs = {}
seen = set()
failures = []
for path in [
    *base.glob("python/tests/*/reference/ts-record-a.jsonl"),
    base / "python/validation/oracle/reference/ts-record-a.jsonl",
    base / "python/tests/durable/oracle/reference.jsonl",
]:
    if path.name.startswith("ts-"):
        assert path.read_bytes() == path.with_name("ts-record-b.jsonl").read_bytes()
    for line in path.read_bytes().splitlines():
        data = json.loads(line)
        assert data["ts_sha"] == ts
        key = (data["case"], data["digest"])
        assert key not in refs
        refs[key] = (path.parents[1].name, data)

with (base / "docs/implementation/python/0.1.0/API.tsv").open(
    encoding="utf8"
) as stream:
    mapping = list(csv.DictReader(stream, delimiter="\t"))
codes = {}
hits = set()
for row in mapping:
    if row["kind"] == "type":
        continue
    name = row["python"]
    obj = getattr(sdk, name)
    if inspect.isfunction(obj):
        codes[obj.__code__] = name
    elif name != "SQLiteDatabaseError":
        for alias in row["members"].split(","):
            member = (
                "aclose"
                if alias == "[Symbol.asyncDispose]"
                else re.sub(
                    r"(?<!^)(?=[A-Z])", "_", alias.removeprefix("static ")
                ).lower()
            )
            fn = getattr(obj, member)
            if isinstance(fn, property):
                fn = fn.fget
            codes[fn.__code__] = name + "." + member
    else:
        codes[obj.__init__.__code__] = name
monitor = sys.monitoring
monitor.use_tool_id(4, "public calls")


def enter(code, offset):
    hits.add(codes[code])
    return monitor.DISABLE


monitor.register_callback(4, monitor.events.PY_START, enter)
for code in codes:
    monitor.set_local_events(4, code, monitor.events.PY_START)
original = compare.diff_observation
current = None


def observe(expected, actual, path=""):
    delta = original(expected, actual, path)
    if current is not None and expected == current.expected:
        key = (current.case, current.digest)
        source, data = refs[key]
        if data["expected"] != expected.to_wire():
            raise AssertionError("reference changed " + current.case)
        if delta:
            failures.append(current.case)
        seen.add(key)
        output.write(
            json.dumps(
                {
                    "reference": source,
                    "digest": current.digest,
                    "case": current.case,
                    "input": data["input"],
                    "expected": data["expected"],
                    "actual": actual.to_wire(),
                    "diff": compare.summarize(delta),
                },
                separators=(",", ":"),
            )
            + "\n"
        )
    return delta


compare.diff_observation = dh_oracle.diff_observation = observe


class Gate:
    def pytest_collection_modifyitems(self, items):
        selected = []
        for item in items:
            if item.path.name == "test_js_probes_reference.py":
                self.probes = item.module
            if item.name == "test_ts_durable_differential":
                self.durable = item.module
            record = getattr(getattr(item, "callspec", None), "params", {}).get(
                "record"
            )
            if (
                record is not None
                and hasattr(record, "expected")
                or item.path.parent.name == "durable"
            ):
                selected.append(item)
        items[:] = selected

    def pytest_runtest_setup(self, item):
        global current
        current = getattr(getattr(item, "callspec", None), "params", {}).get("record")
        if item.name == "test_ts_durable_differential":
            # Non-parameterized approval case is loaded by its own driver.
            current = self.durable.reference()

    def pytest_runtest_logreport(self, report):
        if report.skipped or report.failed:
            failures.append(report.nodeid)

    def pytest_runtest_teardown(self, item):
        global current
        current = None


def main():
    global output
    with gzip.open(report / "observations.jsonl.gz", "wt", encoding="utf8") as output:
        return replay()


def replay():
    paths = sorted(
        p
        for p in base.glob("python/tests/*/test*reference*.py")
        if "integrity" not in p.name
    )
    paths += [
        base / "python/tests/base/test_number_to_string_thresholds.py",
        base / "python/tests/durable",
    ]
    gate = Gate()
    rc = pytest.main(
        ["-q", "--tb=short", "-p", "no:cacheprovider", *map(str, paths)],
        plugins=[gate],
    )
    from calibration import run

    def submit(record, result):
        global current
        current = record
        observe(record.expected, result, "/actual")
        current = None

    run(
        base / "python/validation/oracle/reference/ts-record-a.jsonl",
        submit,
        gate.probes,
    )

    options, ok = gate.durable.options, gate.durable.ok

    with tempfile.TemporaryDirectory() as tmp:
        opts = options(Path(tmp) / "oracle.db")
        store = ok(sdk.ClientWorkflowStoreElement.open(opts, "create-new"))
        try:
            actual = [store.inspect_limits()]
            opts["policy"].denied.add("read")
            actual.append(store.inspect_limits())
        finally:
            store.close()
        expected = json.loads(Path(__file__).with_name("limits.json").read_text())
        (report / "limits.json").write_text(
            json.dumps({"expected": expected, "actual": actual})
        )
        assert json.dumps(actual, sort_keys=True) == json.dumps(
            expected, sort_keys=True
        )
    # Abstract dispatch is exercised by the concrete TS-backed workflow driver.
    assert inspect.isabstract(sdk.WorkflowElement)
    assert issubclass(sdk.XStateWorkflowElement, sdk.WorkflowElement)
    assert "XStateWorkflowElement.run" in hits
    hits.add("WorkflowElement.run")
    missing = {}
    for key in sorted(refs.keys() - seen):
        source, _data = refs[key]
        missing.setdefault(source, []).append(key[0])
    details = {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "ts": ts,
        "records": len(refs),
        "observed": len(seen),
        "failures": failures,
        "missing": missing,
        "hits": sorted(hits),
        "untested": sorted(set(codes.values()) - hits),
    }
    (report / "behavior.json").write_text(json.dumps(details, indent=2))
    print(len(seen), {k: len(v) for k, v in missing.items()}, details["untested"])
    return rc or int(bool(failures or missing or details["untested"]))


if __name__ == "__main__":
    sys.exit(main())
