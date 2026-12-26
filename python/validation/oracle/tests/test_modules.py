"""Tests for Step 3 modules: doubles, observe, specials, manifest and CLI entry points."""
from __future__ import annotations

import asyncio
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from dh_oracle import manifest, observe as obs_mod, records, specials, tagged
from dh_oracle.doubles import Context
from dh_oracle.records import Observation
from dh_oracle.tagged import ProtocolError, encode

from oracle_helpers import ORACLE_DIR, REFERENCE_DIR, compact_line, make_record_dict, redigest


# ------------------------------------------------------------------ doubles

DOUBLE_SPECS = {
    "clk": {"name": "fake-clock", "ticks": [100, 200]},
    "ids": {"name": "fake-ids", "sequence": ["id-1", "id-2"]},
    "log": {"name": "recording-log"},
    "eff": {"name": "effect-counter"},
    "cost": {"name": "cost-meter"},
    "auth": {"name": "authz-table", "grants": [["scope:read", True], ["scope:write", False]], "default": False},
    "fault": {"name": "fault-at", "step": 3, "message": "injected fault"},
}


def test_fake_clock_and_ids_repeat_last_tick():
    ctx = Context({"clk": {"name": "fake-clock", "ticks": [10, 20]},
                   "ids": {"name": "fake-ids", "sequence": ["a"]}})
    d = ctx.doubles
    assert [d["clk"].now() for _ in range(4)] == [10, 20, 20, 20]
    assert ctx.clock == [10, 20, 20, 20]
    assert [d["ids"].next() for _ in range(3)] == ["a", "a", "a"]
    assert ctx.ids == ["a", "a", "a"]


def test_doubles_trace_and_fault_event_before_throw():
    ctx = Context(DOUBLE_SPECS)
    d = ctx.doubles
    d["log"].log("enter", {"step": 1})
    d["eff"].effect("http")  # repeated effect accumulates count
    d["eff"].effect("http")
    d["cost"].charge("units", 3)
    d["cost"].charge("calls")  # default n=1
    assert d["auth"].check("scope:read") is True
    assert d["auth"].check("scope:write") is False
    assert d["auth"].check("scope:unknown") is False  # default False
    assert d["fault"].fault(2) is None  # non-matching step: no event, no throw
    with pytest.raises(Exception) as exc_info:
        d["fault"].fault(3)
    assert str(exc_info.value) == "injected fault"
    assert encode(exc_info.value) == {"t": "err", "v": {"name": "Error", "message": "injected fault", "fields": []}}

    assert ctx.events == [
        (0, "enter", encode({"step": 1})),
        (1, "fault", encode(3)),
    ]
    snap = ctx.snapshot()
    assert snap == {
        "events": [[0, "enter", encode({"step": 1})], [1, "fault", encode(3)]],
        "effects": [["http", 2]],
        "cost": {"units": 3, "calls": 1},
        "clock": [],
        "ids": [],
        "authz": [["scope:read", True], ["scope:unknown", False], ["scope:write", False]],
    }


def test_unregistered_double_rejected():
    with pytest.raises(ProtocolError) as exc_info:
        Context({"bad": {"name": "shell-exec"}})
    assert exc_info.value.code == "UNREGISTERED_DOUBLE"


# ------------------------------------------------------------------ observe


def test_observe_sync_return_and_trace_matches_expected_wire():
    ctx = Context(DOUBLE_SPECS)

    def run(c):
        c.doubles["clk"].now()
        c.doubles["ids"].next()
        c.doubles["log"].log("enter", "x")
        c.doubles["eff"].effect("write")
        c.doubles["cost"].charge("units", 2)
        return [1, -0.0]

    obs = obs_mod.observe(run, ctx)
    expected = Observation(
        kind="return",
        value=encode([1, -0.0]),
        events=[(0, "enter", encode("x"))],
        effects=[("write", 1)],
        cost={"units": 2},
        clock=[100],
        ids=["id-1"],
        authz=[],
    )
    assert obs.to_wire() == expected.to_wire()


