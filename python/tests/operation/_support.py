"""D02 测试辅助：把 ``ts/scenarios.mjs`` 的声明式 adapterSpec 在 Python 侧等价构造。

与 TS 端共享同一份 ``record.input``（TV）与 ``record.doubles``（``effect-counter``），
不执行输入代码，也不从候选输出反推预期。``run_python_candidate`` 是 ``scenarios.mjs``
``run`` 分发表的 1:1 镜像（wire 只载声明式 JSON spec：adapter/runner 由本模块从 spec
materialize，与 TS 侧 ``buildAdapter``/runner 闭包逐字对应）。适配器是普通 dict（自有可枚举
数据属性），因为 ``DurableRebindManifest.declare`` 对它做快照；登记按对象身份
（``registered_operation_adapter`` 检查 ``e.original is adapter``）。根对象是每用例新建的
普通可弱引用对象（生产侧用 ``id(root) → weakref`` 的身份键弱表）。

导入本模块不会导入 ``domain_harness.operation``（候选在测试函数内按需导入）。
"""
from __future__ import annotations

from typing import Any, Callable

from dh_oracle.doubles import Context
from dh_oracle.tagged import UNDEFINED as ORACLE_UNDEFINED
from domain_harness.base import UNDEFINED
from domain_harness.base._sentinel import is_undefined
from domain_harness.codec import DurableRebindManifest, accepted, default_durable_store_limits, rejected


class _JsError(Exception):
    """JS ``new Error(message)`` 的镜像（``name='Error'``，无自有字段）。"""

    name = "Error"


class _Root:
    """每用例新建的普通可弱引用根对象（TS ``{role: '…'}`` 的镜像；身份键弱表的键）。"""

    def __init__(self, role: str) -> None:
        self.role = role


_CLASSIFY_KINDS = {
    "committed": "committed",
    "no-effect": "authoritative-no-effect",
    "never-committed": "definitively-never-committed",
    "bogus-kind": "fulfilled",
    "tamper-status": "committed",
    "tamper-delete-value": "committed",
    "tamper-reflect-delete": "committed",
}


def build_codec(spec: dict[str, Any]) -> dict[str, Any]:
    """TS ``buildCodec``：``{id, version, mode}`` → codec dict；mode ∈ identity |
    encode-throw | encode-undefined | decode-reject | decode-add-field | flip-after-two。"""
    mode = spec.get("mode")
    if is_undefined(mode) or mode is None:
        mode = "identity"

    def ok(value: Any) -> dict[str, Any]:
        return accepted(value)

    encode: Callable[[Any], Any] = lambda value: value
    decode: Callable[[Any], dict[str, Any]] = lambda value: ok(value)
    if mode == "encode-throw":
        def encode(_value: Any) -> Any:
            raise _JsError("PRIVATE")
    elif mode == "encode-undefined":
        def encode(value: Any) -> Any:
            return {**value, "bad": UNDEFINED}
    elif mode == "decode-reject":
        def decode(_value: Any) -> dict[str, Any]:
            return rejected("OWNER_BUSY")
    elif mode == "decode-add-field":
        def decode(value: Any) -> dict[str, Any]:
            return ok({**value, "extra": 1})
    elif mode == "flip-after-two":
        state = {"calls": 0}

        def encode(value: Any) -> Any:
            state["calls"] += 1
            return value if state["calls"] <= 2 else {**value, "flipped": True}
    return {"id": spec["id"], "version": spec["version"], "encode": encode, "decode": decode}


def constant_getter(value: Any, message: str) -> Callable[..., Any]:
    """TS ``constantGetter``：字符串 → 返回常量的回调；否则抛 ``Error(message)`` 的回调。"""
    if isinstance(value, str):
        return lambda *_args: value

    def throwing(*_args: Any) -> Any:
        raise _JsError(message)

    return throwing


