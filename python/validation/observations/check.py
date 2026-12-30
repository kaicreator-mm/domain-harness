"""Run with -I against the installed wheel. No Python source tree required."""

import json
import sqlite3
from pathlib import Path

import domain_harness as sdk
from domain_harness.session._node import safe_detail


def probe(name, fn):
    try:
        actual = {"value": fn()}
    except (TypeError, sdk.SQLiteDatabaseError) as exc:
        actual = {"error": str(exc)}
    assert actual == expected[name], (name, actual, expected[name])


expected = json.loads(Path(__file__).with_name("reference.json").read_bytes())
assert expected["sha"] == "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
# A real sparse array is covered by the oracle-backed source test.
expression = sdk.BoundedExpressionElement()
probe("empty", lambda: expression.evaluate("", "{}"))
probe("zero", lambda: expression.evaluate('{"op":"literal","value":true}', "-0"))
probe(
    "keys",
    lambda: sdk.invalidate_evidence({}, [], [], {"maxItems": 1, "maxDependencies": 1}),
)
for label, obj in {
    "sparse": {"length": 1},
    "over": {"length": 2},
    "dense": {"length": 1, "0": "a"},
    "zeroLength": {"length": 0},
}.items():
    probe(
        label,
        lambda obj=obj: sdk.invalidate_evidence(
            obj, [], [], {"maxItems": 1, "maxDependencies": 1}
        ),
    )
probe("limits", lambda: sdk.invalidate_evidence([], [], [], None))
db = sdk.SQLiteDatabaseElement(":memory:")
probe("mixed", lambda: db.select("SELECT ?3 AS a, ? AS b, :name AS c", [], 1))


class Fault:
    def __init__(self, real):
        self.real = real
        self.fail = True

    def __getattr__(self, key):
        return getattr(self.real, key)

    def close(self):
        if self.fail:
            self.fail = False
            exc = sqlite3.OperationalError("simulated")
            exc.sqlite_errorcode = 10
            raise exc
        self.real.close()


db._conn = Fault(db._conn)
probe("close", db.close)
probe("blocked", lambda: db.select("SELECT 1", [], 1))
probe("retry", db.close)
probe("again", db.close)
assert safe_detail(1, 1) == 1
assert safe_detail([1, 2], 32) == [1, 2]
for bad, limit in [
    ([1, 2], 31),
    ([True, 1], 4),
    ({"a": 1, "b": 2}, 41),
    ({"😀" * 513: 1}, 65536),
]:
    try:
        safe_detail(bad, limit)
    except RuntimeError as exc:
        assert str(exc) == "WORKFLOW_PROJECTION_LIMIT"
    else:
        raise AssertionError("missing limit")
print("observation probes passed")
