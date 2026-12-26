"""Comparator tests (PROTOCOL.md §5): diff kinds, exact field paths, semantics and partial manual."""
from __future__ import annotations

from dh_oracle import compare
from dh_oracle.records import Observation
from dh_oracle.tagged import HOLE, UNDEFINED, encode


def paths(diffs):
    return [d.path for d in diffs]


def test_value_diff_kinds_and_paths():
    # tag diff -> /value/t, kind=tag
    d = compare.diff_tagged(encode(1), encode("1"), "/value")
    assert [(x.path, x.kind) for x in d] == [("/value/t", "tag")]

    # num leaf unequal -> /value/v, kind=unequal
    d = compare.diff_tagged(encode(1), encode(2), "/value")
    assert [(x.path, x.kind) for x in d] == [("/value/v", "unequal")]

    # obj missing / extra keys -> key path; nested value diff -> /value/v/<key>/v/v; ~ / escaping
    e = encode({"a/b~c": 1, "gone": True})
    a = encode({"a/b~c": 2, "new": False})
    d = compare.diff_tagged(e, a, "/value")
    by_path = {x.path: x.kind for x in d}
    assert by_path == {
        "/value/v/a~1b~0c/v/v": "unequal",
        "/value/v/gone": "missing",
        "/value/v/new": "extra",
    }

    # array length n and item paths /value/v/items/<i>/v/v
    e = encode([1, 2, 3])
    a = encode([1, 9, 3, 4])
    d = compare.diff_tagged(e, a, "/value")
    assert ("/value/v/n", "unequal") in [(x.path, x.kind) for x in d]
    assert ("/value/v/items/1/v/v", "unequal") in [(x.path, x.kind) for x in d]
    assert ("/value/v/items/3", "extra") in [(x.path, x.kind) for x in d]

    # err name, message and fields/<key>/v/v
    e = {"t": "err", "v": {"name": "TypeError", "message": "A", "fields": [["code", encode("X")]]}}
    a = {"t": "err", "v": {"name": "Error", "message": "B", "fields": [["code", encode("Y")], ["k", encode(1)]]}}
    d = compare.diff_tagged(e, a, "/value")
    assert set(paths(d)) == {"/value/v/name", "/value/v/message", "/value/v/fields/code/v/v", "/value/v/fields/k"}


def test_obj_key_order_insensitive_and_duplicate_pairs():
    e = {"t": "obj", "v": [["a", encode(1)], ["b", encode(2)], ["c", encode(3)]]}
    a = {"t": "obj", "v": [["c", encode(3)], ["a", encode(1)], ["b", encode(2)]]}
    assert compare.diff_tagged(e, a, "/value") == []

    dup_e = {"t": "obj", "v": [["a", encode(1)], ["a", encode(2)]]}
    dup_a = {"t": "obj", "v": [["a", encode(1)]]}
    d = compare.diff_tagged(dup_e, dup_a, "/value")
    assert any(x.kind == "duplicate" for x in d)


def test_array_order_matters_and_hole_differs_from_undefined():
    assert compare.diff_tagged(encode([1, 2]), encode([2, 1]), "/value") != []
    # encode([HOLE]) has no items entry at index 0; encode([UNDEFINED]) has an entry at index 0.
    d = compare.diff_tagged(encode([HOLE]), encode([UNDEFINED]), "/value")
    assert d != [] and d[0].path == "/value/v/items/0" and d[0].kind == "extra"
    d2 = compare.diff_tagged(encode([UNDEFINED]), encode([HOLE]), "/value")
    assert d2 != [] and d2[0].path == "/value/v/items/0" and d2[0].kind == "missing"
    # distinct from missing object key vs undefined value
    assert compare.diff_tagged(encode({"a": UNDEFINED}), encode({}), "/value")[0].kind == "missing"


def test_effect_diffs_and_duplicate_paths():
    # duplicate on actual side -> /effects/actual/1 kind duplicate
    d = compare.diff_effects([("exit", 1)], [("exit", 1), ("exit", 1)], "/effects")
    assert [(x.path, x.kind) for x in d] == [("/effects/actual/1", "duplicate")]

    # duplicate on expected side -> /effects/expected/1 kind duplicate
    d = compare.diff_effects([("exit", 1), ("exit", 1)], [("exit", 1)], "/effects")
    assert ("/effects/expected/1", "duplicate") in [(x.path, x.kind) for x in d]

    # missing / extra / count unequal
    d = compare.diff_effects([("a", 2)], [("b", 2)], "/effects")
    assert {(x.path, x.kind) for x in d} == {("/effects/a", "missing"), ("/effects/b", "extra")}
    d = compare.diff_effects([("a", 2)], [("a", 3)], "/effects")
    assert [(x.path, x.kind) for x in d] == [("/effects/a", "unequal")]


def test_observation_diff_paths_and_prefix():
    base = dict(kind="return", value=encode("ok"), events=[(0, "enter", encode(1))],
                effects=[("e", 1)], cost={"calls": 1}, clock=[5], ids=["i1"], authz=[("s", True)])
    expected = Observation(**base)
    actual = Observation(
        kind="throw", value=encode(123),
        events=[(0, "leave", encode(2)), (1, "extra", encode(None))],
        effects=[("e", 2)], cost={"calls": 3, "extra": 0}, clock=[6, 7], ids=["i2"], authz=[("s", False), ("s2", True)],
    )
    d = compare.diff_observation(expected, actual)
    ps = set(paths(d))
    assert {
        "/kind", "/value/t", "/events/0/name", "/events/0/payload/v", "/events/1",
        "/effects/e", "/cost/calls", "/cost/extra", "/clock/0", "/clock/1", "/ids/0",
        "/authz/s", "/authz/s2",
    } <= ps
    dp = compare.diff_observation(expected, actual, "/actual")
    assert {"/actual" + p for p in ps} == set(paths(dp))
    assert compare.diff_observation(expected, Observation(**base)) == []


def test_diff_manual_only_checks_present_keys():
    expected = Observation(kind="return", value=encode({"x": 1}), events=[(0, "e", encode(1))],
                           effects=[("w", 3)], cost={"calls": 5}, clock=[1, 2], ids=["x"],
                           authz=[("s", True)])
    # partial manual only pinning kind -> other differing fields ignored
    assert compare.diff_manual({"note": "only kind", "kind": "return"}, expected) == []
    # value pinned
    assert compare.diff_manual({"note": "v", "value": encode({"x": 1})}, expected) == []
    assert compare.diff_manual({"note": "v", "value": encode({"x": 2})}, expected)[0].path == "/expected/value/v/x/v/v"
    # specific sub-parts pinned
    assert compare.diff_manual({"note": "c", "cost": {"calls": 5}}, expected) == []
    d = compare.diff_manual({"note": "c", "cost": {"calls": 4}, "authz": [["s", True]]}, expected)
    assert [(x.path, x.kind) for x in d] == [("/expected/cost/calls", "unequal")]
    assert compare.diff_manual({"note": "k", "kind": "throw"}, expected)[0].path == "/expected/kind"


def test_summarize():
    assert compare.summarize([]) == "no differences"
    d = [compare.Diff("/a", "unequal", 1, 2)] * 25
    text = compare.summarize(d)
    assert "unequal /a" in text and "+5 more" in text