def test_observe_sync_awaitable_and_aobserve():
    async def coro_run(c):
        c.doubles["ids"].next()
        return "done"

    obs = obs_mod.observe(coro_run, Context(DOUBLE_SPECS))
    assert obs.kind == "return" and obs.value == encode("done") and obs.ids == ["id-1"]

    async def coro_throw(c):
        raise TypeError("async-boom")

    obs2 = obs_mod.observe(coro_throw, Context())
    assert obs2.kind == "throw" and obs2.value["v"]["name"] == "TypeError" and obs2.value["v"]["message"] == "async-boom"

    async def main():
        c = Context(DOUBLE_SPECS)
        o1 = await obs_mod.aobserve(coro_run, c)
        o2 = await obs_mod.aobserve(coro_throw, Context())
        return o1, o2

    o1, o2 = asyncio.run(main())
    assert o1.kind == "return" and o1.value == encode("done")
    assert o2.kind == "throw" and o2.value["v"]["message"] == "async-boom"


@pytest.mark.parametrize("exc_type", [KeyboardInterrupt, SystemExit])
def test_observe_does_not_catch_keyboard_interrupt_or_system_exit(exc_type):
    def bad(c):
        raise exc_type("stop")

    with pytest.raises(exc_type):
        obs_mod.observe(bad, Context())
    with pytest.raises(exc_type):
        asyncio.run(obs_mod.aobserve(bad, Context()))


def test_observe_protocol_error_on_encode_not_recorded_as_throw():
    with pytest.raises(ProtocolError) as e1:
        obs_mod.observe(lambda c: lambda: 1, Context())  # returned function is unrepresentable
    assert e1.value.code == "UNSUPPORTED_VALUE"

    def throw_with_bad_field(c):
        exc = ValueError("v")
        exc.bad = lambda: 1
        raise exc

    with pytest.raises(ProtocolError) as e2:
        obs_mod.observe(throw_with_bad_field, Context())
    assert e2.value.code == "UNSUPPORTED_VALUE"


def test_compare_case_end_to_end_identical_and_diff():
    ctx = Context(DOUBLE_SPECS)
    obs = obs_mod.observe(lambda c: c.doubles["eff"].effect("x") or 42, ctx)
    rec = records.parse_record(compact_line(make_record_dict(
        "t/obs", expected=obs.to_wire(), manual=None)), 1)
    rec = replace(rec, expected=obs)
    assert obs_mod.compare_case(rec, obs) == []
    ctx2 = Context(DOUBLE_SPECS)
    obs2 = obs_mod.observe(lambda c: 43, ctx2)  # no effect('x') and different return value
    diffs = obs_mod.compare_case(rec, obs2)
    assert diffs and all(d.path.startswith("/actual") for d in diffs)
    assert {"/actual/value/v", "/actual/effects/x"} <= {d.path for d in diffs}


def test_compare_record_files_distinguishes_env_only_replay(reference_dir, tmp_path):
    import json as _json
    from dh_oracle import manifest as _m
    src = reference_dir / "ts-record-a.jsonl"
    assert _m.compare_record_files(src, reference_dir / "ts-record-b.jsonl") == {"equal": True, "env_only": False, "diff_cases": []}
    replay = tmp_path / "replay.jsonl"
    out = []
    for line in src.read_text(encoding="ascii").splitlines():
        node = _json.loads(line)
        node["env"] = {"node": "v22.23.3", "platform": "linux", "arch": "x64"}
        out.append(_json.dumps(node, ensure_ascii=True, separators=(",", ":")))
    replay.write_text("\n".join(out) + "\n", encoding="ascii", newline="\n")
    assert _m.compare_record_files(src, replay) == {"equal": False, "env_only": True, "diff_cases": []}
    lines = out
    first = _json.loads(lines[0])
    first["expected"]["value"]["v"] = "tampered"
    lines[0] = _json.dumps(first, ensure_ascii=True, separators=(",", ":"))
    replay.write_text("\n".join(lines) + "\n", encoding="ascii", newline="\n")
    result = _m.compare_record_files(src, replay)
    assert result["equal"] is False and result["env_only"] is False and result["diff_cases"] == [_json.loads(lines[0])["case"]]


# ------------------------------------------------------------------ specials


