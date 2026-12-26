"""TS reference drives the Python doubles: the first end-to-end parity test in the repository.

For every ``doubles/*`` record the TS recorder ran a deterministic script against the JS doubles and
captured the trace. Here the *same* script runs against ``dh_oracle.doubles.Context`` built from the
recorded spec, and the Python observation must equal the TS observation field for field. Later tasks
copy this shape for real SDK surfaces: decode inputs -> build doubles -> run -> observe -> diff.
"""
from __future__ import annotations

import pytest

from dh_oracle import decode, diff_observation, load_records
from dh_oracle.observe import observe
from dh_oracle.doubles import Context


def _clock(ctx: Context, count: int):
    return [ctx.doubles["clock"].now() for _ in range(count)]


def _ids(ctx: Context, count: int):
    return [ctx.doubles["ids"].next() for _ in range(count)]


def _recording_log(ctx: Context):
    ctx.doubles["log"].log("enter", {"index": 1, "ok": True})
    ctx.doubles["log"].log("exit", None)
    return "ok"


def _effect_counter(ctx: Context):
    ctx.doubles["fx"].effect("exit")
    ctx.doubles["fx"].effect("exit")
    ctx.doubles["fx"].effect("init")
    return 0


def _cost_meter(ctx: Context):
    ctx.doubles["cost"].charge("calls", 2)
    ctx.doubles["cost"].charge("units")
    ctx.doubles["cost"].charge("units", 4)
    return None


def _authz_table(ctx: Context):
    authz = ctx.doubles["authz"]
    return [authz.check("scope:read"), authz.check("scope:write"), authz.check("scope:admin")]


def _authz_default_allow(ctx: Context):
    authz = ctx.doubles["authz"]
    return [authz.check("scope:admin"), authz.check("scope:write")]


def _fault_steps(ctx: Context):
    for step in (1, 2, 3):
        ctx.doubles["fault"].fault(step)
    return "done"


def _combined(ctx: Context):
    run_id = ctx.doubles["ids"].next()
    started = ctx.doubles["clock"].now()
    allowed = ctx.doubles["authz"].check("run")
    ctx.doubles["log"].log("start", {"id": run_id, "started": started, "allowed": allowed})
    ctx.doubles["cost"].charge("calls")
    ctx.doubles["fx"].effect("dispatch")
    ctx.doubles["fx"].effect("dispatch")
    ended = ctx.doubles["clock"].now()
    ctx.doubles["log"].log("end", {"ended": ended})
    return {"id": run_id, "allowed": allowed, "elapsed": ended - started}


SCRIPTS = {
    # Wire numbers decode as JS ``number`` (Python float); a count is an integral JS number.
    "doubles/fake-clock": lambda ctx, args: _clock(ctx, int(args[0])),
    "doubles/fake-ids": lambda ctx, args: _ids(ctx, int(args[0])),
    "doubles/recording-log": lambda ctx, _args: _recording_log(ctx),
    "doubles/effect-counter": lambda ctx, _args: _effect_counter(ctx),
    "doubles/cost-meter": lambda ctx, _args: _cost_meter(ctx),
    "doubles/authz-table": lambda ctx, _args: _authz_table(ctx),
    "doubles/authz-default-allow": lambda ctx, _args: _authz_default_allow(ctx),
    "doubles/fault-at": lambda ctx, _args: _fault_steps(ctx),
    "doubles/fault-not-hit": lambda ctx, _args: _fault_steps(ctx),
    "doubles/combined": lambda ctx, _args: _combined(ctx),
}


def _doubles_records(whitelist, reference_dir):
    return [r for r in load_records(reference_dir / "ts-record-a.jsonl", whitelist=whitelist) if r.scenario == "doubles"]


def test_every_double_record_has_a_python_script_and_vice_versa(whitelist, reference_dir):
    cases = {r.case for r in _doubles_records(whitelist, reference_dir)}
    assert cases == set(SCRIPTS), (cases ^ set(SCRIPTS))


def test_reference_doubles_records_carry_non_empty_traces(whitelist, reference_dir):
    by_case = {r.case: r for r in _doubles_records(whitelist, reference_dir)}
    assert len(by_case) == 10
    assert by_case["doubles/fake-clock"].expected.clock == [0, 5, 100, 100, 100]
    assert by_case["doubles/fake-ids"].expected.ids == ["id-1", "id-2", "id-2"]
    assert by_case["doubles/authz-table"].expected.authz == [("scope:admin", False), ("scope:read", True), ("scope:write", False)]
    assert by_case["doubles/cost-meter"].expected.cost == {"calls": 2, "units": 5}
    assert by_case["doubles/effect-counter"].expected.effects == [("exit", 2), ("init", 1)]
    assert [name for _seq, name, _payload in by_case["doubles/fault-at"].expected.events] == ["fault"]
    assert by_case["doubles/fault-at"].expected.kind == "throw"
    assert by_case["doubles/fault-not-hit"].expected.events == [] and by_case["doubles/fault-not-hit"].expected.kind == "return"


@pytest.mark.parametrize("case", sorted(SCRIPTS))
def test_python_doubles_reproduce_ts_trace(case, whitelist, reference_dir):
    record = next(r for r in _doubles_records(whitelist, reference_dir) if r.case == case)
    ctx = Context(record.doubles)
    args = [decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    observation = observe(lambda run_ctx: SCRIPTS[case](run_ctx, args), ctx)
    assert diff_observation(record.expected, observation, "/actual") == []
