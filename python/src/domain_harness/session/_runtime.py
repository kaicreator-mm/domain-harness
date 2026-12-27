"""Managed 工作流运行时（移植 workflow-managed-runtime.ts，内部、非根导出）。

根账本、时钟和输出归属同一个 Session；内部机制不从 SDK 根导出。
结果外壳工具、保守计费公式、知识帧链、作用域预约、观察交付、完成验证与终止窗口。
"""
from __future__ import annotations

import inspect
import math
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from domain_harness.base import UNDEFINED, is_safe_integer
from domain_harness.base._numbers import js_number_to_string
from domain_harness.base._sentinel import is_undefined
from domain_harness.base._utf import json_quote, utf8_byte_length
from domain_harness.decision import EvidenceObservation, resolve_evidence

from ._resource import (
    EVENT_SCAN_WORK,
    SessionAbortController,
    WorkflowClock,
    WorkflowResourceLedger,
    frame_scan_work,
    install_admission_boundary,
    knowledge_scan_work,
    valid,
)

__all__ = [
    "EVENT_SCAN_WORK",
    "FixedNodeChargeSpec",
    "LocalFramePolicy",
    "ManagedRuntime",
    "ManagedScope",
    "PredecessorFence",
    "RegionOperationChargeSpec",
    "ScopeFrames",
    "allocate_native_root_id",
    "bounded_text",
    "fixed_node_charge",
    "is_managed_outcome",
    "managed_actor_entry_charge",
    "managed_child_entry_charge",
    "managed_failure",
    "managed_region_entry_charge",
    "managed_region_operation_charge",
    "managed_root_charge",
    "redact",
    "snapshot_control",
    "snapshot_outcome",
    "unknown_outcome",
    "valid_managed_completion",
    "valid_managed_control",
]

MANAGED_FAILURE_MESSAGE = "Managed workflow did not complete"
UNKNOWN_MESSAGE = "Managed workflow result not accepted"
NON_SUCCESS_CODE = "WORKFLOW_NON_SUCCESS"
NON_SUCCESS_MESSAGE = "Workflow result not accepted"
STATUSES = ("COMPLETE", "REJECT", "ASK", "WAIT", "UNKNOWN", "FAILED")
NON_COMPLETE_STATUSES = ("REJECT", "ASK", "WAIT", "UNKNOWN", "FAILED")


def _ok(value: Any) -> dict:
    return {"status": "COMPLETE", "value": value}


def managed_failure(code: str) -> dict:
    """受控失败通道（workflow-managed-runtime.ts:21-23）。"""
    return {"status": "FAILED", "reason": {"code": code, "message": MANAGED_FAILURE_MESSAGE}}


def unknown_outcome(code: str) -> dict:
    """明文 UNKNOWN 通道（workflow-managed-runtime.ts:24-26）。"""
    return {"status": "UNKNOWN", "reason": {"code": code, "message": UNKNOWN_MESSAGE}}


def valid_limit_31(n: Any, max_value: int = 2**31 - 1) -> bool:
    return is_safe_integer(n) and n >= 0 and n <= max_value


def bounded_text(s: Any) -> bool:
    """TS ``boundedText``：``s.length``（UTF-16 码元数）> 0 且 <= 1024（runtime.ts:28）。

    Python ``len(str)`` 是码点数；astral 字符（如 emoji）一个码点占两个码元，必须按码元计数。
    """
    if not isinstance(s, str):
        return False
    units = len(s.encode("utf-16-le")) // 2
    return 0 < units <= 1024


def is_managed_outcome(value: Any) -> bool:
    """结构校验（workflow-managed-runtime.ts:39-46）。"""
    if not isinstance(value, dict) or "status" not in value:
        return False
    status = value["status"]
    if status == "COMPLETE":
        return "value" in value
    return (
        status in NON_COMPLETE_STATUSES
        and isinstance(value.get("reason"), dict)
        and isinstance(value["reason"].get("code"), str)
        and isinstance(value["reason"].get("message"), str)
    )


def snapshot_outcome(value: Any) -> dict:
    """复制结果外壳；原生业务值仍由可信域负责不可变性，不递归复制（:48-52）。"""
    if not is_managed_outcome(value):
        return managed_failure("WORKFLOW_INVALID_OUTCOME")
    if value["status"] == "COMPLETE":
        return {"status": "COMPLETE", "value": value["value"]}
    return {"status": value["status"], "reason": {"code": value["reason"]["code"], "message": value["reason"]["message"]}}


def redact(value: Any) -> dict:
    """不将业务值、错误文本或凭据放入公开观察（:53-59）。"""
    if value["status"] == "COMPLETE":
        return _ok(None)
    return {"status": value["status"], "reason": {"code": NON_SUCCESS_CODE, "message": NON_SUCCESS_MESSAGE}}


def _js_key_to_string(key: Any) -> str:
    """JS ``ToString(own property key)``（RV-M01-2）：字符串原样；``True``/``False``/``None``
    → ``"true"``/``"false"``/``"null"``；数值键按 binary64 的 ``Number::toString(10)``
    （``2.0`` → ``"2"``、``2**53+1`` → ``"9007199254740992"``）。其余类型回退 ``str(key)``。"""
    if isinstance(key, str):
        return key
    if key is True:
        return "true"
    if key is False:
        return "false"
    if key is None:
        return "null"
    if isinstance(key, (int, float)):
        return js_number_to_string(key)
    return str(key)


def _is_js_array_index(key: str) -> bool:
    """规范数组索引字符串：``"0"`` 或无前导零的 ASCII 十进制且 ≤ 4294967294（ES §6.1.7.1）。"""
    if not (key.isascii() and key.isdigit()):
        return False
    if len(key) > 1 and key[0] == "0":
        return False
    return int(key) <= 4294967294


def _json_object(entries: list[tuple[Any, Any]]) -> str:
    """对象序列化（RV-M01-2）：键先按 ``_js_key_to_string`` 字符串化；ToString 后重名的键
    只保留**后写入**的值（属性位置仍是首次创建处）；规范数组索引键升序在前，其余键按
    插入序——与 JS ``JSON.stringify`` 的 OwnPropertyKeys 排序逐字一致。"""
    by_key: dict[str, Any] = {}
    order: list[str] = []
    for k, v in entries:
        key = _js_key_to_string(k)
        if key in by_key:
            by_key[key] = v
        else:
            by_key[key] = v
            order.append(key)
    indices = sorted((k for k in order if _is_js_array_index(k)), key=lambda k: int(k))
    ordered = indices + [k for k in order if not _is_js_array_index(k)]
    return "{" + ",".join(json_quote(k) + ":" + json_stringify(by_key[k]) for k in ordered) + "}"


def json_stringify(value: Any) -> str:
    """紧凑 JS ``JSON.stringify`` 等价物（观察元数据均为 JSON 值；字符串走 ``json_quote``）。

    RV-M01-2 口径：数字一律经 ``base._numbers.js_number_to_string``（ECMAScript
    ``Number::toString(10)``，``1e-7`` 而非 ``1e-07``）；JS number 是 binary64，超出安全整数
    范围的 int 先按 binary64 舍入再输出、溢出到 ±Infinity 按 JSON 规则为 ``null``；
    对象键走 ``_json_object`` 的键序/键名/重名规则。非有限数仍为 ``null``。
    """
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        return json_quote(value)
    if isinstance(value, int):
        if not is_safe_integer(value):
            # JS number 是 binary64：先按 binary64 舍入（溢出到 ±Infinity → null）再输出。
            try:
                rounded = float(value)
            except OverflowError:
                return "null"
            if not math.isfinite(rounded):
                return "null"
            return js_number_to_string(rounded)
        return str(value)
    if isinstance(value, float):
        # JS JSON.stringify：NaN 与 ±Infinity 一律为 null（含嵌套位置）。
        if not math.isfinite(value):
            return "null"
        return js_number_to_string(value)
    if isinstance(value, list):
        return "[" + ",".join(json_stringify(item) for item in value) + "]"
    if isinstance(value, dict):
        return _json_object(list(value.items()))
    return "null"


def json_byte_length(value: Any) -> int:
    return utf8_byte_length(json_stringify(value))


def now_ms() -> float:
    """TS ``performance.now()`` 的 Python 等价物（毫秒浮点）。"""
    return time.perf_counter() * 1000.0


def js_prop(obj: Any, key: str) -> Any:
    """JS ``obj.key``（HYG2，I02 r2 ``read_prop`` 口径）：undefined/null 读取抛 V8 同文案
    ``TypeError``；其余缺失返回 ``UNDEFINED``；显式 null 原样返回。"""
    if is_undefined(obj):
        raise TypeError(f"Cannot read properties of undefined (reading '{key}')")
    if obj is None:
        raise TypeError(f"Cannot read properties of null (reading '{key}')")
    if isinstance(obj, dict):
        return obj.get(key, UNDEFINED)
    return getattr(obj, key, UNDEFINED)


def js_opt_prop(obj: Any, key: str) -> Any:
    """JS ``obj?.key``：undefined/null 短路为 ``UNDEFINED``，其余同 :func:`js_prop`。"""
    if is_undefined(obj) or obj is None:
        return UNDEFINED
    if isinstance(obj, dict):
        return obj.get(key, UNDEFINED)
    return getattr(obj, key, UNDEFINED)


def js_spread(value: Any) -> dict:
    """JS 对象字面量 ``{...value}`` 的展开语义（HYG2）：null/undefined 无条目；字符串产生
    下标键 ``{"0": "x"}``；数字/布尔无自有可枚举属性；数组按下标键；dict 浅拷贝。"""
    if value is None or is_undefined(value) or isinstance(value, (bool, int, float)):
        return {}
    if isinstance(value, str):
        return {str(i): ch for i, ch in enumerate(value)}
    if isinstance(value, list):
        return {str(i): item for i, item in enumerate(value)}
    if isinstance(value, dict):
        return dict(value)
    return {}