def test_specials_keys_match_ts_scenarios_and_have_docstrings():
    text = (ORACLE_DIR / "ts" / "scenarios.mjs").read_text(encoding="utf-8")
    start = text.index("export const SPECIALS = {")
    end = text.index("\n};", start)
    js_keys = re.findall(r"^\s*'([a-z-]+)':", text[start:end], flags=re.M)
    assert len(js_keys) == 16 and len(set(js_keys)) == 16
    assert set(specials.SPECIALS) == set(js_keys)
    for key in js_keys:
        factory = specials.SPECIALS[key]
        doc = factory.__doc__
        assert doc and "\n" not in doc.strip(), f"{key} must have a one-line docstring"
        assert "等价" in doc and "不等价" in doc
    with pytest.raises(ProtocolError):
        specials.build("no-such-special")


def test_specials_behaviors():
    assert specials.build("function")() is True
    p = specials.build("promise")
    assert inspect.isawaitable(p) and asyncio.run(p) is True
    assert encode(specials.build("date")) == {"t": "date", "v": "0"}
    with pytest.raises(ProtocolError):
        encode(specials.build("map"))
    with pytest.raises(ProtocolError):
        encode(specials.build("set"))
    assert specials.build("set") == {1, 2}
    assert specials.build("class-instance").a == 1
    for name in ("class-instance", "boxed-number", "regexp", "proxy", "getter-object"):
        with pytest.raises(ProtocolError):
            encode(specials.build(name))

    c1 = specials.build("cyclic-object")
    assert c1["self"] is c1
    with pytest.raises(ProtocolError) as cyc_exc:
        encode(c1)
    assert cyc_exc.value.code == "DEPTH_EXCEEDED"
    assert specials.build("cyclic-object") is not c1  # fresh cycle each call

    with pytest.raises(Exception) as g_exc:
        _ = specials.build("getter-object").op
    assert str(g_exc.value) == "getter" and encode(g_exc.value)["v"]["name"] == "Error"

    proxy = specials.build("proxy")
    assert specials.is_proxy(proxy) and not specials.is_proxy({})
    with pytest.raises(Exception) as p_exc:
        _ = proxy.foo
    assert str(p_exc.value) == "get"

    frozen = specials.build("frozen-object")
    assert tagged.decode(encode(frozen)) == {"a": 1.0}
    with pytest.raises(TypeError):
        frozen["a"] = 2

    assert specials.build("non-enumerable") == {"a": 1}

    s1, s2 = specials.build("symbol-key"), specials.build("symbol-key")
    sk1 = [k for k in s1 if not isinstance(k, str)]
    sk2 = [k for k in s2 if not isinstance(k, str)]
    assert len(sk1) == 1 and s1["a"] == 2 and s1[sk1[0]] == 1 and sk1[0] != sk2[0]

    assert tagged.decode(encode(specials.build("arguments-object"))) == {"0": 1.0, "1": 2.0}


# ------------------------------------------------------------------ manifest & CLI


@pytest.fixture
def tmp_reference(tmp_path):
    dst = tmp_path / "ref"
    dst.mkdir()
    for name in ("inventory.json", "ts-record-a.jsonl", "ts-record-b.jsonl", "manifest.json"):
        shutil.copy2(REFERENCE_DIR / name, dst / name)
    return dst


def test_verify_manifest_and_cli_entrypoints(tmp_reference):
    assert manifest.verify_manifest(tmp_reference)["equal"] is True

    env = dict(os.environ, PYTHONPATH=str(ORACLE_DIR), PYTHONDONTWRITEBYTECODE="1")
    wl_path = ORACLE_DIR / "scenarios" / "doubles.json"
    for module_name in ("dh_oracle.manifest", "dh_oracle"):
        before = (tmp_reference / "manifest.json").read_bytes()
        proc = subprocess.run(
            [sys.executable, "-B", "-m", module_name, "--reference", str(tmp_reference),
             "--whitelist", str(wl_path)],
            cwd=str(tmp_reference.parent), env=env, capture_output=True, text=True, timeout=60,
        )
        assert proc.returncode == 0, proc.stderr
        after = (tmp_reference / "manifest.json").read_bytes()
        assert after == before, "CLI on unchanged reference must produce byte-identical manifest"
        parsed_out = json.loads(proc.stdout.strip())
        assert parsed_out["equal"] is True and parsed_out["manual_mismatch"] == 0


