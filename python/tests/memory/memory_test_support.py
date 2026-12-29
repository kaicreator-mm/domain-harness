"""D04 测试辅助：把 ``ts/scenarios.mjs`` 的声明式规格在 Python 侧等价构造并镜像每个 ``run``。

与 TS 端共享同一份 ``record.input``（TV）与 ``record.doubles``（``effect-counter`` /
``recording-log``），不执行输入代码，也不从候选输出反推预期。夹具镜像 1:1：

- 受控读取合同双打（``readRecords``：``project_memory_records`` 的 ``read`` 回调合同，
  接纳值形如 ``{record, encoded}``；返回存储自己的引用对象——与请求引用只需规范化身份
  相等，与生产存储一致）；
- ``WorkflowMemoryAccess.read`` 双打（``readMemory``：接纳值为 ``MemoryRecord`` 本体）；
- 绑定 ContextReader 双打（镜像 D03 ``DurableClientStore#projectLiveMemory`` 的形状：
  固定 ``WorkflowContextView`` 副本 + 两个 revision，包住 ``project_memory_records``）；
- 每次 ``memory.read``/读取/reader/verify 调用经 ``effect-counter``（角色 ``fx``）计数，
  个别用例经 ``recording-log``（角色 ``log``）记录实参；
- artifact runner 双打（pass / mutate-before / mutate-after）经 D01 的
  ``attach_durable_artifacts`` 挂到根上；
- ``ModelTurn`` 替身（普通 dict，TS 侧同为普通冻结对象）登记进 M01 的 ``turns`` 表。

TS 根对象 ``{runId, scopeId}`` 在 Python 侧物化为带 ``run_id`` / ``scope_id`` 属性的
SimpleNamespace（候选按 M01 约定读 ``root.run_id`` / ``root.scope_id``）。导入本模块不会
导入 ``domain_harness.memory``（候选在测试函数内按需导入）。
"""
from __future__ import annotations

import copy
from dataclasses import replace as dc_replace
from types import SimpleNamespace
from typing import Any

from dh_oracle.doubles import Context
from dh_oracle.tagged import UNDEFINED
from domain_harness.base._numbers import js_number_to_string


class _PlainRunnerError(Exception):
    """TS ``Error`` 等价物：``name == 'Error'``。"""

    name = "Error"


def _memory_api() -> Any:
    import domain_harness.memory as memory_module

    return memory_module


def _reply_kind(reply: Any) -> Any:
    if isinstance(reply, dict):
        return reply.get("kind", UNDEFINED)
    return UNDEFINED


def _property(value: Any, key: str) -> Any:
    """JS ``value[key]``（JSON 值域）：null/undefined 抛错；原始值与数组得 ``undefined``。"""
    if value is None or value is UNDEFINED:
        raise _PlainRunnerError(f"Cannot read properties of {value!r} (reading '{key}')")
    if isinstance(value, dict):
        return value.get(key, UNDEFINED)
    return UNDEFINED


def _facts_get(value: Any, key: str) -> Any:
    """投影/事实字段读取：dict 用键，ContextProjection 用属性。"""
    if isinstance(value, dict):
        return value.get(key, UNDEFINED)
    return getattr(value, key, UNDEFINED)


def _nullish(value: Any) -> bool:
    """JS ``??`` 的空值判断：``undefined`` 或 ``null``。"""
    return value is UNDEFINED or value is None


def _to_string(value: Any) -> str:
    """JS 模板字面量 ``${value}`` 的 ToString（数字走 ``String(number)`` 口径）。"""
    if value is UNDEFINED:
        return "undefined"
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return js_number_to_string(value)
    return str(value)


def _spread(value: Any) -> Any:
    """JS ``{...value}``：产生一个**不是同一对象**的浅副本（身份测试的另一半）。"""
    if isinstance(value, dict):
        return dict(value)
    if hasattr(value, "__dataclass_fields__"):
        return dc_replace(value)
    return copy.copy(value)


# ---------------------------------------------------------------- world

CODEC_NAMES = ("text", "quantity", "boom")


