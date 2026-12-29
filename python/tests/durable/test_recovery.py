"""Two real processes, each with its own SQLite connection and owner."""

import asyncio
import multiprocessing
import os
from pathlib import Path

import pytest
from domain_harness.durable import ClientWorkflowStoreElement

from .support import options
from .test_oracle import definition, ok


def pair(path, create=False, stop=None, stopped=False):
    opts = options(path)
    opts["policy"].clock = 1_700_000_000_000  # Same logical time in every spawned process.
    opts["policy"].stopped = stopped
    opts["limits"] = {"busyTimeoutMs": 2000}
    store = ok(
        ClientWorkflowStoreElement.open(opts, "create-new" if create else "open-known")
    )

    async def finish(ctx, n):
        assert ctx.root.run_id == ctx.run["id"]
        with Path(str(path) + ".effects").open("a") as stream:  # noqa: ASYNC230 - flush before forced process exit
            stream.write("entered\n")
        if stop == "during":
            os._exit(22)
        return {"kind": "complete", "outcome": {"status": "COMPLETE", "value": n}}

    d = definition(opts["declarations"], "recovery", {"finish": finish}, "finish")
    return store, ok(store.bind(d)), opts["policy"]


def worker(path, ident, stop, ready, results):
    store, b, _ = pair(path, stop=stop)
    ready.wait(timeout=20)
    if stop == "before":
        os._exit(21)
    reply = asyncio.run(b.resume(ident, 0))
    if stop == "after":
        assert ok(reply)["phase"] == "SUCCEEDED"
        os._exit(23)
    results.put(reply)
    ok(store.close())


@pytest.mark.parametrize(
    "stop,exitcode", [(None, 0), ("before", 21), ("during", 22), ("after", 23)]
)
def test_two_process_recovery(tmp_path, stop, exitcode):
    path = tmp_path / "db"
    store, b, _ = pair(path, True)
    run = ok(asyncio.run(b.start("same", 12)))
    assert run["phase"] == "CREATED"
    ident = run["id"]
    ok(store.close())
    ctx = multiprocessing.get_context("spawn")
    count = 1 if stop else 2
    ready = ctx.Barrier(count)
    results = ctx.Queue()
    children = [
        ctx.Process(target=worker, args=(path, ident, stop, ready, results))
        for _ in range(count)
    ]
    for child in children:
        child.start()
    for child in children:
        child.join(25)
        if child.is_alive():
            child.kill()
            child.join()
        assert child.exitcode == exitcode
    if not stop:
        assert sorted(results.get(timeout=3).get("code", "ok") for _ in children) == [
            "REVISION_CONFLICT",
            "ok",
        ]
    store, b, policy = pair(path)
    r = ok(store.inspect(ident))
    if stop == "before":
        r = ok(asyncio.run(b.resume(ident, 0)))
    if stop == "during":
        assert asyncio.run(b.resume(ident, r["revision"])) == {
            "kind": "unknown",
            "code": "OWNER_UNPROVEN",
        }
        policy.stopped = True
        r = ok(asyncio.run(b.resume(ident, r["revision"])))
        assert r["phase"] == "UNKNOWN"
        assert "outcome" not in ok(b.read_result(ident))
    else:
        assert r["phase"] == "SUCCEEDED"
        assert ok(b.read_result(ident))["outcome"]["value"] == 12
    assert asyncio.run(b.resume(ident, r["revision"]))["code"] == "CONTROL_STOPPED"
    assert Path(str(path) + ".effects").read_text() == "entered\n"
    ok(store.close())


def test_clock_and_control(tmp_path):
    s, b, p = pair(tmp_path / "db", True)
    run = ok(asyncio.run(b.start("x", 1)))
    ident = run["id"]
    assert ok(s.control(ident, 0, "pause"))["phase"] == "PAUSED"
    assert s.control(ident, 0, "resume")["code"] == "REVISION_CONFLICT"
    assert ok(s.control(ident, 1, "resume"))["phase"] == "CREATED"
    p.clock -= 1
    assert asyncio.run(b.resume(ident, 0))["code"] == "CLOCK_UNPROVEN"
    p.clock += 5001
    assert ok(s.control(ident, 2, "pause"))["phase"] == "TIMED_OUT"
    assert "outcome" not in ok(b.read_result(ident))
    ok(s.close())