def snapshot_control(control: Any) -> dict:
    """冻结的控制快照（workflow-managed-runtime.ts:100-107）。

    HYG2 字段级口径：展开按 :func:`js_spread` 的 TS 对象展开语义；``limits.model`` 缺失豁免、
    显式 null/原始值经 ``{...model}`` 归一（null → ``{}`` 键仍在、``"x"`` → ``{"0": "x"}``、
    数字/布尔 → ``{}``）；``executionFlow``/``evidence`` 键缺失豁免、显式 null 保留为
    ``{}``（键仍在）。控制对象为 null/undefined 时按 TS 属性读取顺序抛 V8 同文案
    ``TypeError``（先 ``control.limits``、再 ``limits.model``——Node v22.23.3 实测
    ``{...null}`` 本身不抛错，抛点在随后的属性读取）。
    """
    limits = js_prop(control, "limits")
    new_limits = js_spread(limits)
    model = js_prop(limits, "model")
    if not is_undefined(model):
        new_limits["model"] = js_spread(model)
    knowledge = js_prop(control, "knowledge")
    execution_flow = js_prop(control, "executionFlow")
    evidence = js_prop(control, "evidence")
    out = js_spread(control)
    out["limits"] = new_limits
    out["knowledge"] = js_spread(knowledge)
    if not is_undefined(execution_flow):
        out["executionFlow"] = js_spread(execution_flow)
    if not is_undefined(evidence):
        out["evidence"] = js_spread(evidence)
    return out


def valid_managed_control(control: Any) -> bool:
    """Native 与持久定义共用此校验（workflow-managed-runtime.ts:109-120）。

    HYG2 字段级口径：``&&`` 短路顺序逐项对齐 TS——nullish 宿主对象在**对应位置**抛 V8 同文案
    ``TypeError``（``limits``/``knowledge``/``executionFlow``/``evidence`` 为 null，或键缺失
    得 undefined 后继续读属性）；``=== undefined`` 只豁免缺失（显式 null 由各分支自行拒绝）；
    ``valid(maxRecords, l.maxEvents)`` 的第二参缺失时按 TS 缺省参数回退 ``2**31-1``
    （Node v22.23.3 实测 limits 无 ``maxEvents`` 且 ``maxRecords=100`` 时为 true）。
    """
    limits = js_prop(control, "limits")
    if not valid_limit_31(js_prop(limits, "maxNoProgress")):
        return False
    knowledge = js_prop(control, "knowledge")
    if not valid_limit_31(js_prop(knowledge, "maxItems"), 4096):
        return False
    if not callable(js_prop(control, "current")):
        return False
    if not callable(js_prop(knowledge, "current")):
        return False
    if not callable(js_prop(knowledge, "equal")):
        return False
    # TS `knowledge.rank === undefined || typeof knowledge.rank === 'function'`（:115）：
    # 显式 null 不豁免（RV2-W02-3）。
    rank = js_prop(knowledge, "rank")
    if not is_undefined(rank) and not callable(rank):
        return False
    execution_flow = js_prop(control, "executionFlow")
    if not is_undefined(execution_flow):
        max_events = js_prop(limits, "maxEvents")
        max_records = js_prop(execution_flow, "maxRecords")
        effective_max = 2**31 - 1 if is_undefined(max_events) else max_events
        if not (valid_limit_31(max_records, effective_max) and max_records > 0):
            return False
    observe = js_prop(control, "observe")
    if not is_undefined(observe) and not callable(observe):
        return False
    evidence = js_prop(control, "evidence")
    if not is_undefined(evidence):
        if not callable(js_prop(evidence, "emit")):
            return False
        if not isinstance(js_prop(evidence, "required"), bool):
            return False
    return True


def valid_managed_completion(policy: Any, max_items: int) -> bool:
    """持久创建与 native 入口使用相同完成声明验证，不执行任何业务回调（:123-129）。"""
    if policy is None or isinstance(policy, (str, bytes)):
        return False
    try:
        goal = policy["goal"]
        required = policy["requiredKnowledge"]
        terminal_reads = policy["terminalReads"]
        validate = policy["validate"]
        observe = policy.get("observe", UNDEFINED)
    except (KeyError, TypeError):
        return False
    return bool(
        bounded_text(goal)
        and isinstance(required, list)
        and len(required) <= max_items
        and valid_limit_31(terminal_reads)
        and (len(required) == 0 or callable(observe))
        # TS `policy.observe === undefined || typeof policy.observe === 'function'`（runtime.ts:127）：
        # 显式 null 不豁免（RV2-W02-3）。
        and (is_undefined(observe) or callable(observe))
        and callable(validate)
        and not inspect.iscoroutinefunction(validate)
    )


def snapshot_completion_requirements(policy: Any) -> list | None:
    """键非空、不超过 1024 且不重复；accepts 1..4 个、互不重复、只含四个来源（:130-144）。"""
    requirements = policy["requiredKnowledge"]
    keys: set[str] = set()
    result: list[dict] = []
    for requirement in requirements:
        key = requirement.get("key")
        accepts = requirement.get("accepts")
        if (
            not bounded_text(key)
            or key in keys
            or not isinstance(accepts, list)
            or len(accepts) < 1
            or len(accepts) > 4
            or len(set(accepts)) != len(accepts)
            or any(x not in ("authority", "user", "derived", "default") for x in accepts)
        ):
            return None
        keys.add(key)
        result.append({"key": key, "accepts": list(accepts)})
    return result


@dataclass(frozen=True)
class FixedNodeChargeSpec:
    """固定节点的确定性计费规格（workflow-managed-runtime.ts:146-149）。"""

    nodeId: str
    maxItems: int
    knowledge: bool
    cleanup: bool
    context: bool
    binding: dict | None = None


def fixed_node_charge(spec: FixedNodeChargeSpec, parent_frame: int, progress: int) -> dict:
    """与普通固定节点使用相同公式；不包含动态绑定或额外终止读取（:151-156）。"""
    n = 4 + int(spec.knowledge) + int(spec.cleanup) + int(spec.context) + (2 if spec.binding is not None else 0)
    binding = spec.binding
    predecessor_work = 0 if binding is None else binding.get("predecessorWork", 0)
    f = parent_frame + frame_scan_work(spec.maxItems) + predecessor_work
    binding_work = 0 if binding is None else 2 * lease_value(binding.get("maxBindings", 0)) + 15 * binding.get("proofWork", 0)
    context_work = (4 * 4096 + math.ceil(65536 / 256)) if spec.context else 0
    work = n + 4 + 4 * EVENT_SCAN_WORK + 16 * f + knowledge_scan_work(spec.maxItems) + 2 * progress + binding_work + context_work
    return {
        "calls": n,
        "steps": n,
        "work": work,
        "events": 4,
        "activeScopes": 1,
        "terminalReads": 0,
    }


def lease_value(max_bindings: int) -> int:
    from ._resource import lease_scan_work

    return lease_scan_work(max_bindings)


def managed_root_charge(max_items: int, max_events: int, terminal_reads: int, has_observer: bool) -> dict:
    """原生根作用域的确定性预付计划（:159-165）。"""
    if not valid_limit_31(max_items, 4096) or not valid_limit_31(max_events, 65536) or not valid_limit_31(terminal_reads):
        raise ValueError("Invalid root charge")
    final_calls = 1 + int(has_observer) + terminal_reads
    return {
        "calls": final_calls,
        "steps": 1 + final_calls,
        "work": 4 + 3 * EVENT_SCAN_WORK + final_calls + knowledge_scan_work(max_items)
        + (8 + terminal_reads) * frame_scan_work(max_items) + math.floor(max_events / 4),
        "events": 3,
        "activeScopes": 1,
        "terminalReads": terminal_reads,
    }


def managed_region_entry_charge(parent_frame_cost: int, max_items: int) -> dict:
    """原生非预付 Region 入口和持久预约共享同一个保守计费公式（:168-172）。"""
    if not valid_limit_31(parent_frame_cost) or not valid_limit_31(max_items, 4096):
        raise ValueError("Invalid region entry charge")
    return {
        "calls": 0,
        "steps": 1,
        "work": 4 + 3 * EVENT_SCAN_WORK + 4 * (parent_frame_cost + frame_scan_work(max_items)),
        "events": 3,
        "activeScopes": 1,
        "terminalReads": 0,
    }


def managed_child_entry_charge(parent_frame_cost: int, max_items: int, max_events: int) -> dict:
    """直接子作用域保守预付自身完成验证；根与局部使用同一公式（:175-179）。"""
    if not valid_limit_31(max_events, 65536):
        raise ValueError("Invalid child charge")
    entry = managed_region_entry_charge(parent_frame_cost, max_items)
    return {
        "calls": 1,
        "steps": 2,
        "work": entry["work"] + 1 + knowledge_scan_work(max_items)
        + 8 * (parent_frame_cost + frame_scan_work(max_items)) + math.floor(max_events / 4),
        "events": 3,
        "activeScopes": 1,
        "terminalReads": 0,
    }


@dataclass(frozen=True)
class RegionOperationChargeSpec:
    """区域普通阶段的计费规格（workflow-managed-runtime.ts:182-184）。"""

    units: int
    calls: int
    extraChecks: int
    events: int


def managed_region_operation_charge(spec: RegionOperationChargeSpec, frame_cost: int) -> dict:
    """原生 Region 操作的统一计费公式（:185-189）。"""
    if (
        not valid_limit_31(spec.units) or spec.units < 1
        or not valid_limit_31(spec.calls) or spec.calls < 1
        or not valid_limit_31(spec.extraChecks, 256)
        or not valid_limit_31(spec.events, 129)
        or not valid_limit_31(frame_cost)
    ):
        raise ValueError("Invalid region operation charge")
    return {
        "calls": spec.calls,
        "steps": spec.calls,
        "work": spec.units + (8 + spec.extraChecks) * frame_cost + spec.events * EVENT_SCAN_WORK,
        "events": spec.events,
    }