def _codec(name: str) -> Any:
    """``scenarios.mjs`` 的 ``CODECS``：text/quantity 直通或字符串化，boom 编码必抛。"""
    if name == "text":
        return SimpleNamespace(id="text", version=1, encode=lambda v: v,
                               decode=lambda encoded: {"kind": "accepted", "value": None})
    if name == "quantity":
        # TS ``encode: v => String(v)``：JS ``String(number)``，不能用 Python ``str()``（2400.0 → "2400.0"）。
        return SimpleNamespace(id="quantity", version=1, encode=js_number_to_string,
                               decode=lambda encoded: {"kind": "accepted", "value": None})
    if name == "boom":
        def _boom(value: Any) -> Any:
            raise _PlainRunnerError("CODEC_BOOM")

        return SimpleNamespace(id="boom", version=1, encode=_boom,
                               decode=lambda encoded: {"kind": "accepted", "value": None})
    raise _PlainRunnerError(f"UNKNOWN_CODEC {name}")


def _build_world(ctx: Context, fixture: dict) -> dict:
    api = _memory_api()
    from domain_harness.codec import canonical_durable_json, default_durable_store_limits

    override = fixture.get("limits", UNDEFINED)
    limits: dict = {**default_durable_store_limits(), **( {} if _nullish(override) else dict(override) )}
    max_record_bytes = limits["maxRecordBytes"]

    def canon_ref(value: Any) -> dict:
        return canonical_durable_json(value, limits, max_record_bytes)

    table: dict = {}
    label_of: dict = {}
    by_label: dict = {}
    for entry in fixture["items"]:
        ident = canon_ref(entry["ref"])
        table[ident["value"] if ident["kind"] == "accepted" else f'uncanonical:{entry["label"]}'] = entry
        label_of[id(entry["ref"])] = entry["label"]
        by_label[entry["label"]] = entry

    fields = {key: SimpleNamespace(codec=_codec(name)) for key, name in fixture["fields"].items()}

    def encode_of(entry: dict) -> dict:
        field = fields.get(entry["ref"]["fieldKey"])
        if field is None:
            return {"kind": "rejected", "code": "SCOPE_DENIED"}
        try:
            encoded = canonical_durable_json(field.codec.encode(entry["value"]), limits, max_record_bytes)
        except Exception:
            return {"kind": "rejected", "code": "CODEC_INVALID"}
        if encoded["kind"] == "accepted":
            return encoded
        return {"kind": "rejected", "code": "CODEC_INVALID"}

    def lookup(ref: Any) -> Any:
        ident = canon_ref(ref)
        if ident["kind"] != "accepted":
            return None
        return table.get(ident["value"])

    def record_of(entry: Any) -> dict:
        reply = UNDEFINED if entry is None else entry.get("reply", UNDEFINED)
        if entry is None or not _nullish(reply):
            return {"kind": "rejected", "code": "SCOPE_DENIED" if _nullish(reply) else reply}
        actual_ref = entry.get("actualRef", UNDEFINED)
        actual = entry["ref"] if _nullish(actual_ref) else by_label[actual_ref]["ref"]
        record: dict = {
            "ref": actual,
            "value": entry["value"],
            "status": entry["status"],
            "sources": entry["sources"],
            "provenance": entry["provenance"],
        }
        valid_until = entry.get("validUntil", UNDEFINED)
        if valid_until is not UNDEFINED:  # TS ``entry.validUntil !== undefined``（JSON null 也算存在）
            record["validUntil"] = valid_until
        return {"kind": "accepted", "value": record}

    fx = ctx.doubles["fx"]
    log = ctx.doubles.get("log")

    def read_records(ref: Any) -> dict:
        fx.effect("read")
        entry = lookup(ref)
        if log is not None:
            log.log("read", "miss" if entry is None else entry["label"])
        reply = UNDEFINED if entry is None else entry.get("reply", UNDEFINED)
        if entry is None or not _nullish(reply):
            return {"kind": "rejected", "code": "SCOPE_DENIED" if _nullish(reply) else reply}
        explicit_encoded = entry.get("encoded", UNDEFINED)
        encoded = ({"kind": "accepted", "value": explicit_encoded} if explicit_encoded is not UNDEFINED
                   else encode_of(entry))
        if encoded["kind"] != "accepted":
            return encoded
        rec = record_of(entry)
        return {"kind": "accepted", "value": {"record": rec["value"], "encoded": encoded["value"]}}

    def read_memory(key: Any, ref: Any) -> dict:
        fx.effect("read-mem")
        entry = lookup(ref)
        if log is not None:
            log.log("read-mem", f"key={key} ref={'miss' if entry is None else entry['label']}")
        rec = record_of(entry)
        if rec["kind"] == "accepted":
            return {"kind": "accepted", "value": rec["value"]}
        return rec

    world: dict = {
        "api": api,
        "limits": limits,
        "fields": fields,
        "table": table,
        "by_label": by_label,
        "label_of": label_of,
        "saved": {},
        "detachers": {},
        "artifact_detachers": {},
        "turns": {},
        "read_records": read_records,
        "view": dict(fixture["view"]),
        "rev": dict(fixture["rev"]),
        "ctx": ctx,
        "fixture": fixture,
        "objects": {},
    }

    def world_root(label: str) -> Any:
        if label not in world["objects"]:
            source = fixture["roots"][label]
            world["objects"][label] = SimpleNamespace(run_id=source["runId"], scope_id=source["scopeId"])
        return world["objects"][label]

    def world_mem_obj(label: str) -> Any:
        key = "mem:" + label
        if key not in world["objects"]:
            world["objects"][key] = SimpleNamespace(tag="memory-" + label)
        return world["objects"][key]

    def world_acc(label: str) -> Any:
        key = "acc:" + label
        if key not in world["objects"]:
            world["objects"][key] = SimpleNamespace(read=read_memory)
        return world["objects"][key]

    def world_refs(labels: Any) -> list:
        return [None if label is None else by_label[label]["ref"] for label in labels]

    def canon_of(label: str) -> str:
        entry = by_label.get(label)
        ident = None if entry is None else canon_ref(entry["ref"])
        if ident is None or ident["kind"] != "accepted":
            return f"missing:{label}"
        return ident["value"]

    def saved_projection(store: str, do_copy: Any) -> Any:
        reply = world["saved"][store]
        value = reply["value"]
        return _spread(value) if do_copy is True else value

    def reader(selection: Any, max_items: Any, max_bytes: Any) -> dict:
        fx.effect("reader")
        if log is not None:
            log.log("reader-args",
                    f"req={len(selection['required'])} opt={len(selection['optional'])} "
                    f"items={_to_string(max_items)} bytes={_to_string(max_bytes)}")
        if fixture.get("stopped", UNDEFINED) is True:
            return {"kind": "rejected", "code": "CONTROL_STOPPED"}
        result = api.project_memory_records(read_records, selection, max_items, max_bytes, limits)
        if result["kind"] != "accepted":
            return result
        value = result["value"]
        projection = api.ContextProjection(
            memory=value["memory"], required=value["required"], text=value["text"],
            complete=value["complete"], current=dict(world["view"]),
            projectionRevision=world["rev"]["projection"], sharedRevision=world["rev"]["shared"],
        )
        return {"kind": "accepted", "value": projection}

    world.update({
        "canon_of": canon_of,
        "root": world_root,
        "mem_obj": world_mem_obj,
        "acc": world_acc,
        "refs": world_refs,
        "projection": saved_projection,
        "reader": reader,
    })
    return world


