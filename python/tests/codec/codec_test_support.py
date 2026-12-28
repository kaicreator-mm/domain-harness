"""D01 测试辅助：把 ``ts/scenarios.mjs`` 的声明式规格在 Python 侧等价构造并镜像每个 ``run``。

与 TS 端共享同一份 ``record.input``（TV）与 ``record.doubles``（``effect-counter`` /
``recording-log``），不执行输入代码，也不从候选输出反推预期。codec / wait / memory /
operation / slot / definition 夹具按 scenarios.mjs 的同名 helper 1:1 镜像；不可在 Python
端构造的 TS 独有形态（Proxy、getter、类实例、稀疏/带额外键的数组、Symbol）用「非普通
对象」等价物镜像，候选在普通对象门拒绝（同一失败码，见 README 已解释差异）。导入本模块
不会导入 ``domain_harness.codec``（候选在测试函数内按需导入）。
"""
from __future__ import annotations

import json
from typing import Any, Callable

from dh_oracle.doubles import Context
from dh_oracle.tagged import JsBigInt, UNDEFINED

MAX_SAFE_INTEGER = 2**53 - 1

CODES = [
    "INVALID_DEFINITION", "PIN_MISMATCH", "CODEC_INVALID", "BOUND_EXCEEDED", "SCOPE_DENIED",
    "REVISION_CONFLICT", "OWNER_UNPROVEN", "OWNER_BUSY", "STALE_EPOCH", "CONTROL_STOPPED",
    "WAIT_MISMATCH", "WAIT_EXPIRED", "CONFLICT_ACTIVE", "STORE_UNADMITTED", "STORE_CORRUPT",
    "STORE_IO", "STORE_BUSY", "COMMIT_UNKNOWN", "RESTORE_UNPROVEN", "PROVIDER_UNKNOWN",
    "MODEL_UNKNOWN", "ARTIFACT_STALE", "CLOCK_UNPROVEN", "DEADLINE_EXPIRED", "BUDGET_EXHAUSTED",
]
DEFAULT_BOUNDS = {"maxDepth": 64, "maxJsonItems": 16384, "maxKeyBytes": 256}
NUL = "\0"
CJK_TWO = "\u7f05\u7538"
CJK_ONE = "\u4e2d"
ASTRAL_ONE = "\U0001F642"
ASTRAL_TWO = "\U0001F4A9"
BMP_MAX = "\uffff"


# ---------------------------------------------------------------- shared projections / fixtures

def _codec() -> Any:
    import domain_harness.codec as codec_mod

    return codec_mod


def reply(r: Any) -> dict[str, Any]:
    """scenarios.mjs ``reply``：DurableReply → 普通对象投影。"""
    if r["kind"] == "accepted":
        return {"kind": "accepted", "value": r["value"]}
    return {"kind": r["kind"], "code": r["code"]}


def plain(value: Any) -> dict[str, Any]:
    """scenarios.mjs ``plain``：冻结 limits/pin 展开为普通 dict。"""
    return dict(value)


def _frozen_of(value: Any) -> bool:
    """``Object.isFrozen`` 投影（镜像查询候选模块的冻结表达）。"""
    from domain_harness.codec._contract import is_frozen

    return is_frozen(value)


def identity_codec(api: Any) -> dict[str, Any]:
    return {
        "id": "string-v1", "version": 1,
        "encode": lambda v: v,
        "decode": lambda v: api.accepted(v) if isinstance(v, str) else api.rejected("CODEC_INVALID"),
    }


def codec_from_spec(api: Any, spec: dict[str, Any]) -> dict[str, Any]:
    kind = spec["$codec"]
    if kind == "identity-str":
        return {
            "id": spec["id"], "version": spec["version"],
            "encode": lambda v: v,
            "decode": lambda v: api.accepted(v) if isinstance(v, str) else api.rejected("CODEC_INVALID"),
        }
    if kind == "identity-int":
        return {
            "id": spec["id"], "version": spec["version"],
            "encode": lambda v: v,
            "decode": lambda v: (
                api.accepted(v)
                if (isinstance(v, float) or type(v) is int) and not isinstance(v, bool)
                and float(v).is_integer()
                else api.rejected("CODEC_INVALID")
            ),
        }
    if kind == "bigint":
        return {
            "id": spec["id"], "version": spec["version"],
            "encode": lambda v: _bigint_text(v),
            "decode": lambda v: (
                api.accepted(JsBigInt(v))
                if isinstance(v, str) and _int_text(v)
                else api.rejected("CODEC_INVALID")
            ),
        }
    if kind == "str2num":
        return {
            "id": spec["id"], "version": spec["version"],
            "encode": lambda v: _num_text(v) if _is_number(v) else v,
            "decode": lambda v: (
                api.accepted(_num_of(v))
                if isinstance(v, str) and _int_text(v)
                else api.rejected("CODEC_INVALID")
            ),
        }
    if kind == "decode-double":
        return {
            "id": spec["id"], "version": spec["version"],
            "encode": lambda v: v,
            "decode": lambda v: (
                api.accepted(v * 2) if _is_number(v) else api.rejected("CODEC_INVALID")
            ),
        }
    if kind == "encode-throw":
        def _boom(_v: Any, message: str = spec.get("message", "CODEC_BOOM")) -> Any:
            raise _DomainError(message)

        return {"id": spec["id"], "version": spec["version"], "encode": _boom,
                "decode": lambda v: api.accepted(v)}
    if kind == "decode-throw":
        def _dec_boom(_v: Any, message: str = spec.get("message", "DEC_BOOM")) -> Any:
            raise _DomainError(message)

        return {"id": spec["id"], "version": spec["version"], "encode": lambda v: v,
                "decode": _dec_boom}
    if kind == "decode-reject":
        return {"id": spec["id"], "version": spec["version"], "encode": lambda v: v,
                "decode": lambda _v: api.rejected("CODEC_INVALID")}
    if kind == "encode-nonfinite":
        return {"id": spec["id"], "version": spec["version"], "encode": lambda _v: float("nan"),
                "decode": lambda v: api.accepted(v)}
    raise AssertionError(f"UNKNOWN_CODEC_SPEC {kind}")


def _is_number(v: Any) -> bool:
    return isinstance(v, float) or (type(v) is int and not isinstance(v, bool))


def _num_text(v: Any) -> str:
    from domain_harness.base._numbers import js_number_to_string

    return js_number_to_string(v)


def _num_of(v: str) -> Any:
    num = float(v)
    return int(num) if num.is_integer() else num


def _bigint_text(v: Any) -> str:
    if isinstance(v, JsBigInt):
        return str(int(v))
    if isinstance(v, bool):
        raise _DomainError("Cannot convert a BigInt value to a number")
    return str(v)


def _int_text(v: str) -> bool:
    body = v[1:] if v.startswith("-") else v
    return body.isdigit() and (body == "0" or not body.startswith("0"))


class _DomainError(Exception):
    """与 JS ``new Error(message)`` 等价的业务异常（``name`` 属性 → ``"Error"``）。"""

    name = "Error"

    def __init__(self, message: str) -> None:
        super().__init__(message)


def wait_from_spec(api: Any, ctx: Context, spec: dict[str, Any]) -> dict[str, Any]:
    fx = ctx.doubles.get("fx")
    log = ctx.doubles.get("log")

    async def verify(event: dict[str, Any]) -> dict[str, Any]:
        if fx is not None:
            fx.effect("verify")
        if log is not None:
            log.log("verify", {"waitId": event.get("waitId"), "eventId": event.get("eventId"),
                               "correlation": event.get("correlation")})
        if spec["verify"] == "accept-current":
            return api.accepted({"value": event.get("payload"), "sourceRevision": "rev-1",
                                 "evidenceRef": "ev-1"})
        return api.rejected("SCOPE_DENIED")

    return {"id": spec["id"], "pin": spec["pin"], "codec": codec_from_spec(api, spec["codec"]),
            "verify": verify}


def memory_from_spec(api: Any, ctx: Context, spec: dict[str, Any]) -> dict[str, Any]:
    fx = ctx.doubles.get("fx")
    fields: dict[str, Any] = {}
    for field in spec["fields"]:
        field_codec = codec_from_spec(api, field["codec"])

        def confirm(candidate: dict[str, Any], field: dict[str, Any] = field,
                    field_codec: dict[str, Any] = field_codec) -> dict[str, Any]:
            if fx is not None:
                fx.effect("confirm")
            if field["confirm"] == "accept-value":
                provenance = candidate.get("provenance")
                source = (provenance[0] if provenance
                          else {"sourceId": "s", "revision": "r", "scope": {"kind": "app", "id": "a"}})
                return api.accepted({"value": candidate.get("value"),
                                     "confirmation": {"status": "confirmed", "source": source}})
            return api.rejected("SCOPE_DENIED")

        fields[field["key"]] = {"codec": field_codec, "scopes": field["scopes"],
                                "maxEntries": field["maxEntries"], "retentionMs": field["retentionMs"],
                                "confirm": confirm}
    return {"id": spec["id"], "pin": spec["pin"], "fields": fields}


def operation_from_spec(api: Any, ctx: Any, spec: dict[str, Any]) -> dict[str, Any]:
    fx = ctx.doubles.get("fx")

    def classify(original: dict[str, Any]) -> dict[str, Any]:
        if fx is not None:
            fx.effect("classify")
        if spec["classify"] == "unknown-provider":
            return api.accepted({"kind": "unknown", "operationId": original["original"]["operationId"],
                                 "code": "PROVIDER_UNKNOWN"})
        return api.rejected("CODEC_INVALID")

    async def dispatch(_ref: Any, input: Any) -> dict[str, Any]:
        return {"status": "COMPLETE", "value": input}

    async def readback(original: dict[str, Any]) -> dict[str, Any]:
        return {"status": "COMPLETE", "value": original["descriptor"]}

    return {
        "providerId": spec["providerId"], "adapterId": spec["adapterId"],
        "adapterPin": spec["adapterPin"],
        "resourceNamespace": lambda _input: "catalog",
        "input": codec_from_spec(api, {"$codec": "identity-str", "id": "op-input", "version": 1}),
        "descriptor": codec_from_spec(api, {"$codec": "identity-str", "id": "op-descriptor", "version": 1}),
        "output": codec_from_spec(api, {"$codec": "identity-str", "id": "op-output", "version": 1}),
        "makeReadback": lambda _ref, input: input,
        "resourceKey": lambda input: input,
        "replay": spec["replay"],
        "dispatch": dispatch, "readback": readback, "classify": classify,
    }


def slot_from_spec(api: Any, spec: dict[str, Any]) -> Any:
    from domain_harness.region import create_workflow_slot

    accepts: Callable[[Any], bool] = ((lambda _value: True) if spec["accepts"] == "any"
                                      else (lambda value: isinstance(value, str)))
    return create_workflow_slot(spec["slotId"], accepts)


def pinned_of(definition_id: str, package_id: str, digest_hex: str) -> dict[str, Any]:
    return {
        "definitionId": definition_id, "version": "1", "packageId": package_id,
        "packageDigest": "a" * 64, "schemaVersion": 1, "codecId": "string-v1", "codecVersion": 1,
        "codecManifestDigest": digest_hex,
    }


