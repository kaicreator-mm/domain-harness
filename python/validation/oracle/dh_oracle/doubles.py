"""Registered test doubles (Python mirror of ``ts/record.mjs`` DOUBLES / makeContext).

A record's ``doubles`` spec maps role names to ``{"name": <double name>, ...params}`` and never
carries executable code. ``Context(specs)`` builds one double per role under its whitelist name and
collects the same observable trace as the JS ``makeContext``: clock ticks consumed, ids handed out,
causal events ``(seq, name, tv)``, external effect counts, cost counters and authz decisions.
"""
from __future__ import annotations

from typing import Any

from .tagged import UNDEFINED, ProtocolError, encode, utf16_units


def _js_strict_eq(a: Any, b: Any) -> bool:
    """JS ``===`` on JSON-like values (booleans never equal numbers, 1 equals 1.0)."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    return type(a) is type(b) and a == b


def _seq_at(seq: list, index: int) -> Any:
    """JS ``seq.length > index ? seq[index] : seq.at(-1)`` (repeat last element once exhausted)."""
    if len(seq) > index:
        return seq[index]
    return seq[-1] if seq else UNDEFINED


class _FakeClock:
    """Mirror of ``fake-clock``: ``now()`` consumes and records a tick, repeating the last."""

    def __init__(self, spec: dict, ctx: "Context") -> None:
        self._ticks = spec["ticks"]
        self._ctx = ctx

    def now(self) -> Any:
        tick = _seq_at(self._ticks, len(self._ctx.clock))
        self._ctx.clock.append(tick)
        return tick


class _FakeIds:
    """Mirror of ``fake-ids``: ``next()`` consumes and records an id, repeating the last."""

    def __init__(self, spec: dict, ctx: "Context") -> None:
        self._sequence = spec["sequence"]
        self._ctx = ctx

    def next(self) -> str:
        value = _seq_at(self._sequence, len(self._ctx.ids))
        self._ctx.ids.append(value)
        return value


class _RecordingLog:
    """Mirror of ``recording-log``: appends ``[seq, name, encode(payload)]`` to causal events."""

    def __init__(self, _spec: dict, ctx: "Context") -> None:
        self._ctx = ctx

    def log(self, name: str, payload: Any) -> None:
        at = len(self._ctx.events)
        tv = encode(payload, f"/expected/events/{at}/2")
        self._ctx.events.append((at, name, tv))


class _EffectCounter:
    """Mirror of ``effect-counter``: increments the external side-effect counter ``name`` by 1."""

    def __init__(self, _spec: dict, ctx: "Context") -> None:
        self._ctx = ctx

    def effect(self, name: str) -> None:
        self._ctx.effects[name] = self._ctx.effects.get(name, 0) + 1


class _CostMeter:
    """Mirror of ``cost-meter``: ``charge(key, n=1)`` adds ``n`` (default 1) to ``cost[key]``."""

    def __init__(self, _spec: dict, ctx: "Context") -> None:
        self._ctx = ctx

    def charge(self, key: str, n: Any = 1) -> None:
        if n is UNDEFINED:
            n = 1
        self._ctx.cost[key] = self._ctx.cost.get(key, 0) + n


class _AuthzTable:
    """Mirror of ``authz-table``: first matching grant wins, else ``default === true``; records scope."""

    def __init__(self, spec: dict, ctx: "Context") -> None:
        self._grants = spec["grants"]
        self._default = spec.get("default")
        self._ctx = ctx

    def check(self, scope: str) -> bool:
        entry = next((item for item in self._grants if item and _js_strict_eq(item[0], scope)), None)
        allowed = (self._default is True) if entry is None else (entry[1] is True)
        self._ctx.authz[scope] = allowed
        return allowed


class _JsError(Exception):
    """A plain JS ``Error`` analogue whose encoded ``name`` is ``"Error"`` and fields are empty."""

    def __init__(self, message: str, name: str = "Error") -> None:
        super().__init__(message)
        self.name = name


class _FaultAt:
    """Mirror of ``fault-at``: at matching ``step`` logs a ``fault`` event then throws ``Error(message)``."""

    def __init__(self, spec: dict, ctx: "Context") -> None:
        self._step = spec["step"]
        self._message = spec["message"]
        self._ctx = ctx

    def fault(self, step: Any) -> None:
        if not _js_strict_eq(step, self._step):
            return
        at = len(self._ctx.events)
        tv = encode(step, f"/expected/events/{at}/2")
        self._ctx.events.append((at, "fault", tv))
        raise _JsError(self._message)


_BUILDERS = {
    "fake-clock": _FakeClock,
    "fake-ids": _FakeIds,
    "recording-log": _RecordingLog,
    "effect-counter": _EffectCounter,
    "cost-meter": _CostMeter,
    "authz-table": _AuthzTable,
    "fault-at": _FaultAt,
}


class Context:
    """Mirror of ``makeContext`` in ``ts/record.mjs``.

    Attributes mirror the JS context fields: ``clock``, ``ids``, ``events`` (``(seq, name, tv)`` tuples),
    ``effects``, ``cost``, ``authz`` and ``doubles`` (role -> constructed double object).
    """

    def __init__(self, specs: dict[str, dict] | None = None) -> None:
        self.clock: list[int] = []
        self.ids: list[str] = []
        self.events: list[tuple[int, str, dict]] = []
        self.effects: dict[str, int] = {}
        self.cost: dict[str, int] = {}
        self.authz: dict[str, bool] = {}
        self.doubles: dict[str, Any] = {}
        for role, spec in (specs or {}).items():
            name = spec.get("name") if isinstance(spec, dict) else None
            builder = _BUILDERS.get(name) if isinstance(name, str) else None
            if builder is None:
                raise ProtocolError("UNREGISTERED_DOUBLE", f"/doubles/{role}/name", repr(name))
            self.doubles[role] = builder(spec, self)

    def snapshot(self) -> dict[str, Any]:
        """Same shape as JS ``ctx.snapshot()`` (JSON-compatible lists, sorted map keys like JS ``.sort()``)."""
        return {
            "events": [[seq, name, payload] for seq, name, payload in self.events],
            "effects": [[name, self.effects[name]]
                        for name in sorted(self.effects, key=utf16_units)],
            "cost": dict(self.cost),
            "clock": list(self.clock),
            "ids": list(self.ids),
            "authz": [[scope, self.authz[scope]]
                      for scope in sorted(self.authz, key=utf16_units)],
        }