def _materialize_turn(world: dict, name: str) -> Any:
    if name in world["turns"]:
        return world["turns"][name]
    turn: dict = {
        "requestId": "req-" + name,
        "attempt": 1,
        "text": "",
        "calls": [],
        "usage": {"input": None, "output": None, "total": None, "kind": "unavailable"},
    }
    if name != "none":
        owner = world["root"]("r2") if name == "foreign" else world["root"]("r1")
        from domain_harness.model import turns

        turns.set(turn, {
            "profile": None,
            "runId": owner.run_id,
            "scopeId": owner.scope_id,
            "wire": {},
            "turn": turn,
            "stamp": "s",
            "prefix": "p",
        })
    world["turns"][name] = turn
    return turn


def _materialize_request(world: dict, spec: dict) -> dict:
    input_parts: list = []
    for part in spec["input"]:
        if _property(part, "role") == "assistant" and isinstance(_property(part, "turn"), str):
            input_parts.append({"role": "assistant", "turn": _materialize_turn(world, _property(part, "turn"))})
        else:
            input_parts.append(part)
    tools = spec.get("tools", UNDEFINED)
    output = spec.get("output", UNDEFINED)
    max_output_tokens = spec.get("maxOutputTokens", UNDEFINED)
    request_key = spec.get("requestKey", UNDEFINED)
    action = spec.get("action", UNDEFINED)
    reason = spec.get("reason", UNDEFINED)
    return {
        "system": spec["system"],
        "input": input_parts,
        "tools": [] if _nullish(tools) else tools,
        "output": {"kind": "text"} if _nullish(output) else output,
        "maxOutputTokens": 16 if _nullish(max_output_tokens) else max_output_tokens,
        "requestKey": "fixture-request" if _nullish(request_key) else request_key,
        "action": "initial" if _nullish(action) else action,
        "reason": "fixture" if _nullish(reason) else reason,
    }