def def_from_spec(api: Any, spec: dict[str, Any], manifest: Any) -> dict[str, Any]:
    codec = codec_from_spec(api, {"$codec": "identity-str", "id": "string-v1", "version": 1})
    definition: dict[str, Any] = {
        "pin": pinned_of(spec["definitionId"], spec.get("packageId", "public-fixture"), "0" * 64),
        "input": codec, "state": codec, "output": codec, "memory": {}, "manifest": manifest,
        "limits": {"maxCalls": 10, "maxSteps": 10, "maxDepth": 4},
        "control": lambda: {
            "limits": {"maxWork": 1000, "maxActiveMs": 1000, "maxSettlementMs": 100,
                       "maxNoProgress": 10, "maxEvents": 100, "maxActiveScopes": 4},
            "knowledge": {"current": lambda: {"epoch": 0, "context": {"scope": "fixture", "revisions": {}}},
                          "equal": lambda _k, a, b: a is b, "maxItems": 10},
            "current": lambda: True,
        },
        "completion": {
            "goal": spec.get("goal", spec["definitionId"]),
            "requiredKnowledge": spec.get("requiredKnowledge", []),
            "terminalReads": spec.get("terminalReads", 0),
            "validate": lambda: {"status": "COMPLETE", "value": UNDEFINED},
            **({"observe": lambda: {}} if spec.get("withObserve") else {}),
        },
        "initialize": lambda v: {"next": "go", "state": v},
        "continuations": (
            {"go": lambda: {"kind": "complete", "outcome": {"status": "COMPLETE", "value": 1}}}
            if spec.get("continuations") == "sync"
            else {"go": _async_go}
        ),
    }
    if "durableLimits" in spec and not _missing(spec.get("durableLimits")):
        definition["durableLimits"] = spec["durableLimits"]
    if "limits" in spec and not _missing(spec.get("limits")):
        definition["limits"] = spec["limits"]
    if "operationRecovery" in spec and not _missing(spec.get("operationRecovery")):
        definition["operationRecovery"] = spec["operationRecovery"]
    return definition


def _missing(value: Any) -> bool:
    return value is UNDEFINED or value is None


async def _async_step(value: int) -> dict[str, Any]:
    return {"kind": "complete", "outcome": {"status": "COMPLETE", "value": value}}


async def _async_go() -> dict[str, Any]:
    return {"kind": "complete", "outcome": {"status": "COMPLETE", "value": 1}}


async def _async_run_stage(_stage: Any, _input: Any, _root: Any) -> dict[str, Any]:
    return {"status": "COMPLETE", "value": 1.0}


def def_with_digest(api: Any, spec: dict[str, Any], manifest: Any, limits: Any) -> dict[str, Any]:
    definition = def_from_spec(api, spec, manifest)
    definition["pin"]["codecManifestDigest"] = api.definition_manifest_digest(definition, limits)["value"]
    return definition


def proj_bound(bound: dict[str, Any]) -> dict[str, Any]:
    if bound["kind"] == "accepted":
        bound_value = bound["value"]
        return {"kind": "accepted", "pin": plain(bound_value.pin), "key": bound_value.key,
                "limits": plain(bound_value.limits), "current": bound_value.current()}
    return {"kind": bound["kind"], "code": bound["code"]}


class _NotPlain:
    """TS 独有形态（Proxy / getter / 类实例 / Symbol）的 Python 等价物：非普通对象。"""


def exotic(name: str) -> Any:
    if name == "loop":
        o: dict[str, Any] = {}
        o["self"] = o
        return o
    if name == "sparse":
        return _HoleyList([None, None, 1.0])
    if name in ("proxy", "accessor", "non-enum", "proto-object", "class-instance", "symbol-root"):
        return _NotPlain()
    if name in ("array-extra-key", "array-symbol"):
        return _HoleyList([1.0, 2.0])
    if name == "big-holey":
        # TS ``new Array(1e8)``：超长数组触发长度额度 BOUND_EXCEEDED（Python 无空洞精确
        # list，等价物是刚好越过剩余条目额度的精确长 list，同一判定行）。
        return [0.0] * 16390
    raise AssertionError(f"UNKNOWN_EXOTIC {name}")


class _HoleyList(list):
    """带额外键 / 稀疏 / 巨大空洞数组的等价物：list 子类（不是精确 list）。"""


def limits_with(api: Any, overrides: dict[str, Any]) -> dict[str, Any]:
    merged = dict(api.default_durable_store_limits())
    merged.update(overrides)
    return merged


# ---------------------------------------------------------------- family runners

def _canonical_run(api: Any, args: list[Any]) -> dict[str, Any]:
    return reply(api.canonical_durable_json(args[0], args[1], args[2]))


def _canonical_exotic_run(api: Any, args: list[Any]) -> dict[str, Any]:
    return reply(api.canonical_durable_json(exotic(args[0]["$v"]), args[1], args[2]))


def _resolve_run(api: Any, args: list[Any]) -> dict[str, Any]:
    api_limits = api.default_durable_store_limits()
    level = args[1] if len(args) > 1 else "store"
    return reply(api.resolve_durable_limits(args[0], api_limits, level))


def _cross(name: str, overrides: dict[str, Any]) -> tuple[str, Callable[[Any, list[Any]], dict[str, Any]], list[Any]]:
    return (f"codec-limits/cross-{name}", _resolve_run, [overrides])


def _value_case(api: Any, args: list[Any]) -> dict[str, Any]:
    return reply(api.decode_durable_value(codec_from_spec(api, args[0]), args[1], args[2], args[3]))


def _encode_case(api: Any, args: list[Any]) -> dict[str, Any]:
    return reply(api.encode_durable_value(codec_from_spec(api, args[0]), args[1], args[2], args[3]))


RUNS: dict[str, Callable[[Any, Context, list[Any]], Any]] = {}


def _register(cases: list[tuple[str, Callable[[Any, Context, list[Any]], Any]]]) -> None:
    for name, run in cases:
        RUNS[name] = run


# codec-contract
_register([
    ("codec-contract/accepted-value", lambda api, ctx, a: reply(api.accepted(a[0]))),
    ("codec-contract/code-list", lambda api, ctx, a: [reply(api.rejected(code)) for code in CODES]),
    *[("codec-contract/rejected-" + code.lower().replace("_", "-"),
       lambda api, ctx, a: reply(api.rejected(a[0]))) for code in CODES],
])

# codec-canonical
_SIMPLE_CANONICAL = [
    "null-root", "bool-true", "bool-false", "num-zero", "num-negative", "num-exponent",
    "num-small-exponent", "num-max-safe", "string-cjk", "string-astral", "empty-object",
    "empty-array", "nested-mixed", "obj-key-sort-basic", "obj-key-sort-numeric-like",
    "obj-key-sort-nul", "obj-key-sort-astral", "obj-key-sort-astral-pair", "obj-key-sort-cjk",
    "array-of-objects", "reject-prototype-key", "reject-constructor-key", "depth-exact-two",
    "depth-over-two", "depth-over-one", "depth-zero-bound-invalid", "items-object-exact",
    "items-object-over", "items-array-exact", "items-array-over", "key-bytes-exact",
    "key-bytes-over", "key-bytes-cjk-three", "text-bytes-exact", "text-bytes-over",
    "output-bytes-exact", "output-bytes-over", "bounds-float-max-bytes", "bounds-zero-max-bytes",
]
_register([(f"codec-canonical/{name}", lambda api, ctx, a: _canonical_run(api, a))
           for name in _SIMPLE_CANONICAL])
_register([
    ("codec-canonical/num-two-power-53",
     lambda api, ctx, a: reply(api.canonical_durable_json(float(a[0]["$num"]), a[1], a[2]))),
    ("codec-canonical/string-escapes", lambda api, ctx, a: reply(api.canonical_durable_json(
        f"{NUL}{chr(31)}\t\"\\{chr(127)}{chr(0xD800)}{CJK_ONE}", a[0], a[1]))),
    ("codec-canonical/own-proto-key", lambda api, ctx, a: _canonical_run(api, a)),
    ("codec-canonical/reject-negative-zero", lambda api, ctx, a: _canonical_run(api, a)),
    ("codec-canonical/reject-nan", lambda api, ctx, a: _canonical_run(api, a)),
    ("codec-canonical/reject-infinity", lambda api, ctx, a: _canonical_run(api, a)),
    ("codec-canonical/reject-nested-infinity", lambda api, ctx, a: _canonical_run(api, a)),
    ("codec-canonical/reject-bigint", lambda api, ctx, a: _canonical_run(api, a)),
    ("codec-canonical/reject-date", lambda api, ctx, a: _canonical_run(api, a)),
    ("codec-canonical/reject-undefined-root", lambda api, ctx, a: _canonical_run(api, a)),
    *[("codec-canonical/" + name, lambda api, ctx, a: _canonical_exotic_run(api, a))
      for name in ("reject-sparse-array", "reject-cycle", "reject-proxy", "reject-accessor",
                   "reject-non-enumerable", "reject-inherited-proto", "reject-class-instance",
                   "reject-array-extra-key", "reject-array-symbol", "reject-holey-big-array",
                   "reject-symbol-root")],
    ("codec-canonical/proto-null-object",
     lambda api, ctx, a: reply(api.canonical_durable_json({"b": 1, "a": 2}, a[0], a[1]))),
    ("codec-canonical/bounds-max-bytes-over-two-power-53",
     lambda api, ctx, a: reply(api.canonical_durable_json(1, a[1], float(a[2]["$num"])))),
    ("codec-canonical/bounds-max-bytes-at-two-power-53-minus-one",
     lambda api, ctx, a: _canonical_run(api, a)),
])

