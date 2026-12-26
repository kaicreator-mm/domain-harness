"""Candidate observation and comparison (Python side of PROTOCOL.md §4, §5).

``observe`` / ``aobserve`` run a Python candidate ``run(ctx)`` against a :class:`Context` and capture
what it returned (or threw) together with the double trace. Only ``Exception`` is caught (never
``KeyboardInterrupt`` or ``SystemExit``). Encoding with ``tagged.encode`` happens *outside* the ``try``
block so a ``ProtocolError`` from unrepresentable outputs is raised straight to the caller instead of
being misreported as a candidate throw.
"""
from __future__ import annotations

import asyncio
import inspect
from typing import Any, Callable

from .compare import Diff, diff_observation
from .doubles import Context
from .records import Observation, Record
from .tagged import encode

OBSERVATION_VALUE_PATH = "/actual/value"
ACTUAL_PREFIX = "/actual"


def _observation(kind: str, value: Any, ctx: Context) -> Observation:
    encoded = encode(value, OBSERVATION_VALUE_PATH)
    snap = ctx.snapshot()
    return Observation(
        kind=kind,
        value=encoded,
        events=[(item[0], item[1], item[2]) for item in snap["events"]],
        effects=[(item[0], item[1]) for item in snap["effects"]],
        cost=dict(snap["cost"]),
        clock=list(snap["clock"]),
        ids=list(snap["ids"]),
        authz=[(item[0], item[1]) for item in snap["authz"]],
    )


def observe(run: Callable[[Context], Any], ctx: Context) -> Observation:
    """Run ``run(ctx)`` synchronously (awaiting a returned awaitable via ``asyncio.run``) and observe it."""
    kind = "return"
    result: Any = None
    try:
        result = run(ctx)
        if inspect.isawaitable(result):
            result = asyncio.run(result)
    except Exception as exc:  # noqa: BLE001 - intentional: record candidate throws; BaseException escapes
        kind, result = "throw", exc
    return _observation(kind, result, ctx)


async def aobserve(run: Callable[[Context], Any], ctx: Context) -> Observation:
    """Async version of :func:`observe` (``await`` inside an existing event loop)."""
    kind = "return"
    result: Any = None
    try:
        result = run(ctx)
        if inspect.isawaitable(result):
            result = await result
    except Exception as exc:  # noqa: BLE001
        kind, result = "throw", exc
    return _observation(kind, result, ctx)


def compare_case(record: Record, observation: Observation) -> list[Diff]:
    """Compare a candidate observation against a record's TS ``expected`` with ``/actual`` prefix."""
    return diff_observation(record.expected, observation, ACTUAL_PREFIX)