def _apply_mutations(world: dict, mutations: Any) -> None:
    for mutation in mutations:
        what = mutation.get("what")
        if what == "record":
            key = world["canon_of"](mutation["label"])
            entry = world["table"].get(key)
            if entry is None:
                raise _PlainRunnerError(f"MUTATE_UNKNOWN_RECORD {mutation['label']}")
            value = mutation.get("value", UNDEFINED)
            if value is not UNDEFINED:
                entry["value"] = value
            status = mutation.get("status", UNDEFINED)
            if status is not UNDEFINED:
                entry["status"] = status
            reply = mutation.get("reply", UNDEFINED)
            if reply is not UNDEFINED:
                entry["reply"] = reply
            actual_ref = mutation.get("actualRef", UNDEFINED)
            if actual_ref is not UNDEFINED:
                entry["actualRef"] = actual_ref
        elif what == "view":
            world["view"].update(mutation["patch"])
        elif what == "rev":
            world["rev"].update(mutation["patch"])
        else:
            raise _PlainRunnerError(f"UNKNOWN_MUTATION {what}")


def _summarize_projection(world: dict, op: str, reply: dict) -> dict:
    kind = _reply_kind(reply)
    if kind != "accepted":
        return {"op": op, "kind": kind, "code": reply.get("code", UNDEFINED)}
    value = reply["value"]
    out: dict = {
        "op": op,
        "kind": "accepted",
        "text": _facts_get(value, "text"),
        "complete": _facts_get(value, "complete"),
        "memory": [world["label_of"].get(id(item), "unknown") for item in _facts_get(value, "memory")],
        "required": [world["label_of"].get(id(item), "unknown") for item in _facts_get(value, "required")],
    }
    if _facts_get(value, "projectionRevision") is not UNDEFINED:
        out["pr"] = _facts_get(value, "projectionRevision")
        out["sr"] = _facts_get(value, "sharedRevision")
        current = _facts_get(value, "current")
        out["current"] = {
            "runId": _property(current, "runId"),
            "scopeId": _property(current, "scopeId"),
            "stage": _property(current, "stage"),
            "goal": _property(current, "goal"),
        }
    return out


def _saved(world: dict, step: dict, reply: dict) -> None:
    store = step.get("store", UNDEFINED)
    if store is not UNDEFINED:
        world["saved"][store] = reply