# codec-digest
def _digest(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    return {"digest": api.durable_digest(a[0])}


def _canonical_policy_defaults(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    return {"text": api.canonical_policy(api.default_durable_store_limits())}


def _policy_digest_defaults(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    return {"digest": api.policy_digest(api.default_durable_store_limits())}


def _policy_digest_override(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    resolved = api.resolve_durable_limits(a[0], api.default_durable_store_limits(), "store")
    if resolved["kind"] == "accepted":
        return {"digest": api.policy_digest(resolved["value"])}
    return reply(resolved)


def _decode_policy_defaults_ok(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    return reply(api.decode_policy(api.canonical_policy(p), api.policy_digest(p)))


def _decode_value_full(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    resolved = api.resolve_durable_limits(a[0], p, "store")
    if resolved["kind"] != "accepted":
        return reply(resolved)
    return reply(api.decode_policy(api.canonical_policy(resolved["value"]),
                                   api.policy_digest(resolved["value"])))


def _decode_with(mutate: Callable[[dict[str, Any]], str]) -> Callable[[Any, Context, list[Any]], Any]:
    def run(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
        p = api.default_durable_store_limits()
        text = mutate(api.canonical_policy(p))
        return reply(api.decode_policy(text, api.policy_digest(p)))

    return run


def _decode_wrong_digest(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    return reply(api.decode_policy(api.canonical_policy(p), "0" * 64))


def _decode_reordered(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    node = json.loads(api.canonical_policy(p))
    reversed_pairs = list(node.items())[::-1]
    return reply(api.decode_policy(json.dumps(dict(reversed_pairs), separators=(",", ":")),
                                   api.policy_digest(p)))


def _decode_spaced(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    spaced = json.dumps(json.loads(api.canonical_policy(p)), indent=1)
    return reply(api.decode_policy(spaced, api.policy_digest(p)))


def _decode_missing_key(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    node = json.loads(api.canonical_policy(p))
    node.pop("maxRuns")
    return reply(api.decode_policy(json.dumps(node, separators=(",", ":")), api.policy_digest(p)))


def _decode_extra_key(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    node = json.loads(api.canonical_policy(p))
    node["zz"] = 1
    return reply(api.decode_policy(json.dumps(node, separators=(",", ":")), api.policy_digest(p)))


def _decode_null(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    return reply(api.decode_policy("null", "0" * 64))


def _decode_array(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    return reply(api.decode_policy("[]", "0" * 64))


def _decode_broken(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    return reply(api.decode_policy("{", "0" * 64))


def _decode_nonstring(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    return reply(api.decode_policy(a[0], "0" * 64))


def _decode_oversize(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    return reply(api.decode_policy("x" * 8193, "0" * 64))


def _decode_string_value(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    node = json.loads(api.canonical_policy(p))
    node["maxRuns"] = "1000"
    return reply(api.decode_policy(json.dumps(node, separators=(",", ":")), api.policy_digest(p)))


def _decode_run_level_ok(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    original = api.resolve_durable_limits({"maxReturnItems": 10, "maxRecordBytes": 32768}, p, "run")
    if original["kind"] != "accepted":
        return reply(original)
    return reply(api.decode_policy(api.canonical_policy(original["value"]),
                                   api.policy_digest(original["value"]), "run"))


def _decode_run_policy_at_store(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    original = api.resolve_durable_limits({"maxReturnItems": 10, "maxRecordBytes": 32768}, p, "run")
    if original["kind"] != "accepted":
        return reply(original)
    return reply(api.decode_policy(api.canonical_policy(original["value"]),
                                   api.policy_digest(original["value"]), "store"))


def _decode_store_uncapped(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    heavy = limits_with(api, a[0])
    return reply(api.decode_policy(api.canonical_policy(heavy), api.policy_digest(heavy), "store"))


_register([
    ("codec-digest/empty-text", _digest),
    ("codec-digest/utf8-text", _digest),
    ("codec-digest/canonical-policy-defaults", _canonical_policy_defaults),
    ("codec-digest/policy-digest-defaults", _policy_digest_defaults),
    ("codec-digest/policy-digest-override", _policy_digest_override),
    ("codec-digest/decode-defaults-ok", _decode_policy_defaults_ok),
    ("codec-digest/decode-value-full", _decode_value_full),
    ("codec-digest/decode-wrong-digest", _decode_wrong_digest),
    ("codec-digest/decode-reordered-keys", _decode_reordered),
    ("codec-digest/decode-spaced", _decode_spaced),
    ("codec-digest/decode-missing-key", _decode_missing_key),
    ("codec-digest/decode-extra-key", _decode_extra_key),
    ("codec-digest/decode-null", _decode_null),
    ("codec-digest/decode-array", _decode_array),
    ("codec-digest/decode-broken-json", _decode_broken),
    ("codec-digest/decode-nonstring", _decode_nonstring),
    ("codec-digest/decode-oversize", _decode_oversize),
    ("codec-digest/decode-string-value", _decode_string_value),
    ("codec-digest/decode-run-level-ok", _decode_run_level_ok),
    ("codec-digest/decode-run-policy-at-store", _decode_run_policy_at_store),
    ("codec-digest/decode-store-uncapped", _decode_store_uncapped),
])

# codec-pin
BASE_PIN = {
    "definitionId": "catalog-order", "version": "1", "packageId": "catalog",
    "packageDigest": "a" * 64, "schemaVersion": 1, "codecId": "catalog-state",
    "codecVersion": 1, "codecManifestDigest": "b" * 64,
}


def _pin_snapshot_ok(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    r = api.snapshot_definition_pin(a[0], a[1])
    if r["kind"] == "accepted":
        return {"kind": "accepted", "value": plain(r["value"]), "frozen": _frozen_of(r["value"])}
    return reply(r)


class _AccessorPin(dict):
    """TS ``Object.defineProperty(pin, 'version', {get})`` 的等价物：非普通对象。"""


def _pin_entry(overrides: dict[str, Any]) -> dict[str, Any]:
    merged = dict(BASE_PIN)
    merged.update(overrides)
    return merged


def _reject_accessor_pin(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    class _GetterPin:
        pass

    return reply(api.snapshot_definition_pin(_GetterPin(), a[0]))


_register([
    ("codec-pin/snapshot-ok", _pin_snapshot_ok),
    ("codec-pin/snapshot-padded-id", lambda api, ctx, a: reply(api.snapshot_definition_pin(_pin_entry({"definitionId": " ok "}), a[1]))),
    ("codec-pin/digest-ok", lambda api, ctx, a: reply(api.definition_pin_digest(a[0], a[1]))),
    ("codec-pin/digest-key-order-insensitive",
     lambda api, ctx, a: reply(api.definition_pin_digest(_reversed_pairs(BASE_PIN), a[1]))),
    ("codec-pin/digest-version-change",
     lambda api, ctx, a: reply(api.definition_pin_digest(_pin_entry({"version": "2"}), a[1]))),
    ("codec-pin/digest-package-change",
     lambda api, ctx, a: reply(api.definition_pin_digest(_pin_entry({"packageId": "repair"}), a[1]))),
    ("codec-pin/reject-uppercase-digest",
     lambda api, ctx, a: reply(api.snapshot_definition_pin(_pin_entry({"codecManifestDigest": "B" * 64}), a[1]))),
    ("codec-pin/reject-short-digest",
     lambda api, ctx, a: reply(api.snapshot_definition_pin(_pin_entry({"packageDigest": "a" * 63}), a[1]))),
    ("codec-pin/reject-extra-key",
     lambda api, ctx, a: reply(api.snapshot_definition_pin(_pin_entry({"zz": 1.0}), a[1]))),
    ("codec-pin/reject-missing-key",
     lambda api, ctx, a: reply(api.snapshot_definition_pin(
         {k: v for k, v in BASE_PIN.items() if k != "definitionId"}, a[1]))),
    ("codec-pin/reject-codec-version-zero",
     lambda api, ctx, a: reply(api.snapshot_definition_pin(_pin_entry({"codecVersion": 0.0}), a[1]))),
    ("codec-pin/reject-codec-version-over-int31",
     lambda api, ctx, a: reply(api.snapshot_definition_pin(_pin_entry({"codecVersion": 2147483648.0}), a[1]))),
    ("codec-pin/reject-schema-float",
     lambda api, ctx, a: reply(api.snapshot_definition_pin(_pin_entry({"schemaVersion": 1.5}), a[1]))),
    ("codec-pin/reject-version-number-type",
     lambda api, ctx, a: reply(api.snapshot_definition_pin(_pin_entry({"version": 1.0}), a[1]))),
    ("codec-pin/reject-empty-string",
     lambda api, ctx, a: reply(api.snapshot_definition_pin(_pin_entry({"definitionId": ""}), a[1]))),
    ("codec-pin/reject-blank-string",
     lambda api, ctx, a: reply(api.snapshot_definition_pin(_pin_entry({"definitionId": "   "}), a[1]))),
    ("codec-pin/reject-nul-string",
     lambda api, ctx, a: reply(api.snapshot_definition_pin(_pin_entry({"definitionId": f"a{NUL}b"}), a[1]))),
    ("codec-pin/key-bytes-exact",
     lambda api, ctx, a: reply(api.snapshot_definition_pin(_pin_entry({"definitionId": "a" * 256}), a[1]))),
    ("codec-pin/key-bytes-over",
     lambda api, ctx, a: reply(api.snapshot_definition_pin(_pin_entry({"definitionId": "a" * 257}), a[1]))),
    ("codec-pin/key-bytes-cjk-exact",
     lambda api, ctx, a: reply(api.snapshot_definition_pin(_pin_entry({"definitionId": CJK_ONE * 85}), a[1]))),
    ("codec-pin/key-bytes-cjk-over",
     lambda api, ctx, a: reply(api.snapshot_definition_pin(_pin_entry({"definitionId": CJK_ONE * 86}), a[1]))),
    ("codec-pin/reject-max-key-bytes-zero",
     lambda api, ctx, a: reply(api.snapshot_definition_pin(_pin_entry({}), a[1]))),
    ("codec-pin/reject-max-key-bytes-float",
     lambda api, ctx, a: reply(api.snapshot_definition_pin(_pin_entry({}), a[1]))),
    ("codec-pin/reject-null-pin",
     lambda api, ctx, a: reply(api.snapshot_definition_pin(None, a[1]))),
    ("codec-pin/reject-array-pin",
     lambda api, ctx, a: reply(api.snapshot_definition_pin([1.0], a[1]))),
    ("codec-pin/reject-proxy-pin",
     lambda api, ctx, a: reply(api.snapshot_definition_pin(exotic(a[0]["$v"]), a[1]))),
    ("codec-pin/reject-accessor-pin", _reject_accessor_pin),
])


def _reversed_pairs(node: dict[str, Any]) -> dict[str, Any]:
    return dict(list(node.items())[::-1])


# codec-limits
def _cross_cases() -> list[tuple[str, Any]]:
    overrides = [
        ("depth-exact", {"maxDepth": 1000.0}), ("depth-over", {"maxDepth": 1001.0}),
        ("return-exact", {"maxReturnItems": 1000.0}), ("return-over", {"maxReturnItems": 1001.0}),
        ("reconcile-exact", {"maxReconcileSubjectsPerCall": 100.0, "maxReturnItems": 100.0}),
        ("reconcile-over", {"maxReconcileSubjectsPerCall": 101.0}),
        ("record-exact", {"maxRecordBytes": 1048576.0}), ("record-over", {"maxRecordBytes": 1048577.0}),
        ("checkpoint-exact", {"maxCheckpointBytes": 268435456.0}),
        ("checkpoint-over", {"maxCheckpointBytes": 268435457.0}),
        ("localmem-exact", {"maxLocalMemoryBytes": 268435456.0}),
        ("localmem-over", {"maxLocalMemoryBytes": 268435457.0}),
        ("payload-exact", {"maxPayloadBytes": 536870912.0}),
        ("payload-over", {"maxPayloadBytes": 536870913.0}),
        ("key-exact", {"maxKeyBytes": 65536.0}), ("key-over", {"maxKeyBytes": 65537.0}),
        ("stage-exact", {"maxStageSubjects": 10000.0}), ("stage-over", {"maxMemoryRecords": 20001.0}),
        ("backups-exact", {"maxRetainedBackups": 32.0}), ("backups-over", {"maxRetainedBackups": 33.0}),
        ("slice-exact", {"activeSliceMs": 2000.0}), ("slice-over", {"activeSliceMs": 2001.0}),
        ("busy-exact", {"busyTimeoutMs": 2000.0}), ("busy-over", {"busyTimeoutMs": 2001.0}),
    ]
    return [(f"codec-limits/cross-{name}", (lambda ov: lambda api, ctx, a: _resolve_run(api, a))(ov))
            for name, ov in overrides]


def _run_accept_below(api: Any, a: list[Any]) -> dict[str, Any]:
    r = api.resolve_durable_limits(a[0], api.default_durable_store_limits(), a[1])
    if r["kind"] == "accepted":
        return {"kind": "accepted", "maxRecordBytes": r["value"]["maxRecordBytes"]}
    return reply(r)


def _run_min_zero(api: Any, a: list[Any], key: str) -> dict[str, Any]:
    r = api.resolve_durable_limits(a[0], api.default_durable_store_limits(), "store")
    if r["kind"] == "accepted":
        return {"kind": "accepted", key: r["value"][key]}
    return reply(r)


def _intersect_tightens(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    original = api.resolve_durable_limits(a[0], p, "run")
    changed = api.resolve_durable_limits(a[1], p, "store")
    if original["kind"] != "accepted" or changed["kind"] != "accepted":
        return {"original": reply(original), "changed": reply(changed)}
    effective = api.intersect_durable_limits(original["value"], changed["value"])
    if effective["kind"] == "accepted":
        return {"kind": "accepted", "value": plain(effective["value"]),
                "frozen": _frozen_of(effective["value"])}
    return reply(effective)


def _intersect_no_grant(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    effective = api.intersect_durable_limits(p, limits_with(api, a[0]))
    if effective["kind"] == "accepted":
        return {"kind": "accepted", "maxRuns": effective["value"]["maxRuns"]}
    return reply(effective)


def _intersect_invalid_original(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    merged = dict(p)
    merged.update(a[0])
    return reply(api.intersect_durable_limits(merged, p))


_register([
    ("codec-limits/defaults-frozen", lambda api, ctx, _a: {
        "values": plain(api.default_durable_store_limits()),
        "frozen": _frozen_of(api.default_durable_store_limits())}),
    ("codec-limits/store-raise-ok", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/store-nonbyte-at-int31", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/reject-nonbyte-over-int31", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/accept-bytekey-above-int31", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/reject-run-storeonly", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/reject-workflow-storeonly", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/reject-run-above-base", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/reject-workflow-above-base", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/accept-run-below-base", lambda api, ctx, a: _run_accept_below(api, a)),
    ("codec-limits/reject-run-reconcile-storeonly", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/override-null", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/override-array", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/override-string", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/override-number", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/unknown-key", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/value-nan", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/value-infinity", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/value-negative", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/value-zero", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/value-unsafe", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/value-undefined", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/value-string", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/value-bool", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/min-zero-accept-retries", lambda api, ctx, a: _run_min_zero(api, a, "maxSafeRetries")),
    ("codec-limits/min-zero-accept-backups", lambda api, ctx, a: _run_min_zero(api, a, "maxRetainedBackups")),
    ("codec-limits/min-zero-reject-retries", lambda api, ctx, a: _resolve_run(api, a)),
    ("codec-limits/cross-backups-over-files", lambda api, ctx, a: _resolve_run(api, a)),
    *_cross_cases(),
    ("codec-limits/intersect-tightens", _intersect_tightens),
    ("codec-limits/intersect-no-grant", _intersect_no_grant),
    ("codec-limits/intersect-invalid-original", _intersect_invalid_original),
])


# codec-value
STR_CODEC = {"$codec": "identity-str", "id": "string-v1", "version": 1}
INT_CODEC = {"$codec": "identity-int", "id": "int-v1", "version": 1}
_BIGINT_CODEC = {"$codec": "bigint", "id": "quantity", "version": 1}


def _bigint_encode(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    return reply(api.encode_durable_value(codec_from_spec(api, _BIGINT_CODEC), a[0], a[1], a[2]))


def _bigint_decode(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    return reply(api.decode_durable_value(codec_from_spec(api, _BIGINT_CODEC), a[0], a[1], a[2]))


_register([
    ("codec-value/encode-string", lambda api, ctx, a: _encode_case(api, a)),
    ("codec-value/encode-object", lambda api, ctx, a: _encode_case(api, a)),
    ("codec-value/encode-nonfinite-through-codec", lambda api, ctx, a: _encode_case(api, a)),
    ("codec-value/encode-throw", lambda api, ctx, a: _encode_case(api, a)),
    ("codec-value/encode-throw-preempts-bound", lambda api, ctx, a: _encode_case(api, a)),
    ("codec-value/encode-bound", lambda api, ctx, a: _encode_case(api, a)),
    ("codec-value/decode-roundtrip", lambda api, ctx, a: _value_case(api, a)),
    ("codec-value/decode-leading-space", lambda api, ctx, a: _value_case(api, a)),
    ("codec-value/decode-trailing-space", lambda api, ctx, a: _value_case(api, a)),
    ("codec-value/decode-float-one-point-zero", lambda api, ctx, a: _value_case(api, a)),
    ("codec-value/decode-exponent-one-e-two", lambda api, ctx, a: _value_case(api, a)),
    ("codec-value/decode-unsorted-keys", lambda api, ctx, a: _value_case(api, a)),
    ("codec-value/decode-spaced-object", lambda api, ctx, a: _value_case(api, a)),
    ("codec-value/decode-nonstring", lambda api, ctx, a: _value_case(api, a)),
    ("codec-value/decode-over-max-bytes", lambda api, ctx, a: _value_case(api, a)),
    ("codec-value/decode-exact-max-bytes", lambda api, ctx, a: _value_case(api, a)),
    ("codec-value/decode-broken-json", lambda api, ctx, a: _value_case(api, a)),
    ("codec-value/decode-inner-bound-becomes-codec-invalid", lambda api, ctx, a: _value_case(api, a)),
    ("codec-value/decode-codec-rejects", lambda api, ctx, a: _value_case(api, a)),
    ("codec-value/decode-codec-throws", lambda api, ctx, a: _value_case(api, a)),
    ("codec-value/decode-reencode-mismatch", lambda api, ctx, a: _value_case(api, a)),
    ("codec-value/decode-type-changing-roundtrip", lambda api, ctx, a: _value_case(api, a)),
    ("codec-value/bigint-encode", _bigint_encode),
    ("codec-value/bigint-decode-roundtrip", _bigint_decode),
    ("codec-value/bigint-decode-leading-zero", lambda api, ctx, a: _value_case(api, a)),
])

# codec-rebind
WAIT_SPEC = {"id": "approval", "pin": "source-v1",
             "codec": {"$codec": "identity-str", "id": "string-v1", "version": 1},
             "verify": "reject-scope"}
WAIT_SPEC_B = {"id": "external-job", "pin": "source-v1",
               "codec": {"$codec": "identity-str", "id": "string-v1", "version": 1},
               "verify": "reject-scope"}
MEMORY_SPEC = {
    "id": "preferences", "pin": "v1",
    "fields": [{"key": "preference",
                "codec": {"$codec": "identity-str", "id": "string-v1", "version": 1},
                "scopes": ["workflow", "user"], "maxEntries": 2.0, "retentionMs": 1000.0,
                "confirm": "reject-scope"}],
}
OPERATION_SPEC = {"$op": {"providerId": "provider", "adapterId": "catalog", "adapterPin": "v1",
                          "replay": "never", "classify": "unknown-provider"}}
NO_CTX_D = {"doubles": {}}


class _NoCtx:
    doubles: dict[str, Any] = {}


_NO_CTX = _NoCtx()


def _declare_empty_inspect(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    m = api.DurableRebindManifest.declare(lambda r: None)
    return reply(api.inspect_rebind_manifest(m, api.default_durable_store_limits()))


def _declare_empty_memory_only(api: Any, ctx: Context, _a: list[Any]) -> Any:
    return api.memory_only_manifest(api.DurableRebindManifest.declare(lambda r: None))


def _declare_order_independent(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    wa = wait_from_spec(api, _NO_CTX, a[0])
    wb = wait_from_spec(api, _NO_CTX, a[1])

    def first_build(r: Any) -> None:
        r.wait(wa)
        r.wait(wb)

    def second_build(r: Any) -> None:
        r.wait(wb)
        r.wait(wa)

    first = api.DurableRebindManifest.declare(first_build)
    second = api.DurableRebindManifest.declare(second_build)
    p = api.default_durable_store_limits()
    d1 = api.inspect_rebind_manifest(first, p)
    d2 = api.inspect_rebind_manifest(second, p)
    equal = d1["kind"] == "accepted" and d2["kind"] == "accepted" and d1["value"] == d2["value"]
    return {"first": reply(d1), "second": reply(d2), "equal": equal}


def _single_wait_digest(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    w = wait_from_spec(api, _NO_CTX, a[0])
    m = api.DurableRebindManifest.declare(lambda r: r.wait(w))
    return reply(api.inspect_rebind_manifest(m, api.default_durable_store_limits()))


def _late_registrar(api: Any, ctx: Context, a: list[Any]) -> str:
    holder: dict[str, Any] = {}

    def build(r: Any) -> None:
        holder["r"] = r

    api.DurableRebindManifest.declare(build)
    holder["r"].wait(wait_from_spec(api, _NO_CTX, {**WAIT_SPEC, "id": "late"}))
    return "no-throw"


def _duplicate(api: Any, ctx: Context, _a: list[Any]) -> str:
    w = wait_from_spec(api, _NO_CTX, WAIT_SPEC)

    def build(r: Any) -> None:
        r.wait(w)
        r.wait(w)

    api.DurableRebindManifest.declare(build)
    return "no-throw"


def _duplicate_caught(api: Any, ctx: Context, _a: list[Any]) -> str:
    w = wait_from_spec(api, _NO_CTX, WAIT_SPEC)

    def build(r: Any) -> None:
        r.wait(w)
        try:
            r.wait(w)
        except Exception:
            pass

    api.DurableRebindManifest.declare(build)
    return "no-throw"


def _same_id_different_pin(api: Any, ctx: Context, _a: list[Any]) -> str:
    w = wait_from_spec(api, _NO_CTX, WAIT_SPEC)
    wrong = dict(w)
    wrong["pin"] = "wrong"

    def build(r: Any) -> None:
        r.wait(w)
        r.wait(wrong)

    api.DurableRebindManifest.declare(build)
    return "no-throw"


def _build_returns_value(api: Any, ctx: Context, _a: list[Any]) -> str:
    api.DurableRebindManifest.declare(lambda _r: 42)
    return "no-throw"


def _build_returns_promise(api: Any, ctx: Context, _a: list[Any]) -> str:
    async def _awaitable() -> None:
        return None

    api.DurableRebindManifest.declare(lambda _r: _awaitable())
    return "no-throw"


def _async_build(api: Any, ctx: Context, _a: list[Any]) -> str:
    async def build(_r: Any) -> None:
        return None

    api.DurableRebindManifest.declare(build)
    return "no-throw"


def _build_raw_error(api: Any, ctx: Context, _a: list[Any]) -> str:
    def build(_r: Any) -> None:
        raise _DomainError("BOOM")

    api.DurableRebindManifest.declare(build)
    return "no-throw"


def _constructor_token_guard(api: Any, ctx: Context, _a: list[Any]) -> str:
    api.DurableRebindManifest(object())
    return "no-throw"


def _inspect_prototype_only(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    fake = object.__new__(api.DurableRebindManifest)
    return reply(api.inspect_rebind_manifest(fake, api.default_durable_store_limits()))


def _inspect_mutation_and_restore(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    w = wait_from_spec(api, _NO_CTX, a[0])
    m = api.DurableRebindManifest.declare(lambda r: r.wait(w))
    p = api.default_durable_store_limits()
    before = reply(api.inspect_rebind_manifest(m, p))
    w["pin"] = "modified"
    after = reply(api.inspect_rebind_manifest(m, p))
    w["pin"] = a[0]["pin"]
    restored = reply(api.inspect_rebind_manifest(m, p))
    return {"before": before, "after": after, "restored": restored}


def _inspect_long_key(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    w = wait_from_spec(api, _NO_CTX, a[0])
    m = api.DurableRebindManifest.declare(lambda r: r.wait(w))
    return reply(api.inspect_rebind_manifest(m, api.default_durable_store_limits()))


def _inspect_max_stage_subjects(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    w1 = wait_from_spec(api, _NO_CTX, a[0])
    w2 = wait_from_spec(api, _NO_CTX, {**WAIT_SPEC, "id": "w2"})
    w3 = wait_from_spec(api, _NO_CTX, {**WAIT_SPEC, "id": "w3"})

    def build(r: Any) -> None:
        r.wait(w1)
        r.wait(w2)
        r.wait(w3)

    m = api.DurableRebindManifest.declare(build)
    adjusted = dict(p)
    adjusted["maxStageSubjects"] = 2.0
    return reply(api.inspect_rebind_manifest(m, adjusted))


def _inspect_max_checkpoint_bytes(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    w = wait_from_spec(api, _NO_CTX, a[0])
    m = api.DurableRebindManifest.declare(lambda r: r.wait(w))
    adjusted = dict(p)
    adjusted["maxCheckpointBytes"] = 1024.0
    return reply(api.inspect_rebind_manifest(m, adjusted))


def _memory_only_kinds(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    domain = memory_from_spec(api, _NO_CTX, a[0])
    w = wait_from_spec(api, _NO_CTX, WAIT_SPEC)

    def mixed_build(r: Any) -> None:
        r.memory(domain)
        r.wait(w)

    only = api.DurableRebindManifest.declare(lambda r: r.memory(domain))
    mixed = api.DurableRebindManifest.declare(mixed_build)
    none = api.DurableRebindManifest.declare(lambda r: None)
    return {"memoryOnly": api.memory_only_manifest(only),
            "mixed": api.memory_only_manifest(mixed),
            "empty": api.memory_only_manifest(none)}


def _registered_memory_identity(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    domain = memory_from_spec(api, _NO_CTX, a[0])
    m = api.DurableRebindManifest.declare(lambda r: r.memory(domain))
    p = api.default_durable_store_limits()
    ok = api.registered_memory_domain(m, domain, p)
    copy = api.registered_memory_domain(m, dict(domain), p)
    return {"ok": {"kind": ok["kind"], "sameObject": ok["kind"] == "accepted" and ok["value"] is domain},
            "copy": reply(copy)}


def _lookup_memory_by_id_pin(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    domain = memory_from_spec(api, _NO_CTX, a[0])
    m = api.DurableRebindManifest.declare(lambda r: r.memory(domain))
    p = api.default_durable_store_limits()
    ok = api.lookup_registered_memory_domain(m, "preferences", "v1", p)
    wrong_pin = api.lookup_registered_memory_domain(m, "preferences", "nope", p)
    unknown = api.lookup_registered_memory_domain(m, "zzz", "v1", p)
    return {
        "ok": ({"kind": "accepted", "id": ok["value"]["id"], "pin": ok["value"]["pin"]}
               if ok["kind"] == "accepted" else reply(ok)),
        "wrongPin": reply(wrong_pin),
        "unknown": reply(unknown),
    }


def _lookup_operation_adapter(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    adapter = operation_from_spec(api, _NO_CTX, a[0]["$op"])
    m = api.DurableRebindManifest.declare(lambda r: r.operation(adapter))
    p = api.default_durable_store_limits()
    ok = api.lookup_operation_adapter(m, "provider", "catalog", "v1", p)
    wrong_pin = api.lookup_operation_adapter(m, "provider", "catalog", "bad", p)
    unknown = api.lookup_operation_adapter(m, "provider", "zz", "v1", p)
    return {
        "ok": ({"kind": "accepted", "providerId": ok["value"]["providerId"],
                "adapterId": ok["value"]["adapterId"], "adapterPin": ok["value"]["adapterPin"]}
               if ok["kind"] == "accepted" else reply(ok)),
        "wrongPin": reply(wrong_pin),
        "unknown": reply(unknown),
        "registered": api.registered_operation_adapter(m, adapter, p),
        "copyRegistered": api.registered_operation_adapter(m, dict(adapter), p),
    }


def _registered_wait_identity(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    w = wait_from_spec(api, _NO_CTX, a[0])
    m = api.DurableRebindManifest.declare(lambda r: r.wait(w))
    p = api.default_durable_store_limits()
    return {"registered": api.registered_wait_source(m, w, p),
            "copy": api.registered_wait_source(m, dict(w), p)}


async def _lookup_wait_and_verify(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    w = wait_from_spec(api, ctx, a[0])
    m = api.DurableRebindManifest.declare(lambda r: r.wait(w))
    p = api.default_durable_store_limits()
    ok = api.lookup_wait_source(m, "approval", p)
    unknown = api.lookup_wait_source(m, "zz", p)
    verified = await ok["value"]["verify"](a[1]) if ok["kind"] == "accepted" else None
    return {
        "ok": ({"kind": "accepted", "id": ok["value"]["id"], "pin": ok["value"]["pin"]}
               if ok["kind"] == "accepted" else reply(ok)),
        "unknown": reply(unknown),
        "verified": None if verified is None else reply(verified),
    }


def _lookup_slot_by_key_and_token(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    slot = slot_from_spec(api, a[0])
    codec = identity_codec(api)
    declaration = {"key": a[1]["key"], "slot": slot, "codec": codec}
    m = api.DurableRebindManifest.declare(lambda r: r.slot(declaration))
    p = api.default_durable_store_limits()
    by_key = api.lookup_persistent_slot(m, "catalog-quantity", p)
    by_key_unknown = api.lookup_persistent_slot(m, "nope", p)
    by_token = api.lookup_slot_by_token(m, slot, p)
    fresh = slot_from_spec(api, {"slotId": "fresh", "accepts": "any"})
    by_token_unknown = api.lookup_slot_by_token(m, fresh, p)

    def two_build(r: Any) -> None:
        r.slot({"key": "a", "slot": slot, "codec": declaration["codec"]})
        r.slot({"key": "b", "slot": slot, "codec": declaration["codec"]})

    two = api.DurableRebindManifest.declare(two_build)
    ambiguous = api.lookup_slot_by_token(two, slot, p)
    return {
        "byKey": ({"kind": "accepted", "key": by_key["value"]["key"],
                   "slotId": by_key["value"]["slot"]["id"], "codecId": by_key["value"]["codec"]["id"]}
                  if by_key["kind"] == "accepted" else reply(by_key)),
        "byKeyUnknown": reply(by_key_unknown),
        "byToken": ({"kind": "accepted", "key": by_token["value"]["key"]}
                    if by_token["kind"] == "accepted" else reply(by_token)),
        "byTokenUnknown": reply(by_token_unknown),
        "ambiguous": reply(ambiguous),
    }


def _lookup_occurrence_child(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    child = def_with_digest(api, {"definitionId": "maintenance"},
                            api.DurableRebindManifest.declare(lambda r: None), p)
    slot_decl = {"key": "maintenance-step", "pin": child["pin"],
                 "input": child["input"], "output": child["output"]}
    m = api.DurableRebindManifest.declare(lambda r: r.child(slot_decl, child))
    ok = api.lookup_occurrence_declaration(m, "child", "maintenance-step", p)
    wrong_key = api.lookup_occurrence_declaration(m, "child", "zz", p)
    wrong_kind = api.lookup_occurrence_declaration(m, "actor", "maintenance-step", p)
    return {
        "ok": ({"kind": "accepted", "pin": plain(ok["value"]["pin"]),
                "hasChildManifest": "childManifest" in ok["value"],
                "hasChildDefinition": "childDefinition" in ok["value"]}
               if ok["kind"] == "accepted" else reply(ok)),
        "wrongKey": reply(wrong_key),
        "wrongKind": reply(wrong_kind),
    }


def _lookup_occurrence_actor(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    nested = def_with_digest(api, {"definitionId": "nested"},
                             api.DurableRebindManifest.declare(lambda r: None), p)
    actor = {
        "key": "actor", "pin": nested["pin"], "input": nested["input"], "output": nested["output"],
        "stages": ["prepare", "finish"],
        "validateStage": lambda _stage, _input: api.accepted(UNDEFINED),
        "runStage": _async_run_stage,
    }
    m = api.DurableRebindManifest.declare(lambda r: r.actor(actor))
    ok = api.lookup_occurrence_declaration(m, "actor", "actor", p)
    if ok["kind"] == "accepted":
        return {"kind": "accepted", "pin": plain(ok["value"]["pin"]), "stages": ok["value"]["stages"],
                "hasValidateStage": "validateStage" in ok["value"]}
    return reply(ok)


def _lookup_occurrence_region(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    nested = def_with_digest(api, {"definitionId": "nested"},
                             api.DurableRebindManifest.declare(lambda r: None), p)
    slot = slot_from_spec(api, {"slotId": "value", "accepts": "str"})
    region_def = region_definition_fixture(slot)
    region = {"key": "region", "pin": nested["pin"], "input": nested["input"],
              "output": nested["output"], "definition": region_def}
    m = api.DurableRebindManifest.declare(lambda r: r.region(region))
    ok = api.lookup_occurrence_declaration(m, "region", "region", p)
    if ok["kind"] == "accepted":
        return {"kind": "accepted", "pin": plain(ok["value"]["pin"]),
                "hasRegionDefinition": "regionDefinition" in ok["value"]}
    return reply(ok)


def actor_fixture(api: Any, pin: Any, stages: list[str], validate_stage: Any) -> dict[str, Any]:
    codec = identity_codec(api)

    async def run_stage(_stage: Any, _input: Any, _root: Any) -> dict[str, Any]:
        return {"status": "COMPLETE", "value": 1.0}

    return {"key": "a", "pin": pin, "input": codec, "output": codec, "stages": stages,
            "validateStage": validate_stage, "runStage": run_stage}


def memory_fixture(api: Any, scopes: list[str], confirm: Any = None) -> dict[str, Any]:
    if confirm is None:
        def confirm(_candidate: Any) -> dict[str, Any]:
            return api.rejected("SCOPE_DENIED")
    codec = identity_codec(api)
    return {"id": "m", "pin": "v1",
            "fields": {"f": {"codec": codec, "scopes": scopes, "maxEntries": 1.0,
                             "retentionMs": 1.0, "confirm": confirm}}}


def operation_fixture(api: Any, replay: str, classify: Any) -> dict[str, Any]:
    codec = identity_codec(api)

    async def dispatch(_ref: Any, _input: Any) -> dict[str, Any]:
        return {"status": "COMPLETE", "value": 1.0}

    async def readback(_original: Any) -> dict[str, Any]:
        return {"status": "COMPLETE", "value": 1.0}

    return {
        "providerId": "p", "adapterId": "a", "adapterPin": "pin",
        "resourceNamespace": lambda _input: "n",
        "input": codec, "descriptor": codec, "output": codec,
        "makeReadback": lambda _ref, _input: 1, "resourceKey": lambda _input: "k",
        "replay": replay, "classify": classify,
        "dispatch": dispatch, "readback": readback,
    }


def bind_capability(api: Any, slot: Any) -> Any:
    from domain_harness.region import bind_workflow_function

    return bind_workflow_function({
        "id": "lookup", "description": "lookup", "inputs": {"value": slot},
        "outputs": {"value": slot},
        "input": lambda reader: reader.read("value", slot),
        "node": {
            "id": "lookup", "goal": "lookup", "requiredKnowledge": [], "replay": "pure-read-only",
            "before": lambda: {"status": "COMPLETE", "value": UNDEFINED},
            "run": lambda v: {"status": "COMPLETE", "value": v},
            "after": lambda: {"status": "COMPLETE", "value": UNDEFINED},
            "project": lambda: {"effect": "none", "detail": None},
        },
        "output": lambda v, writer: writer.put("value", slot, v),
    })


def region_definition_fixture(slot: Any, capabilities: Any = None,
                              overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    overrides = overrides or {}

    async def async_knowledge_current() -> dict[str, Any]:
        return {}

    async def async_current() -> bool:
        return True

    knowledge_current = async_knowledge_current if overrides.get("asyncCurrent") else (lambda: {})
    knowledge = {
        "maxItems": overrides.get("maxItems", 1.0),
        "equal": _same_is,
        "current": knowledge_current,
    }
    return {
        "id": "region", "goal": "query",
        "constraints": overrides.get("constraints", []),
        "limits": {"maxWork": 100.0, "maxDescendantDepth": 1.0, "maxCandidateBytes": 1024.0,
                   "maxJsonDepth": 8.0, "maxJsonItems": 100.0, "maxNodes": 2.0,
                   "maxBindings": 2.0, "maxEdits": 1.0, "maxProjectionBytes": 1024.0},
        "capabilities": capabilities if capabilities is not None else [],
        "knowledge": knowledge,
        "current": async_current if overrides.get("asyncCurrent") else (lambda: True),
        "requiredKnowledge": [], "optionalKnowledge": [],
        "contextSlots": {"value": slot}, "layout": [],
        "replay": overrides.get("replay", "pure-read-only"),
        "refresh": lambda: {"status": "COMPLETE",
                            "value": {"changed": [], "dependencies": [], "observations": [],
                                      "slotEvidence": {}}},
        "plan": lambda v: {"status": "COMPLETE", "value": {
            "source": "native", "proposal": {"runId": v["runId"], "regionId": v["regionId"],
                                             "planRevision": v.get("planRevision", 0.0),
                                             "factRevision": v["factRevision"], "action": "finish",
                                             "edits": []}}},
        "admit": lambda: {"status": "COMPLETE", "value": UNDEFINED},
        "canSkip": lambda: {"status": "COMPLETE", "value": UNDEFINED},
        "canRebind": lambda: {"status": "COMPLETE", "value": UNDEFINED},
        "complete": lambda: {"status": "COMPLETE", "value": "done"},
    }


async def _async_value(value: Any) -> Any:
    return value


def _same_is(a: Any, b: Any) -> bool:
    return a is b


_INVALID_DECLARATIONS = [
    ("fake-slot-rejected", lambda api, r, _slot, _cap: r.slot(
        {"key": "k", "slot": {"id": "s"}, "codec": identity_codec(api)})),
    ("actor-duplicate-stages", lambda api, r, _slot, _cap: r.actor(actor_fixture(
        api, pinned_of("p", "pkg", "c" * 64), ["x", "x"], lambda _s, _i: api.accepted(UNDEFINED)))),
    ("actor-empty-stages", lambda api, r, _slot, _cap: r.actor(actor_fixture(
        api, pinned_of("p", "pkg", "c" * 64), [], lambda _s, _i: api.accepted(UNDEFINED)))),
    ("actor-async-validate-stage", lambda api, r, _slot, _cap: r.actor(actor_fixture(
        api, pinned_of("p", "pkg", "c" * 64), ["x"], _async_validate))),
    ("memory-duplicate-scopes", lambda api, r, _slot, _cap: r.memory(memory_fixture(api, ["user", "user"]))),
    ("memory-unknown-scope", lambda api, r, _slot, _cap: r.memory(memory_fixture(api, ["galaxy"]))),
    ("memory-async-confirm", lambda api, r, _slot, _cap: r.memory(memory_fixture(
        api, ["app"], _async_reject_scope))),
    ("operation-bad-replay", lambda api, r, _slot, _cap: r.operation(operation_fixture(
        api, "always", lambda _o: api.accepted(
            {"kind": "unknown", "operationId": "o", "code": "PROVIDER_UNKNOWN"})))),
    ("operation-async-classify", lambda api, r, _slot, _cap: r.operation(operation_fixture(
        api, "never", _async_classify))),
    ("wait-async-verify-allowed", lambda api, r, _slot, _cap: r.wait(
        {"id": "w", "pin": "p", "codec": identity_codec(api), "verify": _async_reject_scope})),
    ("region-fake-capability", lambda api, r, slot, capability: r.region(
        {"key": "k", "pin": pinned_of("p", "pkg", "c" * 64), "input": identity_codec(api),
         "output": identity_codec(api),
         "definition": region_definition_fixture(slot, [dict(capability)])})),
    ("region-bad-replay", lambda api, r, slot, _cap: r.region(
        {"key": "k", "pin": pinned_of("p", "pkg", "c" * 64), "input": identity_codec(api),
         "output": identity_codec(api),
         "definition": region_definition_fixture(slot, [], {"replay": "sometimes"})})),
    ("region-missing-knowledge", lambda api, r, slot, _cap: r.region(
        {"key": "k", "pin": pinned_of("p", "pkg", "c" * 64), "input": identity_codec(api),
         "output": identity_codec(api),
         "definition": {**region_definition_fixture(slot), "knowledge": UNDEFINED}})),
    ("region-async-current", lambda api, r, slot, _cap: r.region(
        {"key": "k", "pin": pinned_of("p", "pkg", "c" * 64), "input": identity_codec(api),
         "output": identity_codec(api),
         "definition": region_definition_fixture(slot, [], {"asyncCurrent": True})})),
    ("region-knowledge-max-items-over", lambda api, r, slot, _cap: r.region(
        {"key": "k", "pin": pinned_of("p", "pkg", "c" * 64), "input": identity_codec(api),
         "output": identity_codec(api),
         "definition": region_definition_fixture(slot, [], {"maxItems": 4097.0})})),
    ("region-constraints-non-json", lambda api, r, slot, _cap: r.region(
        {"key": "k", "pin": pinned_of("p", "pkg", "c" * 64), "input": identity_codec(api),
         "output": identity_codec(api),
         "definition": region_definition_fixture(slot, [], {"constraints": lambda: 1})})),
]


async def _async_validate(_stage: Any, _input: Any) -> dict[str, Any]:
    return {"kind": "accepted", "value": UNDEFINED}


async def _async_reject_scope(_event: Any) -> dict[str, Any]:
    return {"kind": "rejected", "code": "SCOPE_DENIED"}


async def _async_classify(_original: Any) -> dict[str, Any]:
    return {"kind": "accepted",
            "value": {"kind": "unknown", "operationId": "o", "code": "PROVIDER_UNKNOWN"}}


def _register_invalid_declarations() -> None:
    for label, build in _INVALID_DECLARATIONS:
        case = f"codec-rebind/{label}"

        def run(api: Any, ctx: Context, a: list[Any], _build: Any = build) -> str:
            slot = slot_from_spec(api, {"slotId": "value", "accepts": "str"})
            capability = bind_capability(api, slot)
            api.DurableRebindManifest.declare(lambda r: _build(api, r, slot, capability))
            return "no-throw"

        RUNS[case] = run


_register_invalid_declarations()


def _child_pin_mismatch(api: Any, ctx: Context, _a: list[Any]) -> str:
    child = def_with_digest(api, {"definitionId": "kid"},
                            api.DurableRebindManifest.declare(lambda r: None),
                            api.default_durable_store_limits())
    slot = {"key": "kid", "pin": {**child["pin"], "version": "2"},
            "input": child["input"], "output": child["output"]}
    api.DurableRebindManifest.declare(lambda r: r.child(slot, child))
    return "no-throw"


def _child_codec_identity(api: Any, ctx: Context, _a: list[Any]) -> str:
    child = def_with_digest(api, {"definitionId": "kid"},
                            api.DurableRebindManifest.declare(lambda r: None),
                            api.default_durable_store_limits())
    fresh_codec = {"id": "string-v1", "version": 1, "encode": lambda v: v,
                   "decode": lambda v: api.accepted(v)}
    slot = {"key": "kid", "pin": child["pin"], "input": fresh_codec, "output": child["output"]}
    api.DurableRebindManifest.declare(lambda r: r.child(slot, child))
    return "no-throw"


_register([
    ("codec-rebind/declare-empty-inspect", _declare_empty_inspect),
    ("codec-rebind/declare-empty-memory-only", _declare_empty_memory_only),
    ("codec-rebind/declare-order-independent", _declare_order_independent),
    ("codec-rebind/single-wait-digest", _single_wait_digest),
    ("codec-rebind/late-registrar-throws", _late_registrar),
    ("codec-rebind/duplicate-throws", _duplicate),
    ("codec-rebind/duplicate-caught-still-throws", _duplicate_caught),
    ("codec-rebind/same-id-different-pin-throws", _same_id_different_pin),
    ("codec-rebind/build-returns-value-throws", _build_returns_value),
    ("codec-rebind/build-returns-promise-throws", _build_returns_promise),
    ("codec-rebind/async-build-throws", _async_build),
    ("codec-rebind/build-raw-error-propagates", _build_raw_error),
    ("codec-rebind/constructor-token-guard", _constructor_token_guard),
    ("codec-rebind/inspect-prototype-only-object", _inspect_prototype_only),
    ("codec-rebind/inspect-mutation-and-restore", _inspect_mutation_and_restore),
    ("codec-rebind/inspect-long-key-pin-mismatch", _inspect_long_key),
    ("codec-rebind/inspect-max-stage-subjects", _inspect_max_stage_subjects),
    ("codec-rebind/inspect-max-checkpoint-bytes", _inspect_max_checkpoint_bytes),
    ("codec-rebind/memory-only-kinds", _memory_only_kinds),
    ("codec-rebind/registered-memory-identity", _registered_memory_identity),
    ("codec-rebind/lookup-memory-by-id-pin", _lookup_memory_by_id_pin),
    ("codec-rebind/lookup-operation-adapter", _lookup_operation_adapter),
    ("codec-rebind/registered-wait-identity", _registered_wait_identity),
    ("codec-rebind/lookup-wait-and-verify", _lookup_wait_and_verify),
    ("codec-rebind/lookup-slot-by-key-and-token", _lookup_slot_by_key_and_token),
    ("codec-rebind/lookup-occurrence-child", _lookup_occurrence_child),
    ("codec-rebind/lookup-occurrence-actor", _lookup_occurrence_actor),
    ("codec-rebind/lookup-occurrence-region", _lookup_occurrence_region),
    ("codec-rebind/child-pin-mismatch-throws", _child_pin_mismatch),
    ("codec-rebind/child-codec-identity-throws", _child_codec_identity),
])

# codec-definition
WAIT_FOR_DEFS = {"id": "approval", "pin": "source-v1",
                 "codec": {"$codec": "identity-str", "id": "string-v1", "version": 1},
                 "verify": "reject-scope"}


def _digest_static_alias(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    w = wait_from_spec(api, _NO_CTX, a[0])
    definition = def_with_digest(api, {"definitionId": "catalog"},
                                 api.DurableRebindManifest.declare(lambda r: r.wait(w)), p)
    via_static = api.DurableRebindManifest.definition_digest(definition, p)
    via_internal = api.definition_manifest_digest(definition, p)
    equal = via_static["kind"] == "accepted" and via_internal["kind"] == "accepted" \
        and via_static["value"] == via_internal["value"]
    return {"static": reply(via_static), "internal": reply(via_internal), "equal": equal}


def _definition_case(mutate: Callable[[Any, Any], Any]) -> Callable[[Any, Context, list[Any]], Any]:
    def run(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
        p = api.default_durable_store_limits()
        definition = def_with_digest(api, {"definitionId": _DEF_IDS[mutate]},
                                     api.DurableRebindManifest.declare(lambda r: None), p)
        mutate(api, definition)
        return reply(api.definition_manifest_digest(definition, p))

    return run


_DEF_IDS: dict[Callable[[Any, Any], Any], str] = {}


def _mutation(definition_id: str) -> Callable[[Callable[[Any, Any], Any]], Callable[[Any, Any], Any]]:
    def wrap(fn: Callable[[Any, Any], Any]) -> Callable[[Any, Any], Any]:
        _DEF_IDS[fn] = definition_id
        return fn

    return wrap


@_mutation("s2")
def _mut_schema_two(_api: Any, definition: dict[str, Any]) -> None:
    definition["pin"]["schemaVersion"] = 2


@_mutation("sm")
def _mut_state_codec(api: Any, definition: dict[str, Any]) -> None:
    definition["state"] = {"id": "other", "version": 1, "encode": lambda v: v,
                           "decode": lambda v: api.accepted(v)}


@_mutation("ce")
def _mut_continuations_empty(_api: Any, definition: dict[str, Any]) -> None:
    definition["continuations"] = {}


@_mutation("bn")
def _mut_continuation_bad_name(_api: Any, definition: dict[str, Any]) -> None:
    definition["continuations"] = {" ": lambda: _async_step(1)}


@_mutation("ai")
def _mut_async_initialize(_api: Any, definition: dict[str, Any]) -> None:
    async def initialize(v: Any) -> dict[str, Any]:
        return {"next": "go", "state": v}

    definition["initialize"] = initialize


@_mutation("ac")
def _mut_async_control(_api: Any, definition: dict[str, Any]) -> None:
    async def control() -> dict[str, Any]:
        return {}

    definition["control"] = control


@_mutation("l2")
def _mut_limits_two_keys(_api: Any, definition: dict[str, Any]) -> None:
    definition["limits"] = {"maxCalls": 10.0, "maxSteps": 10.0}


@_mutation("nd")
def _mut_native_depth_over(_api: Any, definition: dict[str, Any]) -> None:
    definition["limits"] = {"maxCalls": 10.0, "maxSteps": 10.0, "maxDepth": 65.0}
    definition["durableLimits"] = {"maxDepth": 64.0}


def _accept_native_depth_equal(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    definition = def_with_digest(api, {"definitionId": "ne", "durableLimits": {"maxDepth": 64.0}},
                                 api.DurableRebindManifest.declare(lambda r: None), p)
    definition["limits"] = {"maxCalls": 10.0, "maxSteps": 10.0, "maxDepth": 64.0}
    definition["pin"]["codecManifestDigest"] = api.definition_manifest_digest(definition, p)["value"]
    return reply(api.definition_manifest_digest(definition, p))


@_mutation("dl")
def _mut_durable_limits_storeonly(_api: Any, definition: dict[str, Any]) -> None:
    definition["durableLimits"] = {"maxRuns": 10.0}


def _accept_async_validate_and_observe(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    definition = def_from_spec(api, {"definitionId": "ao"},
                               api.DurableRebindManifest.declare(lambda r: None))

    async def validate() -> dict[str, Any]:
        return {"status": "COMPLETE", "value": UNDEFINED}

    async def observe() -> dict[str, Any]:
        return {}

    definition["completion"] = {"goal": "ao", "requiredKnowledge": [], "terminalReads": 0.0,
                                "validate": validate, "observe": observe}
    definition["pin"]["codecManifestDigest"] = api.definition_manifest_digest(definition, p)["value"]
    return reply(api.definition_manifest_digest(definition, p))


def _accept_required_knowledge_junk(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    definition = def_with_digest(api, {"definitionId": "rk", "requiredKnowledge": [{"bad": 1.0}]},
                                 api.DurableRebindManifest.declare(lambda r: None), p)
    return reply(api.definition_manifest_digest(definition, p))


def _accept_sync_continuation(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    definition = def_with_digest(api, {"definitionId": "sc", "continuations": "sync"},
                                 api.DurableRebindManifest.declare(lambda r: None), p)
    return reply(api.definition_manifest_digest(definition, p))


def _operation_recovery_ok(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    w = wait_from_spec(api, _NO_CTX, WAIT_FOR_DEFS)
    definition = def_from_spec(api, {"definitionId": "rec"},
                               api.DurableRebindManifest.declare(lambda r: r.wait(w)))
    definition["continuations"] = {
        "go": lambda: _async_step(1), "go2": lambda: _async_step(2)}
    definition["operationRecovery"] = {"go": {"slot": "k", "resume": "go2"}}
    definition["pin"]["codecManifestDigest"] = api.definition_manifest_digest(definition, p)["value"]
    return reply(api.definition_manifest_digest(definition, p))


@_mutation("re0")
def _mut_recovery_empty(_api: Any, definition: dict[str, Any]) -> None:
    definition["operationRecovery"] = {}


@_mutation("reu")
def _mut_recovery_unknown(_api: Any, definition: dict[str, Any]) -> None:
    definition["operationRecovery"] = {"zz": {"slot": "k", "resume": "go"}}


@_mutation("rrs")
def _mut_recovery_self(_api: Any, definition: dict[str, Any]) -> None:
    definition["operationRecovery"] = {"go": {"slot": "k", "resume": "go"}}


@_mutation("rex")
def _mut_recovery_extra(_api: Any, definition: dict[str, Any]) -> None:
    definition["operationRecovery"] = {"go": {"slot": "k", "resume": "go2", "zz": 1.0}}


@_mutation("ge")
def _mut_goal_empty(_api: Any, definition: dict[str, Any]) -> None:
    definition["completion"] = {"goal": "", "requiredKnowledge": [], "terminalReads": 0.0,
                                "validate": lambda: {"status": "COMPLETE", "value": UNDEFINED}}


@_mutation("tr")
def _mut_terminal_reads_negative(_api: Any, definition: dict[str, Any]) -> None:
    definition["completion"] = {"goal": "tr", "requiredKnowledge": [], "terminalReads": -1.0,
                                "validate": lambda: {"status": "COMPLETE", "value": UNDEFINED}}


def _accept_memory_field(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    domain = memory_from_spec(api, _NO_CTX, a[0])
    definition = def_from_spec(api, {"definitionId": "mf"},
                               api.DurableRebindManifest.declare(lambda r: r.memory(domain)))
    definition["memory"] = domain["fields"]
    definition["pin"]["codecManifestDigest"] = api.definition_manifest_digest(definition, p)["value"]
    return reply(api.definition_manifest_digest(definition, p))


def _bind_ok(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    w = wait_from_spec(api, _NO_CTX, a[0])
    other = wait_from_spec(api, _NO_CTX, a[1])
    definition = def_with_digest(api, {"definitionId": "catalog"},
                                 api.DurableRebindManifest.declare(lambda r: r.wait(w)), p)

    def registry_build(r: Any) -> None:
        r.wait(w)
        r.wait(other)

    registry = api.DurableRebindManifest.declare(registry_build)
    return proj_bound(api.bind_durable_definition(definition, registry, p))


def _bind_case(make_registry: Callable[[Any, Any, Any], Any],
               patch: Callable[[dict[str, Any]], dict[str, Any]] | None = None) -> Callable[[Any, Context, list[Any]], Any]:
    def run(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
        p = api.default_durable_store_limits()
        w = wait_from_spec(api, _NO_CTX, a[0])
        definition = def_with_digest(api, {"definitionId": "catalog"},
                                     api.DurableRebindManifest.declare(lambda r: r.wait(w)), p)
        registry = make_registry(api, w, p)
        target = patch(definition) if patch is not None else definition
        return proj_bound(api.bind_durable_definition(target, registry, p))

    return run


def _bind_wrong_pin(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    w = wait_from_spec(api, _NO_CTX, a[0])
    definition = def_with_digest(api, {"definitionId": "catalog"},
                                 api.DurableRebindManifest.declare(lambda r: r.wait(w)), p)
    registry = api.DurableRebindManifest.declare(lambda r: r.wait(w))
    wrong = dict(definition)
    wrong["pin"] = {**definition["pin"], "codecManifestDigest": "f" * 64}
    return proj_bound(api.bind_durable_definition(wrong, registry, p))


def _bind_substitute(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    w = wait_from_spec(api, _NO_CTX, a[0])
    definition = def_with_digest(api, {"definitionId": "catalog"},
                                 api.DurableRebindManifest.declare(lambda r: r.wait(w)), p)
    substitute = api.DurableRebindManifest.declare(lambda r: r.wait(dict(w)))
    return proj_bound(api.bind_durable_definition(definition, substitute, p))


def _bind_empty_registry(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    w = wait_from_spec(api, _NO_CTX, a[0])
    definition = def_with_digest(api, {"definitionId": "catalog"},
                                 api.DurableRebindManifest.declare(lambda r: r.wait(w)), p)
    return proj_bound(api.bind_durable_definition(
        definition, api.DurableRebindManifest.declare(lambda r: None), p))


def _bind_limits_changed(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    w = wait_from_spec(api, _NO_CTX, a[0])
    definition = def_with_digest(api, {"definitionId": "catalog"},
                                 api.DurableRebindManifest.declare(lambda r: r.wait(w)), p)
    registry = api.DurableRebindManifest.declare(lambda r: r.wait(w))
    changed = dict(definition)
    changed["limits"] = {**definition["limits"], "maxSteps": 11.0}
    return proj_bound(api.bind_durable_definition(changed, registry, p))


def _bind_current_after_mutation(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    w = wait_from_spec(api, _NO_CTX, a[0])
    definition = def_with_digest(api, {"definitionId": "catalog"},
                                 api.DurableRebindManifest.declare(lambda r: r.wait(w)), p)
    registry = api.DurableRebindManifest.declare(lambda r: r.wait(w))
    bound = api.bind_durable_definition(definition, registry, p)
    if bound["kind"] != "accepted":
        return proj_bound(bound)
    before = bound["value"].current()
    w["pin"] = "modified"
    during = bound["value"].current()
    w["pin"] = a[0]["pin"]
    after = bound["value"].current()
    return {"before": before, "during": during, "after": after}


def _two_children(sx: Any, dx: Any, sy: Any, dy: Any) -> Callable[[Any], None]:
    def build(r: Any) -> None:
        r.child(sx, dx)
        r.child(sy, dy)

    return build


def _three_children(sx: Any, dx: Any, sy: Any, dy: Any, sc: Any, dc: Any) -> Callable[[Any], None]:
    def build(r: Any) -> None:
        r.child(sx, dx)
        r.child(sy, dy)
        r.child(sc, dc)

    return build


def _bind_twin_conflict(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    gc = def_with_digest(api, {"definitionId": "gc"},
                         api.DurableRebindManifest.declare(lambda r: None), p)
    slot_c = {"key": "c", "pin": gc["pin"], "input": gc["input"], "output": gc["output"]}
    def_x = def_with_digest(api, {"definitionId": "dupe"},
                            api.DurableRebindManifest.declare(lambda r: r.child(slot_c, gc)), p)
    def_y = def_with_digest(api, {"definitionId": "dupe"},
                            api.DurableRebindManifest.declare(lambda r: r.child(slot_c, gc)), p)
    slot_x = {"key": "x", "pin": def_x["pin"], "input": def_x["input"], "output": def_x["output"]}
    slot_y = {"key": "y", "pin": def_y["pin"], "input": def_y["input"], "output": def_y["output"]}
    holder = def_with_digest(api, {"definitionId": "holder"},
                             api.DurableRebindManifest.declare(_two_children(slot_x, def_x, slot_y, def_y)), p)
    registry = api.DurableRebindManifest.declare(_three_children(slot_x, def_x, slot_y, def_y, slot_c, gc))
    digest_x = api.definition_manifest_digest(def_x, p)["value"]
    digest_y = api.definition_manifest_digest(def_y, p)["value"]
    return {"sameDigest": digest_x == digest_y,
            "bind": proj_bound(api.bind_durable_definition(holder, registry, p))}


def _bind_unregistered_child(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    child = def_with_digest(api, {"definitionId": "maintenance"},
                            api.DurableRebindManifest.declare(lambda r: None), p)
    slot_decl = {"key": "maintenance-step", "pin": child["pin"],
                 "input": child["input"], "output": child["output"]}
    parent = def_with_digest(api, {"definitionId": "parent"},
                             api.DurableRebindManifest.declare(lambda r: r.child(slot_decl, child)), p)
    return proj_bound(api.bind_durable_definition(
        parent, api.DurableRebindManifest.declare(lambda r: None), p))


def _bind_child_chain(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    child = def_with_digest(api, {"definitionId": "maintenance"},
                            api.DurableRebindManifest.declare(lambda r: None), p)
    slot_decl = {"key": "maintenance-step", "pin": child["pin"],
                 "input": child["input"], "output": child["output"]}
    parent = def_with_digest(api, {"definitionId": "parent"},
                             api.DurableRebindManifest.declare(lambda r: r.child(slot_decl, child)), p)
    registry = api.DurableRebindManifest.declare(lambda r: r.child(slot_decl, child))
    return proj_bound(api.bind_durable_definition(parent, registry, p))


def build_chain(api: Any) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    chain: list[Any] = [None] * 5
    slots: list[Any] = [None] * 5
    for i in range(4, -1, -1):
        child_idx = i + 1
        slot_decl = ({"key": f"child-{child_idx}", "pin": chain[child_idx]["pin"],
                      "input": chain[child_idx]["input"], "output": chain[child_idx]["output"]}
                     if child_idx < 5 else None)
        slots[i] = slot_decl
        if child_idx < 5:
            child = chain[child_idx]

            def child_build(r: Any, sd: Any = slot_decl, c: Any = child) -> None:
                r.child(sd, c)

            manifest = api.DurableRebindManifest.declare(child_build)
        else:
            manifest = api.DurableRebindManifest.declare(lambda r: None)
        chain[i] = def_with_digest(api, {"definitionId": f"level-{i}"}, manifest, p)

    def registry_build(r: Any) -> None:
        for i in range(4):
            r.child(slots[i], chain[i + 1])

    registry = api.DurableRebindManifest.declare(registry_build)
    return {"root": chain[0], "registry": registry}


def _bind_chain_depth(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    built = build_chain(api)
    p = api.default_durable_store_limits()
    return {
        "default": proj_bound(api.bind_durable_definition(built["root"], built["registry"], p)),
        "maxDepthThree": proj_bound(api.bind_durable_definition(
            built["root"], built["registry"], {**p, "maxDepth": 3.0})),
        "maxDepthFour": proj_bound(api.bind_durable_definition(
            built["root"], built["registry"], {**p, "maxDepth": 4.0})),
    }


def _bind_chain_stage_subjects(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    built = build_chain(api)
    p = api.default_durable_store_limits()
    return {
        "maxSubjectsFour": proj_bound(api.bind_durable_definition(
            built["root"], built["registry"], {**p, "maxStageSubjects": 4.0})),
        "maxSubjectsFive": proj_bound(api.bind_durable_definition(
            built["root"], built["registry"], {**p, "maxStageSubjects": 5.0})),
    }


def _bind_self_cycle(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    p = api.default_durable_store_limits()
    definition = def_from_spec(api, {"definitionId": "selfy"}, None)
    slot_self = {"key": "me", "pin": definition["pin"], "input": definition["input"],
                 "output": definition["output"]}
    definition["manifest"] = api.DurableRebindManifest.declare(lambda r: r.child(slot_self, definition))
    registry = api.DurableRebindManifest.declare(lambda r: r.child(slot_self, definition))
    # TS ``…definitionManifestDigest(def, p).value`` 在拒绝形态上是 undefined。
    digest_result = api.definition_manifest_digest(definition, p)
    definition["pin"]["codecManifestDigest"] = digest_result.get("value", UNDEFINED)
    return {"inspect": reply(api.inspect_rebind_manifest(definition["manifest"], p)),
            "bind": proj_bound(api.bind_durable_definition(definition, registry, p))}


_register([
    ("codec-definition/digest-static-alias", _digest_static_alias),
    ("codec-definition/digest-schema-two", _definition_case(_mut_schema_two)),
    ("codec-definition/digest-state-codec-mismatch", _definition_case(_mut_state_codec)),
    ("codec-definition/reject-continuations-empty", _definition_case(_mut_continuations_empty)),
    ("codec-definition/reject-continuation-bad-name", _definition_case(_mut_continuation_bad_name)),
    ("codec-definition/reject-async-initialize", _definition_case(_mut_async_initialize)),
    ("codec-definition/reject-async-control", _definition_case(_mut_async_control)),
    ("codec-definition/reject-limits-two-keys", _definition_case(_mut_limits_two_keys)),
    ("codec-definition/reject-native-depth-over", _definition_case(_mut_native_depth_over)),
    ("codec-definition/accept-native-depth-equal", _accept_native_depth_equal),
    ("codec-definition/reject-durable-limits-storeonly", _definition_case(_mut_durable_limits_storeonly)),
    ("codec-definition/accept-async-validate-and-observe", _accept_async_validate_and_observe),
    ("codec-definition/accept-required-knowledge-junk", _accept_required_knowledge_junk),
    ("codec-definition/accept-sync-continuation", _accept_sync_continuation),
    ("codec-definition/operation-recovery-ok", _operation_recovery_ok),
    ("codec-definition/reject-operation-recovery-empty", _definition_case(_mut_recovery_empty)),
    ("codec-definition/reject-operation-recovery-unknown-continuation", _definition_case(_mut_recovery_unknown)),
    ("codec-definition/reject-operation-recovery-resume-self", _definition_case(_mut_recovery_self)),
    ("codec-definition/reject-operation-recovery-extra-key", _definition_case(_mut_recovery_extra)),
    ("codec-definition/reject-goal-empty", _definition_case(_mut_goal_empty)),
    ("codec-definition/reject-terminal-reads-negative", _definition_case(_mut_terminal_reads_negative)),
    ("codec-definition/accept-memory-field", _accept_memory_field),
    ("codec-definition/bind-ok", _bind_ok),
    ("codec-definition/bind-wrong-pin-digest", _bind_wrong_pin),
    ("codec-definition/bind-substitute-manifest", _bind_substitute),
    ("codec-definition/bind-empty-registry", _bind_empty_registry),
    ("codec-definition/bind-limits-changed", _bind_limits_changed),
    ("codec-definition/bind-current-after-mutation", _bind_current_after_mutation),
    ("codec-definition/bind-twin-pin-identity-conflict", _bind_twin_conflict),
    ("codec-definition/bind-unregistered-child", _bind_unregistered_child),
    ("codec-definition/bind-child-chain", _bind_child_chain),
    ("codec-definition/bind-chain-depth-bound", _bind_chain_depth),
    ("codec-definition/bind-chain-stage-subjects", _bind_chain_stage_subjects),
    ("codec-definition/bind-self-child-cycle", _bind_self_cycle),
])

# codec-artifact
BASE_REF = {"id": "a1", "owner": {"kind": "app", "id": "app-scope"}, "runId": "r1",
            "occurrenceId": "r1", "resourceKind": "file", "version": "v1"}


def _identity_case(overrides: dict[str, Any] | None = None,
                   run_id: str = "r1", scope: str = "app-scope") -> Callable[[Any, Context, list[Any]], Any]:
    def run(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
        ref = dict(BASE_REF)
        if overrides:
            ref.update(overrides)
        return reply(api.artifact_identity(ref, run_id, scope, api.default_durable_store_limits()))

    return run


def _identity_with_digest(api: Any, ctx: Context, _a: list[Any]) -> dict[str, Any]:
    ref = {**BASE_REF, "digest": "d" * 64}
    return reply(api.artifact_identity(ref, "r1", "app-scope", api.default_durable_store_limits()))


def _identity_nul_id(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    ref = dict(BASE_REF)
    ref["id"] = a[0]
    return reply(api.artifact_identity(ref, "r1", "app-scope", api.default_durable_store_limits()))


def _identity_bound_passthrough(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    return reply(api.artifact_identity(a[0], a[1], a[2], limits_with(api, a[3])))


def _identity_ref_kind(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    return reply(api.artifact_identity(a[0], "r1", "app-scope", api.default_durable_store_limits()))


def _identity_proxy_ref(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    return reply(api.artifact_identity(exotic(a[0]["$v"]), "r1", "app-scope",
                                       api.default_durable_store_limits()))


def _attach_twice(api: Any, ctx: Context, _a: list[Any]) -> str:
    root: dict[str, Any] = {}
    api.attach_durable_artifacts(root, _stale_runner)
    api.attach_durable_artifacts(root, _stale_runner)
    return "no-throw"


async def _stale_runner(_ref: Any, _verify: Any) -> dict[str, Any]:
    return {"kind": "rejected", "code": "ARTIFACT_STALE"}


async def _validate_delegates(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    root: dict[str, Any] = {}
    log = ctx.doubles["log"]

    async def runner(ref: Any, verify: Any) -> dict[str, Any]:
        log.log("runner", {"id": ref["id"]})
        result = await verify(ref)
        log.log("runner-done", {"kind": result["kind"]})
        return result

    detach = api.attach_durable_artifacts(root, runner)

    async def verify_ref(ref: Any) -> dict[str, Any]:
        log.log("verify", {"id": ref["id"]})
        return api.accepted("current")

    outcome = await api.validate_artifact_reference(root, a[0], verify_ref)
    detach()

    async def verify_x(_ref: Any) -> dict[str, Any]:
        return api.accepted("x")

    detached = await api.validate_artifact_reference(root, a[0], verify_x)
    return {"outcome": reply(outcome), "detached": reply(detached)}


def _validate_no_runner(api: Any, ctx: Context, a: list[Any]) -> Any:
    async def run() -> dict[str, Any]:
        async def verify(_ref: Any) -> dict[str, Any]:
            return api.accepted("x")

        return reply(await api.validate_artifact_reference({}, a[0], verify))

    return run()


async def _validate_runner_rejects(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    root: dict[str, Any] = {}
    log = ctx.doubles["log"]

    async def runner(_ref: Any, _verify: Any) -> dict[str, Any]:
        log.log("runner-only", {})
        return api.rejected("ARTIFACT_STALE")

    detach = api.attach_durable_artifacts(root, runner)

    async def verify(_ref: Any) -> dict[str, Any]:
        log.log("verify-must-not-run", {})
        return api.accepted("x")

    outcome = await api.validate_artifact_reference(root, a[0], verify)
    detach()
    return reply(outcome)


async def _verify_throw_propagates(api: Any, ctx: Context, a: list[Any]) -> dict[str, Any]:
    root: dict[str, Any] = {}

    async def runner(ref: Any, verify: Any) -> dict[str, Any]:
        return await verify(ref)

    detach = api.attach_durable_artifacts(root, runner)

    async def verify(_ref: Any) -> dict[str, Any]:
        raise _DomainError("VERIFY_BOOM")

    try:
        outcome = await api.validate_artifact_reference(root, a[0], verify)
        detach()
        return reply(outcome)
    except BaseException:
        detach()
        raise


_register([
    ("codec-artifact/identity-ok", _identity_case()),
    ("codec-artifact/identity-with-digest-ok", _identity_with_digest),
    ("codec-artifact/identity-extra-field", _identity_case({"note": "x"})),
    ("codec-artifact/identity-wrong-owner-kind", _identity_case({"owner": {"kind": "user", "id": "app-scope"}})),
    ("codec-artifact/identity-wrong-scope", _identity_case({"owner": {"kind": "app", "id": "other"}})),
    ("codec-artifact/identity-wrong-run", _identity_case({"runId": "r2"})),
    ("codec-artifact/identity-wrong-occurrence", _identity_case({"occurrenceId": "r2"})),
    ("codec-artifact/identity-empty-id", _identity_case({"id": ""})),
    ("codec-artifact/identity-blank-id", _identity_case({"id": "   "})),
    ("codec-artifact/identity-nul-id", _identity_nul_id),
    ("codec-artifact/identity-id-exact-key-bytes", _identity_case({"id": "a" * 256})),
    ("codec-artifact/identity-id-over-key-bytes", _identity_case({"id": "a" * 257})),
    ("codec-artifact/identity-digest-empty", _identity_case({"digest": ""})),
    ("codec-artifact/identity-canonical-bound-passthrough",
     lambda api, ctx, a: _identity_bound_passthrough(api, ctx, a)),
    ("codec-artifact/identity-ref-number", _identity_ref_kind),
    ("codec-artifact/identity-ref-string", _identity_ref_kind),
    ("codec-artifact/identity-ref-array", _identity_ref_kind),
    ("codec-artifact/identity-ref-proxy-canonical-invalid", _identity_proxy_ref),
    ("codec-artifact/attach-twice-throws", _attach_twice),
    ("codec-artifact/validate-delegates", _validate_delegates),
    ("codec-artifact/validate-no-runner", _validate_no_runner),
    ("codec-artifact/validate-runner-rejects-without-verify", _validate_runner_rejects),
    ("codec-artifact/verify-throw-propagates", _verify_throw_propagates),
])


# ---------------------------------------------------------------- entry point

def run_python_candidate(scenario: str, ctx: Context, decoded_args: list[Any]) -> Any:
    """按 case 名在 Python 候选上执行与 ``scenarios.mjs`` 对应 ``run`` 完全相同的调用。"""
    api = _codec()
    run = RUNS.get(scenario)
    if run is None:
        raise AssertionError(f"UNKNOWN_SCENARIO {scenario}")
    return run(api, ctx, decoded_args)


__all__ = [
    "BASE_PIN",
    "BASE_REF",
    "CODES",
    "MEMORY_SPEC",
    "OPERATION_SPEC",
    "RUNS",
    "WAIT_SPEC",
    "build_chain",
    "run_python_candidate",
]
