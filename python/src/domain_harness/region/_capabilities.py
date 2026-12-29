"""能力绑定与内部调用（TS ``workflow-capabilities.ts`` 的逐行移植）。

默认失败码 ``WORKFLOW_BINDING_INVALID``；能力身份按对象同一性（``WeakKeyDictionary``
+ 身份哈希的 ``_Frozen``），不按名称查找。子区域工厂的 ``run`` 在公开签名
``run_workflow_region`` 不转发子证明时于 region encode 处失败 ``WORKFLOW_CHILD_PROVENANCE``
（TS-OBS-6，``capabilities.ts:95``）。
"""
from __future__ import annotations

import inspect
import weakref
from typing import Any, Callable

from domain_harness.base._sentinel import UNDEFINED, is_undefined
from domain_harness.base._utf import utf16_length
from domain_harness.session._composition import (
    execute_bound_node,
    guard_bound_factory,
    prepare_region_proofs,
    prepay_region_proofs,
)
from domain_harness.session._node import BoundNodePreparation, safe_detail
from domain_harness.session._runtime import managed_failure

from domain_harness.region._common import _Frozen, byte_length, freeze, js_trim
from domain_harness.region._slots import slot_declarations

FAIL_DEFAULT = "WORKFLOW_BINDING_INVALID"


class _RegionError(Exception):
    """与 JS ``new Error(code)`` 等价的同步业务异常。"""


def fail(code: str = FAIL_DEFAULT) -> dict:
    return managed_failure(code)


def ok(value: Any) -> dict:
    return {"status": "COMPLETE", "value": value}


async def _resolved(value: Any) -> Any:
    return value


async def _await(value: Any) -> Any:
    if inspect.isawaitable(value):
        return await value
    return value


#: TS ``capabilities``（模块级 ``WeakMap``）：能力身份 → 私有数据。
_capabilities: "weakref.WeakKeyDictionary[Any, Any]" = weakref.WeakKeyDictionary()


def _text(value: Any, max: int) -> bool:
    """``workflow-capabilities.ts:45-47``：字符串、trim 非空、UTF-8 ≤ max。"""
    return isinstance(value, str) and utf16_length(js_trim(value)) > 0 and byte_length(value) <= max


def _names(value: Any) -> Any:
    """``workflow-capabilities.ts:48-50``：``slotDeclarations`` 规范化为冻结对象。"""
    return freeze(dict(slot_declarations(value, 2048)))


def _common(binding: Any) -> Any:
    """``workflow-capabilities.ts:51-61``。"""
    bid = binding.get("id")
    if not _text(bid, 128) or not _text(binding.get("description"), 65536) or "/" in bid:
        raise _RegionError("WORKFLOW_BINDING_INVALID")
    node_input = binding.get("input")
    node_output = binding.get("output")
    if not callable(node_input) or inspect.iscoroutinefunction(node_input) \
            or not callable(node_output) or inspect.iscoroutinefunction(node_output):
        raise _RegionError("WORKFLOW_BINDING_INVALID")
    raw_model = binding.get("model", UNDEFINED)
    if is_undefined(raw_model):
        model = None
    else:
        # TS ``binding.model.schema``：显式 null 在此抛 TypeError（JSON null 走自己的路径）。
        model = freeze({"schema": safe_detail(raw_model["schema"], 65536), "describe": raw_model["describe"]})
    if model is not None and not _text(model["describe"], 65536):
        raise _RegionError("WORKFLOW_BINDING_INVALID")
    out: dict[str, Any] = {
        "id": bid, "description": binding["description"],
        "inputs": _names(binding["inputs"]), "outputs": _names(binding["outputs"]),
        "input": node_input, "output": node_output,
    }
    if model is not None:
        out["model"] = model
    return freeze(out)


def _is_array(v: Any) -> bool:
    return isinstance(v, list)