def managed_actor_entry_charge(parent_frame: int, projections: int) -> dict:
    """原生 Actor 入口和持久阶段共用同一预付公式（:192-196）。"""
    if not valid_limit_31(parent_frame) or not valid_limit_31(projections, 65536) or projections < 1:
        raise ValueError("Invalid actor charge")
    return {
        "calls": 1,
        "steps": 2,
        "work": 4 + 3 * EVENT_SCAN_WORK + 4 * parent_frame + 1 + projections * (1 + EVENT_SCAN_WORK + parent_frame),
        "events": 3 + projections,
        "activeScopes": 1,
        "terminalReads": 0,
    }


def allocate_native_root_id() -> str:
    """原生根标识由 SDK 分配；持久模式在创建事务前分配，重开时不得重新生成（:199）。"""
    return str(uuid.uuid4())


@dataclass
class PredecessorFence:
    """接纳时固定的前序义务校验，随当前节点作用域向下继承（workflow-managed-runtime.ts:64-67）。"""

    work: int
    check: Callable[[dict], bool]


@dataclass
class LocalFramePolicy:
    """作用域局部帧策略（workflow-managed-runtime.ts:89-93）。"""

    knowledge: dict
    current: Callable[[], bool]
    last: dict | None = None


@dataclass
class ScopeFrames:
    """已捕获的帧链（workflow-managed-runtime.ts:94-97）。"""

    root: dict
    locals: list[dict] = field(default_factory=list)


class ManagedScope:
    """managed 作用域（workflow-managed-runtime.ts:69-87；Python 原生可变类）。"""

    def __init__(
        self,
        id: str,  # noqa: A002 - TS 字段名保持原样
        owner: Any,
        ticket: Any,
        parent: "ManagedScope | None" = None,
        local: Any = None,
        actor: dict | None = None,
        policy: LocalFramePolicy | None = None,
        predecessor_fence: PredecessorFence | None = None,
        parent_id: str | None = None,
    ) -> None:
        self.id = id
        self.parent_id = parent_id
        self.owner = owner
        self.ticket = ticket
        self.delivery = "not-required"
        self.diagnostic = False
        self.parent = parent
        self.local = local
        self.actor = actor
        self.policy = policy
        self.predecessor_fence = predecessor_fence
        self.bound: ScopeFrames | None = None
        self.resolved: Any = None
        self.final_current: Callable[[dict], bool] | None = None
        self.feedback_count: int | None = None
        self.unsafe_replay: bool = False
        self.prepaid_child_work: int | None = None