def build_classify(spec: dict[str, Any]) -> Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]:
    """TS ``buildClassify``：mode ∈ committed | no-effect | never-committed | unknown |
    unknown-kind | wrong-id | rejected | throw | bogus-kind | tamper-status |
    tamper-delete-value | tamper-reflect-delete；receipt 缺席默认 ``receipt-1``。"""
    mode = spec.get("mode")
    if is_undefined(mode) or mode is None:
        mode = "committed"
    receipt = spec.get("receipt")
    if is_undefined(receipt) or receipt is None:
        receipt = "receipt-1"

    def classify(original: dict[str, Any], observed: dict[str, Any]) -> dict[str, Any]:
        if mode == "throw":
            raise _JsError("PRIVATE")
        if mode == "rejected":
            code = spec.get("code")
            return rejected(code if not is_undefined(code) and code is not None else "OWNER_UNPROVEN")
        if mode == "unknown":
            code = spec.get("code")
            return accepted({"kind": "unknown",
                             "operationId": original["original"]["operationId"],
                             "code": code if not is_undefined(code) and code is not None else "PROVIDER_UNKNOWN"})
        if mode == "unknown-kind":
            # 分类的 value 带 kind 'unknown' 而其余守卫条件全部干净（operationId 与 original
            # 相等、receiptRef 是合法键）：只有 durable-operation.ts:38 的
            # ``c.kind === 'unknown'`` 守卫允许触发——UNKNOWN 不得被包成权威结论。
            return accepted({"kind": "unknown",
                             "operationId": original["original"]["operationId"],
                             "receiptRef": receipt})
        if mode == "wrong-id":
            return accepted({"kind": "committed", "operationId": "other-op-id", "receiptRef": receipt})
        if mode == "tamper-status":
            # TS 严格模式在冻结外壳的第一条赋值处抛 TypeError；未冻结实现会两条都写入，
            # 把 UNKNOWN 错提升为 accepted committed。
            observed["status"] = "COMPLETE"
            observed["value"] = {"remaining": 17}
        if mode == "tamper-delete-value":
            # 严格模式 delete 的对应物：冻结属性抛 TypeError。
            del observed["value"]
        if mode == "tamper-reflect-delete":
            # Reflect.deleteProperty 的对应物：不抛错、不改动（_FrozenOutcome.pop）。
            observed.pop("value", None)
        return accepted({"kind": _CLASSIFY_KINDS[mode],
                         "operationId": original["original"]["operationId"],
                         "receiptRef": receipt})

    return classify


def build_adapter(spec: dict[str, Any]) -> dict[str, Any]:
    """TS ``buildAdapter``：普通 dict 适配器（自有可枚举数据属性；``declare`` 快照、登记按身份）。"""

    async def dispatch(_ref: Any, _input: Any) -> Any:
        raise _JsError("PRIVATE_DISPATCH")

    async def readback(_original: Any) -> Any:
        raise _JsError("PRIVATE_READBACK_CALL")

    replay = spec.get("replay")
    adapter: dict[str, Any] = {
        "providerId": spec["providerId"],
        "adapterId": spec["adapterId"],
        "adapterPin": spec["adapterPin"],
        "replay": replay if not is_undefined(replay) and replay is not None else "never",
        "resourceNamespace": constant_getter(spec["resourceNamespace"], "PRIVATE_NAMESPACE"),
        "resourceKey": constant_getter(spec["resourceKey"], "PRIVATE_RESOURCE_KEY"),
        "input": build_codec(spec["input"]),
        "descriptor": build_codec(spec["descriptor"]),
        "output": build_codec(spec["output"]),
        "makeReadback": None,  # type: ignore[assignment] — 紧接着按 spec 装配
        "dispatch": dispatch,
        "readback": readback,
        "classify": build_classify(spec.get("classify") if spec.get("classify") is not None else {}),
    }
    if spec.get("makeReadback") == "throw":
        def make_readback(_ref: Any, _input: Any) -> Any:
            raise _JsError("PRIVATE_READBACK")
    else:
        descriptor_value = spec["descriptorValue"]

        def make_readback(ref: Any, _input: Any, _value: Any = descriptor_value) -> Any:
            return {"original": ref, "descriptor": dict(_value)}
    adapter["makeReadback"] = make_readback
    mutate = spec.get("mutatePinTo", UNDEFINED)
    if not is_undefined(mutate):
        stable = adapter["input"]["encode"]

        def wrapping_encode(value: Any, _adapter: dict[str, Any] = adapter,
                            _mutate: Any = mutate, _stable: Any = stable) -> Any:
            _adapter["adapterPin"] = _mutate
            return _stable(value)

        adapter["input"]["encode"] = wrapping_encode
    return adapter


def declare_manifest(spec: dict[str, Any], adapter: Any) -> Any:
    """TS ``declareManifest``：``emptyManifest === true`` → 空清单；否则登记该适配器。"""
    if spec.get("emptyManifest") is True:
        return DurableRebindManifest.declare(lambda _registry: None)
    return DurableRebindManifest.declare(lambda registry: registry.operation(adapter))


def _pad(args: list[Any], count: int) -> list[Any]:
    """TS 侧缺省实参即 ``undefined``：右侧以 oracle UNDEFINED 哨兵补齐。"""
    return list(args) + [ORACLE_UNDEFINED] * (count - len(args))