def _read_js_prop(value: Any, name: str) -> Any:
    """JS ``value.name`` 属性读取（workflow-capabilities.ts:64-65 的 ``r.key`` /
    ``r.accepts``，workflow-region.ts:270/290 的 ``r.key``）。

    ``null`` / ``undefined`` 读取抛 V8 同文案 ``TypeError``（Node v22.23.3 实测：
    ``Cannot read properties of null (reading 'key')``）；映射缺键与非映射条目
    （原始值装箱读取、数组）静默为 ``UNDEFINED``。
    """
    if is_undefined(value):
        raise TypeError(f"Cannot read properties of undefined (reading '{name}')")
    if value is None:
        raise TypeError(f"Cannot read properties of null (reading '{name}')")
    if isinstance(value, dict):
        return value.get(name, UNDEFINED)
    return UNDEFINED


def _js_spread_items(value: Any) -> list:
    """JS ``[...value]`` 展开（workflow-capabilities.ts:65 的 ``[...r.accepts]``）。

    JS 可迭代性 = 有 ``@@iterator``：Python 镜像为类型有 ``__iter__``，但 ``dict``
    （JS 普通对象）在 JS 不可迭代，须显式排除。不可迭代 → V8 同文案 ``TypeError``
    （Node v22.23.3 实测成员表达式 ``[...r.accepts]`` 对 ``5`` / ``true`` / ``null`` /
    ``undefined`` / ``{}`` / 函数一律 ``r.accepts is not iterable``）；字符串按码点
    展开（``[...'a\\ud83d\\ude00b']`` → ``['a', '\\ud83d\\ude00', 'b']``）；其余可迭代值
    （list / tuple / set / frozenset / 生成器）逐项展开。
    """
    if not hasattr(type(value), "__iter__"):
        raise TypeError("r.accepts is not iterable")
    if isinstance(value, dict):
        raise TypeError("r.accepts is not iterable")
    return list(value)


def node_snapshot(node: Any) -> Any:
    """``workflow-capabilities.ts:62-67``。

    ``requiredKnowledge`` 保持 ``list``（逐项冻结）：W02 的 ``admit_node`` 以
    ``isinstance(required, list)`` 校验节点声明，冻结数组语义由逐项 ``_Frozen`` 表达。
    条目按 JS 语义读属性（``_read_js_prop``）：``null`` / ``undefined`` 条目在读
    ``key`` 时抛 V8 同文案 ``TypeError``；缺 ``key`` 静默为 undefined（:64-65）。
    ``accepts`` 经 ``[...r.accepts]`` 展开（:65）：缺失或不可迭代抛 V8 同文案
    ``TypeError``（``r.accepts is not iterable``）；JS 普通对象（``dict``）不可迭代。
    """
    required = node.get("requiredKnowledge") if isinstance(node, dict) else None
    if not node or not _is_array(required) or len(required) > 4096:
        raise _RegionError("WORKFLOW_BINDING_INVALID")
    frozen_required = []
    for r in required:
        # TS 对象字面量 ``{ key: r.key, accepts: Object.freeze([...r.accepts]) }``：
        # 先读 key 再展开 accepts（条目 null/undefined 报读 'key' 的 TypeError）。
        key = _read_js_prop(r, "key")
        accepts = _js_spread_items(_read_js_prop(r, "accepts"))
        frozen_required.append(freeze({"key": key, "accepts": freeze(accepts)}))
    return freeze({**node, "requiredKnowledge": frozen_required})


def _nullish_default(value: Any, default: Any) -> Any:
    """TS ``value ?? default``。"""
    return default if is_undefined(value) or value is None else value


class _CapabilityData:
    """TS ``CapabilityData``（含 ``invoke``）；``as_record`` 供内部观察。"""

    def __init__(self, inputs: Any, outputs: Any, description: str, replay: str,
                 invoke: Callable[[Any], Any], model: Any = None) -> None:
        self.inputs = inputs
        self.outputs = outputs
        self.description = description
        self.replay = replay
        self.invoke = invoke
        self.model = model

    def as_record(self) -> Any:
        out: dict[str, Any] = {
            "inputs": self.inputs, "outputs": self.outputs, "description": self.description,
            "replay": self.replay,
        }
        if self.model is not None:
            out["model"] = self.model
        return freeze(out)