async def _exec_step(world: dict, step: dict) -> dict:
    api = world["api"]
    op = step.get("op")
    if op == "attach":
        detach = api.attach_memory_context(world["root"](step["root"]), world["mem_obj"](step["memory"]),
                                           world["reader"], step["maxRequestBytes"])
        world["detachers"][step["root"]] = detach
        return {"op": "attach", "kind": "accepted"}
    if op == "detach":
        detach = world["detachers"].get(step["root"])
        if detach is not None:
            detach()
        return {"op": "detach", "kind": "accepted"}
    if op == "select":
        reply = api.select_memory_context(world["root"](step["root"]), world["mem_obj"](step["memory"]),
                                          step["maxItems"], step["maxBytes"],
                                          {"required": world["refs"](step["required"]),
                                           "optional": world["refs"](step["optional"])})
        _saved(world, step, reply)
        return _summarize_projection(world, "select", reply)
    if op == "project":
        selection = step["rawSelection"] if "rawSelection" in step else {
            "required": world["refs"](step["required"]),
            "optional": world["refs"](step["optional"]),
        }
        reply = api.project_memory_facts(world["acc"]("acc"), world["fields"], selection,
                                         step["maxItems"], step["maxBytes"], world["limits"])
        return _summarize_projection(world, "project", reply)
    if op == "project-records":
        reply = api.project_memory_records(world["read_records"],
                                           {"required": world["refs"](step["required"]),
                                            "optional": world["refs"](step["optional"])},
                                           step["maxItems"], step["maxBytes"], world["limits"])
        return _summarize_projection(world, "records", reply)
    if op == "compact":
        reply = api.compact_memory_context(world["root"](step["root"]), world["mem_obj"](step["memory"]),
                                           world["projection"](step["projection"], step.get("copy", UNDEFINED)),
                                           step["maxBytes"])
        _saved(world, step, reply)
        return _summarize_projection(world, "compact", reply)
    if op == "current":
        value = api.current_memory_context(world["root"](step["root"]),
                                           world["projection"](step["projection"], step.get("copy", UNDEFINED)))
        return {"op": "current", "value": value}
    if op == "artifact":
        from domain_harness.codec import accepted, attach_durable_artifacts, rejected

        async def verify(*_args: Any) -> dict:
            world["ctx"].doubles["fx"].effect("verify")
            mutate = step["verify"].get("mutate", UNDEFINED)
            if mutate is not UNDEFINED:
                _apply_mutations(world, mutate)
            if step["verify"]["kind"] == "accept":
                return accepted(step["verify"]["value"])
            return rejected(step["verify"]["code"])

        runner_name = step.get("runner", UNDEFINED)
        if runner_name != "none":
            async def run_pass(ref_obj: Any, verify_cb: Any) -> dict:
                return await verify_cb(ref_obj)

            async def run_mutate_before(ref_obj: Any, verify_cb: Any) -> dict:
                _apply_mutations(world, step["mutate"])
                return await verify_cb(ref_obj)

            async def run_mutate_after(ref_obj: Any, verify_cb: Any) -> dict:
                result = await verify_cb(ref_obj)
                _apply_mutations(world, step["mutate"])
                return result

            runners = {"pass": run_pass, "mutate-before": run_mutate_before, "mutate-after": run_mutate_after}
            world["artifact_detachers"][step["root"]] = attach_durable_artifacts(
                world["root"](step["root"]), runners[step["runner"]])
        reply = await api.validate_memory_artifact(world["root"](step["root"]),
                                                   world["projection"](step["projection"], UNDEFINED),
                                                   step["ref"], verify)
        if reply["kind"] == "accepted":
            return {"op": "artifact", "kind": "accepted", "value": reply["value"]}
        return {"op": "artifact", "kind": reply["kind"], "code": reply["code"]}
    if op == "assemble":
        reply = api.assemble_memory_model_request(world["root"](step["root"]), world["mem_obj"](step["memory"]),
                                                  _materialize_request(world, step["request"]),
                                                  world["projection"](step["projection"], UNDEFINED))
        _saved(world, step, reply)
        if reply["kind"] == "accepted":
            handle = reply["value"]
            keys = list(handle) if isinstance(handle, dict) else []
            return {"op": "assemble", "kind": "accepted", "keys": keys}
        return {"op": "assemble", "kind": reply["kind"], "code": reply["code"]}
    if op == "prepared":
        handle = world["projection"](step["handle"], step.get("copy", UNDEFINED))
        got = api.read_prepared_memory_request(world["root"](step["root"]), handle)
        if got is None:
            return {"op": "prepared", "found": False}
        request = got.request
        return {"op": "prepared", "found": True, "system": request["system"],
                "roles": [_property(part, "role") for part in request["input"]]}
    if op == "generate":
        from domain_harness.model import ModelElement

        profile = dict(world["fixture"]["models"][step["model"]])

        def credential() -> str:
            return "fixture-credential"

        profile["credential"] = credential
        model = ModelElement(profile)
        outcome = await api.generate_memory_model(world["root"](step["root"]), model,
                                                  world["projection"](step["handle"], UNDEFINED))
        if outcome["status"] == "FAILED":
            return {"op": "generate", "status": "FAILED", "code": outcome["reason"]["code"]}
        return {"op": "generate", "status": outcome["status"]}
    if op == "mutate":
        _apply_mutations(world, step["mutations"])
        return {"op": "mutate", "done": True}
    raise _PlainRunnerError(f"UNKNOWN_OP {op}")


async def run_memory_case(ctx: Context, args: list) -> dict:
    """``scenarios.mjs`` ``runMemoryCase`` 的 Python 镜像：``args = [fixture, script]``。"""
    fixture, script = args
    world = _build_world(ctx, fixture)
    steps: list = []
    for step in script:
        try:
            steps.append(await _exec_step(world, step))
        except Exception as error:  # noqa: BLE001 - 与 TS runner 一致：步骤异常进入投影
            name = getattr(error, "name", None)
            steps.append({"op": step.get("op"), "kind": "threw",
                          "name": "Error" if name is None else name, "message": str(error)})
    return {"steps": steps}


def run_python_candidate(case: str, ctx: Context, decoded_args: list) -> Any:
    """测试入口：返回协程，由 ``dh_oracle.observe.observe`` 驱动。"""
    return run_memory_case(ctx, decoded_args)