def run_python_candidate(scenario: str, ctx: Context, decoded_args: list[Any]) -> Any:
    """按场景族在 Python 候选上执行与 ``scenarios.mjs`` ``run`` 完全相同的调用。

    ``decoded_args[0]`` 是分发票（TS ``args[0]``）；返回 awaitable 的分支与 TS 返回 Promise
    对应（oracle ``observe`` 会 await）。``scenario``（族名）仅用于对账，不参与分发。
    """
    assert scenario in ("operation-intent", "operation-classify", "operation-route",
                        "operation-recovery"), f"UNKNOWN_SCENARIO {scenario}"
    import domain_harness.operation as op

    limits = default_durable_store_limits()
    key = decoded_args[0]

    if key == "intent":
        _, spec, root_id, occurrence_id, slot, input = _pad(decoded_args, 6)
        adapter = build_adapter(spec)
        manifest = declare_manifest(spec, adapter)
        subject = dict(adapter) if spec.get("passClone") is True else adapter
        return op.operation_intent(manifest, root_id, occurrence_id, slot, input, subject, limits)

    if key == "intent-compare":
        _, spec, triple_a, triple_b, input = _pad(decoded_args, 5)
        adapter = build_adapter(spec)
        manifest = declare_manifest(spec, adapter)

        def project(triple: list[Any]) -> dict[str, Any]:
            reply = op.operation_intent(manifest, triple[0], triple[1], triple[2], input, adapter, limits)
            if reply["kind"] != "accepted":
                return {"kind": reply["kind"], "code": reply["code"]}
            return {"operationId": reply["value"]["ref"]["operationId"],
                    "inputDigest": reply["value"]["ref"]["inputDigest"],
                    "descriptorDigest": reply["value"]["descriptorDigest"],
                    "descriptorCodec": reply["value"]["descriptorCodec"]}

        a = project(triple_a)
        b = project(triple_b)
        return {"a": a, "b": b,
                "sameOperationId": a.get("operationId", UNDEFINED) == b.get("operationId", UNDEFINED),
                "sameInputDigest": a.get("inputDigest", UNDEFINED) == b.get("inputDigest", UNDEFINED)}

    if key == "classify":
        _, spec, original_spec, outcome = _pad(decoded_args, 4)
        adapter = build_adapter(spec)
        seen: list[dict[str, Any]] = []
        base_classify = adapter["classify"]

        def recording_classify(original: dict[str, Any], observed: dict[str, Any]) -> dict[str, Any]:
            seen.append({"operationId": original["original"]["operationId"], "observed": observed})
            return base_classify(original, observed)

        adapter["classify"] = recording_classify
        original = {"original": original_spec["ref"], "descriptor": original_spec["descriptor"]}
        return {"reply": op.classify_operation(adapter, original, outcome, limits), "seen": seen}

    if key == "route-execute":
        _, spec, runner_spec, slot, input, executions = _pad(decoded_args, 6)
        adapter = build_adapter(spec)
        outcomes = runner_spec.get("outcomes")
        if is_undefined(outcomes) or outcomes is None:
            outcomes = []
        state = {"call": 0}

        async def runner(_slot: Any, _input: Any, _adapter: Any) -> Any:
            ctx.doubles["fx"].effect("runner")
            dispatch_effect = runner_spec.get("dispatchEffect", UNDEFINED)
            if not is_undefined(dispatch_effect):
                ctx.doubles["fx"].effect(dispatch_effect)
            outcome = outcomes[min(state["call"], len(outcomes) - 1)] if outcomes else UNDEFINED
            state["call"] += 1
            return outcome

        async def _run() -> dict[str, Any]:
            root = _Root("route-root")
            op.attach_durable_operations(root, runner)
            results = []
            # TS ``for (let index = 0; index < executions; index += 1)``：executions 是 JS
            # number（线码还原为 float），按同一循环口径执行。
            index = 0.0
            while index < executions:
                results.append(await op.execute_durable_operation(root, slot, input, adapter))
                index += 1.0
            return {"results": results}

        return _run()

    if key == "route-unattached":
        _, spec, slot, input = _pad(decoded_args, 4)
        adapter = build_adapter(spec)

        async def _run() -> dict[str, Any]:
            root = _Root("unattached-root")
            return await op.execute_durable_operation(root, slot, input, adapter)

        return _run()

    if key == "route-unknown-constant":
        return op.operation_unknown()

    if key == "route-attach-twice":
        # decoded_args[1]（adapter spec）随线码作为夹具说明；登记本身只需要 runner。
        runner_spec = decoded_args[2]

        async def runner() -> Any:
            return runner_spec["outcomes"][0]

        root = _Root("attach-twice-root")
        op.attach_durable_operations(root, runner)
        op.attach_durable_operations(root, runner)
        return {"attached": True}

    if key == "route-detach":
        _, spec, runner_spec, slot, input = _pad(decoded_args, 5)
        adapter = build_adapter(spec)

        async def runner(_slot: Any, _input: Any, _adapter: Any) -> Any:
            ctx.doubles["fx"].effect("runner")
            return runner_spec["outcomes"][0]

        async def _run() -> dict[str, Any]:
            root = _Root("detach-root")
            detach = op.attach_durable_operations(root, runner)
            detach()
            detach()
            return {"result": await op.execute_durable_operation(root, slot, input, adapter)}

        return _run()

    if key == "route-runner-throw":
        _, spec, runner_spec, slot, input = _pad(decoded_args, 5)
        adapter = build_adapter(spec)
        throw_message = runner_spec["throwMessage"]

        async def runner(_slot: Any, _input: Any, _adapter: Any) -> Any:
            raise _JsError(throw_message)

        async def _run() -> Any:
            root = _Root("runner-throw-root")
            op.attach_durable_operations(root, runner)
            return await op.execute_durable_operation(root, slot, input, adapter)

        return _run()

    if key == "route-falsy-runner":
        # durable-operation.ts:55 的 ``runner ?`` 是 JS 真值判断：登记假值 runner（声明式
        # ``runner_spec["falsy"]``，如 ``false``）与未登记一样解析为 operationUnknown()，
        # 而不是调用它。
        _, spec, runner_spec, slot, input = _pad(decoded_args, 5)
        adapter = build_adapter(spec)

        async def _run() -> dict[str, Any]:
            root = _Root("falsy-runner-root")
            op.attach_durable_operations(root, runner_spec["falsy"])
            return {"result": await op.execute_durable_operation(root, slot, input, adapter)}

        return _run()

    if key == "recovery":
        _, spec, root_id, occurrence_id, slot, input = _pad(decoded_args, 6)
        adapter = build_adapter(spec)
        manifest = DurableRebindManifest.declare(lambda registry: registry.operation(adapter))
        intents: list[dict[str, Any]] = []
        classifications: list[dict[str, Any]] = []
        state = {"call": 0}

        async def runner(runner_slot: Any, runner_input: Any, runner_adapter: Any) -> Any:
            ctx.doubles["fx"].effect("runner")
            intent = op.operation_intent(manifest, root_id, occurrence_id, runner_slot,
                                         runner_input, runner_adapter, limits)
            if intent["kind"] != "accepted":
                classifications.append({"kind": "intent-rejected", "code": intent["code"]})
                return {"status": "FAILED",
                        "reason": {"code": "DH_INTENT_REJECTED", "message": intent["code"]}}
            intents.append({"operationId": intent["value"]["ref"]["operationId"],
                            "inputDigest": intent["value"]["ref"]["inputDigest"]})
            state["call"] += 1
            ctx.doubles["fx"].effect("dispatch")
            if state["call"] == 1:
                outcome: dict[str, Any] = {"status": "UNKNOWN",
                                           "reason": {"code": "COMMIT_UNKNOWN",
                                                      "message": "provider reply lost"}}
            else:
                outcome = {"status": "COMPLETE", "value": {"remaining": 17}}
            classification = op.classify_operation(runner_adapter, intent["value"]["descriptor"],
                                                   outcome, limits)
            classifications.append(classification)
            if classification["kind"] == "accepted":
                return {"status": "COMPLETE", "value": classification["value"]["value"]}
            if classification["kind"] == "unknown":
                return op.operation_unknown()
            return {"status": "FAILED",
                    "reason": {"code": classification["code"], "message": "not authoritatively settled"}}

        async def _run() -> dict[str, Any]:
            root = _Root("recovery-root")
            op.attach_durable_operations(root, runner)
            first = await op.execute_durable_operation(root, slot, input, adapter)
            second = await op.execute_durable_operation(root, slot, input, adapter)
            return {"first": first, "second": second,
                    "operationIds": [intents[0]["operationId"], intents[1]["operationId"]],
                    "inputDigests": [intents[0]["inputDigest"], intents[1]["inputDigest"]],
                    "sameOperationId": intents[0]["operationId"] == intents[1]["operationId"],
                    "sameInputDigest": intents[0]["inputDigest"] == intents[1]["inputDigest"],
                    "classifications": classifications}

        return _run()

    raise AssertionError(f"UNKNOWN_DISPATCH {key}")


__all__ = [
    "build_adapter",
    "build_classify",
    "build_codec",
    "constant_getter",
    "declare_manifest",
    "run_python_candidate",
]