class ManagedRuntime:
    """根账本、时钟和输出归属同一个 Session（workflow-managed-runtime.ts:202-892）。"""

    def __init__(self, control: Any, ledger: WorkflowResourceLedger, durable: Any = UNDEFINED) -> None:
        self.control = control
        self.ledger = ledger
        has_durable = not is_undefined(durable)
        self.run_id = durable["runId"] if has_durable else allocate_native_root_id()
        self._durable_root = has_durable
        self._finish_durable_root = durable.get("finishRoot") if has_durable else None
        self._finish_durable_child = durable.get("finishChild") if has_durable else None
        from weakref import WeakSet as _WeakSet

        self._durable_regions: "_WeakSet[ManagedScope]" = _WeakSet()
        self._durable_actors: "_WeakSet[ManagedScope]" = _WeakSet()
        self._durable_children: "_WeakSet[ManagedScope]" = _WeakSet()
        self._reservation_kind: str | None = None
        self._declared_occurrence: str | None = None
        self._region_spec: RegionOperationChargeSpec | None = None
        self._node_spec: FixedNodeChargeSpec | None = None
        self._durable_scope: ManagedScope | None = None
        self._final: list[dict] = []
        self._seq = 0
        self._node_final: dict[str, dict] = {}
        self._progress: dict[str, dict[str, dict]] = {}
        self._active_leaves = 0
        self._waiting_leaves = 0
        self._callback = False
        self._critical_failed = False
        self._last: dict | None = None
        self._flow: list[dict] | None = None
        self._flow_started: dict[str, float] = {}
        self._flow_seen: set[int] = set()
        self._flow_dropped = False
        self._flow_terminal = False
        if has_durable:
            def boundary(charge: dict, local: Any) -> Any:
                if self._reservation_kind is not None:
                    return durable["reserve"](self._reservation_kind, charge, local, self._node_spec, self._declared_occurrence, self._region_spec)
                return None

            install_admission_boundary(ledger, boundary)
        # TS `const l = control.limits;`（runtime.ts:283）：control 为 null/undefined 或键缺失
        # 时在对应位置抛 V8 同文案 TypeError（HYG2-A2；Node 实测 R0/R1）。
        limits = js_prop(control, "limits")
        self._limits = limits
        if not valid_managed_control(control):
            raise ValueError("Invalid managed workflow options")
        # TS `new WorkflowClock(l.maxActiveMs, l.maxWallMs, l.maxSettlementMs, …)`（:285）：
        # 缺键读出 undefined / 显式 null → 时钟 `valid(...)` 假 → `Invalid workflow clock
        # limit`（HYG2-A1/A2；Node 实测 R3-R5/R7）。
        self.clock = WorkflowClock(
            js_prop(limits, "maxActiveMs"),
            js_prop(limits, "maxWallMs"),
            js_prop(limits, "maxSettlementMs"),
            control.get("signal", UNDEFINED),
        )

    # -- 序号与进度 ---------------------------------------------------------

    def sequence(self) -> int:
        self._seq += 1
        return self._seq

    def observed_sequence(self) -> int:
        return self._seq

    @property
    def progress_scan_cost(self) -> int:
        return math.floor(self._limits["maxEvents"] / 4)

    def progress(self, scope_id: str) -> list[dict]:
        entries = self._progress.get(scope_id)
        if entries is not None and len(entries) > self.progress_scan_cost:
            raise ValueError("WORKFLOW_PROGRESS_LIMIT")
        return list(entries.values()) if entries is not None else []

    def note_node(self, record: dict, scope: ManagedScope | None = None) -> None:
        occurrence = record["occurrence"]
        instance_id = occurrence["instanceId"]
        definition_id = occurrence["definitionId"]
        if record["phase"] == "enter":
            state = "running"
        elif record["acceptance"] == "accepted":
            state = "accepted"
        elif record["effect"] == "unknown":
            state = "unknown"
        elif record["acceptance"] == "stale":
            state = "stale"
        else:
            state = "rejected"
        parent = record.get("parentScopeId", record["scopeId"])
        entries = self._progress.setdefault(parent, {})
        entries[instance_id] = {"instanceId": instance_id, "definitionId": definition_id, "state": state}
        if record["phase"] == "disposition":
            self.capture_flow(record)
            self._final.append(record)
            self._node_final[instance_id] = record
            # 子区域的所有实际后代（含域直接调用的受控节点）都参与保守重执行资格。
            if record["entered"] and (record["effect"] != "none" or record["acceptance"] != "accepted"):
                owner = scope
                while owner is not None:
                    if owner.feedback_count is not None:
                        owner.unsafe_replay = True
                    owner = owner.parent

    def note_skip(self, record: dict) -> None:
        """区域逻辑跳过不是执行尝试；仅记录已提交的本地裁定，不污染实际节点索引（:253-255）。"""
        self.capture_flow(record)
        self._final.append(record)

    def node_disposition(self, instance_id: str) -> dict | None:
        return self._node_final.get(instance_id)

    def local_remaining(self, scope: ManagedScope) -> int:
        if scope.local is None:
            return self.ledger.remaining()["work"]
        return self.ledger.local_remaining(scope.local)

    @property
    def critical_failed(self) -> bool:
        return self._critical_failed

    def activity(self, active_delta: int, waiting_delta: int) -> None:
        """只接收已拥有操作的叶子状态变化；时钟需要是否存在（:266-270）。"""
        self._active_leaves += active_delta
        self._waiting_leaves += waiting_delta
        self.clock.activity(1 if self._active_leaves > 0 else 0, 1 if self._waiting_leaves > 0 else 0)

    # -- 围栏 ---------------------------------------------------------------

    def guarded(self, callback: Callable[[], Any], project: Callable[[Any], Any] | None = None) -> Any:
        """同步围栏：重入、async 函数或返回 awaitable 一律拒绝（:376-387）。"""
        if self._callback or inspect.iscoroutinefunction(callback):
            raise RuntimeError("WORKFLOW_REENTRANT")
        self._callback = True
        try:
            value = callback()
            if inspect.isawaitable(value):
                # 在读取投影字段或转换 JSON 前观察意外 awaitable，仍保持重入围栏。
                task = None
                try:
                    import asyncio

                    task = asyncio.ensure_future(value)
                except RuntimeError:
                    task = None
                if task is not None:
                    task.add_done_callback(lambda done: done.exception())
                raise RuntimeError("WORKFLOW_ASYNC_POLICY")
            return value if project is None else project(value)
        finally:
            self._callback = False

    # -- 知识帧 -------------------------------------------------------------

    @property
    def frame_cost(self) -> int:
        return frame_scan_work(self.control["knowledge"]["maxItems"])

    def available(self) -> bool:
        return not self._callback and not self._critical_failed and self.clock.check()

    @property
    def signal(self) -> Any:
        return self.clock.signal

    def _capture(self, knowledge: dict, current: Callable[[], bool], last: dict | None = None) -> dict | None:
        if not self.available():
            return None
        try:
            actual_current = current
            policy_current = knowledge.get("current")
            if inspect.iscoroutinefunction(actual_current) or inspect.iscoroutinefunction(policy_current):
                return None
            if self.guarded(actual_current) is not True:
                return None
            actual = self.guarded(policy_current)
            context = actual["context"]
            revisions = context.get("revisions", {})
            max_items = knowledge["maxItems"]
            if (
                not valid_limit_31(actual["epoch"], 2**53 - 1)
                or not bounded_text(context.get("scope"))
                or len(revisions) > max_items
                or ("asOf" in context and not math.isfinite(context["asOf"]))
            ):
                return None
            normalized: dict[str, str] = {}
            visited = 0
            for key, revision in revisions.items():
                visited += 1
                if visited > max_items or key in normalized or not bounded_text(key) or not bounded_text(revision):
                    return None
                normalized[key] = revision
            if len(normalized) != len(revisions):
                return None
            frame: dict = {"epoch": actual["epoch"], "context": {"scope": context["scope"], "revisions": normalized}}
            if "asOf" in context:
                frame["context"]["asOf"] = context["asOf"]
            if last is not None and (
                frame["epoch"] < last["epoch"]
                or frame["context"]["scope"] != last["context"]["scope"]
                or (frame["epoch"] == last["epoch"] and not self._same(last, frame))
            ):
                return None
            return frame if self.available() else None
        except Exception:
            return None

    def frame(self) -> dict | None:
        frame = self._capture(self.control["knowledge"], self.control["current"], self._last)
        if frame is not None:
            self._last = frame
        return frame

    def _policies(self, scope: ManagedScope | None) -> list[LocalFramePolicy]:
        result: list[LocalFramePolicy] = []
        owner = scope
        while owner is not None:
            if owner.policy is not None:
                result.append(owner.policy)
            owner = owner.parent
        result.reverse()
        return result

    def frame_chain_cost(self, scope: ManagedScope | None) -> int:
        cost = self.frame_cost
        owner = scope
        while owner is not None:
            if owner.policy is not None:
                cost += frame_scan_work(owner.policy.knowledge["maxItems"])
            fence = owner.predecessor_fence
            if fence is not None:
                cost += fence.work
            owner = owner.parent
        return cost

    def frames(self, scope: ManagedScope) -> ScopeFrames | None:
        root = self.frame()
        if root is None:
            return None
        locals_: list[dict] = []
        for policy in self._policies(scope):
            frame = self._capture(policy.knowledge, policy.current, policy.last)
            if frame is None:
                return None
            policy.last = frame
            locals_.append({"policy": policy, "frame": frame})
        captured = ScopeFrames(root=root, locals=locals_)
        # 祖先绑定在接纳时已验证其更早祖先；逐层检查自身绑定与最深的根绑定（:448-465）。
        root_checked = False
        index = len(locals_) - 1
        owner: ManagedScope | None = scope
        while owner is not None:
            bound = owner.bound
            if bound is not None and not root_checked:
                if not self._same(bound.root, root):
                    return None
                root_checked = True
            if owner.policy is None:
                owner = owner.parent
                continue
            if index < 0:
                return None
            current = locals_[index]
            index -= 1
            if current["policy"] is not owner.policy:
                return None
            fence = owner.predecessor_fence
            if fence is not None and not fence.check(current["frame"]):
                return None
            if bound is None:
                owner = owner.parent
                continue
            own = bound.locals[-1] if bound.locals else None
            if own is None or own["policy"] is not current["policy"] or not self._same(own["frame"], current["frame"]) \
                    or not self._evidence_current(current["frame"], owner.resolved):
                return None
            owner = owner.parent
        return captured

    def check_frames(
        self,
        scope: ManagedScope,
        captured: ScopeFrames,
        resolution: Any = UNDEFINED,
        validate: Callable[[dict], bool] | None = None,
    ) -> bool:
        now = self.frames(scope)
        if now is None or not self._same(captured.root, now.root) or len(now.locals) != len(captured.locals):
            return False
        for i, item in enumerate(captured.locals):
            now_item = now.locals[i]
            if item["policy"] is not now_item["policy"] or not self._same(item["frame"], now_item["frame"]):
                return False
        frame = now.locals[-1]["frame"] if now.locals else now.root
        resolution_arg = None if is_undefined(resolution) else resolution
        if not self._evidence_current(frame, resolution_arg):
            return False
        return True if validate is None else bool(validate(frame))

    def detached_plan(self, proofs: Any) -> Any:
        """已知私有子域证明的有限扫描计划，不调用可信策略（:480-506）。"""
        if not self.available() or len(proofs) > 256:
            return None
        if len(proofs) == 0:
            return {"work": 0, "check": lambda: True}
        seen: list[Any] = []
        pending = list(proofs)
        work = 1
        links = 0
        i = 0
        while i < len(pending):
            p = pending[i]
            i += 1
            if any(seen_item is p for seen_item in seen):
                continue
            if len(seen) >= 256 or len(p["children"]) > 256 or not valid_limit_31(p["knowledge"].get("maxItems"), 4096):
                return None
            links += len(p["sources"]) + len(p["children"])
            if links > 16384:
                return None
            seen.append(p)
            work += frame_scan_work(p["knowledge"]["maxItems"]) + 4 * (len(p["sources"]) + len(p["children"]))
            for child in p["children"]:
                if not any(seen_item is child for seen_item in seen):
                    pending.append(child)

        def check() -> bool:
            for p in seen:
                now = self._capture(p["knowledge"], p["current"], p["frame"])
                if now is None or not self._same(p["frame"], now):
                    return False
                for source in p["sources"]:
                    validity = source.get("validity")
                    as_of = now["context"].get("asOf")
                    if (
                        source["scope"] != now["context"]["scope"]
                        or now["context"]["revisions"].get(source["id"]) != source["revision"]
                        or (
                            validity is not None
                            and (as_of is None or as_of < validity["from"] or as_of >= validity["until"])
                        )
                    ):
                        return False
            return self.available()

        return {"work": work, "check": check}

    def check_detached(self, scope: ManagedScope, proofs: Any) -> bool:
        """区域普通阶段按已有 work 额度校验（:509-517）。"""
        plan = self.detached_plan(proofs)
        if plan is None:
            return False
        if plan["work"] == 0:
            return True
        admission = self.ledger.reserve(scope.owner, {"calls": 0, "steps": 0, "work": plan["work"]}, scope.local)
        if not admission["ok"]:
            return False
        try:
            return bool(plan["check"]())
        finally:
            admission["ticket"].close(scope.owner)

    def _same(self, a: dict, b: dict) -> bool:
        if a["epoch"] != b["epoch"] or a["context"]["scope"] != b["context"]["scope"]:
            return False
        ra, rb = a["context"]["revisions"], b["context"]["revisions"]
        if len(ra) != len(rb):
            return False
        for key, value in ra.items():
            if rb.get(key) != value:
                return False
        a_as_of = a["context"].get("asOf")
        b_as_of = b["context"].get("asOf")
        return a_as_of is None or (b_as_of is not None and b_as_of >= a_as_of)

    def check(self, frame: dict, resolution: Any = UNDEFINED) -> bool:
        now = self.frame()
        if now is None or not self._same(frame, now):
            return False
        return self._evidence_current(now, None if is_undefined(resolution) else resolution)

    def _evidence_current(self, now: dict, resolution: Any) -> bool:
        if isinstance(resolution, dict) and resolution.get("complete"):
            for item in resolution["items"]:
                for observation in item.get("evidence", ()):
                    validity = observation["source"].get("validity")
                    as_of = now["context"].get("asOf")
                    if validity is not None and (as_of is None or as_of < validity["from"] or as_of >= validity["until"]):
                        return False
        return True

    # -- 作用域预约 ---------------------------------------------------------

    def reserve_scope(
        self,
        parent_id: Any = UNDEFINED,
        completion: Any = UNDEFINED,
        parent: ManagedScope | None = None,
        max_local_work: Any = UNDEFINED,
        actor_projections: Any = UNDEFINED,
        region: Any = UNDEFINED,
        prepaid: bool = False,
        occurrence_id: Any = UNDEFINED,
        declared_child: bool = False,
    ) -> dict:
        if not self.available() or self._reservation_kind is not None:
            return {"code": "WORKFLOW_STOPPED"}
        has_occurrence = not is_undefined(occurrence_id)
        has_completion = not is_undefined(completion)
        has_region = not is_undefined(region)
        has_max_local = not is_undefined(max_local_work)
        has_actor = not is_undefined(actor_projections)
        if declared_child and (not has_occurrence or not has_region or not self._durable_root or not has_max_local):
            return {"code": "WORKFLOW_DURABLE_ADMISSION"}
        if has_occurrence:
            parent_ok = parent is not None and (
                parent is self._durable_scope or (declared_child and any(seen is parent for seen in self._durable_children))
            )
            if not self._durable_root or not parent_ok or has_completion or prepaid:
                return {"code": "WORKFLOW_DURABLE_ADMISSION"}
            if has_region:
                if has_actor or not has_max_local:
                    return {"code": "WORKFLOW_DURABLE_ADMISSION"}
            elif actor_projections != 1 or has_max_local:
                return {"code": "WORKFLOW_DURABLE_ADMISSION"}
        if has_actor and (
            not valid_limit_31(actor_projections, 65536)
            or actor_projections < 1
            or has_completion
            or parent is None
        ):
            return {"code": "WORKFLOW_INVALID_LIMIT"}
        if has_region and (
            has_completion
            or parent is None
            # TS `region.knowledge.maxItems` / `region.knowledge.current` / `.equal`
            # （runtime.ts:549-551）：knowledge 缺键/为 null 的属性读取抛 V8 同文案
            # TypeError（HYG2-A3；Node 实测 G1/G2）；`{}` 与缺 `current`/`equal` 走
            # valid/typeof 假 → WORKFLOW_INVALID_LIMIT（G3/G5）。
            or not valid_limit_31(js_prop(js_prop(region, "knowledge"), "maxItems"), 4096)
            or not callable(region.get("current"))
            or not callable(js_prop(js_prop(region, "knowledge"), "current"))
            or not callable(js_prop(js_prop(region, "knowledge"), "equal"))
        ):
            return {"code": "WORKFLOW_INVALID_LIMIT"}
        projections = actor_projections if has_actor else 0
        actor_calls = 1 if has_actor else 0
        owner = object()
        reads = completion.get("terminalReads", 0) if has_completion else 0
        # TS `Number(completion.observe !== undefined)`（runtime.ts:556/:558）：显式 null 也算已提供
        # 的观察者，只有缺失豁免（RV2-W02-3）。
        has_observer = has_completion and not is_undefined(completion.get("observe", UNDEFINED))
        final_calls = 0 if not has_completion else 1 + int(has_observer) + reads
        is_root = parent is None and is_undefined(parent_id) and has_completion and not has_actor and not has_region
        if is_root:
            charge = managed_root_charge(
                self.control["knowledge"]["maxItems"], self._limits["maxEvents"], reads,
                has_observer,
            )
        elif declared_child and has_region:
            charge = managed_child_entry_charge(
                self.frame_chain_cost(parent), region["knowledge"]["maxItems"], self._limits["maxEvents"],
            )
        elif has_region and not has_actor:
            charge = managed_region_entry_charge(self.frame_chain_cost(parent), region["knowledge"]["maxItems"])
        elif has_actor:
            charge = managed_actor_entry_charge(self.frame_chain_cost(parent), actor_projections)
        else:
            calls = final_calls + actor_calls
            completion_work = (
                knowledge_scan_work(self.control["knowledge"]["maxItems"]) + (8 + reads) * self.frame_cost + self.progress_scan_cost
                if has_completion
                else 4 * (self.frame_chain_cost(parent) + (frame_scan_work(region["knowledge"]["maxItems"]) if has_region else 0))
            )
            charge = {
                "calls": calls,
                "steps": 1 + calls,
                "work": 4 + 3 * EVENT_SCAN_WORK + final_calls + completion_work
                + actor_calls + projections * (1 + EVENT_SCAN_WORK + self.frame_chain_cost(parent)),
                "events": 3 + projections,
                "activeScopes": 1,
                "terminalReads": reads,
            }
        if has_max_local and not valid_limit_31(max_local_work):
            return {"code": "WORKFLOW_INVALID_LIMIT"}
        # 局部额度包含作用域自身准入、所有后代及终止预留；不从根转移或复制实际余额。
        local = None
        if prepaid:
            if (
                parent is None
                or not has_region
                or parent.prepaid_child_work is None
                or has_completion
                or has_actor
                or not has_max_local
                or charge["work"] > parent.prepaid_child_work
            ):
                return {"code": "WORKFLOW_CHILD_ADMISSION"}
            if max_local_work < charge["work"]:
                return {"code": "WORKFLOW_LOCAL_WORK_BUDGET"}
            local = self.ledger.prepaid_local(max_local_work, charge["work"], parent.local)
            split = parent.ticket.split_child(parent.owner, owner)
            if split is None:
                return {"code": "WORKFLOW_CHILD_ADMISSION"}
            parent.prepaid_child_work = None
            ticket = split
        else:
            if has_max_local:
                local = self.ledger.local(max_local_work, parent.local if parent is not None else None)
            else:
                local = parent.local if parent is not None else None
            self._reservation_kind = (
                "root" if is_root
                else ("child-entry" if declared_child else ("region" if has_region else "actor")) if has_occurrence
                else None
            )
            self._declared_occurrence = occurrence_id if has_occurrence else None
            try:
                admission = self.ledger.reserve(owner, charge, local)
            finally:
                self._reservation_kind = None
                self._declared_occurrence = None
            if not admission["ok"]:
                return {"code": admission["code"]}
            ticket = admission["ticket"]
        scope_id = occurrence_id if has_occurrence else (
            self.run_id if self._durable_root and parent is None and is_undefined(parent_id) else str(uuid.uuid4())
        )
        scope = ManagedScope(
            id=scope_id,
            owner=owner,
            ticket=ticket,
            parent=parent,
            local=local,
            actor={"remaining": projections} if has_actor else None,
            policy=None,
            parent_id=parent.id if parent is not None else None,
        )
        if has_region:
            scope.policy = LocalFramePolicy(knowledge=dict(region["knowledge"]), current=region["current"])
            if not declared_child:
                scope.feedback_count = 0
        if self._durable_root and parent is None and is_undefined(parent_id):
            self._durable_scope = scope
        if self._durable_root and has_occurrence:
            if declared_child:
                self._durable_children.add(scope)
            elif has_region:
                self._durable_regions.add(scope)
            else:
                self._durable_actors.add(scope)
        return {"scope": scope}

    def reserve_fixed_node(self, parent: ManagedScope, owner: object, charge: dict, spec: FixedNodeChargeSpec | None) -> dict:
        """固定纯只读节点使用原生预付票据（:601-608）。"""
        if not self._durable_root:
            return self.ledger.reserve(owner, charge, parent.local)
        parent_ok = parent is self._durable_scope or (
            any(seen is parent for seen in self._durable_regions) and spec is not None and spec.binding is not None
        )
        if not self.available() or self._reservation_kind is not None or spec is None or not parent_ok:
            return {"ok": False, "code": "WORKFLOW_DURABLE_ADMISSION"}
        self._reservation_kind = "region-node" if spec.binding is not None else "node"
        self._node_spec = spec
        if spec.binding is not None:
            self._declared_occurrence = parent.id
        try:
            return self.ledger.reserve(owner, charge, parent.local)
        finally:
            self._reservation_kind = None
            self._node_spec = None
            self._declared_occurrence = None

    def reserve_region_operation(self, scope: ManagedScope, spec: RegionOperationChargeSpec) -> dict:
        """持久 Region 只接纳实际原生阶段的资源申请（:611-620）。"""
        try:
            charge = managed_region_operation_charge(spec, self.frame_chain_cost(scope))
        except ValueError:
            return {"ok": False, "code": "WORKFLOW_INVALID_LIMIT"}
        if not self._durable_root:
            return self.ledger.reserve(scope.owner, charge, scope.local)
        durable_region = any(seen is scope for seen in self._durable_regions)
        if not self.available() or self._reservation_kind is not None or not durable_region or scope.local is None:
            return {"ok": False, "code": "WORKFLOW_DURABLE_ADMISSION"}
        self._reservation_kind = "region-op"
        self._declared_occurrence = scope.id
        self._region_spec = spec
        try:
            return self.ledger.reserve(scope.owner, charge, scope.local)
        finally:
            self._reservation_kind = None
            self._declared_occurrence = None
            self._region_spec = None

    def reserve_model(self, scope: ManagedScope, charge: dict, memory_bound: bool) -> dict:
        """只为受控记忆请求复用持久根的普通调用记录（:623-629）。"""
        if not self._durable_root:
            return self.ledger.reserve(scope.owner, charge, scope.local)
        is_root_scope = self._durable_scope is scope
        if not memory_bound or not is_root_scope or not self.available() or self._reservation_kind is not None:
            return {"ok": False, "code": "WORKFLOW_DURABLE_ADMISSION"}
        self._reservation_kind = "call"
        try:
            return self.ledger.reserve(scope.owner, charge, scope.local)
        finally:
            self._reservation_kind = None

    def reserve_call(self, scope: ManagedScope, calls: int, units: int) -> dict:
        """普通调用预留：扣费后立即关闭票据，再取帧（:631-646）。"""
        if not self.available() or self._reservation_kind is not None:
            return {"code": "WORKFLOW_STOPPED"}
        child = any(seen is scope for seen in self._durable_children)
        if self._durable_scope is scope:
            self._reservation_kind = "call"
        elif child:
            self._reservation_kind = "child-call"
        if child:
            self._declared_occurrence = scope.id
        try:
            admission = self.ledger.reserve(
                scope.owner, {"calls": calls, "steps": calls, "work": units + 4 * calls * self.frame_chain_cost(scope)},
                scope.local,
            )
        finally:
            self._reservation_kind = None
            self._declared_occurrence = None
        if not admission["ok"]:
            return {"code": admission["code"]}
        if not admission["ticket"].close(scope.owner):
            return {"code": "WORKFLOW_DURABLE_ADMISSION"}
        if not self.available():
            return {"code": "WORKFLOW_STOPPED"}
        frame = self.frames(scope)
        if frame is None:
            return {"code": "WORKFLOW_CURRENTNESS"}
        return {"frame": frame}

    # -- 检查点与模型决定 ---------------------------------------------------

    def feedback_checkpoint(self, scope: ManagedScope) -> dict:
        """用户响应实际进入分析前预留检查点（:651-668）。"""
        if not self.available():
            return managed_failure("WORKFLOW_STOPPED")
        admission = self.ledger.reserve(
            scope.owner,
            {"calls": 1, "steps": 1, "work": 1 + 4 * self.frame_chain_cost(scope), "events": 1},
            scope.local,
        )
        if not admission["ok"]:
            return managed_failure(admission["code"])
        try:
            frame = self.frames(scope)
            if frame is None or not self.check_frames(scope, frame):
                return unknown_outcome("WORKFLOW_CURRENTNESS")
            if not admission["ticket"].event(scope.owner):
                return managed_failure("WORKFLOW_EVENT_BUDGET")
            owner: ManagedScope | None = scope
            while owner is not None:
                if owner.feedback_count is not None:
                    if not is_safe_integer(owner.feedback_count + 1):
                        return managed_failure("WORKFLOW_FEEDBACK_LIMIT")
                    owner.feedback_count += 1
                    break
                owner = owner.parent
            return _ok(None)
        finally:
            admission["ticket"].close(scope.owner)

    def model_decision(self, scope: ManagedScope, reason: str, action: str) -> dict:
        """显式记录领域不调用模型的决定（:670-688）。"""
        from domain_harness.base._utf import utf8_byte_length

        if (
            not self.available()
            or not bounded_text(reason)
            or utf8_byte_length(reason) > 1024
            or action not in ("not-needed", "unavailable")
        ):
            return managed_failure("WORKFLOW_MODEL_DECISION_INVALID")
        admission = self.ledger.reserve(
            scope.owner,
            {"calls": 0, "steps": 1, "work": 1 + EVENT_SCAN_WORK + 2 * self.frame_chain_cost(scope), "events": 1},
            scope.local,
        )
        if not admission["ok"]:
            return managed_failure(admission["code"])
        try:
            frame = self.frames(scope)
            if frame is None:
                return unknown_outcome("WORKFLOW_CURRENTNESS")
            if not admission["ticket"].event(scope.owner):
                return managed_failure("WORKFLOW_EVENT_BUDGET")
            # TS 键序（runtime.ts:681-683）：parentScopeId 在 scopeId 后、seq 前（RV2-W02-5）。
            record = {
                "kind": "model",
                "action": action,
                "decisionId": str(uuid.uuid4()),
                "reason": reason,
                "usage": {"input": None, "output": None, "total": None, "kind": "unavailable"},
                "detail": None,
                "runId": self.run_id,
                "scopeId": scope.id,
            }
            if scope.parent_id is not None:
                record["parentScopeId"] = scope.parent_id
            record["seq"] = self.sequence()
            record["factRevision"] = (frame.locals[-1]["frame"]["epoch"] if frame.locals else frame.root["epoch"])
            record["stage"] = "model-decision"
            if not self.deliver(scope, record):
                return managed_failure("WORKFLOW_EVIDENCE_FAILED")
            return _ok(None) if self.check_frames(scope, frame) else unknown_outcome("WORKFLOW_CURRENTNESS")
        finally:
            admission["ticket"].close(scope.owner)

    # -- 观察交付 -----------------------------------------------------------

    def _scope_record(
        self,
        scope: ManagedScope,
        phase: str,
        reason: str,
        quiescent: bool,
        delivery: str,
        value: dict | None = None,
        candidate_seq: int | None = None,
    ) -> dict:
        # TS 键序（runtime.ts:692-698）：parentScopeId 在 seq 前，outcome 在 delivery 后，
        # candidateSeq 最后（RV2-W02-5）。
        record: dict = {
            "kind": "scope",
            "phase": phase,
            "runId": self.run_id,
            "scopeId": scope.id,
        }
        if scope.parent_id is not None:
            record["parentScopeId"] = scope.parent_id
        self._seq += 1
        record["seq"] = self._seq
        record["factRevision"] = self._last["epoch"] if self._last is not None else 0
        record["stage"] = "root" if scope.parent_id is None else "child"
        record["reason"] = reason
        record["localQuiescent"] = quiescent
        record["delivery"] = delivery
        if value is not None:
            record["outcome"] = redact(value)
        if candidate_seq is not None:
            record["candidateSeq"] = candidate_seq
        return record

    def deliver(self, scope: ManagedScope, record: dict, origin: Any = UNDEFINED) -> bool:
        """观察交付（workflow-managed-runtime.ts:700-725）。"""
        if json_byte_length(record) > 65536:
            scope.diagnostic = True
            evidence = self.control.get("evidence")
            if evidence is not None and evidence.get("required"):
                scope.delivery = "failed"
                self._critical_failed = True
            return False
        self.capture_flow(record, origin)
        # TS `observe !== undefined` / `evidence !== undefined`（:711/:716）：只有缺失豁免，
        # 显式 null 同样进入分支（HYG2；校验已拒 null，正常控制对象不可达，语义按源码对齐）。
        observe = self.control.get("observe", UNDEFINED)
        evidence_opt = self.control.get("evidence", UNDEFINED)
        required_ok = True
        if not is_undefined(observe):
            try:
                if inspect.iscoroutinefunction(observe):
                    raise RuntimeError("WORKFLOW_ASYNC_OBSERVER")
                self.guarded(lambda: observe(record))
            except Exception:
                scope.diagnostic = True
        if not is_undefined(evidence_opt):
            try:
                emit_fn = js_prop(evidence_opt, "emit")
                if inspect.iscoroutinefunction(emit_fn):
                    raise RuntimeError("WORKFLOW_ASYNC_EVIDENCE")
                result = self.guarded(lambda: emit_fn(record))
                if not is_managed_outcome(result) or result["status"] != "COMPLETE":
                    raise RuntimeError("WORKFLOW_EVIDENCE_FAILED")
                if scope.delivery != "failed":
                    scope.delivery = "satisfied"
            except Exception:
                scope.delivery = "failed"
                # TS catch 里直接读 `evidence.required`（:722）：evidence 为 null 时此处抛
                # V8 同文案 TypeError 并向 deliver 调用方传播（Node 实测，HYG2）。
                required = js_prop(evidence_opt, "required")
                required_ok = not required
                if required:
                    self._critical_failed = True
        return required_ok

    def open(self, scope: ManagedScope) -> bool:
        if not scope.ticket.event(scope.owner):
            return False
        delivery = "not-required" if is_undefined(self.control.get("evidence", UNDEFINED)) else "pending"
        return self.deliver(scope, self._scope_record(scope, "open", "WORKFLOW_SCOPE_OPEN", False, delivery))

    def close(
        self,
        scope: ManagedScope,
        value: dict,
        frame: dict | None = None,
        resolution: Any = UNDEFINED,
        chain: ScopeFrames | None = None,
    ) -> dict:
        """先候选交付，再检查当前性，最后不调用用户代码地提交唯一裁定（:734-768）。"""
        result = snapshot_outcome(value)
        seq: int | None = None
        candidate_delivered = False
        delivery = "not-required" if is_undefined(self.control.get("evidence", UNDEFINED)) else "pending"
        if scope.ticket.event(scope.owner):
            candidate = self._scope_record(scope, "candidate", "WORKFLOW_SCOPE_CANDIDATE", True, delivery, result)
            seq = candidate["seq"]
            delivered = self.deliver(scope, candidate)
            candidate_delivered = delivered
            if not delivered and result["status"] == "COMPLETE":
                result = managed_failure("WORKFLOW_EVIDENCE_FAILED")
        elif result["status"] == "COMPLETE":
            result = managed_failure("WORKFLOW_EVENT_BUDGET")
        if result["status"] == "COMPLETE" and self._critical_failed:
            result = managed_failure("WORKFLOW_EVIDENCE_FAILED")
        if result["status"] == "COMPLETE":
            resolution_arg = None if is_undefined(resolution) else resolution
            ok_current = (
                self.check_frames(scope, chain, resolution_arg, scope.final_current)
                if chain is not None
                else (frame is not None and self.check(frame, resolution_arg))
            )
            if not ok_current:
                result = unknown_outcome("WORKFLOW_CURRENTNESS")
        if not scope.ticket.event(scope.owner):
            if not scope.ticket.close(scope.owner):
                return managed_failure("WORKFLOW_DURABLE_ADMISSION")
            if result["status"] == "COMPLETE":
                return managed_failure("WORKFLOW_EVENT_BUDGET")
            return result
        durable_child_or_actor_or_region = (
            any(seen is scope for seen in self._durable_children)
            or any(seen is scope for seen in self._durable_actors)
            or any(seen is scope for seen in self._durable_regions)
        )
        if scope is self._durable_scope and self._finish_durable_root is not None and (
            result["status"] == "COMPLETE"
            or (
                result["status"] in ("REJECT", "FAILED")
                and candidate_delivered
                and frame is not None
                and not self._critical_failed
                and self.available()
                and self.check(frame)
            )
        ):
            try:
                if not self._finish_durable_root(
                    result, lambda: frame is not None and self.check(frame, None if is_undefined(resolution) else resolution)
                ):
                    result = managed_failure("WORKFLOW_DURABLE_ADMISSION")
            except Exception:
                result = managed_failure("WORKFLOW_DURABLE_ADMISSION")
        # 上方已执行完整原生最终证明；持久 Region 仅支持无副作用的已登记能力。
        if durable_child_or_actor_or_region and result["status"] == "COMPLETE":
            # TS :759 `!this.#finishDurableChild?.(...)`：未登记的 finisher 经 `?.()` 得
            # undefined、取反为真 → WORKFLOW_DURABLE_ADMISSION（绝不能虚报 COMPLETE）。
            try:
                finisher = self._finish_durable_child
                outcome = None if finisher is None else finisher(
                    scope.id, result, lambda: chain is not None and self.check_frames(scope, chain, resolution if not is_undefined(resolution) else None)
                )
                if not outcome:
                    result = managed_failure("WORKFLOW_DURABLE_ADMISSION")
            except Exception:
                result = managed_failure("WORKFLOW_DURABLE_ADMISSION")
        reason = (
            "WORKFLOW_OBSERVER_FAILED" if scope.diagnostic
            else ("WORKFLOW_ACCEPTED" if result["status"] == "COMPLETE" else "WORKFLOW_NOT_ACCEPTED")
        )
        if not scope.ticket.close(scope.owner):
            return managed_failure("WORKFLOW_DURABLE_ADMISSION")
        closed = self._scope_record(scope, "closed", reason, True, scope.delivery, result, seq)
        self.capture_flow(closed)
        self._final.append(closed)
        return result

    def suspend_root(self, scope: ManagedScope, prepare: Callable[[Callable[[], bool]], bool], frame: dict) -> bool:
        """真正静默后的安全挂起不调用业务完成验证，也不发布业务 outcome（:771-779）。"""
        if (
            scope is not self._durable_scope
            or not self.available()
            or not self.check(frame)
            or not scope.ticket.event(scope.owner)
        ):
            return False
        delivery = "not-required" if is_undefined(self.control.get("evidence", UNDEFINED)) else "pending"
        candidate = self._scope_record(scope, "candidate", "WORKFLOW_CHECKPOINT", True, delivery)
        if not self.deliver(scope, candidate) or self._critical_failed or not self.check(frame) or not scope.ticket.event(scope.owner):
            return False
        if not prepare(lambda: self.available() and self.check(frame)):
            return False
        if not scope.ticket.close(scope.owner):
            return False
        self._final.append(self._scope_record(scope, "closed", "WORKFLOW_CHECKPOINT", True, scope.delivery, None, candidate["seq"]))
        return True

    # -- 完成验证 -----------------------------------------------------------

    def valid_completion(self, policy: Any) -> bool:
        return valid_managed_completion(policy, self.control["knowledge"]["maxItems"])

    def requirements(self, policy: Any) -> list | None:
        return snapshot_completion_requirements(policy)

    async def complete(
        self,
        scope: ManagedScope,
        value: dict,
        policy: Any,
        requirements: list,
        depth: int,
        local: bool = False,
    ) -> dict:
        """根完成验证（workflow-managed-runtime.ts:790-846）。"""
        value = snapshot_outcome(value)
        if value["status"] != "COMPLETE":
            frame = None
            if scope is self._durable_scope and self.available() and value["status"] in ("REJECT", "FAILED"):
                frame = self.frame()
            return {"result": value, "frame": frame} if frame is not None else {"result": value}
        if not self.available():
            return {"result": unknown_outcome("WORKFLOW_STOPPED")}
        if local and (
            not any(seen is scope for seen in self._durable_children)
            # TS `policy.observe !== undefined`（runtime.ts:799）：显式 null 也算已提供（RV2-W02-3）。
            or not is_undefined(policy.get("observe", UNDEFINED))
            or policy["terminalReads"] != 0
            or len(requirements) != 0
        ):
            return {"result": managed_failure("WORKFLOW_DURABLE_ADMISSION")}
        chain = self.frames(scope) if local else None
        frame = (chain.locals[-1]["frame"] if chain.locals else None) if local else self.frame()
        knowledge = scope.policy.knowledge if local else self.control["knowledge"]
        if frame is None or knowledge is None:
            return {"result": managed_failure("WORKFLOW_CURRENTNESS")}

        def check(resolution: Any = None) -> bool:
            if local:
                return chain is not None and self.check_frames(scope, chain, resolution)
            return self.check(frame, resolution)

        raw: list = []
        # TS `if (policy.observe !== undefined)`（runtime.ts:806）：显式 null 进入观察分支后调用
        # `policy.observe(...)` 抛错，被 catch 归为 WORKFLOW_COMPLETION_OBSERVATION（RV2-W02-3）。
        if not is_undefined(policy.get("observe", UNDEFINED)):
            terminal = self.terminal(scope, frame)
            try:
                observed = policy["observe"](value["value"], terminal["context"])
                if inspect.isawaitable(observed):
                    observed = await observed
                unjoined = await terminal["close"]()
                if unjoined or not is_managed_outcome(observed) or observed["status"] != "COMPLETE":
                    return {"result": managed_failure("WORKFLOW_COMPLETION_OBSERVATION")}
                raw = observed["value"]
            except Exception:
                await terminal["close"]()
                return {"result": managed_failure("WORKFLOW_COMPLETION_OBSERVATION")}
        max_items = knowledge["maxItems"]
        if (
            not check()
            or not isinstance(raw, list)
            or len(raw) > max_items
            or any(
                not isinstance(o, dict)
                or not bounded_text(o.get("key"))
                or not isinstance(o.get("source"), dict)
                or not bounded_text(o["source"].get("id"))
                or not bounded_text(o["source"].get("scope"))
                or not bounded_text(o["source"].get("revision"))
                for o in raw
            )
        ):
            return {"result": managed_failure("WORKFLOW_CURRENTNESS")}
        try:
            resolution = self.guarded(
                lambda: resolve_evidence(requirements, raw, frame["context"], knowledge, max_items)
            )
        except Exception:
            return {"result": managed_failure("WORKFLOW_COMPLETION_KNOWLEDGE")}
        if not resolution.get("complete") or any(i["status"] != "resolved" for i in resolution["items"]) or not check(resolution):
            return {"result": managed_failure("WORKFLOW_COMPLETION_KNOWLEDGE")}
        remaining = self.ledger.remaining()
        view = {
            "runId": self.run_id,
            "scopeId": scope.id,
            "goal": policy["goal"],
            "stage": "completion",
            "factRevision": frame["epoch"],
            "knowledge": resolution,
            "capabilities": [],
            "constraints": [],
            "progress": self.progress(scope.id),
            "feedbackRevision": 0,
            # TS 键序（runtime.ts:832-834）：clock.remaining() 展开在 localWork 之前（RV2-W02-5）。
            "remaining": {
                "calls": remaining["calls"],
                "steps": remaining["steps"],
                "maxDescendantDepth": depth,
                "work": remaining["work"],
                "events": remaining["events"],
                **self.clock.remaining(),
                "localWork": self.local_remaining(scope),
            },
        }
        try:
            validated = self.guarded(lambda: policy["validate"](value["value"], view))
            if not is_managed_outcome(validated):
                return {"result": managed_failure("WORKFLOW_COMPLETION_INVALID")}
            if validated["status"] != "COMPLETE":
                return {"result": snapshot_outcome(validated)}
            if not check(resolution):
                return {"result": unknown_outcome("WORKFLOW_CURRENTNESS")}
        except Exception:
            return {"result": managed_failure("WORKFLOW_COMPLETION_INVALID")}
        return {"result": value, "frame": frame, "resolution": resolution, "chain": chain} if chain is not None else {
            "result": value, "frame": frame, "resolution": resolution,
        }

    # -- 终止观察窗口 -------------------------------------------------------

    def terminal(self, scope: ManagedScope, frame: dict | None = None, chain: ScopeFrames | None = None, actual_observation: bool = False) -> dict:
        """终止观察窗口（workflow-managed-runtime.ts:848-891）。"""
        controller = SessionAbortController()
        pending: set[Any] = set()
        state = {"open": True, "invalid": False}
        clock_reason = self.clock.reason
        remaining_ms = self._limits["maxSettlementMs"] if clock_reason is None else self.clock.begin_settlement()
        started = now_ms()

        def left() -> float:
            base = max(0.0, remaining_ms - (now_ms() - started))
            if self.clock.reason is None:
                return base
            return min(base, float(self.clock.settlement_remaining()))

        timeout_handle = None
        loop = None
        try:
            import asyncio

            loop = asyncio.get_running_loop()
            timeout_handle = loop.call_later(max(1, math.ceil(remaining_ms)) / 1000.0, lambda: controller.abort('settlement-timeout'))
        except RuntimeError:
            timeout_handle = None

        async def read(action: Callable[[Any], Any]) -> dict:
            if (
                not state["open"]
                or self._callback
                or controller.signal.aborted
                or left() <= 0
                or not scope.ticket.terminal_read(scope.owner)
            ):
                state["invalid"] = True
                return managed_failure("WORKFLOW_TERMINAL_READ_DENIED")
            release_future: Any = None
            try:
                import asyncio

                release_future = asyncio.get_running_loop().create_future()
            except RuntimeError:
                release_future = None
            if release_future is not None:
                pending.add(release_future)
            try:
                raw_value = action(controller.signal)
                if inspect.isawaitable(raw_value):
                    raw_value = await raw_value
                value = snapshot_outcome(raw_value)
                current = self.check_frames(scope, chain) if chain is not None else (frame is not None and self.check(frame))
                if not is_managed_outcome(raw_value) or (not actual_observation and not current) or controller.signal.aborted or left() <= 0:
                    state["invalid"] = True
                    return managed_failure("WORKFLOW_TERMINAL_READ_STALE")
                return value
            except Exception:
                state["invalid"] = True
                return managed_failure("WORKFLOW_TERMINAL_READ_FAILED")
            finally:
                if release_future is not None:
                    pending.discard(release_future)
                    release_future.set_result(None)

        async def close() -> bool:
            state["open"] = False
            work = list(pending)
            for item in work:
                await item
            if timeout_handle is not None:
                timeout_handle.cancel()
            expired = controller.signal.aborted or left() <= 0
            controller.abort('terminal-closed')
            return len(work) > 0 or state["invalid"] or expired

        return {"context": {"signal": controller.signal, "read": read}, "close": close}

    # -- 执行流 -------------------------------------------------------------

    def execution_flow(self) -> dict:
        # TS `this.control.executionFlow === undefined ? 'disabled' : …`（:304）：只有缺失豁免，
        # 显式 null（快照后为 {} 键）属 incomplete（HYG2）。
        enabled = not is_undefined(self.control.get("executionFlow", UNDEFINED))
        if not enabled:
            status = "disabled"
        elif self._flow_terminal and not self._flow_dropped:
            status = "complete"
        else:
            status = "incomplete"
        records = sorted(self._flow or [], key=lambda r: r["seq"])
        return {"status": status, "records": records}

    def capture_flow(self, record: dict, origin: Any = UNDEFINED) -> None:
        """按 kind 提炼元数据，不含原始业务值（workflow-managed-runtime.ts:307-344）。"""
        limit = None if self.control.get("executionFlow") is None else self.control["executionFlow"]["maxRecords"]
        if limit is None or self._flow_dropped or record["seq"] in self._flow_seen:
            return
        if len(self._flow or []) >= limit:
            self._flow_dropped = True
            return
        try:
            base = {
                "runId": record["runId"],
                "scopeId": record["scopeId"],
                "seq": record["seq"],
                "factRevision": record["factRevision"],
            }
            if record.get("parentScopeId") is not None:
                base["parentScopeId"] = record["parentScopeId"]
            if record.get("planRevision") is not None:
                base["planRevision"] = record["planRevision"]
            kind = record["kind"]
            phase: str
            metadata: Any
            if kind == "scope":
                phase = record["phase"]
                outcome = record.get("outcome")
                metadata = {
                    "status": outcome["status"] if outcome is not None else None,
                    "outcomeCode": (outcome["reason"]["code"] if outcome is not None and outcome["status"] != "COMPLETE" else None),
                    "delivery": record["delivery"],
                    "reason": record.get("reason") is not None and record.get("reason") or None,
                    "candidateSeq": record.get("candidateSeq"),
                }
            elif kind == "node":
                phase = record["phase"]
                outcome = record.get("outcome")
                metadata = {
                    "definitionId": record["occurrence"]["definitionId"],
                    "instanceId": record["occurrence"]["instanceId"],
                    "attempt": record["occurrence"].get("attempt") if record["occurrence"].get("attempt") is not None else None,
                    "entered": record["entered"],
                    "acceptance": record["acceptance"],
                    "effect": record["effect"],
                    "post": record["post"],
                    "status": outcome["status"] if outcome is not None else None,
                    "outcomeCode": (outcome["reason"]["code"] if outcome is not None and outcome["status"] != "COMPLETE" else None),
                    "reason": record.get("reason") is not None and record.get("reason") or None,
                    "candidateSeq": record.get("candidateSeq"),
                    "receiptId": record.get("receiptId"),
                    "sources": [
                        {"key": s["key"], "id": s["id"], "scope": s["scope"], "revision": s["revision"], "status": s["status"]}
                        for s in record["sources"]
                    ],
                }
            elif kind == "region":
                phase = "candidate" if record["action"] == "edit" else record["action"]
                metadata = {
                    "regionId": record["regionId"],
                    "beforeRevision": record["beforeRevision"],
                    "afterRevision": record["afterRevision"],
                    "reason": record["reason"],
                }
                if not is_undefined(origin):
                    metadata["origin"] = origin
            elif kind == "model":
                if "requestId" in record:
                    phase = record["action"]
                    # TS 键序（runtime.ts:320）：result 展开在 protocol 后、usage 前（RV2-W02-5）。
                    metadata = {
                        "requestId": record["requestId"],
                        "attempt": record["attempt"],
                        "profileId": record["profileId"],
                        "model": record["model"],
                        "protocol": record["protocol"],
                    }
                    if record["action"] == "result":
                        metadata["result"] = record["detail"]
                    metadata["usage"] = dict(record["usage"])
                    metadata["reason"] = record.get("reason") is not None and record.get("reason") or None
                else:
                    phase = record["action"]
                    metadata = {
                        "decisionId": record["decisionId"],
                        "usage": dict(record["usage"]),
                        "reason": record.get("reason") is not None and record.get("reason") or None,
                    }
            elif kind == "actor":
                phase = "actual"
                metadata = {"definitionId": record["definitionId"]}
            else:  # evidence
                phase = "failed"
                metadata = {"required": record["required"]}
            if kind == "model" and "requestId" in record:
                key = f"model:{record['scopeId']}:{record['requestId']}:{record['attempt']}"
                if record["action"] != "result":
                    self._flow_started[key] = now_ms()
                else:
                    start = self._flow_started.pop(key, None)
                    if start is not None:
                        metadata["elapsedMs"] = max(0, now_ms() - start)
            if kind in ("scope", "node"):
                if kind == "scope":
                    key = f"scope:{record['scopeId']}"
                else:
                    key = f"node:{record['scopeId']}:{record['occurrence']['instanceId']}:{record['occurrence'].get('attempt')}"
                if record["phase"] in ("open", "enter"):
                    self._flow_started[key] = now_ms()
                if record["phase"] in ("closed", "disposition"):
                    start = self._flow_started.pop(key, None)
                    if start is not None:
                        metadata["elapsedMs"] = max(0, now_ms() - start)
            self._flow_seen.add(record["seq"])
            entry = dict(base)
            entry["kind"] = kind
            entry["phase"] = phase
            entry["metadata"] = metadata
            if self._flow is None:
                self._flow = []
            self._flow.append(entry)
            if kind == "scope" and record["phase"] == "closed" and record.get("parentScopeId") is None and "outcome" in record:
                self._flow_terminal = True
        except Exception:
            self._flow_dropped = True

    def has_flow_decision(self, scope: ManagedScope, seq: int, fact_revision: int) -> bool:
        if self._flow is None:
            return False
        return any(
            r["kind"] == "decision" and r["phase"] == "selected" and r["seq"] == seq
            and r["scopeId"] == scope.id and r["factRevision"] == fact_revision
            for r in self._flow
        )

    def capture_decision(self, scope: ManagedScope, decision_input: dict) -> dict:
        """记录应用明确选择的规则、版本及适用依据（:348-364）。"""
        limit = None if self.control.get("executionFlow") is None else self.control["executionFlow"]["maxRecords"]
        if limit is None or self._flow_dropped:
            return _ok(None)
        if len(self._flow or []) >= limit:
            self._flow_dropped = True
            return _ok(None)
        try:
            rule = decision_input["rule"]
            version = decision_input["version"]
            applicability = decision_input["applicability"]
            selected = decision_input["selected"]
            reason = decision_input["reason"]
            optional = {
                k: decision_input[k]
                for k in (
                    "domain", "package", "strategy", "verification", "feedback", "domainVersion", "packageVersion",
                    "strategyVersion", "workflowRef", "factsRef", "resultRef", "guardRef", "validityRef",
                    "occurrenceRef", "requestRef", "decisionRef", "outcomeStatus", "hostCostRef",
                )
                # TS `.filter(x => x !== undefined)`（runtime.ts:355）：显式 null 保留并随后因
                # 非字符串被丢弃；缺失（undefined）被过滤（RV2-W02-3）。
                # TS metadata 的键序把 verification 放在 strategy 与 feedback 之间
                # （runtime.ts:362 的展开顺序，RV2-W02-5）。
                if not is_undefined(decision_input.get(k, UNDEFINED))
            }
            verification = decision_input.get("verification", UNDEFINED)
            phase_in = decision_input.get("phase", UNDEFINED)
            plan_revision = decision_input.get("planRevision", UNDEFINED)
            texts = [rule, version, applicability, selected, reason, *optional.values()]
            if not all(bounded_text(t) for t in texts):
                self._flow_dropped = True
                return _ok(None)
            if not is_undefined(verification) and verification not in ("authority-readback", "app-assertion", "model-assessment", "unknown"):
                self._flow_dropped = True
                return _ok(None)
            if not is_undefined(phase_in) and phase_in not in ("selected", "tool-proposed", "tool-actual", "verification", "feedback"):
                self._flow_dropped = True
                return _ok(None)
            fact_revision = None
            if scope.bound is not None and scope.bound.locals:
                fact_revision = scope.bound.locals[-1]["frame"]["epoch"]
            elif scope.policy is not None and scope.policy.last is not None:
                fact_revision = scope.policy.last["epoch"]
            elif scope.bound is not None:
                fact_revision = scope.bound.root["epoch"]
            elif self._last is not None:
                fact_revision = self._last["epoch"]
            if fact_revision is None or (
                # TS `planRevision !== undefined && (!isSafeInteger || < 0)`（runtime.ts:359）：
                # 显式 null 也判非法丢弃（RV2-W02-3）。
                not is_undefined(plan_revision) and not (is_safe_integer(plan_revision) and plan_revision >= 0)
            ):
                self._flow_dropped = True
                return _ok(None)
            seq = self.sequence()
            metadata = {
                "rule": rule, "version": version, "applicability": applicability,
                "selected": selected, "reason": reason, **optional,
            }
            # TS 键序（runtime.ts:363）：parentScopeId 在 seq 前、planRevision 在 kind 前（RV2-W02-5）。
            record = {
                "runId": self.run_id,
                "scopeId": scope.id,
            }
            if scope.parent_id is not None:
                record["parentScopeId"] = scope.parent_id
            record["seq"] = seq
            record["factRevision"] = fact_revision
            if not is_undefined(plan_revision):
                record["planRevision"] = plan_revision
            record["kind"] = "decision"
            record["phase"] = phase_in if (phase_in is not None and not is_undefined(phase_in)) else "selected"
            record["metadata"] = metadata
            if self._flow is None:
                self._flow = []
            self._flow.append(record)
            return _ok(seq)
        except Exception:
            self._flow_dropped = True
            return _ok(None)

    def capture_region_structure(
        self,
        scope: ManagedScope,
        region_id: str,
        phase: str,
        revision: int,
        fact_revision: int,
        project: Callable[[], Any],
    ) -> None:
        limit = None if self.control.get("executionFlow") is None else self.control["executionFlow"]["maxRecords"]
        if limit is None or self._flow_dropped:
            return
        if len(self._flow or []) >= limit:
            self._flow_dropped = True
            return
        try:
            metadata = {"regionId": region_id, "structure": project()}
            # TS 键序（runtime.ts:370）：parentScopeId 在 seq 前、planRevision 在 kind 前（RV2-W02-5）。
            record = {
                "runId": self.run_id,
                "scopeId": scope.id,
            }
            if scope.parent_id is not None:
                record["parentScopeId"] = scope.parent_id
            record["seq"] = self.sequence()
            record["factRevision"] = fact_revision
            record["planRevision"] = revision
            record["kind"] = "region"
            record["phase"] = phase
            record["metadata"] = metadata
            if self._flow is None:
                self._flow = []
            self._flow.append(record)
        except Exception:
            self._flow_dropped = True

    def dispositions(self) -> list[dict]:
        return list(self._final)