def _factory(binding: Any, kind: str, build: Callable[[Any], Any], replay: str) -> Any:
    """``workflow-capabilities.ts:68-115``；``binding`` 是 ``_common`` 的规范化产物。"""
    capability = freeze({"id": binding["id"], "kind": kind})

    async def invoke(invocation: Any) -> dict:
        root = invocation["root"]
        leases = invocation["leases"]
        inputs = invocation["inputs"]
        max_bindings = invocation["maxBindings"]
        options = invocation["options"]
        staged: Any = None
        obligation: Any = None
        child_proof: Any = None
        check_child: Callable[[], bool] | None = None
        try:
            if len(inputs) > max_bindings:
                return fail()
            children: dict[int, Any] = {}
            for entry in inputs.values():
                for child in entry.get("children") or ():
                    children[id(child)] = child
            known = prepare_region_proofs(root, list(children.values()))
            if not known:
                return fail("WORKFLOW_CHILD_PROVENANCE")

            def receive_proof(proof: Any) -> None:
                nonlocal child_proof, check_child
                child_proof = proof
                check_child = prepay_region_proofs(root, [proof], 15)

            def current(frame: dict) -> bool:
                # TS ``&&`` 短路（workflow-capabilities.ts:81-82）：check_child() 消耗
                # prepay_region_proofs 的 15 次配额，必须只在前序合取都通过时求值。
                if not leases.entries_current(inputs, frame):
                    return False
                if staged is not None and not leases.entries_current(staged, frame):
                    return False
                if not known["check"]():
                    return False
                if child_proof is not None:
                    if check_child is None or check_child() is not True:
                        return False
                return True

            def input_fn() -> dict:
                # 每个声明输入必须存在；实际 token、值、来源在同一租约再次验证。
                declared = slot_declarations(binding["inputs"], max_bindings)
                slot_declarations(binding["outputs"], max_bindings)
                if len(inputs) != len(declared):
                    return fail()
                for name, token in declared.items():
                    entry = inputs.get(name)
                    if entry is None or entry.get("slot") is not token:
                        return fail()
                return leases.read(
                    binding["inputs"], inputs, max_bindings,
                    lambda reader: binding["input"](reader), True,
                )

            def encode(value: Any, resolution: Any) -> dict:
                nonlocal staged
                if kind == "region" and child_proof is None:
                    return fail("WORKFLOW_CHILD_PROVENANCE")
                stage = leases.write(
                    binding["outputs"], max_bindings,
                    lambda writer: binding["output"](value, writer), True,
                )
                if stage["status"] != "COMPLETE":
                    return stage

                def capture(proof: Any) -> None:
                    nonlocal obligation
                    obligation = proof

                entries = leases.result_entries(stage["value"], inputs, resolution, child_proof, capture)
                if entries["status"] != "COMPLETE":
                    return entries
                staged = entries["value"]
                return ok(None)

            occurrence = invocation.get("occurrence")
            binding_prep = BoundNodePreparation(
                maxBindings=max_bindings,
                child=kind == "region",
                current=current,
                input=input_fn,
                encode=encode,
                knownProofWork=known["work"],
                predecessorFence=invocation.get("predecessorFence"),
                occurrence=None if is_undefined(occurrence) or occurrence is None else dict(occurrence),
            )
            result = await execute_bound_node(root, build({**invocation, "receiveProof": receive_proof}),
                                              options, _hybrid_binding(binding_prep))
            if result["status"] != "COMPLETE":
                return result
            if staged is None or obligation is None:
                return fail()
            accepted_obligation = invocation.get("acceptedObligation")
            if accepted_obligation is not None and not is_undefined(accepted_obligation):
                accepted_obligation(obligation)
            accepted_child = invocation.get("acceptedChild")
            if child_proof is not None and accepted_child is not None and not is_undefined(accepted_child):
                accepted_child(child_proof)
            return ok(staged)
        except Exception:
            return fail()

    data = _CapabilityData(
        inputs=binding["inputs"], outputs=binding["outputs"], description=binding["description"],
        replay=replay, invoke=invoke, model=binding.get("model"),
    )
    _capabilities[capability] = data
    return capability


