"""W03 测试辅助：把 ``ts/scenarios.mjs`` 的 164 条命令式 ``run`` 逐条在 Python 候选上镜像。

与 TS 端共享同一份 ``record.input``（TV）与 ``record.doubles``（``recording-log`` /
``effect-counter``）。禁止从候选输出反推预期：所有投影都与 TS 场景的 ``run`` 逐行对应。
导入本模块不会导入 ``domain_harness.region``（候选在测试函数内按需导入）。

RV-M01-5 寿命口径：模型提案登记表以承载 ``ModelTurn`` 的对象为弱引用锚。本驱动把
每次 ``register_model_json`` 的**真 ``ModelTurn``**（可弱引用 dataclass，`domain_harness.
model.ModelTurn`）保存在 ``RegionEnv.turns`` 里贯穿整个用例——去掉这段保留、turn 被
回收后登记表条目随之消失，区域运行中的模型提案失效（变异可证）。
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Callable

from dh_oracle.doubles import Context
from dh_oracle.tagged import JsBigInt

from domain_harness.base._sentinel import UNDEFINED, is_undefined
from domain_harness.region._common import _is_js_bigint as is_js_bigint
from domain_harness.region._common import same_value

# ---------------------------------------------------------------- tagged helpers

S = lambda v: {"t": "str", "v": v}  # noqa: E731 - 与 scenarios.mjs 的 S 一致

UUID_V4_LEN = 36


class DomainError(Exception):
    """与 JS ``new Error(message)`` 对应、按 ``Error`` 名编码的业务异常。"""

    name = "Error"


def _ok(value: Any) -> dict:
    return {"status": "COMPLETE", "value": value}


def _deny() -> dict:
    return {"status": "REJECT", "reason": {"code": "DOMAIN_DENIED", "message": "domain denied"}}


def _throw_info(fn: Callable[[], Any]) -> dict:
    try:
        fn()
        return {"threw": False}
    except Exception as error:
        return {"threw": True, "message": str(error)}


def _code_of(r: Any) -> dict:
    if r is not None and not is_undefined(r) and r.get("status") == "COMPLETE":
        return {"status": "COMPLETE"}
    return {"status": r.get("status"), "code": r.get("reason", {}).get("code")}


def _outcome_code(fn: Callable[[], Any]) -> dict:
    try:
        return _code_of(fn())
    except Exception as error:
        return {"threw": True, "message": str(error)}


def entry_out(e: Any) -> dict:
    return {
        "value": e["value"],
        "epoch": e["epoch"],
        "scope": e["scope"],
        "evidenceKeys": list(e["evidenceKeys"]),
        "sources": [{"id": s["id"], "scope": s["scope"], "revision": s["revision"]} for s in e["sources"]],
    }


def epoch0() -> datetime:
    return datetime.fromtimestamp(0, tz=timezone.utc)


# ---------------------------------------------------------------- slot lease environment


class SlotEnv:
    """``slotEnv``：无需会话、全同步（frame 是普通可变状态）。"""

    def __init__(self, api: Any) -> None:
        from domain_harness.region._slots import SlotLeaseScope

        self.api = api
        self.epoch = 1
        self.scope = "shop"
        self.revision = "1"
        self.as_of = 1

        def current() -> Any:
            return {
                "epoch": self.epoch,
                "context": {"scope": self.scope, "revisions": {"authority": self.revision}, "asOf": self.as_of},
            }

        self.leases = SlotLeaseScope(current)

    def frame_context(self) -> dict:
        return {"scope": self.scope, "revisions": {"authority": self.revision}, "asOf": self.as_of}

    def current(self) -> dict:
        return {"epoch": self.epoch, "context": self.frame_context()}

    def resolution(self, keys: list[str]) -> Any:
        from domain_harness.decision import resolve_evidence

        return resolve_evidence(
            [{"key": key, "accepts": ["authority"]} for key in keys],
            [{"key": key, "origin": "authority", "state": "known", "value": key,
              "source": {"id": "authority", "scope": self.scope, "revision": self.revision,
                          "validity": {"from": 0, "until": 5}}} for key in keys],
            self.frame_context(), {"equal": same_value}, 16,
        )

    def bump(self) -> None:
        self.epoch += 1

    def re_rev(self) -> None:
        self.revision = "2"

    def expire(self) -> None:
        self.as_of = 5

    def foreign(self) -> None:
        self.scope = "other"


def bigint_slot(api: Any) -> Any:
    return api.create_workflow_slot("count", lambda v: is_js_bigint(v))


def date_slot(api: Any) -> Any:
    return api.create_workflow_slot("date", lambda v: isinstance(v, datetime) and v.tzinfo is not None)


def number_slot(api: Any) -> Any:
    def guard(v: Any) -> bool:
        from domain_harness.base._numbers import is_safe_integer

        return isinstance(v, (int, float)) and not isinstance(v, bool) and is_safe_integer(v)

    return api.create_workflow_slot("score", guard)


def stage_one(api: Any, env: SlotEnv, slot: Any) -> Any:
    stage = env.leases.write({"count": slot}, 1,
                             lambda w: w["put"]("count", slot, JsBigInt(9007199254740993)))
    if stage["status"] != "COMPLETE":
        raise DomainError(f"stage failed: {stage['reason']['code']}")
    return stage["value"]


def stage_pair(api: Any, env: SlotEnv) -> dict:
    count = bigint_slot(api)
    date = date_slot(api)
    when = epoch0()
    stage = env.leases.write({"count": count, "date": date}, 2, lambda w: _write_pair(w, count, date, when))
    if stage["status"] != "COMPLETE":
        raise DomainError(f"stage failed: {stage['reason']['code']}")
    return {"count": count, "date": date, "when": when, "stage": stage["value"]}


def _write_pair(w: Any, count: Any, date: Any, when: datetime) -> dict:
    a = w["put"]("count", count, JsBigInt(9007199254740993))
    if a["status"] != "COMPLETE":
        return a
    return w["put"]("date", date, when)


# ---------------------------------------------------------------- region environment

LIMITS = {"maxWork": 20000000, "maxDescendantDepth": 3, "maxCandidateBytes": 16384, "maxJsonDepth": 16,
          "maxJsonItems": 1024, "maxNodes": 40, "maxBindings": 32, "maxEdits": 8, "maxProjectionBytes": 16384}
ROOT = {"maxCalls": 1000, "maxSteps": 1500, "maxDepth": 5}
CONTROL = {"maxWork": 30000000, "maxEvents": 400, "maxActiveScopes": 32, "maxActiveMs": 30000,
           "maxSettlementMs": 2000, "maxNoProgress": 3}

REGION_DOUBLES = {"log": {"name": "recording-log"}, "fx": {"name": "effect-counter"}}

REQUIREMENTS = [{"key": "vehicle", "accepts": ["authority"]}, {"key": "quote", "accepts": ["authority"]}]


def _namer() -> Callable[[Any], str]:
    mapping: dict[Any, str] = {}

    def name(value: Any) -> str:
        if value not in mapping:
            mapping[value] = f"#{len(mapping) + 1}"
        return mapping[value]

    return name


def _norm_deep(name: Callable[[Any], str], node: Any) -> Any:
    if isinstance(node, str) and _is_uuid_v4(node):
        return name(node)
    if isinstance(node, list):
        return [_norm_deep(name, item) for item in node]
    if isinstance(node, dict):
        return {k: _norm_deep(name, v) for k, v in node.items()}
    return node


def _is_uuid_v4(v: Any) -> bool:
    if not isinstance(v, str) or len(v) != UUID_V4_LEN:
        return False
    parts = v.split("-")
    if [len(p) for p in parts] != [8, 4, 4, 4, 12]:
        return False
    return parts[2][0] == "4" and parts[3][0] in "89ab" \
        and all(c in "0123456789abcdef" for c in v.replace("-", ""))


class RegionEnv:
    """``regionEnv``：区域端到端环境（镜像 ``tests/core/workflow-region.test.ts``）。"""

    def __init__(self, api: Any, ctx: Context) -> None:
        from domain_harness.base._numbers import is_safe_integer

        self.api = api
        self.epoch = 1
        self.quote_rev = "1"
        self.quote = 5
        self.name = _namer()
        self.trace: list[Any] = []
        self.turns: list[Any] = []
        self.log = ctx.doubles.get("log")
        self.fx = ctx.doubles.get("fx")
        self.integer = api.create_workflow_slot(
            "integer",
            lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and is_safe_integer(v),
        )

    # -- 知识策略 ---------------------------------------------------------

    def policy(self) -> dict:
        return {
            "maxItems": 2,
            "equal": same_value,
            "current": lambda: {
                "epoch": self.epoch,
                "context": {"scope": "shop", "revisions": {"vehicle": "1", "quote": self.quote_rev}},
            },
        }

    def observations(self) -> list[dict]:
        return [
            {"key": "vehicle", "origin": "authority", "state": "known", "value": 7,
             "source": {"id": "vehicle", "scope": "shop", "revision": "1"}},
            {"key": "quote", "origin": "authority", "state": "known", "value": self.quote,
             "source": {"id": "quote", "scope": "shop", "revision": self.quote_rev}},
        ]

    def session(self, patch: Any = None) -> Any:
        from domain_harness.session import StandardWorkflowSession

        env = self

        def observe(record: Any) -> None:
            env.trace.append(record)
            if env.log is not None and record.get("kind") == "region":
                env.log.log("region", {
                    "seq": record["seq"], "action": record["action"], "reason": record["reason"],
                    "before": record["beforeRevision"], "after": record["afterRevision"],
                    "factRevision": record["factRevision"], "planRevision": record["planRevision"],
                    "detail": _norm_deep(env.name, record.get("detail")),
                })

        control: dict[str, Any] = {"limits": dict(CONTROL), "knowledge": self.policy(),
                                   "current": lambda: True, "observe": observe}
        if patch:
            control = {**control, **patch}
        return StandardWorkflowSession(dict(ROOT), control)

    def change(self, v: int = 3) -> None:
        self.epoch += 1
        self.quote_rev = str(self.epoch)
        self.quote = v

    # -- 默认定义 ---------------------------------------------------------

    def _default_refresh(self, input_value: Any, root: Any, previous: Any, writer: Any) -> dict:
        a = writer["put"]("vehicle", self.integer, 7)
        if a["status"] != "COMPLETE":
            return a
        b = writer["put"]("quote", self.integer, self.quote)
        if b["status"] != "COMPLETE":
            return b
        return _ok({
            "changed": [],
            "dependencies": [{"key": r["key"], "dependsOn": []} for r in REQUIREMENTS],
            "observations": self.observations(),
            "slotEvidence": {"vehicle": ["vehicle"], "quote": ["quote"]},
        })

    def region(self, patch: Any = None) -> dict:
        definition: dict[str, Any] = {
            "id": "region", "goal": "actual goal", "limits": dict(LIMITS), "capabilities": [],
            "constraints": [], "knowledge": self.policy(), "current": lambda: True,
            "requiredKnowledge": [dict(r) for r in REQUIREMENTS], "optionalKnowledge": [],
            "contextSlots": {"vehicle": self.integer, "quote": self.integer}, "layout": [],
            "replay": "pure-read-only",
            "refresh": self._default_refresh,
            "plan": lambda view, root=None: result(view, "finish"),
            "admit": lambda view, proposal: _ok(None),
            "canSkip": lambda node_id, view: _ok(None),
            "canRebind": lambda node_id, input_name, frm, to, view: _ok(None),
            "complete": lambda view, root=None: _deny(),
        }
        if patch:
            definition = {**definition, **patch}
        return definition


def result(view: Any, action: str, edits: Any = ()) -> dict:
    plan_revision = view.get("planRevision")
    return _ok({"source": "native", "proposal": {
        "runId": view["runId"], "regionId": view["regionId"],
        "planRevision": 0 if plan_revision is None or is_undefined(plan_revision) else plan_revision,
        "factRevision": view["factRevision"], "action": action, "edits": list(edits)}})


def id_of(view: Any, definition: str) -> str:
    found = next((n for n in view["progress"] if n["definitionId"] == definition), None)
    if found is None:
        raise DomainError("missing node")
    return found["instanceId"]


def accepted(view: Any, definition: str) -> bool:
    return any(n["definitionId"] == definition and n["state"] == "accepted" for n in view["progress"])


def literal(value: Any) -> dict:
    return {"kind": "literal", "value": value}


def ctx_ref(slot: str) -> dict:
    return {"kind": "context", "slot": slot}


def ref(node: Any, slot: str = "value") -> dict:
    return {"kind": "result", "node": node, "slot": slot}


def capability(env: RegionEnv, name: str, action: Callable[[Any], Any], opts: Any = None) -> Any:
    """区域能力：run 计数走 effect-counter 双身。"""
    env_fx = env.fx

    def run(input_value: Any, root: Any = None, view: Any = None) -> dict:
        env_fx.effect(name)
        return _ok(action(input_value))

    def project(*_args: Any) -> dict:
        if opts is not None and opts.get("effect") == "committed":
            return {"effect": "committed", "receiptId": "receipt-1", "detail": None}
        return {"effect": "none", "detail": None}

    return env.api.bind_workflow_function({
        "id": name, "description": name, "inputs": {"value": env.integer},
        "outputs": {"value": env.integer},
        "input": lambda reader: reader["read"]("value", env.integer),
        "node": {"id": name, "goal": name, "requiredKnowledge": [], "replay": "pure-read-only",
                 "before": lambda *a: _ok(None), "run": run, "after": lambda *a: _ok(None),
                 "project": project},
        "output": lambda v, w: w["put"]("value", env.integer, v),
    })


def model_capability(env: RegionEnv, name: str, action: Callable[[Any], Any]) -> Any:
    """带 model 声明的能力（模型访问投影要求）。"""
    env_fx = env.fx

    def run(input_value: Any, root: Any = None, view: Any = None) -> dict:
        env_fx.effect(name)
        return _ok(action(input_value))

    return env.api.bind_workflow_function({
        "id": name, "description": name, "inputs": {"value": env.integer},
        "outputs": {"value": env.integer},
        "input": lambda reader: reader["read"]("value", env.integer),
        "node": {"id": name, "goal": name, "requiredKnowledge": [], "replay": "pure-read-only",
                 "before": lambda *a: _ok(None), "run": run, "after": lambda *a: _ok(None),
                 "project": lambda *a: {"effect": "none", "detail": None}},
        "output": lambda v, w: w["put"]("value", env.integer, v),
        "model": {"schema": {"type": "object"}, "describe": "model-backed calculator"},
    })


def completion(verify: Callable[[Any], bool]) -> dict:
    def validate(value: Any, view: Any = None) -> dict:
        return _ok(None) if verify(value) else _deny()

    return {"goal": "actual goal", "requiredKnowledge": [], "terminalReads": 0, "validate": validate}


def region_outcome(r: Any) -> dict:
    if r["status"] == "COMPLETE":
        return {"status": "COMPLETE", "value": r["value"]}
    return {"status": r["status"], "code": r["reason"]["code"]}


def node_runs(s: Any) -> list[dict]:
    return [
        {"definition": r["occurrence"]["definitionId"], "attempt": r["occurrence"].get("attempt") or 0,
         "acceptance": r["acceptance"], "effect": r["effect"]}
        for r in s.dispositions()
        if r["kind"] == "node" and r["phase"] == "disposition"
    ]


def skip_count(s: Any) -> int:
    return sum(1 for r in s.dispositions() if r["kind"] == "node" and r["phase"] == "skip")


def region_trace(env: RegionEnv) -> list[dict]:
    return [
        {"action": r["action"], "reason": r["reason"], "before": r["beforeRevision"],
         "after": r["afterRevision"]}
        for r in env.trace if r.get("kind") == "region"
    ]


def clarify_interaction(env: RegionEnv, value: int) -> Callable[[Any, Any], Any]:
    """真实交互 submit；clarify 反馈必须被区域观察到。"""
    from domain_harness.interaction import InteractionElement

    async def clarify(view: Any, root: Any) -> dict:
        loop = asyncio.get_event_loop()

        def on_prompt(p: Any, actual: Any) -> None:
            loop.call_soon(lambda: actual.submit({
                "intentId": p["intentId"], "revision": p["revision"], "decisionKey": p["decisionKey"],
                "action": "submit", "values": {"quote": value}}))

        interaction = InteractionElement({"onPrompt": on_prompt})

        def decide(_s: Any, event: Any, *_rest: Any) -> dict:
            if event["kind"] == "initial":
                return _ok({"kind": "clarify", "state": 1, "prompt": {
                    "decisionKey": "quote", "title": "quote", "actions": ["submit"],
                    "fields": [{"id": "quote", "kind": "number", "label": "quote", "required": True}]}})
            response = event.get("response")
            quote_value = (response or {}).get("values", {}).get("quote") if response else None
            if response is None or response["action"] != "submit" \
                    or not isinstance(quote_value, (int, float)) or isinstance(quote_value, bool):
                return _deny()
            return _ok({"kind": "ready", "intent": quote_value})

        response = await interaction.run_in(root, lambda scope: scope.resolve(0, decide))
        if response["status"] != "COMPLETE":
            return response
        env.change(response["value"])
        return _ok(None)

    return clarify


# ---------------------------------------------------------------- family: region-slot

def _run_slot_identity(api: Any, ctx: Context, args: list[Any]) -> dict:
    guard = lambda v: is_js_bigint(v)  # noqa: E731
    a = api.create_workflow_slot("count", guard)
    b = api.create_workflow_slot("count", guard)
    forged = {"id": a["id"], "accepts": guard}

    def forged_declaration() -> None:
        from domain_harness.region._slots import slot_declarations

        slot_declarations({"n": forged}, 8)

    return {
        "sameObject": a is b,
        "id": a["id"],
        "acceptsOk": a["accepts"](JsBigInt(1)) is True and a["accepts"](1) is False,
        "declaredIsA": _declared_is(api, a),
        "forgedDeclaration": _throw_info(forged_declaration),
    }


def _declared_is(api: Any, slot: Any) -> bool:
    from domain_harness.region._slots import slot_declarations

    return slot_declarations({"n": slot}, 8)["n"] is slot


def _run_slot_create_name(api: Any, ctx: Context, args: list[Any]) -> dict:
    mode = args[0]
    name = "" if mode == "empty" else "   " if mode == "blank" else "a/b" \
        if mode == "slash" else "x" * (129 if mode == "long129" else 128)
    try:
        slot = api.create_workflow_slot(name, lambda v: is_js_bigint(v))
        return {"created": True, "idChars": len(slot["id"])}
    except Exception as error:
        return {"created": False, "message": str(error)}


def _run_slot_create_accepts(api: Any, ctx: Context, args: list[Any]) -> dict:
    async def _afn() -> bool:
        return True

    try:
        slot = api.create_workflow_slot("count", None) if args[0] == "not-function" \
            else api.create_workflow_slot("count", _afn)
        return {"created": True, "frozen": _object_frozen(slot)}
    except Exception as error:
        return {"created": False, "message": str(error)}


def _object_frozen(value: Any) -> bool:
    from domain_harness.region._common import is_frozen

    return is_frozen(value)


def _run_slot_create_async_throws(api: Any, ctx: Context, args: list[Any]) -> None:
    async def _afn() -> bool:
        return True

    api.create_workflow_slot("count", _afn)


def _run_slot_frozen(api: Any, ctx: Context, args: list[Any]) -> dict:
    slot = api.create_workflow_slot("count", lambda v: is_js_bigint(v))
    return {"frozen": _object_frozen(slot), "keys": list(slot.keys())}


def _slot_declaration_mode(api: Any, env: SlotEnv, mode: str) -> dict:
    from domain_harness.region._slots import slot_declarations

    slot = bigint_slot(api)
    results: dict[str, Callable[[], Any]] = {
        "max-zero": lambda: slot_declarations({"a": slot}, 0),
        "max-negative": lambda: slot_declarations({"a": slot}, -1),
        "max-over": lambda: slot_declarations({"a": slot}, 2049),
        "max-ok": lambda: slot_declarations({"a": slot}, 1),
        "unregistered": lambda: slot_declarations({"a": {"id": slot["id"], "accepts": slot["accepts"]}}, 8),
        "accessor": lambda: slot_declarations(_accessor_object(slot), 8),
        "foreign-proto": lambda: slot_declarations(_foreign_object(slot), 8),
        "array-input": lambda: slot_declarations([slot], 8),
        "null-input": lambda: slot_declarations(None, 8),
        "proto-key": lambda: slot_declarations({"__proto__": slot}, 8),
        "handles-ok": lambda: slot_declarations({"a/b": slot}, 8, True),
        "handles-off": lambda: slot_declarations({"a/b": slot}, 8),
        "handles-bad-part": lambda: slot_declarations({"a//b": slot}, 8, True),
    }
    fn = results[mode]
    try:
        out = fn()
        return {"size": len(out)}
    except Exception as error:
        return {"threw": True, "message": str(error)}


class _AccessorObject:
    """TS 访问器属主的 Python 类比：property 不是自有数据属性，由普通对象门拒绝。"""

    def __init__(self, slot: Any) -> None:
        self._slot = slot

    @property
    def a(self) -> Any:  # noqa: D401 - 模拟 JS getter
        return self._slot


def _accessor_object(slot: Any) -> Any:
    return _AccessorObject(slot)


class _ForeignObject:
    """TS ``Object.create({inherited: slot})``：继承属性不可枚举为自有键。"""

    def __init__(self, slot: Any) -> None:
        self.inherited = slot


def _foreign_object(slot: Any) -> Any:
    return _ForeignObject(slot)


# ---------------------------------------------------------------- family: region-slot-write

def _run_write_stage_and_late_put(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = SlotEnv(api)
    count = bigint_slot(api)
    saved: dict[str, Any] = {}
    late_calls = {"n": 0}

    def callback(w: Any) -> dict:
        saved["w"] = w
        put = w["put"]("count", count, JsBigInt(1))
        if put["status"] != "COMPLETE":
            return put
        return _ok("payload")

    def mark_late() -> None:
        late_calls["n"] += 1

    stage = env.leases.write({"count": count}, 1, callback, False, mark_late)
    after_close = saved["w"]["put"]("count", count, JsBigInt(2))
    return {
        "stage": {"result": stage["value"]["result"]} if stage["status"] == "COMPLETE"
        else {"code": stage["reason"]["code"]},
        "latePut": _outcome_code(lambda: after_close),
        "lateCalls": late_calls["n"],
    }


def _run_write_put_conflicts(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = SlotEnv(api)
    count = bigint_slot(api)
    same_name = api.create_workflow_slot("count", lambda v: is_js_bigint(v))

    def twice() -> Any:
        def cb(w: Any) -> Any:
            first = w["put"]("count", count, JsBigInt(1))
            if first["status"] != "COMPLETE":
                return first
            return w["put"]("count", count, JsBigInt(2))

        return env.leases.write({"count": count}, 1, cb)

    def undeclared() -> Any:
        return env.leases.write({"count": count}, 1, lambda w: w["put"]("other", count, JsBigInt(1)))

    def guard_reject() -> Any:
        return env.leases.write({"count": count}, 1, lambda w: w["put"]("count", count, 1))

    def forged_token() -> Any:
        return env.leases.write({"count": same_name}, 1, lambda w: w["put"]("count", count, JsBigInt(1)))

    runs = {"twice": twice, "undeclared": undeclared, "guard-reject": guard_reject,
            "forged-token": forged_token}
    return {"stage": _outcome_code(runs[args[0]])}


def _run_write_put_limit(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = SlotEnv(api)
    count = bigint_slot(api)
    score = number_slot(api)
    third: dict[str, Any] = {}

    def cb(w: Any) -> Any:
        first = w["put"]("count", count, JsBigInt(1))
        if first["status"] != "COMPLETE":
            return first
        second = w["put"]("score", score, 2)
        if second["status"] != "COMPLETE":
            return second
        third["outcome"] = w["put"]("count", count, JsBigInt(9))
        return _ok("x")

    stage = env.leases.write({"count": count, "score": score}, 2, cb)
    return {
        "thirdPut": _outcome_code(lambda: third["outcome"]),
        "stage": _outcome_code(lambda: stage),
    }


def _run_write_async_callback(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = SlotEnv(api)
    count = bigint_slot(api)
    entered = {"n": 0}

    async def async_cb(_w: Any) -> dict:
        entered["n"] += 1
        return _ok(1)

    def promise_cb(_w: Any) -> Any:
        entered["n"] += 1

        async def _reject() -> Any:
            raise DomainError("private marker")

        return _reject()

    callback = async_cb if args[0] == "async-function" else promise_cb
    stage = env.leases.write({"count": count}, 1, callback)
    return {"stage": _outcome_code(lambda: stage), "entered": entered["n"]}


def _run_write_callback_throws(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = SlotEnv(api)
    count = bigint_slot(api)

    def cb(_w: Any) -> Any:
        raise DomainError("boom")

    stage = env.leases.write({"count": count}, 1, cb)
    return {"stage": _outcome_code(lambda: stage)}


def _run_write_guard_reentry(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = SlotEnv(api)
    count = bigint_slot(api)
    inner: dict[str, Any] = {}

    def guard(v: Any) -> bool:
        inner["outcome"] = env.leases.write({"count": count}, 1,
                                             lambda w: w["put"]("count", count, JsBigInt(1)))
        return isinstance(v, (int, float)) and not isinstance(v, bool)

    reentry = api.create_workflow_slot("reentry", guard)
    outer = env.leases.write({"reentry": reentry}, 1, lambda w: w["put"]("reentry", reentry, 1))
    return {
        "inner": _outcome_code(lambda: inner["outcome"]),
        "outer": _outcome_code(lambda: outer),
    }


def _run_write_scope_closed(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = SlotEnv(api)
    count = bigint_slot(api)
    env.leases.close()
    stage = env.leases.write({"count": count}, 1, lambda w: w["put"]("count", count, JsBigInt(1)))
    return {"stage": _outcome_code(lambda: stage)}


def _run_write_twice_headroom(api: Any, ctx: Context, args: list[Any]) -> dict:
    """RV-W03-4：maxBindings=2 余量下同名第二次 put 命中 ``values.has(name)``。"""
    env = SlotEnv(api)
    count = bigint_slot(api)
    score = number_slot(api)
    inner: list[Any] = []

    def callback(w: Any) -> Any:
        first = w["put"]("count", count, JsBigInt(1))
        inner.append(_code_of(first))
        if first["status"] != "COMPLETE":
            return first
        second = w["put"]("count", count, JsBigInt(2))
        inner.append(_code_of(second))
        return second

    stage = env.leases.write({"count": count, "score": score}, 2, callback)
    return {"inner": inner, "stage": _outcome_code(lambda: stage)}


def _run_write_passthrough_and_currentness(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = SlotEnv(api)
    count = bigint_slot(api)
    score = number_slot(api)
    mode = args[0]

    def reject_passthrough() -> Any:
        return env.leases.write({"count": count}, 1, lambda _w: _deny())

    def frame_change() -> Any:
        def cb(w: Any) -> Any:
            put = w["put"]("count", count, JsBigInt(1))
            if put["status"] != "COMPLETE":
                return put
            env.bump()
            return _ok("r")

        return env.leases.write({"count": count}, 1, cb)

    def require_all_short() -> Any:
        return env.leases.write({"count": count, "score": score}, 2,
                                lambda w: w["put"]("count", count, JsBigInt(1)), True)

    runs = {"reject-passthrough": reject_passthrough, "frame-change": frame_change,
            "require-all-short": require_all_short}
    return {"stage": _outcome_code(runs[mode])}


def _run_write_stage_one_shot(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = SlotEnv(api)
    count = bigint_slot(api)
    stage = stage_one(api, env, count)
    resolution = env.resolution(["quantity"])
    first = env.leases.context_entries(stage, {"count": ["quantity"]}, resolution)
    second = env.leases.context_entries(stage, {"count": ["quantity"]}, resolution)
    return {
        "first": {"size": len(first["value"]), "entry": entry_out(first["value"]["count"])}
        if first["status"] == "COMPLETE" else {"code": first["reason"]["code"]},
        "second": _outcome_code(lambda: second),
    }


# ---------------------------------------------------------------- family: region-slot-read

def _run_read_context_entries_success(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = SlotEnv(api)
    pair = stage_pair(api, env)
    entries = env.leases.context_entries(
        pair["stage"], {"count": ["quantity"], "date": ["when"]}, env.resolution(["quantity", "when"]))
    if entries["status"] != "COMPLETE":
        return {"entries": {"code": entries["reason"]["code"]}}
    return {
        "count": entry_out(entries["value"]["count"]),
        "date": {"value": entries["value"]["date"]["value"], "epoch": entries["value"]["date"]["epoch"]},
        "frozen": _object_frozen(entries["value"]["count"]),
        "dateValue": pair["when"],
    }


def _run_read_context_entries_invalid(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.decision import resolve_evidence

    env = SlotEnv(api)
    count = bigint_slot(api)
    stage = stage_one(api, env, count)
    mode = args[0]
    if mode == "duplicate-resolution":
        resolution = resolve_evidence(
            [{"key": "quantity", "accepts": ["authority"]}, {"key": "quantity", "accepts": ["authority"]}],
            [{"key": "quantity", "origin": "authority", "state": "known", "value": 1,
              "source": {"id": "authority", "scope": "shop", "revision": "1"}}],
            env.frame_context(), {"equal": same_value}, 16)
    else:
        resolution = env.resolution(["quantity"])
    unknown_state = resolve_evidence(
        [{"key": "quantity", "accepts": ["authority"]}],
        [{"key": "quantity", "origin": "authority", "state": "unknown",
          "source": {"id": "authority", "scope": "shop", "revision": "1"}}],
        env.frame_context(), {"equal": same_value}, 16)
    runs: dict[str, Callable[[], Any]] = {
        "unknown-key": lambda: env.leases.context_entries(stage, {"count": ["not-declared"]}, resolution),
        "no-slot-evidence": lambda: env.leases.context_entries(stage, {}, resolution),
        "extra-name": lambda: env.leases.context_entries(
            stage, {"count": ["quantity"], "extra": ["quantity"]}, resolution),
        "duplicate-resolution": lambda: env.leases.context_entries(stage, {"count": ["quantity"]}, resolution),
        "empty-keys": lambda: env.leases.context_entries(stage, {"count": []}, resolution),
        "unknown-state": lambda: env.leases.context_entries(stage, {"count": ["quantity"]}, unknown_state),
        "array-evidence": lambda: env.leases.context_entries(stage, ["count"], resolution),
        "null-evidence": lambda: env.leases.context_entries(stage, None, resolution),
    }
    return {"entries": _outcome_code(runs[mode])}


def _run_read_success_roundtrip(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = SlotEnv(api)
    pair = stage_pair(api, env)
    entries = env.leases.context_entries(
        pair["stage"], {"count": ["quantity"], "date": ["when"]}, env.resolution(["quantity", "when"]))
    if entries["status"] != "COMPLETE":
        raise DomainError("entries failed")

    def cb(r: Any) -> dict:
        a = r["read"]("count", pair["count"])
        if a["status"] != "COMPLETE":
            return a
        b = r["read"]("date", pair["date"])
        return b if b["status"] != "COMPLETE" else _ok({"count": a["value"], "date": b["value"]})

    read = env.leases.read({"count": pair["count"], "date": pair["date"]}, entries["value"], 2, cb, True)
    if read["status"] == "COMPLETE":
        return {"status": "COMPLETE", "count": read["value"]["count"],
                "dateMs": int(read["value"]["date"].timestamp() * 1000),
                "sameDate": read["value"]["date"] is pair["when"]}
    return {"status": read["status"], "code": read["reason"]["code"]}


def _run_read_token_mismatches(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = SlotEnv(api)
    count = bigint_slot(api)
    stage = stage_one(api, env, count)
    entries = env.leases.context_entries(stage, {"count": ["quantity"]}, env.resolution(["quantity"]))
    if entries["status"] != "COMPLETE":
        raise DomainError("entries failed")
    entered = {"n": 0}
    same_name = api.create_workflow_slot("count", lambda v: is_js_bigint(v))
    forged = {"id": count["id"], "accepts": count["accepts"]}
    mode = args[0]

    def same_name_slot() -> Any:
        def cb(r: Any) -> Any:
            entered["n"] += 1
            return r["read"]("count", same_name)

        return env.leases.read({"count": same_name}, entries["value"], 1, cb)

    def forged_declared() -> Any:
        def cb(r: Any) -> Any:
            entered["n"] += 1
            return r["read"]("count", forged)

        return env.leases.read({"count": forged}, entries["value"], 1, cb)

    def undeclared_read() -> Any:
        def cb(r: Any) -> Any:
            entered["n"] += 1
            v = r["read"]("missing", count)
            return v if v["status"] != "COMPLETE" else _ok(1)

        return env.leases.read({"count": count}, entries["value"], 1, cb)

    def missing_entry() -> Any:
        def cb(r: Any) -> Any:
            entered["n"] += 1
            return r["read"]("count", count)

        return env.leases.read({"count": count}, {}, 1, cb)

    runs = {"same-name-slot": same_name_slot, "forged-declared": forged_declared,
            "undeclared-read": undeclared_read, "missing-entry": missing_entry}
    return {"read": _outcome_code(runs[mode]), "entered": entered["n"]}


def _run_read_over_limit(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = SlotEnv(api)
    count = bigint_slot(api)
    stage = stage_one(api, env, count)
    entries = env.leases.context_entries(stage, {"count": ["quantity"]}, env.resolution(["quantity"]))
    if entries["status"] != "COMPLETE":
        raise DomainError("entries failed")

    def cb(r: Any) -> Any:
        a = r["read"]("count", count)
        if a["status"] != "COMPLETE":
            return a
        return r["read"]("count", count)

    read = env.leases.read({"count": count}, entries["value"], 1, cb)
    return {"read": _outcome_code(lambda: read)}


def _run_read_currentness(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = SlotEnv(api)
    count = bigint_slot(api)
    score = number_slot(api)
    mode = args[0]
    if mode == "require-all-short":
        staged = env.leases.write({"count": count, "score": score}, 2,
                                  lambda w: _write_short(w, count, score))
        entries = env.leases.context_entries(
            staged["value"], {"count": ["quantity"], "score": ["quantity"]}, env.resolution(["quantity"]))
    else:
        stage = stage_one(api, env, count)
        entries = env.leases.context_entries(stage, {"count": ["quantity"]}, env.resolution(["quantity"]))
    if entries["status"] != "COMPLETE":
        raise DomainError("entries failed")
    entered = {"n": 0}
    deferred = mode in ("source-stale", "expiry", "revision", "foreign")
    declared = {"count": count, **({"score": score} if mode == "require-all-short" else {})}

    def run_read() -> Any:
        def cb(r: Any) -> Any:
            entered["n"] += 1
            if mode == "frame-change":
                env.bump()
            return r["read"]("count", count)

        return env.leases.read(declared, entries["value"], 2 if mode == "require-all-short" else 1, cb,
                               mode == "require-all-short")

    if deferred:
        run_read()
        if mode == "source-stale":
            env.bump()
        if mode == "expiry":
            env.expire()
        if mode == "revision":
            env.re_rev()
        if mode == "foreign":
            env.foreign()

        def again_cb(r: Any) -> Any:
            return r["read"]("count", count)

        again = env.leases.read({"count": count}, entries["value"], 1, again_cb)
        return {"read": _outcome_code(lambda: again), "entered": entered["n"]}
    return {"read": _outcome_code(run_read), "entered": entered["n"]}


def _write_short(w: Any, count: Any, score: Any) -> Any:
    a = w["put"]("count", count, JsBigInt(1))
    if a["status"] != "COMPLETE":
        return a
    return w["put"]("score", score, 2)


def _run_read_closed(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = SlotEnv(api)
    count = bigint_slot(api)
    stage = stage_one(api, env, count)
    entries = env.leases.context_entries(stage, {"count": ["quantity"]}, env.resolution(["quantity"]))
    if entries["status"] != "COMPLETE":
        raise DomainError("entries failed")
    mode = args[0]
    if mode == "scope-closed":
        env.leases.close()

        def cb(r: Any) -> Any:
            return r["read"]("count", count)

        read = env.leases.read({"count": count}, entries["value"], 1, cb)
        return {"read": _outcome_code(lambda: read)}
    if mode == "closed-during":
        def cb(r: Any) -> Any:
            v = r["read"]("count", count)
            env.leases.close()
            return v

        read = env.leases.read({"count": count}, entries["value"], 1, cb)
        return {"read": _outcome_code(lambda: read)}
    saved: dict[str, Any] = {}

    def cb(r: Any) -> Any:
        saved["r"] = r
        return r["read"]("count", count)

    read = env.leases.read({"count": count}, entries["value"], 1, cb)
    after = saved["r"]["read"]("count", count)
    return {"read": _outcome_code(lambda: read), "afterClose": _outcome_code(lambda: after)}


def _run_read_async_callback(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = SlotEnv(api)
    count = bigint_slot(api)
    stage = stage_one(api, env, count)
    entries = env.leases.context_entries(stage, {"count": ["quantity"]}, env.resolution(["quantity"]))
    if entries["status"] != "COMPLETE":
        raise DomainError("entries failed")
    entered = {"n": 0}

    async def async_cb(_r: Any) -> dict:
        entered["n"] += 1
        return _ok(1)

    def promise_cb(_r: Any) -> Any:
        entered["n"] += 1

        async def _reject() -> Any:
            raise DomainError("private marker")

        return _reject()

    callback = async_cb if args[0] == "async-function" else promise_cb
    read = env.leases.read({"count": count}, entries["value"], 1, callback)
    return {"read": _outcome_code(lambda: read), "entered": entered["n"]}


def _run_read_outcome_passthrough(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = SlotEnv(api)
    count = bigint_slot(api)
    stage = stage_one(api, env, count)
    entries = env.leases.context_entries(stage, {"count": ["quantity"]}, env.resolution(["quantity"]))
    if entries["status"] != "COMPLETE":
        raise DomainError("entries failed")
    read = env.leases.read({"count": count}, entries["value"], 1, lambda _r: _deny())
    return {"read": _outcome_code(lambda: read)}


def _run_read_frame_missing(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.base._numbers import is_safe_integer
    from domain_harness.region._slots import SlotLeaseScope

    mode = args[0]
    if mode == "epoch-zero":
        epoch: Any = 0
    elif mode == "epoch-not-int":
        epoch = 1.5
    else:
        epoch = 1

    def current() -> Any:
        if mode == "current-undefined":
            return None
        return {"epoch": epoch, "context": {"scope": "shop",
                                            "revisions": {"authority": "1"}, "asOf": 1}}

    leases = SlotLeaseScope(current)
    count = bigint_slot(api)
    if mode == "epoch-zero":
        staged = leases.write({"count": count}, 1, lambda w: w["put"]("count", count, JsBigInt(1)))
        if staged["status"] != "COMPLETE":
            return {"stage": _outcome_code(lambda: staged)}
        from domain_harness.decision import resolve_evidence

        resolution = resolve_evidence(
            [{"key": "quantity", "accepts": ["authority"]}],
            [{"key": "quantity", "origin": "authority", "state": "known", "value": 1,
              "source": {"id": "authority", "scope": "shop", "revision": "1"}}],
            current()["context"], {"equal": same_value}, 16)
        entries = leases.context_entries(staged["value"], {"count": ["quantity"]}, resolution)
        if entries["status"] != "COMPLETE":
            raise DomainError("entries failed")

        def cb(r: Any) -> Any:
            return r["read"]("count", count)

        read = leases.read({"count": count}, entries["value"], 1, cb)
        return {"read": _outcome_code(lambda: read)}
    if mode == "current-undefined":
        def cb(r: Any) -> Any:
            return r["read"]("count", count)

        read = leases.read({"count": count}, {}, 1, cb)
        return {"read": _outcome_code(lambda: read)}
    # viewLease 在 execute 之外调用 frame()：CURRENTNESS 以同步异常穿出（TS 同款抛出路径）。
    lease = leases.view_lease({}, 8, lambda fn: fn())
    _ = is_safe_integer
    return {"viewLease": "open", "valid": lease.valid()}


def _run_read_literal_rules(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = SlotEnv(api)
    count = bigint_slot(api)
    forged = {"id": count["id"], "accepts": count["accepts"]}
    mode = args[0]

    def ok_literal() -> Any:
        return env.leases.literal(count, JsBigInt(5))

    def unregistered_slot() -> Any:
        return env.leases.literal(forged, JsBigInt(5))

    def guard_reject() -> Any:
        return env.leases.literal(count, 1)

    def frame_change() -> Any:
        sneaky = api.create_workflow_slot("sneaky", lambda v: (env.bump(), is_js_bigint(v))[1])
        return env.leases.literal(sneaky, JsBigInt(1))

    runs = {"ok": ok_literal, "unregistered-slot": unregistered_slot,
            "guard-reject": guard_reject, "frame-change": frame_change}
    literal_outcome = runs[mode]()
    if literal_outcome["status"] != "COMPLETE":
        return {"literal": _code_of(literal_outcome)}
    entry = literal_outcome["value"]

    def cb(r: Any) -> Any:
        return r["read"]("count", count)

    read = env.leases.read({"count": count}, {"count": entry}, 1, cb)
    return {"literal": {"entry": entry_out(entry)}, "read": _outcome_code(lambda: read)}


def _run_read_retain_and_entries_current(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = SlotEnv(api)
    count = bigint_slot(api)
    stage = stage_one(api, env, count)
    entries = env.leases.context_entries(stage, {"count": ["quantity"]}, env.resolution(["quantity"]))
    if entries["status"] != "COMPLETE":
        raise DomainError("entries failed")
    before = env.leases.entries_current(entries["value"], env.current())
    env.bump()
    after = env.leases.entries_current(entries["value"], env.current())
    hit = env.leases.retain(entries["value"], {"quantity"})
    fresh = env.leases.retain(entries["value"], set())

    def read_cb(r: Any) -> Any:
        return r["read"]("count", count)

    read = env.leases.read({"count": count}, fresh["value"], 1, read_cb) \
        if fresh["status"] == "COMPLETE" else {"status": "FAILED"}
    view: Any = None
    if fresh["status"] == "COMPLETE":
        lease = env.leases.view_lease(fresh["value"], 8, lambda fn: fn())
        good = lease.reader["read"]("count", count)
        valid_after_good = lease.valid()
        bad = lease.reader["read"]("missing", count)
        view = {"validAfterGood": valid_after_good, "validAfterBad": lease.valid(),
                "good": _outcome_code(lambda: good), "bad": _outcome_code(lambda: bad)}

    def over_limit() -> Any:
        return env.leases.view_lease(entries["value"], 0, lambda fn: fn())

    return {
        "currentBefore": before,
        "currentAfterBump": after,
        "evidenceHit": _outcome_code(lambda: hit),
        "retain": _outcome_code(lambda: fresh),
        "readAfterRetain": _outcome_code(lambda: read),
        "viewLease": view,
        "viewLeaseOverLimit": _throw_info(over_limit),
    }


# ---------------------------------------------------------------- family: region-bind

async def _bind_session(api: Any, fn: Callable[[Any], Any], verify: Any = None) -> dict:
    from domain_harness.session import StandardWorkflowSession

    policy = {"maxItems": 4, "equal": same_value,
              "current": lambda: {"epoch": 1, "context": {"scope": "shop",
                                                          "revisions": {"authority": "1"}, "asOf": 1}}}
    s = StandardWorkflowSession({"maxCalls": 200, "maxSteps": 300, "maxDepth": 3},
                                {"limits": dict(CONTROL), "knowledge": policy, "current": lambda: True})
    r = await s.run(fn, completion(verify if verify is not None else (lambda _v: True)))
    return {"r": r, "s": s}


def number_entries(api: Any) -> dict:
    from domain_harness.base._numbers import is_safe_integer

    env = SlotEnv(api)
    value = api.create_workflow_slot(
        "value", lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and is_safe_integer(v))
    staged = env.leases.write({"value": value}, 1, lambda w: w["put"]("value", value, 5))
    if staged["status"] != "COMPLETE":
        raise DomainError("stage failed")
    from domain_harness.decision import resolve_evidence

    resolution = resolve_evidence(
        [{"key": "quote", "accepts": ["authority"]}],
        [{"key": "quote", "origin": "authority", "state": "known", "value": 1,
          "source": {"id": "authority", "scope": "shop", "revision": "1"}}],
        env.frame_context(), {"equal": same_value}, 4)
    entries = env.leases.context_entries(staged["value"], {"value": ["quote"]}, resolution)
    if entries["status"] != "COMPLETE":
        raise DomainError("entries failed")
    return {"env": env, "value": value, "entries": entries["value"]}


def _bind_options(env: SlotEnv) -> dict:
    return {"knowledge": {"maxItems": 4, "equal": same_value, "current": env.current},
            "current": lambda: True}


async def _run_bind_invoke_success(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.region._capabilities import invoke_capability

    built = number_entries(api)
    env, value, entries = built["env"], built["value"], built["entries"]
    fx = ctx.doubles["fx"]
    cap = _bind_capability(api, "calc", lambda v: v + 1, fx, value)
    options = _bind_options(env)
    outcome = await _bind_session(
        api, lambda root: invoke_capability(cap, [cap], {
            "root": root, "leases": env.leases, "inputs": entries, "maxBindings": 2, "options": options}))
    r = outcome["r"]
    if r["status"] != "COMPLETE":
        return {"status": r["status"], "code": r["reason"]["code"]}
    staged = r["value"]

    def cb(reader: Any) -> Any:
        return reader["read"]("value", value)

    back = env.leases.read({"value": value}, staged, 1, cb)
    return {
        "status": "COMPLETE",
        "output": {"value": back["value"]} if back["status"] == "COMPLETE"
        else {"code": back["reason"]["code"]},
        "evidenceKeys": list(staged["value"].get("evidenceKeys", ())) if "value" in staged else [],
        "sources": [{"id": s["id"], "scope": s["scope"], "revision": s["revision"]}
                    for s in staged["value"].get("sources", ())] if "value" in staged else [],
    }


def _bind_capability(api: Any, name: str, action: Any, fx: Any, integer: Any) -> Any:
    def run(input_value: Any, root: Any = None, view: Any = None) -> dict:
        fx.effect(name)
        return _ok(action(input_value))

    return api.bind_workflow_function({
        "id": name, "description": name, "inputs": {"value": integer}, "outputs": {"value": integer},
        "input": lambda reader: reader["read"]("value", integer),
        "node": {"id": name, "goal": name, "requiredKnowledge": [], "replay": "pure-read-only",
                 "before": lambda *a: _ok(None), "run": run, "after": lambda *a: _ok(None),
                 "project": lambda *a: {"effect": "none", "detail": None}},
        "output": lambda v, w: w["put"]("value", integer, v),
    })


async def _run_bind_capability_identity(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.region._capabilities import capability_data, invoke_capability

    built = number_entries(api)
    env, value, entries = built["env"], built["value"], built["entries"]
    fx = ctx.doubles["fx"]
    first = _bind_capability(api, "dup", lambda v: v, fx, value)
    second = _bind_capability(api, "dup", lambda v: v + 1, fx, value)
    forged = dict(first)
    options = _bind_options(env)

    async def invoke(cap: Any, allowed: Any) -> Any:
        outcome = await _bind_session(
            api, lambda root: invoke_capability(cap, allowed, {
                "root": root, "leases": env.leases, "inputs": entries, "maxBindings": 2,
                "options": options}))
        return outcome["r"]

    mode = args[0]
    if mode == "forged":
        r = await invoke(forged, [forged])
        return {"dataMissing": capability_data(forged) is None, "invoke": _code_of(r)}
    if mode == "same-name":
        r = await invoke(second, [first])
        return {"distinct": first is not second, "invoke": _code_of(r)}
    r = await invoke(first, [])
    return {"invoke": _code_of(r)}


def _base_binding(integer: Any) -> dict:
    def run(input_value: Any, root: Any = None, view: Any = None) -> dict:
        return _ok(input_value)

    return {
        "id": "calc", "description": "add one", "inputs": {"value": integer},
        "outputs": {"value": integer},
        "input": lambda reader: reader["read"]("value", integer),
        "node": {"id": "calc", "goal": "calc", "requiredKnowledge": [], "before": lambda *a: _ok(None),
                 "run": run, "after": lambda *a: _ok(None),
                 "project": lambda *a: {"effect": "none", "detail": None}},
        "output": lambda v, w: w["put"]("value", integer, v),
    }


def _run_bind_invalid(api: Any, ctx: Context, args: list[Any]) -> dict:
    integer = api.create_workflow_slot(
        "integer", lambda v: isinstance(v, (int, float)) and not isinstance(v, bool))
    mode = args[0]

    async def _input_async(_reader: Any) -> dict:
        return _ok(1)

    async def _output_async(_v: Any, _w: Any) -> dict:
        return _ok(None)

    patches: dict[str, Any] = {
        "id-slash": {"id": "a/b"},
        "id-long": {"id": "x" * 129},
        "description-empty": {"description": "  "},
        "input-async": {"input": _input_async},
        "output-async": {"output": _output_async},
        "model-describe-empty": {"model": {"schema": {}, "describe": ""}},
        "required-knowledge-missing": {
            "node": {"id": "calc", "goal": "calc", "before": lambda *a: _ok(None),
                     "run": lambda v, root=None, view=None: _ok(v), "after": lambda *a: _ok(None),
                     "project": lambda *a: {"effect": "none", "detail": None}}},
        "required-knowledge-over": {
            "node": {"id": "calc", "goal": "calc",
                     "requiredKnowledge": [{"key": f"k{i}", "accepts": ["authority"]} for i in range(4097)],
                     "before": lambda *a: _ok(None),
                     "run": lambda v, root=None, view=None: _ok(v), "after": lambda *a: _ok(None),
                     "project": lambda *a: {"effect": "none", "detail": None}}},
    }

    async def _create_async() -> dict:
        return _ok({})

    def region_create_async() -> Any:
        return api.bind_workflow_region({
            "id": "child", "description": "child", "inputs": {}, "outputs": {},
            "input": lambda reader: _ok(1), "output": lambda v, w: _ok(None),
            "node": {"id": "child", "goal": "child", "requiredKnowledge": [],
                     "before": lambda *a: _ok(None), "after": lambda *a: _ok(None),
                     "project": lambda *a: {"effect": "none", "detail": None}},
            "create": _create_async})

    try:
        if mode == "region-create-async":
            region_create_async()
        else:
            api.bind_workflow_function({**_base_binding(integer), **patches[mode]})
        return {"threw": False}
    except Exception as error:
        return {"threw": True, "message": str(error)}


async def _run_bind_region_required_runner(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.region._capabilities import invoke_capability

    built = number_entries(api)
    env, value = built["env"], built["value"]
    fx = ctx.doubles["fx"]
    _bind_capability(api, "leaf", lambda v: v, fx, value)
    created = {"n": 0}

    def create(input_value: Any = None) -> dict:
        created["n"] += 1
        fx.effect("create")
        return _ok({})

    region = api.bind_workflow_region({
        "id": "child", "description": "child factory", "inputs": {}, "outputs": {},
        "input": lambda reader: _ok(1), "output": lambda v, w: _ok(None),
        "node": {"id": "child", "goal": "child", "requiredKnowledge": [],
                 "before": lambda *a: _ok(None), "after": lambda *a: _ok(None),
                 "project": lambda *a: {"effect": "none", "detail": None}},
        "create": create})
    options = _bind_options(env)
    outcome = await _bind_session(
        api, lambda root: invoke_capability(region, [region], {
            "root": root, "leases": env.leases, "inputs": {}, "maxBindings": 0, "options": options}))
    return {"result": _code_of(outcome["r"])}


async def _run_bind_region_unauthorized_delegated(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.region._capabilities import invoke_capability

    built = number_entries(api)
    env, value = built["env"], built["value"]
    fx = ctx.doubles["fx"]
    child = _bind_capability(api, "leaf", lambda v: v, fx, value)
    ran = {"n": 0}

    def create(input_value: Any = None) -> dict:
        fx.effect("create")
        return _ok({
            "id": "child-def", "goal": "child", "limits": {**LIMITS, "maxDescendantDepth": 0},
            "capabilities": [child], "constraints": [],
            "knowledge": {"maxItems": 4, "equal": same_value,
                          "current": lambda: {"epoch": 1, "context": {"scope": "shop", "revisions": {}}}},
            "current": lambda: True, "requiredKnowledge": [], "optionalKnowledge": [],
            "contextSlots": {}, "layout": [],
            "refresh": lambda input_value, root, previous, writer: _ok(
                {"changed": [], "dependencies": [], "observations": [], "slotEvidence": {}}),
            "plan": lambda view, root=None: result(view, "finish"),
            "admit": lambda view, proposal: _ok(None),
            "canSkip": lambda node_id, view: _ok(None),
            "canRebind": lambda node_id, input_name, frm, to, view: _ok(None),
            "replay": "never", "complete": lambda view, root=None: _ok(1)})

    region = api.bind_workflow_region({
        "id": "child", "description": "child factory", "inputs": {}, "outputs": {},
        "input": lambda reader: _ok(1), "output": lambda v, w: _ok(None),
        "node": {"id": "child", "goal": "child", "requiredKnowledge": [],
                 "before": lambda *a: _ok(None), "after": lambda *a: _ok(None),
                 "project": lambda *a: {"effect": "none", "detail": None}},
        "create": create})

    def run_region(*_args: Any) -> Any:
        ran["n"] += 1
        return _ok(None)

    options = _bind_options(env)
    outcome = await _bind_session(
        api, lambda root: invoke_capability(region, [region], {
            "root": root, "leases": env.leases, "inputs": {}, "maxBindings": 0, "options": options,
            "delegated": [], "runRegion": run_region}))
    return {"result": _code_of(outcome["r"]), "ran": ran["n"]}


async def _run_bind_region_runner_proof_required(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.region._capabilities import invoke_capability
    from domain_harness.region._region import run_workflow_region

    built = number_entries(api)
    env, value = built["env"], built["value"]
    fx = ctx.doubles["fx"]
    options = _bind_options(env)

    def create(input_value: Any = None) -> dict:
        fx.effect("create")
        return _ok({
            "id": "child-def", "goal": "child", "limits": {**LIMITS, "maxDescendantDepth": 0},
            "capabilities": [], "constraints": [], "knowledge": dict(options["knowledge"]),
            "current": lambda: True, "requiredKnowledge": [], "optionalKnowledge": [],
            "contextSlots": {}, "layout": [],
            "refresh": lambda input_value, root, previous, writer: _ok(
                {"changed": [], "dependencies": [], "observations": [], "slotEvidence": {}}),
            "plan": lambda view, root=None: result(view, "finish"),
            "admit": lambda view, proposal: _ok(None),
            "canSkip": lambda node_id, view: _ok(None),
            "canRebind": lambda node_id, input_name, frm, to, view: _ok(None),
            "replay": "never", "complete": lambda view, root=None: _ok(7)})

    region = api.bind_workflow_region({
        "id": "child", "description": "child factory", "inputs": {}, "outputs": {"value": value},
        "input": lambda reader: _ok(1), "output": lambda v, w: w["put"]("value", value, v),
        "node": {"id": "child", "goal": "child", "requiredKnowledge": [],
                 "before": lambda *a: _ok(None), "after": lambda *a: _ok(None),
                 "project": lambda *a: {"effect": "none", "detail": None}},
        "create": create})
    # runWorkflowRegion 公开签名没有 receiveProof：基于它的 runner 无法把子证明交给工厂，
    # region encode 必须失败关死（TS-OBS-6，capabilities.ts:95）。
    outcome = await _bind_session(
        api, lambda root: invoke_capability(region, [region], {
            "root": root, "leases": env.leases, "inputs": {}, "maxBindings": 2, "options": options,
            "delegated": [],
            "runRegion": lambda child_root, definition, region_input, *rest:
                run_workflow_region(child_root, definition, region_input)}))
    return {"result": _code_of(outcome["r"])}


def _run_bind_capability_data_shape(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.region._capabilities import capability_data

    integer = api.create_workflow_slot(
        "integer", lambda v: isinstance(v, (int, float)) and not isinstance(v, bool))

    def run(input_value: Any, root: Any = None, view: Any = None) -> dict:
        return _ok(input_value)

    cap = api.bind_workflow_function({
        "id": "calc", "description": "calc", "inputs": {"value": integer}, "outputs": {"value": integer},
        "input": lambda reader: reader["read"]("value", integer),
        "node": {"id": "calc", "goal": "calc", "requiredKnowledge": [], "replay": "pure-read-only",
                 "before": lambda *a: _ok(None), "run": run, "after": lambda *a: _ok(None),
                 "project": lambda *a: {"effect": "none", "detail": None}},
        "output": lambda v, w: w["put"]("value", integer, v),
        "model": {"schema": {"type": "object"}, "describe": "model-backed"}})
    data = capability_data(cap)
    return {
        "capability": {"id": cap["id"], "kind": cap["kind"], "frozen": _object_frozen(cap)},
        "replay": data.replay,
        "inputsFrozen": _object_frozen(data.inputs),
        "inputNames": list(data.inputs.keys()),
        "modelFrozen": _object_frozen(data.model),
        "modelDescribe": data.model["describe"],
        "invokeIsFunction": callable(data.invoke),
    }




# ---------------------------------------------------------------- family: region-run

async def _run_region_case(api: Any, ctx: Context, build: Callable[[Any, Any], Any],
                           input_value: Any = UNDEFINED, initial: Any = UNDEFINED,
                           verify: Any = None, session_patch: Any = None,
                           with_runs: bool = True) -> dict:
    env = RegionEnv(api, ctx)
    env.api = api
    d = build(env, api)
    s = env.session(session_patch)
    if verify is None:
        verify = lambda _v: True  # noqa: E731

    async def action(root: Any) -> Any:
        if initial is UNDEFINED:
            return await api.run_workflow_region(root, d, input_value)
        return await api.run_workflow_region(root, d, input_value, initial)

    r = await s.run(action, completion(verify))
    out = {**region_outcome(r), "trace": region_trace(env)}
    if with_runs:
        out["runs"] = node_runs(s)
        out["skips"] = skip_count(s)
    return out


async def _run_anchor_finish(api: Any, ctx: Context, args: list[Any]) -> dict:
    def build(env: RegionEnv, api: Any) -> dict:
        read = capability(env, "read", lambda v: v + 1)

        def plan(view: Any, root: Any = None) -> dict:
            return result(view, "finish" if accepted(view, "read") else "continue")

        def complete(view: Any, root: Any = None) -> Any:
            return view["reader"]["read"](f"{id_of(view, 'read')}/value", env.integer)

        return env.region({
            "capabilities": [read],
            "layout": [{"kind": "anchor", "id": "read",
                        "node": {"alias": "a", "capability": "read", "input": {"value": ctx_ref("quote")}}}],
            "plan": plan, "complete": complete,
        })

    return await _run_region_case(api, ctx, build, verify=lambda v: v == 6)


async def _run_insert_rebind_edit(api: Any, ctx: Context, args: list[Any]) -> dict:
    def build(env: RegionEnv, api: Any) -> dict:
        read = capability(env, "read", lambda v: v + 1)
        double = capability(env, "double", lambda v: v * 2)
        final = capability(env, "final", lambda v: v + 1)
        edited = {"flag": False}

        def plan(view: Any, root: Any = None) -> dict:
            if not edited["flag"] and accepted(view, "read"):
                edited["flag"] = True
                return result(view, "continue", [
                    {"kind": "insert", "gap": "flex",
                     "node": {"alias": "b", "capability": "double",
                              "input": {"value": ref(id_of(view, "read"))}}},
                    {"kind": "rebind", "node": id_of(view, "final"), "input": "value", "to": ref("b")}])
            return result(view, "finish" if accepted(view, "final") else "continue")

        def complete(view: Any, root: Any = None) -> Any:
            return view["reader"]["read"](f"{id_of(view, 'final')}/value", env.integer)

        return env.region({
            "capabilities": [read, double, final],
            "layout": [
                {"kind": "anchor", "id": "read",
                 "node": {"alias": "a", "capability": "read", "input": {"value": ctx_ref("quote")}}},
                {"kind": "gap", "id": "flex", "templates": [], "seed": []},
                {"kind": "anchor", "id": "final",
                 "node": {"alias": "c", "capability": "final", "input": {"value": ref("a")}}}],
            "plan": plan, "complete": complete,
        })

    return await _run_region_case(api, ctx, build, verify=lambda v: v == 13)


async def _run_reuse_move_skip_remove(api: Any, ctx: Context, args: list[Any]) -> dict:
    def build(env: RegionEnv, api: Any) -> dict:
        read = capability(env, "read", lambda v: v + 1)
        extra = capability(env, "extra", lambda v: v * 3)
        final = capability(env, "final", lambda v: v + 1)
        edited = {"flag": False}

        def plan(view: Any, root: Any = None) -> dict:
            if not edited["flag"]:
                edited["flag"] = True
                seed = id_of(view, "extra")
                return result(view, "continue", [
                    {"kind": "reuse", "gap": "flex", "template": "template", "alias": "one"},
                    {"kind": "reuse", "gap": "flex", "template": "template", "alias": "two",
                     "before": "one"},
                    {"kind": "move", "node": "one", "before": "two"},
                    {"kind": "skip", "node": seed},
                    {"kind": "remove", "node": "two"},
                    {"kind": "rebind", "node": id_of(view, "final"), "input": "value",
                     "to": ref("one")}])
            return result(view, "finish" if accepted(view, "final") else "continue")

        def complete(view: Any, root: Any = None) -> Any:
            return view["reader"]["read"](f"{id_of(view, 'final')}/value", env.integer)

        return env.region({
            "capabilities": [read, extra, final],
            "layout": [
                {"kind": "anchor", "id": "read",
                 "node": {"alias": "a", "capability": "read", "input": {"value": ctx_ref("quote")}}},
                {"kind": "gap", "id": "flex",
                 "templates": [{"alias": "template", "capability": "extra",
                                "input": {"value": literal(2)}}], "seed": ["template"]},
                {"kind": "anchor", "id": "final",
                 "node": {"alias": "c", "capability": "final", "input": {"value": ctx_ref("quote")}}}],
            "plan": plan, "complete": complete,
        })

    return await _run_region_case(api, ctx, build, verify=lambda v: v == 7)


async def _run_feedback_reopens_affected(api: Any, ctx: Context, args: list[Any]) -> dict:
    def build(env: RegionEnv, api: Any) -> dict:
        vehicle = capability(env, "vehicle", lambda v: v)
        quote = capability(env, "quote", lambda v: v * 2)
        final = capability(env, "final", lambda v: v + 1)
        asked = {"flag": False}

        def plan(view: Any, root: Any = None) -> dict:
            if accepted(view, "final") and not asked["flag"]:
                asked["flag"] = True
                return result(view, "clarify")
            return result(view, "finish" if accepted(view, "final") else "continue")

        def complete(view: Any, root: Any = None) -> Any:
            return view["reader"]["read"](f"{id_of(view, 'final')}/value", env.integer)

        return env.region({
            "capabilities": [vehicle, quote, final],
            "layout": [
                {"kind": "anchor", "id": "vehicle",
                 "node": {"alias": "a", "capability": "vehicle", "input": {"value": ctx_ref("vehicle")}}},
                {"kind": "anchor", "id": "quote",
                 "node": {"alias": "b", "capability": "quote", "input": {"value": ctx_ref("quote")}}},
                {"kind": "anchor", "id": "final",
                 "node": {"alias": "c", "capability": "final", "input": {"value": ref("b")}}}],
            "plan": plan, "clarify": clarify_interaction(env, 3), "complete": complete,
        })

    return await _run_region_case(api, ctx, build, verify=lambda v: v == 7)


async def _run_nested_child_regions(api: Any, ctx: Context, args: list[Any]) -> dict:
    fx = ctx.doubles["fx"]
    env = RegionEnv(api, ctx)
    env.api = api

    def bundle_guard(v: Any) -> bool:
        return (isinstance(v, dict) and "quantity" in v and is_js_bigint(v["quantity"])
                and "date" in v and isinstance(v["date"], datetime) and v["date"].tzinfo is not None)

    bundle = api.create_workflow_slot("bundle", bundle_guard)
    value = {"quantity": JsBigInt(9007199254740993), "date": epoch0()}

    def leaf_run(input_value: Any, root: Any = None, view: Any = None) -> dict:
        fx.effect("leaf")
        return _ok(input_value)

    leaf = api.bind_workflow_function({
        "id": "leaf", "description": "native leaf", "inputs": {"value": bundle},
        "outputs": {"value": bundle},
        "input": lambda reader: reader["read"]("value", bundle),
        "node": {"id": "leaf", "goal": "native leaf", "requiredKnowledge": [],
                 "before": lambda *a: _ok(None), "run": leaf_run, "after": lambda *a: _ok(None),
                 "project": lambda *a: {"effect": "none", "detail": None}},
        "output": lambda v, w: w["put"]("value", bundle, v)})

    def make(name: str, inner: Any, delegated: Any, depth: int) -> dict:
        definition = env.region({})
        definition.update({
            "id": name, "goal": name, "current": lambda: True,
            "limits": {**LIMITS, "maxDescendantDepth": depth}, "capabilities": delegated,
            "contextSlots": {"value": bundle},
            "layout": [{"kind": "anchor", "id": "call",
                        "node": {"alias": "call", "capability": inner["id"],
                                 "input": {"value": ctx_ref("value")}}}],
        })

        def refresh(input_value: Any, root: Any, previous: Any, writer: Any) -> dict:
            written = writer["put"]("value", bundle, input_value)
            if written["status"] != "COMPLETE":
                return written
            return _ok({
                "changed": [],
                "dependencies": [{"key": "vehicle", "dependsOn": []},
                                 {"key": "quote", "dependsOn": []}],
                "observations": [
                    {"key": "vehicle", "origin": "authority", "state": "known", "value": input_value,
                     "source": {"id": "vehicle", "scope": "shop", "revision": "1"}},
                    {"key": "quote", "origin": "authority", "state": "known", "value": 5,
                     "source": {"id": "quote", "scope": "shop", "revision": "1"}}],
                "slotEvidence": {"value": ["vehicle"]}})

        def plan(view: Any, root: Any = None) -> dict:
            return result(view, "finish" if accepted(view, inner["id"]) else "continue")

        def complete(view: Any, root: Any = None) -> Any:
            return view["reader"]["read"](f"{id_of(view, inner['id'])}/value", bundle)

        definition["refresh"] = refresh
        definition["plan"] = plan
        definition["complete"] = complete
        return definition

    def wrap(name: str, inner: Any, delegated: Any, depth: int) -> Any:
        def create(input_value: Any = None) -> dict:
            fx.effect(name)
            return _ok(make(name, inner, delegated, depth))

        return api.bind_workflow_region({
            "id": name, "description": name, "inputs": {"value": bundle},
            "outputs": {"value": bundle},
            "input": lambda reader: reader["read"]("value", bundle),
            "output": lambda v, w: w["put"]("value", bundle, v),
            "node": {"id": name, "goal": name, "requiredKnowledge": [],
                     "before": lambda *a: _ok(None), "after": lambda *a: _ok(None),
                     "project": lambda *a: {"effect": "none", "detail": None}},
            "create": create})

    grandchild = wrap("grandchild", leaf, [leaf], 0)
    child = wrap("child", grandchild, [grandchild, leaf], 1)
    d = make("outer", child, [child, grandchild, leaf], 2)
    s = env.session()

    async def action(root: Any) -> Any:
        return await api.run_workflow_region(root, d, value)

    r = await s.run(action, completion(lambda v: v is value))
    return {**region_outcome(r), "trace": region_trace(env),
            "runs": node_runs(s), "skips": skip_count(s)}


async def _run_initial_seed_after_gap(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = RegionEnv(api, ctx)
    env.api = api
    read = capability(env, "read", lambda v: v + 1)

    def plan(view: Any, root: Any = None) -> dict:
        return result(view, "finish" if accepted(view, "read") else "continue")

    def complete(view: Any, root: Any = None) -> Any:
        return view["reader"]["read"](f"{id_of(view, 'read')}/value", env.integer)

    d = env.region({
        "capabilities": [read],
        "layout": [{"kind": "gap", "id": "flex", "templates": [], "seed": []}],
        "plan": plan, "complete": complete,
    })
    s = env.session()
    initial = [{"alias": "x", "capability": "read", "input": {"value": literal(3)}}]

    async def action(root: Any) -> Any:
        return await api.run_workflow_region(root, d, UNDEFINED, initial)

    r = await s.run(action, completion(lambda v: v == 4))
    return {**region_outcome(r), "trace": region_trace(env),
            "runs": node_runs(s), "skips": skip_count(s)}


async def _run_no_progress_limit(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = RegionEnv(api, ctx)
    env.api = api
    d = env.region({"plan": lambda view, root=None: result(view, "continue")})
    s = env.session()

    async def action(root: Any) -> Any:
        return await api.run_workflow_region(root, d, UNDEFINED)

    r = await s.run(action, completion(lambda _v: True))
    return {**region_outcome(r), "trace": region_trace(env)}


async def _run_clarify_without_callback(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = RegionEnv(api, ctx)
    env.api = api
    d = env.region({"plan": lambda view, root=None: result(view, "clarify")})
    s = env.session()

    async def action(root: Any) -> Any:
        return await api.run_workflow_region(root, d, UNDEFINED)

    r = await s.run(action, completion(lambda _v: True))
    return {**region_outcome(r), "trace": region_trace(env)}


async def _run_premature_finish(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = RegionEnv(api, ctx)
    env.api = api
    read = capability(env, "read", lambda v: v)
    d = env.region({
        "capabilities": [read],
        "layout": [{"kind": "anchor", "id": "read",
                    "node": {"alias": "a", "capability": "read", "input": {"value": ctx_ref("quote")}}}],
        "plan": lambda view, root=None: result(view, "finish")})
    s = env.session()

    async def action(root: Any) -> Any:
        return await api.run_workflow_region(root, d, UNDEFINED)

    r = await s.run(action, completion(lambda _v: True))
    return {**region_outcome(r), "trace": region_trace(env),
            "runs": node_runs(s), "skips": skip_count(s)}


async def _run_definition_invalid(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = RegionEnv(api, ctx)
    env.api = api
    mode = args[0]
    bad_limits = {**LIMITS, "maxCandidateBytes": 0}
    if mode == "limits-bad":
        d = env.region({"limits": bad_limits})
    elif mode == "missing-callback":
        d = env.region({})
        del d["admit"]
    elif mode == "knowledge-oversize":
        d = env.region({"requiredKnowledge": [
            {"key": "a", "accepts": ["authority"]}, {"key": "b", "accepts": ["authority"]},
            {"key": "c", "accepts": ["authority"]}]})
    elif mode == "bad-replay":
        d = env.region({"replay": "sometimes"})
    else:
        raise DomainError(f"unknown mode {mode}")
    s = env.session()

    async def action(root: Any) -> Any:
        return await api.run_workflow_region(root, d, UNDEFINED)

    r = await s.run(action, completion(lambda _v: True))
    return {**region_outcome(r), "trace": region_trace(env)}


async def _run_work_budget_starved(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = RegionEnv(api, ctx)
    env.api = api
    d = env.region({})
    s = env.session({"limits": {**CONTROL, "maxWork": 150000}})
    # refresh 单阶段需要约 206k 工作单位；150000 在根准入（约 99k）成功之后饿死它。

    async def action(root: Any) -> Any:
        return await api.run_workflow_region(root, d, UNDEFINED)

    r = await s.run(action, completion(lambda _v: True))
    return {**region_outcome(r), "trace": region_trace(env)}


async def _run_abort_mid_run(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.session._resource import SessionAbortController

    env = RegionEnv(api, ctx)
    env.api = api
    controller = SessionAbortController()
    seen = {"n": 0}
    read = capability(env, "read", lambda v: v + 1)
    double = capability(env, "double", lambda v: v * 2)
    edited = {"flag": False}

    def plan(view: Any, root: Any = None) -> dict:
        if not edited["flag"] and accepted(view, "read"):
            edited["flag"] = True
            return result(view, "continue", [
                {"kind": "insert", "gap": "flex",
                 "node": {"alias": "b", "capability": "double",
                          "input": {"value": ref(id_of(view, "read"))}}}])
        return result(view, "finish" if accepted(view, "double") else "continue")

    def complete(view: Any, root: Any = None) -> Any:
        return view["reader"]["read"](f"{id_of(view, 'double')}/value", env.integer)

    d = env.region({
        "capabilities": [read, double],
        "layout": [
            {"kind": "anchor", "id": "read",
             "node": {"alias": "a", "capability": "read", "input": {"value": ctx_ref("quote")}}},
            {"kind": "gap", "id": "flex", "templates": [], "seed": []}],
        "plan": plan, "complete": complete,
    })

    def observe(record: Any) -> None:
        env.trace.append(record)
        if env.log is not None and record.get("kind") == "region":
            seen["n"] += 1
            env.log.log("region", {"seq": record["seq"], "action": record["action"],
                                   "reason": record["reason"]})
            controller.abort()

    s = env.session({"signal": controller.signal, "observe": observe})

    async def action(root: Any) -> Any:
        return await api.run_workflow_region(root, d, UNDEFINED)

    r = await s.run(action, completion(lambda _v: True))
    return {**region_outcome(r), "trace": region_trace(env), "eventsSeen": seen["n"],
            "runs": node_runs(s), "skips": skip_count(s)}


# ---------------------------------------------------------------- family: region-proposal

def _proposal_limits() -> dict:
    return dict(LIMITS)


def _run_proposal_candidate_copy(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.region._common import is_frozen, is_plain_object
    from domain_harness.region._proposal import candidate

    out = candidate({"a": 1, "b": [True, None, "x"]}, _proposal_limits())
    return {
        "frozen": is_frozen(out),
        "arrayFrozen": is_frozen(out["b"]),
        "nullProto": is_plain_object(out),
        "equal": out["a"] == 1 and out["b"][0] is True and out["b"][1] is None and out["b"][2] == "x",
    }


def _run_proposal_candidate_limits(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.region._proposal import candidate

    mode = args[0]
    if mode == "bytes":
        return _throw_info(lambda: candidate({"s": "x" * 20000}, _proposal_limits()))
    if mode == "bytes-sum":
        return _throw_info(lambda: candidate(
            {f"k{i}": "y" * 16 for i in range(2000)}, _proposal_limits()))
    if mode == "depth":
        node: Any = 1
        for _ in range(20):
            node = [node]
        return _throw_info(lambda: candidate(node, _proposal_limits()))
    if mode == "items":
        return _throw_info(lambda: candidate(list(range(2000)), _proposal_limits()))
    if mode == "array-oversize":
        return _throw_info(lambda: candidate({"n": 2000, "list": list(range(2000))},
                                             _proposal_limits()))
    raise DomainError(f"unknown mode {mode}")


def _run_proposal_candidate_cycle(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.region._proposal import candidate

    if args[0] == "self":
        obj: dict[str, Any] = {"v": 1}
        obj["self"] = obj
        return _throw_info(lambda: candidate(obj, _proposal_limits()))
    shared = {"v": 1}
    return _throw_info(lambda: candidate({"a": shared, "b": shared}, _proposal_limits()))


def _run_proposal_candidate_values(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.region._proposal import candidate

    class _AccessorOwner:
        @property
        def x(self) -> int:  # noqa: D401 - 模拟 JS getter
            return 1

    runs: dict[str, Callable[[], Any]] = {
        "function": lambda: candidate({"f": lambda: 1}, _proposal_limits()),
        "proxy": lambda: candidate(_AccessorOwner(), _proposal_limits()),
        "accessor": lambda: candidate(_AccessorOwner(), _proposal_limits()),
        "undefined": lambda: candidate({"x": UNDEFINED}, _proposal_limits()),
        "bigint": lambda: candidate({"x": JsBigInt(1)}, _proposal_limits()),
        "nonfinite": lambda: candidate({"x": float("inf")}, _proposal_limits()),
    }
    return _throw_info(runs[args[0]])


def _run_proposal_candidate_unsafe_keys(api: Any, ctx: Context, args: list[Any]) -> dict:
    import json as _json

    from domain_harness.region._proposal import candidate

    def proto_define() -> Any:
        return candidate({"__proto__": 1}, _proposal_limits())

    def proto_parse() -> Any:
        return candidate(_json.loads('{"__proto__": 1}'), _proposal_limits())

    runs: dict[str, Callable[[], Any]] = {
        "constructor": lambda: candidate({"constructor": 1}, _proposal_limits()),
        "prototype": lambda: candidate({"prototype": 1}, _proposal_limits()),
        "proto-define": proto_define,
        "proto-parse": proto_parse,
        "long-key": lambda: candidate({("k" + "x" * 20000): 1}, _proposal_limits()),
    }
    return _throw_info(runs[args[0]])


def _run_proposal_fields(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.region._common import is_frozen
    from domain_harness.region._proposal import proposal

    base = {"runId": "run-1", "regionId": "region-1", "planRevision": 0, "factRevision": 1,
            "edits": [], "action": "continue"}
    mode = args[0]
    if mode == "ok":
        fn: Callable[[], Any] = lambda: proposal(dict(base), _proposal_limits())  # noqa: E731
    elif mode == "missing-field":
        fn = lambda: proposal({**base, "factRevision": UNDEFINED}, _proposal_limits())  # noqa: E731
    elif mode == "extra-field":
        fn = lambda: proposal({**base, "oops": 1}, _proposal_limits())  # noqa: E731
    elif mode == "bad-action":
        fn = lambda: proposal({**base, "action": "pause"}, _proposal_limits())  # noqa: E731
    elif mode == "edits-over":
        fn = lambda: proposal({**base, "edits": [{"kind": "skip", "node": "n1"} for _ in range(9)]},
                              _proposal_limits())
    elif mode == "plan-not-int":
        fn = lambda: proposal({**base, "planRevision": 1.5}, _proposal_limits())  # noqa: E731
    elif mode == "runid-not-opaque":
        fn = lambda: proposal({**base, "runId": "has space"}, _proposal_limits())  # noqa: E731
    else:
        raise DomainError(f"unknown mode {mode}")
    try:
        out = fn()
        return {"ok": True, "action": out["action"], "frozen": is_frozen(out)}
    except Exception as error:
        return {"ok": False, "message": str(error)}


def _run_proposal_slot_binding_rules(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.region._proposal import proposal

    base = {"runId": "run-1", "regionId": "region-1", "planRevision": 0, "factRevision": 1,
            "action": "continue"}
    to = {
        "literal-ok": {"kind": "literal", "value": 5},
        "context-proto-name": {"kind": "context", "slot": "__proto__"},
        "context-slash": {"kind": "context", "slot": "a/b"},
        "unknown-kind": {"kind": "mystery"},
        "context-extra-field": {"kind": "context", "slot": "q", "extra": 1},
        "result-bad-node": {"kind": "result", "node": "not ok!", "slot": "v"},
        "result-ok": {"kind": "result", "node": "n1", "slot": "v"},
    }
    try:
        out = proposal({**base, "edits": [{"kind": "rebind", "node": "n1", "input": "value",
                                           "to": to[args[0]]}]}, _proposal_limits())
        return {"ok": True, "to": dict(out["edits"][0]["to"])}
    except Exception as error:
        return {"ok": False, "message": str(error)}


def _run_proposal_node_proposal_rules(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.base._sentinel import is_undefined as _und
    from domain_harness.region._proposal import node_proposal

    mode = args[0]
    runs: dict[str, Callable[[], Any]] = {
        "ok": lambda: node_proposal({"alias": "a", "capability": "c", "input": {}}, _proposal_limits()),
        "alias-not-opaque": lambda: node_proposal(
            {"alias": "bad alias", "capability": "c", "input": {}}, _proposal_limits()),
        "input-not-object": lambda: node_proposal(
            {"alias": "a", "capability": "c", "input": []}, _proposal_limits()),
        "initial-nested": lambda: node_proposal(
            {"alias": "r", "capability": "region", "input": {},
             "initial": [{"alias": "x", "capability": "leaf", "input": {}}]}, _proposal_limits()),
        "initial-over-max": lambda: node_proposal(
            {"alias": "r", "capability": "region", "input": {},
             "initial": [{"alias": f"x{i}", "capability": "leaf", "input": {}}
                         for i in range(41)]}, _proposal_limits()),
    }
    try:
        out = runs[mode]()
        initial = out.get("initial")
        return {"ok": True, "alias": out["alias"],
                "initial": None if initial is None or _und(initial) else len(initial)}
    except Exception as error:
        return {"ok": False, "message": str(error)}


async def _run_proposal_invalid_batch_atomic(api: Any, ctx: Context, args: list[Any]) -> dict:
    def build(env: RegionEnv, api: Any) -> dict:
        read = capability(env, "read", lambda v: v)
        final = capability(env, "final", lambda v: v)

        def plan(view: Any, root: Any = None) -> dict:
            return result(view, "continue", [
                {"kind": "reuse", "gap": "flex", "template": "seed", "alias": "new"},
                {"kind": "remove", "node": id_of(view, "read")}])

        return env.region({
            "capabilities": [read, final],
            "layout": [
                {"kind": "gap", "id": "flex",
                 "templates": [{"alias": "seed", "capability": "read",
                                "input": {"value": ctx_ref("quote")}}], "seed": ["seed"]},
                {"kind": "anchor", "id": "anchor",
                 "node": {"alias": "b", "capability": "final", "input": {"value": ref("seed")}}}],
            "plan": plan, "complete": lambda view, root=None: _ok(1)})

    return await _run_region_case(api, ctx, build)


async def _run_proposal_edit_rejections(api: Any, ctx: Context, args: list[Any]) -> dict:
    mode = args[0]

    def build(env: RegionEnv, api: Any) -> dict:
        read = capability(env, "read", lambda v: v)
        extra = capability(env, "extra", lambda v: v * 3)
        if mode == "gap-behind-cursor":
            layout = [
                {"kind": "gap", "id": "early",
                 "templates": [{"alias": "t", "capability": "extra", "input": {"value": literal(1)}}],
                 "seed": []},
                {"kind": "anchor", "id": "read",
                 "node": {"alias": "a", "capability": "read", "input": {"value": ctx_ref("quote")}}}]
        else:
            layout = [
                {"kind": "anchor", "id": "read",
                 "node": {"alias": "a", "capability": "read", "input": {"value": ctx_ref("quote")}}},
                {"kind": "gap", "id": "flex",
                 "templates": [{"alias": "t", "capability": "extra", "input": {"value": literal(1)}}],
                 "seed": ["t"]}]

        def edits(view: Any) -> list:
            if mode == "gap-behind-cursor":
                return [{"kind": "insert", "gap": "early",
                         "node": {"alias": "n", "capability": "extra",
                                  "input": {"value": literal(1)}}}]
            if mode == "template-missing":
                return [{"kind": "reuse", "gap": "flex", "template": "nope", "alias": "n"}]
            if mode == "skip-required":
                return [{"kind": "skip", "node": id_of(view, "read")}]
            if mode == "move-stale":
                return [{"kind": "skip", "node": id_of(view, "extra")},
                        {"kind": "move", "node": id_of(view, "extra")}]
            if mode == "rebind-missing-input":
                return [{"kind": "rebind", "node": id_of(view, "read"), "input": "nope",
                         "to": literal(1)}]
            return [{"kind": "insert", "gap": "flex", "before": id_of(view, "read"),
                     "node": {"alias": "n", "capability": "extra", "input": {"value": literal(1)}}}]

        def plan(view: Any, root: Any = None) -> dict:
            if accepted(view, "read"):
                return result(view, "continue", edits(view))
            return result(view, "continue")

        return env.region({
            "capabilities": [read, extra], "layout": layout, "plan": plan,
            "complete": lambda view, root=None: _ok(1)})

    return await _run_region_case(api, ctx, build)


# ---------------------------------------------------------------- family: region-model

async def _run_region_model_case(api: Any, ctx: Context, build: Callable[[Any, Any], Any],
                                 verify: Any = None, with_planned: bool = False) -> dict:
    env = RegionEnv(api, ctx)
    env.api = api
    d = build(env, api)
    s = env.session()
    if verify is None:
        verify = lambda _v: True  # noqa: E731

    async def action(root: Any) -> Any:
        return await api.run_workflow_region(root, d, UNDEFINED)

    r = await s.run(action, completion(verify))
    out = {**region_outcome(r), "trace": region_trace(env),
           "runs": node_runs(s), "skips": skip_count(s)}
    return out


async def _run_model_native_plan_success(api: Any, ctx: Context, args: list[Any]) -> dict:
    def build(env: RegionEnv, api: Any) -> dict:
        calc = model_capability(env, "calc", lambda v: v + 1)

        def plan(view: Any, root: Any = None) -> dict:
            return result(view, "finish" if accepted(view, "calc") else "continue")

        def complete(view: Any, root: Any = None) -> Any:
            return view["reader"]["read"](f"{id_of(view, 'calc')}/value", env.integer)

        return env.region({
            "capabilities": [calc],
            "layout": [{"kind": "anchor", "id": "calc",
                        "node": {"alias": "a", "capability": "calc",
                                 "input": {"value": ctx_ref("quote")}}}],
            "plan": plan, "complete": complete})

    return await _run_region_model_case(api, ctx, build, verify=lambda v: v == 6)


def _register_model_output(env: RegionEnv, wire: Any, root: Any, raw: dict) -> None:
    """登记模型输出；**真 ``ModelTurn``**（可弱引用）由 ``RegionEnv.turns`` 持有
    （RV-M01-5 寿命口径：登记表条目随 turn 存活期消失）。"""
    from domain_harness.model import ModelTurn

    turn = ModelTurn(requestId="req-1", attempt=1, text="", json=raw)
    wire.register_model_json(turn, root.run_id, root.scope_id, wire.model_plan(root))
    env.turns.append(turn)


async def _run_model_plan_success(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.model import _wire as wire

    def build(env: RegionEnv, api: Any) -> dict:
        calc = model_capability(env, "calc", lambda v: v + 1)
        planned = {"flag": False}

        def plan(view: Any, root: Any = None) -> dict:
            if planned["flag"]:
                return result(view, "finish" if accepted(view, "calc") else "continue")
            planned["flag"] = True
            raw = {"runId": view["runId"], "regionId": view["regionId"],
                   "planRevision": view.get("planRevision") or 0,
                   "factRevision": view["factRevision"], "action": "continue",
                   "edits": [{"kind": "insert", "gap": "flex",
                              "node": {"alias": "m", "capability": "calc",
                                       "input": {"value": literal(1)}}}]}
            _register_model_output(env, wire, root, raw)
            return _ok({"source": "model", "proposal": raw,
                        "access": {"capabilities": ["calc"], "contextSlots": ["quote"],
                                   "resultSlots": []}})

        def complete(view: Any, root: Any = None) -> Any:
            return view["reader"]["read"](f"{id_of(view, 'calc')}/value", env.integer)

        return env.region({
            "capabilities": [calc],
            "layout": [{"kind": "gap", "id": "flex", "templates": [], "seed": []}],
            "plan": plan, "complete": complete})

    return await _run_region_model_case(api, ctx, build, verify=lambda v: v == 2)


async def _run_model_access_denied(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.model import _wire as wire

    mode = args[0]

    def build(env: RegionEnv, api: Any) -> dict:
        calc = model_capability(env, "calc", lambda v: v + 1)

        def plan(view: Any, root: Any = None) -> dict:
            raw = {"runId": view["runId"], "regionId": view["regionId"],
                   "planRevision": view.get("planRevision") or 0,
                   "factRevision": view["factRevision"], "action": "continue",
                   "edits": [{"kind": "insert", "gap": "flex",
                              "node": {"alias": "m", "capability": "calc",
                                       "input": {"value": ctx_ref("quote") if mode == "unprojected-slot"
                                                 else literal(1)}}}]}
            _register_model_output(env, wire, root, raw)
            return _ok({"source": "model", "proposal": raw, "access": {
                "capabilities": [] if mode == "unprojected-capability" else ["calc"],
                "contextSlots": [] if mode == "unprojected-slot" else ["quote"],
                "resultSlots": []}})

        return env.region({
            "capabilities": [calc],
            "layout": [{"kind": "gap", "id": "flex", "templates": [], "seed": []}],
            "plan": plan, "complete": lambda view, root=None: _ok(1)})

    return await _run_region_model_case(api, ctx, build)


async def _run_model_relabeled_native(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.model import _wire as wire

    def build(env: RegionEnv, api: Any) -> dict:
        calc = model_capability(env, "calc", lambda v: v)

        def plan(view: Any, root: Any = None) -> dict:
            raw = {"runId": view["runId"], "regionId": view["regionId"],
                   "planRevision": view.get("planRevision") or 0,
                   "factRevision": view["factRevision"], "action": "finish", "edits": []}
            _register_model_output(env, wire, root, raw)
            return _ok({"source": "native", "proposal": raw})

        return env.region({
            "capabilities": [calc],
            "layout": [{"kind": "gap", "id": "flex", "templates": [], "seed": []}],
            "plan": plan, "complete": lambda view, root=None: _ok(1)})

    return await _run_region_model_case(api, ctx, build)


async def _run_model_forged_object(api: Any, ctx: Context, args: list[Any]) -> dict:
    def build(env: RegionEnv, api: Any) -> dict:
        calc = model_capability(env, "calc", lambda v: v)

        def plan(view: Any, root: Any = None) -> dict:
            raw = {"runId": view["runId"], "regionId": view["regionId"],
                   "planRevision": view.get("planRevision") or 0,
                   "factRevision": view["factRevision"], "action": "finish", "edits": []}
            return _ok({"source": "model", "proposal": raw,
                        "access": {"capabilities": ["calc"], "contextSlots": ["quote"],
                                   "resultSlots": []}})

        return env.region({
            "capabilities": [calc],
            "layout": [{"kind": "gap", "id": "flex", "templates": [], "seed": []}],
            "plan": plan, "complete": lambda view, root=None: _ok(1)})

    return await _run_region_model_case(api, ctx, build)


async def _run_model_single_consumption(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.model import _wire as wire

    planned_counter = {"n": 0}

    def build(env: RegionEnv, api: Any) -> dict:
        calc = model_capability(env, "calc", lambda v: v + 1)
        raw_holder: dict[str, Any] = {"raw": None}

        def plan(view: Any, root: Any = None) -> dict:
            planned_counter["n"] += 1
            if planned_counter["n"] == 1:
                raw = {"runId": view["runId"], "regionId": view["regionId"],
                       "planRevision": view.get("planRevision") or 0,
                       "factRevision": view["factRevision"], "action": "continue",
                       "edits": [{"kind": "insert", "gap": "flex",
                                  "node": {"alias": "m", "capability": "calc",
                                           "input": {"value": literal(1)}}}]}
                raw_holder["raw"] = raw
                _register_model_output(env, wire, root, raw)
                return _ok({"source": "model", "proposal": raw,
                            "access": {"capabilities": ["calc"], "contextSlots": ["quote"],
                                       "resultSlots": []}})
            # 同一对象、不再登记：第一次 choose 已消费。
            return _ok({"source": "model", "proposal": raw_holder["raw"],
                        "access": {"capabilities": ["calc"], "contextSlots": ["quote"],
                                   "resultSlots": []}})

        return env.region({
            "capabilities": [calc],
            "layout": [{"kind": "gap", "id": "flex", "templates": [], "seed": []}],
            "plan": plan, "complete": lambda view, root=None: _ok(1)})

    out = await _run_region_model_case(api, ctx, build)
    out["planned"] = planned_counter["n"]
    return out


async def _run_model_foreign_scope(api: Any, ctx: Context, args: list[Any]) -> dict:
    from domain_harness.model import _wire as wire

    def build(env: RegionEnv, api: Any) -> dict:
        calc = model_capability(env, "calc", lambda v: v)

        def plan(view: Any, root: Any = None) -> dict:
            raw = {"runId": view["runId"], "regionId": view["regionId"],
                   "planRevision": view.get("planRevision") or 0,
                   "factRevision": view["factRevision"], "action": "finish", "edits": []}
            from domain_harness.model import ModelTurn

            turn = ModelTurn(requestId="req-1", attempt=1, text="", json=raw)
            wire.register_model_json(turn, "other-run", root.scope_id, wire.model_plan(root))
            env.turns.append(turn)
            return _ok({"source": "model", "proposal": raw,
                        "access": {"capabilities": ["calc"], "contextSlots": ["quote"],
                                   "resultSlots": []}})

        return env.region({
            "capabilities": [calc],
            "layout": [{"kind": "gap", "id": "flex", "templates": [], "seed": []}],
            "plan": plan, "complete": lambda view, root=None: _ok(1)})

    return await _run_region_model_case(api, ctx, build)


# ---------------------------------------------------------------- family: region-failure-channels

async def _run_failure_controlled_stop(api: Any, ctx: Context, args: list[Any]) -> dict:
    def build(env: RegionEnv, api: Any) -> dict:
        read = capability(env, "read", lambda v: v)
        return env.region({
            "capabilities": [read],
            "layout": [{"kind": "anchor", "id": "read",
                        "node": {"alias": "a", "capability": "read",
                                 "input": {"value": ctx_ref("quote")}}}],
            "plan": lambda view, root=None: result(view, "stop")})

    return await _run_region_case(api, ctx, build)


async def _run_failure_sync_throw_swallowed(api: Any, ctx: Context, args: list[Any]) -> dict:
    mode = args[0]

    def build(env: RegionEnv, api: Any) -> dict:
        read = capability(env, "read", lambda v: v)
        if mode == "layout-bad-kind":
            return env.region({
                "capabilities": [read],
                "layout": [{"kind": "circle", "id": "weird",
                            "node": {"alias": "a", "capability": "read", "input": {}}}],
                "complete": lambda view, root=None: _ok(1)})
        return env.region({
            "capabilities": [read],
            "plan": lambda view, root=None: _ok({"source": "native", "proposal": {
                "runId": view["runId"], "regionId": view["regionId"],
                "planRevision": view.get("planRevision") or 0,
                "factRevision": view["factRevision"], "action": "finish"}}),
            "complete": lambda view, root=None: _ok(1)})

    # TS 此族只投影 outcome + trace（无 runs/skips）。
    return await _run_region_case(api, ctx, build, with_runs=False)


async def _run_failure_stale_revision(api: Any, ctx: Context, args: list[Any]) -> dict:
    def build(env: RegionEnv, api: Any) -> dict:
        read = capability(env, "read", lambda v: v)
        return env.region({
            "capabilities": [read],
            "layout": [{"kind": "anchor", "id": "read",
                        "node": {"alias": "a", "capability": "read",
                                 "input": {"value": ctx_ref("quote")}}}],
            "plan": lambda view, root=None: _ok({"source": "native", "proposal": {
                "runId": view["runId"], "regionId": view["regionId"],
                "planRevision": view.get("planRevision") or 0,
                "factRevision": view["factRevision"] + 1, "action": "finish", "edits": []}}),
            "complete": lambda view, root=None: _ok(1)})

    return await _run_region_case(api, ctx, build)


async def _run_failure_committed_stale(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = RegionEnv(api, ctx)
    env.api = api
    read = capability(env, "read", lambda v: v, {"effect": "committed"})
    asked = {"flag": False}

    def plan(view: Any, root: Any = None) -> dict:
        if accepted(view, "read") and not asked["flag"]:
            asked["flag"] = True
            return result(view, "clarify")
        return result(view, "continue")

    d = env.region({
        "capabilities": [read],
        "layout": [{"kind": "anchor", "id": "read",
                    "node": {"alias": "a", "capability": "read",
                             "input": {"value": ctx_ref("quote")}}}],
        "plan": plan, "clarify": clarify_interaction(env, 3),
        "complete": lambda view, root=None: _ok(1)})
    s = env.session()

    async def action(root: Any) -> Any:
        return await api.run_workflow_region(root, d, UNDEFINED)

    r = await s.run(action, completion(lambda _v: True))
    receipts = sum(1 for x in s.dispositions()
                   if x["kind"] == "node" and x["phase"] == "disposition"
                   and x.get("receiptId") == "receipt-1")
    return {**region_outcome(r), "trace": region_trace(env), "receipts": receipts,
            "runs": node_runs(s), "skips": skip_count(s)}


async def _run_failure_feedback_not_observed(api: Any, ctx: Context, args: list[Any]) -> dict:
    def build(env: RegionEnv, api: Any) -> dict:
        read = capability(env, "read", lambda v: v)
        asked = {"flag": False}

        def plan(view: Any, root: Any = None) -> dict:
            if accepted(view, "read") and not asked["flag"]:
                asked["flag"] = True
                return result(view, "clarify")
            return result(view, "continue")

        def fake_clarify(view: Any, root: Any = None) -> dict:
            env.change(3)
            return _ok(None)

        return env.region({
            "capabilities": [read],
            "layout": [{"kind": "anchor", "id": "read",
                        "node": {"alias": "a", "capability": "read",
                                 "input": {"value": ctx_ref("quote")}}}],
            "plan": plan, "clarify": fake_clarify,
            "complete": lambda view, root=None: _ok(1)})

    return await _run_region_case(api, ctx, build)


# ---------------------------------------------------------------- dispatcher



# ---------------------------------------------------------------- RV-W03-1/2 镜像

async def _run_async_refresh_case(api: Any, ctx: Context, mode: str) -> dict:
    """async refresh 三个时序变体的 Python 镜像（TS 探针 B / B2 / P3）。"""
    env = RegionEnv(api, ctx)
    env.api = api

    if mode == "sync-prefix":
        async def refresh(input_value: Any, root: Any, previous: Any, writer: Any) -> dict:
            a = writer["put"]("vehicle", env.integer, 7)
            if a["status"] != "COMPLETE":
                return a
            b = writer["put"]("quote", env.integer, 5)
            if b["status"] != "COMPLETE":
                return b
            return _ok({"changed": [], "dependencies": [{"key": "vehicle", "dependsOn": []},
                                                        {"key": "quote", "dependsOn": []}],
                        "observations": [
                            {"key": "vehicle", "origin": "authority", "state": "known", "value": 7,
                             "source": {"id": "vehicle", "scope": "shop", "revision": "1"}},
                            {"key": "quote", "origin": "authority", "state": "known", "value": 5,
                             "source": {"id": "quote", "scope": "shop", "revision": "1"}}],
                        "slotEvidence": {"vehicle": ["vehicle"], "quote": ["quote"]}})
    elif mode == "late-put":
        async def refresh(input_value: Any, root: Any, previous: Any, writer: Any) -> dict:
            await asyncio.sleep(0)  # TS await setImmediate
            a = writer["put"]("vehicle", env.integer, 7)
            if a["status"] != "COMPLETE":
                return a
            return _ok({"changed": [], "dependencies": [{"key": "vehicle", "dependsOn": []}],
                        "observations": [
                            {"key": "vehicle", "origin": "authority", "state": "known", "value": 7,
                             "source": {"id": "vehicle", "scope": "shop", "revision": "1"}},
                            {"key": "quote", "origin": "authority", "state": "known", "value": 5,
                             "source": {"id": "quote", "scope": "shop", "revision": "1"}}],
                        "slotEvidence": {"vehicle": ["vehicle"], "quote": ["quote"]}})
    else:
        async def refresh(input_value: Any, root: Any, previous: Any, writer: Any) -> dict:
            raise RuntimeError("WORKFLOW_REGION_KNOWLEDGE")

    d = env.region({
        "refresh": refresh,
        "plan": lambda view, root=None: result(view, "finish"),
        "complete": lambda view, root=None: _ok(7)})
    s = env.session()

    async def action(root: Any) -> Any:
        return await api.run_workflow_region(root, d, UNDEFINED)

    r = await s.run(action, completion(lambda v: v == 7))
    return {**region_outcome(r), "trace": region_trace(env), "runs": node_runs(s), "skips": skip_count(s)}


async def _run_async_refresh_sync_prefix(api: Any, ctx: Context, args: list[Any]) -> dict:
    return await _run_async_refresh_case(api, ctx, "sync-prefix")


async def _run_async_refresh_late_put(api: Any, ctx: Context, args: list[Any]) -> dict:
    return await _run_async_refresh_case(api, ctx, "late-put")


async def _run_sync_refresh_throw(api: Any, ctx: Context, args: list[Any]) -> dict:
    env = RegionEnv(api, ctx)
    env.api = api

    def refresh(input_value: Any, root: Any, previous: Any, writer: Any) -> dict:
        raise RuntimeError("WORKFLOW_REGION_KNOWLEDGE")

    d = env.region({
        "refresh": refresh,
        "plan": lambda view, root=None: result(view, "finish"),
        "complete": lambda view, root=None: _ok(7)})
    s = env.session()

    async def action(root: Any) -> Any:
        return await api.run_workflow_region(root, d, UNDEFINED)

    r = await s.run(action, completion(lambda _v: True))
    return {**region_outcome(r), "trace": region_trace(env), "runs": node_runs(s), "skips": skip_count(s)}


def _run_proposal_node_input_key(api: Any, ctx: Context, args: list[Any]) -> dict:
    """RV-W03-3 镜像：input 键名过 slotName（workflow-region-proposal.ts:78）。"""
    from domain_harness.region._proposal import proposal

    key = "a/b" if args[0] == "slash" else "k" * 200
    base = {"runId": "run-1", "regionId": "region-1", "planRevision": 0, "factRevision": 1,
            "action": "continue"}

    def parse() -> None:
        proposal({**base, "edits": [{"kind": "insert", "gap": "g",
                                     "node": {"alias": "a", "capability": "x",
                                              "input": {key: {"kind": "literal", "value": 1}}}}]},
                 dict(LIMITS))

    return _throw_info(parse)

_RUNNERS: dict[str, Callable[[Any, Context, list[Any]], Any]] = {
    "region-slot/create-and-identity": _run_slot_identity,
    "region-slot/create-async-throws": _run_slot_create_async_throws,
    "region-slot/slot-frozen": _run_slot_frozen,
    "region-slot-write/stage-and-late-put": _run_write_stage_and_late_put,
    "region-slot-write/put-limit": _run_write_put_limit,
    "region-slot-write/callback-throws": _run_write_callback_throws,
    "region-slot-write/guard-reentry": _run_write_guard_reentry,
    "region-slot-write/scope-closed": _run_write_scope_closed,
    "region-slot-write/put-conflicts/twice-with-headroom": _run_write_twice_headroom,
    "region-slot-write/stage-one-shot": _run_write_stage_one_shot,
    "region-slot-read/context-entries-success": _run_read_context_entries_success,
    "region-slot-read/read-success-roundtrip": _run_read_success_roundtrip,
    "region-slot-read/read-over-limit": _run_read_over_limit,
    "region-slot-read/outcome-passthrough": _run_read_outcome_passthrough,
    "region-slot-read/retain-and-entries-current": _run_read_retain_and_entries_current,
    "region-bind/function-invoke-success": _run_bind_invoke_success,
    "region-bind/region-required-runner": _run_bind_region_required_runner,
    "region-bind/region-unauthorized-delegated": _run_bind_region_unauthorized_delegated,
    "region-bind/region-runner-proof-required": _run_bind_region_runner_proof_required,
    "region-bind/capability-data-shape": _run_bind_capability_data_shape,
    "region-run/anchor-finish": _run_anchor_finish,
    "region-run/insert-rebind-edit": _run_insert_rebind_edit,
    "region-run/reuse-move-skip-remove": _run_reuse_move_skip_remove,
    "region-run/feedback-reopens-affected": _run_feedback_reopens_affected,
    "region-run/nested-child-regions": _run_nested_child_regions,
    "region-run/initial-seed-after-gap": _run_initial_seed_after_gap,
    "region-run/no-progress-limit": _run_no_progress_limit,
    "region-run/clarify-without-callback": _run_clarify_without_callback,
    "region-run/premature-finish": _run_premature_finish,
    "region-run/work-budget-starved": _run_work_budget_starved,
    "region-run/abort-mid-run": _run_abort_mid_run,
    "region-run/async-refresh-sync-prefix": _run_async_refresh_sync_prefix,
    "region-run/async-refresh-late-put": _run_async_refresh_late_put,
    "region-run/sync-refresh-throw": _run_sync_refresh_throw,
    "region-proposal/candidate-copy": _run_proposal_candidate_copy,
    "region-proposal/invalid-batch-atomic": _run_proposal_invalid_batch_atomic,
    "region-model/native-plan-success": _run_model_native_plan_success,
    "region-model/model-plan-success": _run_model_plan_success,
    "region-model/relabeled-native-model-json": _run_model_relabeled_native,
    "region-model/forged-model-object": _run_model_forged_object,
    "region-model/model-json-single-consumption": _run_model_single_consumption,
    "region-model/model-json-foreign-run": _run_model_foreign_scope,
    "region-failure-channels/controlled-failed-stop": _run_failure_controlled_stop,
    "region-failure-channels/stale-wrong-fact-revision": _run_failure_stale_revision,
    "region-failure-channels/committed-effect-stale-unknown": _run_failure_committed_stale,
    "region-failure-channels/feedback-not-observed": _run_failure_feedback_not_observed,
}

_PARAM_RUNNERS: dict[str, Callable[[Any, Context, list[Any]], Any]] = {
    "region-slot/create-name": _run_slot_create_name,
    "region-slot/create-accepts": _run_slot_create_accepts,
    "region-slot/declarations": lambda api, ctx, args: _slot_declaration_mode(api, SlotEnv(api), args[0]),
    "region-slot-write/put-conflicts": _run_write_put_conflicts,
    "region-slot-write/async-callback": _run_write_async_callback,
    "region-slot-write/passthrough-and-currentness": _run_write_passthrough_and_currentness,
    "region-slot-read/context-entries-invalid": _run_read_context_entries_invalid,
    "region-slot-read/read-token-mismatches": _run_read_token_mismatches,
    "region-slot-read/read-currentness": _run_read_currentness,
    "region-slot-read/read-closed": _run_read_closed,
    "region-slot-read/async-callback": _run_read_async_callback,
    "region-slot-read/frame-missing": _run_read_frame_missing,
    "region-slot-read/literal-rules": _run_read_literal_rules,
    "region-bind/capability-identity": _run_bind_capability_identity,
    "region-bind/bind-invalid": _run_bind_invalid,
    "region-run/definition-invalid": _run_definition_invalid,
    "region-proposal/candidate-limits": _run_proposal_candidate_limits,
    "region-proposal/node-input-key": _run_proposal_node_input_key,
    "region-proposal/candidate-cycle": _run_proposal_candidate_cycle,
    "region-proposal/candidate-values": _run_proposal_candidate_values,
    "region-proposal/candidate-unsafe-keys": _run_proposal_candidate_unsafe_keys,
    "region-proposal/proposal-fields": _run_proposal_fields,
    "region-proposal/slot-binding-rules": _run_proposal_slot_binding_rules,
    "region-proposal/node-proposal-rules": _run_proposal_node_proposal_rules,
    "region-proposal/edit-rejections": _run_proposal_edit_rejections,
    "region-model/model-access-denied": _run_model_access_denied,
    "region-failure-channels/sync-throw-swallowed": _run_failure_sync_throw_swallowed,
}


def run_python_candidate(scenario: str, case: str, ctx: Context, decoded_args: list[Any]) -> Any:
    """按 case 名执行与 ``scenarios.mjs`` 对应 ``run`` 完全相同的调用序列。"""
    import domain_harness.region as region_module

    runner = _RUNNERS.get(case)
    if runner is None:
        prefix = case.rsplit("/", 1)[0] if "/" in case else case
        runner = _PARAM_RUNNERS.get(prefix) or _PARAM_RUNNERS.get(scenario)
    if runner is None:
        raise AssertionError(f"UNKNOWN_CASE {case}")
    return runner(region_module, ctx, decoded_args)


__all__ = [
    "run_python_candidate",
    "DomainError",
]