def test_manifest_rejects_sha_tamper(tmp_reference):
    p = tmp_reference / "ts-record-a.jsonl"
    p.write_bytes(p.read_bytes() + b" ")
    for fn in (manifest.verify_manifest, manifest.recompute_manifest, manifest.update_manifest):
        with pytest.raises(ProtocolError) as exc_info:
            fn(tmp_reference)
        assert exc_info.value.code == "RECORD_SHA_MISMATCH"


def test_manifest_equal_false_when_a_and_b_differ_in_bytes(tmp_reference):
    raw_a = (tmp_reference / "ts-record-a.jsonl").read_bytes()
    raw_b = raw_a.replace(b'{"protocol"', b'{ "protocol"', 1)
    assert raw_b != raw_a
    (tmp_reference / "ts-record-b.jsonl").write_bytes(raw_b)
    m = tagged.loads_strict((tmp_reference / "manifest.json").read_text(encoding="utf-8"))
    m["records"]["b"]["sha256"] = tagged.sha256_hex(raw_b)
    (tmp_reference / "manifest.json").write_text(json.dumps(m, indent=2) + "\n", encoding="utf-8")

    updated = manifest.update_manifest(tmp_reference)
    assert updated["equal"] is False and updated["manual_mismatch"] == []
    assert manifest.verify_manifest(tmp_reference)["equal"] is False

    # verify_manifest also rejects a forged equal:true that disagrees with bytes on disk
    m2 = tagged.loads_strict((tmp_reference / "manifest.json").read_text(encoding="utf-8"))
    m2["equal"] = True
    (tmp_reference / "manifest.json").write_text(json.dumps(m2, indent=2) + "\n", encoding="utf-8")
    with pytest.raises(ProtocolError) as exc_info:
        manifest.verify_manifest(tmp_reference)
    assert exc_info.value.code == "MANIFEST_SUMMARY_MISMATCH"


def test_manifest_recomputes_manual_mismatch_and_rejects_forged_empty_summary(tmp_reference):
    # Inject a wrong manual expectation into BOTH a and b (recomputing record digest and file sha).
    wl = records.load_doubles_whitelist(ORACLE_DIR / "scenarios" / "doubles.json")
    raw_lines = (tmp_reference / "ts-record-a.jsonl").read_bytes().decode("ascii").split("\n")[:-1]
    changed_case = None
    out_lines = []
    for line in raw_lines:
        node = tagged.loads_strict(line)
        if node["manual"] is not None and changed_case is None:
            node["manual"]["kind"] = "throw" if node["manual"].get("kind") != "throw" else "return"
            node["digest"] = redigest(node)
            changed_case = node["case"]
        out_lines.append(compact_line(node))
    new_text = "\n".join(out_lines) + "\n"
    for label in ("a", "b"):
        (tmp_reference / f"ts-record-{label}.jsonl").write_text(new_text, encoding="ascii", newline="\n")

    m = tagged.loads_strict((tmp_reference / "manifest.json").read_text(encoding="utf-8"))
    for label in ("a", "b"):
        m["records"][label]["sha256"] = tagged.sha256_hex(new_text)
    (tmp_reference / "manifest.json").write_text(json.dumps(m, indent=2) + "\n", encoding="utf-8")

    updated = manifest.update_manifest(tmp_reference, whitelist=wl)
    assert updated["equal"] is True and changed_case is not None
    assert len(updated["manual_mismatch"]) == 1
    entry = updated["manual_mismatch"][0]
    assert entry["case"] == changed_case and isinstance(entry["diffs"], list) and len(entry["diffs"]) >= 1
    assert all(isinstance(s, str) for s in entry["diffs"])
    assert manifest.verify_manifest(tmp_reference, whitelist=wl)["manual_mismatch"] == updated["manual_mismatch"]

    # Forging manifest.json to claim zero mismatches (without changing records) is rejected.
    m_forged = tagged.loads_strict((tmp_reference / "manifest.json").read_text(encoding="utf-8"))
    m_forged["manual_mismatch"] = []
    (tmp_reference / "manifest.json").write_text(json.dumps(m_forged, indent=2) + "\n", encoding="utf-8")
    with pytest.raises(ProtocolError) as exc_info:
        manifest.verify_manifest(tmp_reference, whitelist=wl)
    assert exc_info.value.code == "MANIFEST_SUMMARY_MISMATCH"