def _registry_get(capability: Any) -> Any:
    """``WeakMap.get``：不可哈希的伪造对象等价于未登记（TS WeakMap 对非对象返回 undefined）。"""
    try:
        return _capabilities.get(capability)
    except TypeError:
        return None


def _includes(items: Any, value: Any) -> bool:
    """TS ``Array.prototype.includes``：对象按身份。"""
    return any(item is value for item in items)


class _HybridBinding(dict):
    """W02 接缝的混合绑定：``execute_bound_node`` 的 runner 读 ``binding["input"]``（dict 键），
    节点接纳/执行内部读属性（``binding.maxBindings`` 等）。两者都由同一对象满足。
    """

    __dh_frozen_mapping__ = True  # HYG5 C（配合 codec HYG5 B）：显式 opt-in 标记

    def __init__(self, prep: Any) -> None:
        super().__init__({
            "maxBindings": prep.maxBindings, "child": prep.child, "current": prep.current,
            "input": prep.input, "encode": prep.encode, "knownProofWork": prep.knownProofWork,
            "predecessorFence": prep.predecessorFence, "occurrence": prep.occurrence,
        })
        self.maxBindings = prep.maxBindings
        self.child = prep.child
        self.current = prep.current
        self.input = prep.input
        self.encode = prep.encode
        self.knownProofWork = prep.knownProofWork
        self.predecessorFence = prep.predecessorFence
        self.occurrence = prep.occurrence


def _hybrid_binding(prep: Any) -> Any:
    return None if prep is None else _HybridBinding(prep)


def bind_workflow_function(binding: Any) -> Any:
    """``workflow-capabilities.ts:121-124``。"""
    captured = _common(binding)
    node = node_snapshot(binding["node"])
    replay = _nullish_default(node.get("replay", UNDEFINED), "never")
    return _factory(captured, "function", lambda _invocation: node, replay)


def bind_workflow_region(binding: Any) -> Any:
    """``workflow-capabilities.ts:130-147``。"""
    captured = _common(binding)
    create = binding.get("create")
    if not callable(create) or inspect.iscoroutinefunction(create):
        raise _RegionError("WORKFLOW_BINDING_INVALID")
    envelope = node_snapshot({**binding["node"], "run": lambda *args: fail()})
    replay = _nullish_default(envelope.get("replay", UNDEFINED), "never")

    def build(invocation: Any) -> Any:
        async def run(input: Any, root: Any, _view: Any = None) -> dict:
            run_region = invocation.get("runRegion")
            delegated = invocation.get("delegated")
            if run_region is None or is_undefined(run_region) or delegated is None or is_undefined(delegated):
                return await _resolved(fail("WORKFLOW_REGION_REQUIRED"))
            child = guard_bound_factory(root, lambda: create(input))
            if child["status"] != "COMPLETE":
                return await _resolved(child)
            definition = child["value"]
            caps = definition.get("capabilities") if isinstance(definition, dict) else None
            if not definition or not _is_array(caps) or len(caps) > 2048 \
                    or any(_registry_get(c) is None or not _includes(delegated, c) for c in caps):
                return await _resolved(fail("WORKFLOW_CAPABILITY_DENIED"))
            receive_proof = invocation.get("receiveProof")
            return await _await(run_region(
                root, definition, input, invocation.get("initial"),
                None if receive_proof is None or is_undefined(receive_proof) else receive_proof,
            ))

        return freeze({**envelope, "run": run})

    return _factory(captured, "region", build, replay)


def capability_data(capability: Any) -> Any:
    """``workflow-capabilities.ts:150-152``：内部接纳读取已分配身份。"""
    return _registry_get(capability)


def invoke_capability(capability: Any, allowed: Any, invocation: Any) -> Any:
    """``workflow-capabilities.ts:155-160``：内部调用必须属于本区域明确允许的能力身份集合。"""
    data = _registry_get(capability)
    if data is None or not _includes(allowed, capability):
        return _resolved(fail("WORKFLOW_CAPABILITY_DENIED"))
    return data.invoke(invocation)
