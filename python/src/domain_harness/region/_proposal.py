"""提案的有限 JSON 复制与解析（TS ``workflow-region-proposal.ts`` 的逐行移植）。

全部拒绝都是抛 ``WORKFLOW_REGION_PROPOSAL_INVALID``（同步异常，由区域边界收敛）。
字节计费复用 session/base 的 JS 序列化口径（CTRL-OBS-9）：``JSON.stringify`` 文本经
``base._utf.json_quote`` 与 ``session._runtime.json_stringify``，不得用 ``json.dumps``。
"""
from __future__ import annotations

from typing import Any

from domain_harness.base._numbers import is_finite, is_safe_integer
from domain_harness.base._sentinel import UNDEFINED, is_hole, is_undefined
from domain_harness.base._utf import json_quote, utf16_length
from domain_harness.base._utf import utf8_byte_length as byte_length
from domain_harness.decision._semantic import opaque_id
from domain_harness.session._runtime import json_stringify

from domain_harness.region._common import _Frozen, freeze, is_plain_object, js_trim

PROPOSAL_INVALID = "WORKFLOW_REGION_PROPOSAL_INVALID"


def _reject() -> None:
    raise _ProposalError(PROPOSAL_INVALID)


class _ProposalError(Exception):
    """TS ``throw Error('WORKFLOW_REGION_PROPOSAL_INVALID')``。"""


def _object(v: Any) -> Any:
    """``workflow-region-proposal.ts:8-11``。"""
    if v is None or not isinstance(v, dict) or isinstance(v, (list, tuple)):
        _reject()
    return v


def _has_own(v: Any, key: str) -> bool:
    return key in v


def _fields(v: Any, required: Any, optional: Any = ()) -> None:
    """``workflow-region-proposal.ts:12-14``：必需键齐全且不得出现集合之外的键。"""
    if any(not _has_own(v, k) for k in required) \
            or any(k not in required and k not in optional for k in v):
        _reject()


def _id(v: Any) -> str:
    """``workflow-region-proposal.ts:15``。"""
    return v if opaque_id(v) else _reject()


def _slot_name(v: Any) -> str:
    """``workflow-region-proposal.ts:16-19``。"""
    if (
        isinstance(v, str)
        and utf16_length(js_trim(v)) > 0
        and byte_length(v) <= 128
        and "/" not in v
        and v not in ("__proto__", "constructor", "prototype")
    ):
        return v
    return _reject()


def _number(v: Any) -> int:
    """``workflow-region-proposal.ts:20``：非负安全整数。"""
    return v if is_safe_integer(v) and v >= 0 else _reject()


def _list(v: Any) -> Any:
    """``workflow-region-proposal.ts:21``（冻结数组在 Python 是 ``tuple``）。"""
    if not isinstance(v, (list, tuple)):
        _reject()
    return v


def candidate(value: Any, limits: Any) -> Any:
    """``workflow-region-proposal.ts:24-65``：有界深拷贝为冻结 JSON；绝不序列化领域原生值。

    输出对象是「无原型字典语义」的 ``_Frozen``（不得带 ``__proto__`` 之类键）；循环检测按
    当前祖先链（进入加、离开删，兄弟位置复用同一对象允许）。
    """
    items = 0
    bytes_total = 0
    seen: set[int] = set()

    def debit(n: int) -> None:
        nonlocal bytes_total
        bytes_total += n
        if bytes_total > limits["maxCandidateBytes"]:
            _reject()

    def copy_node(v: Any, depth: int) -> Any:
        nonlocal items
        items += 1
        if items > limits["maxJsonItems"] or depth > limits["maxJsonDepth"]:
            _reject()
        if v is None or v is True or v is False:
            debit(4 if v is not False else 5)
            return v
        if isinstance(v, (int, float)) and not isinstance(v, bool) and is_finite(v):
            debit(len(json_stringify(v).encode("utf-8")))
            return v
        if isinstance(v, str):
            if utf16_length(v) > limits["maxCandidateBytes"]:
                _reject()
            debit(len(json_quote(v).encode("utf-8")))
            return v
        if not isinstance(v, (dict, list)) or v is None or id(v) in seen:
            _reject()
        seen.add(id(v))
        try:
            if isinstance(v, list):
                if len(v) > limits["maxJsonItems"] - items:
                    _reject()
                debit(2 + max(0, len(v) - 1))
                out: list[Any] = []
                for element in v:
                    if is_hole(element) or element is UNDEFINED or is_undefined(element):
                        _reject()
                    out.append(copy_node(element, depth + 1))
                return freeze(out)
            if not is_plain_object(v):
                _reject()
            out_obj: dict[str, Any] = {}
            debit(2)
            count = 0
            for key in v:
                if not isinstance(key, str) or not _has_own(v, key) \
                        or key in ("__proto__", "constructor", "prototype") \
                        or utf16_length(key) > limits["maxCandidateBytes"]:
                    _reject()
                element = v[key]
                if is_hole(element) or element is UNDEFINED or is_undefined(element):
                    _reject()
                debit(len(json_quote(key).encode("utf-8")) + 1 + (1 if count > 0 else 0))
                count += 1
                out_obj[key] = copy_node(element, depth + 1)
            return freeze(out_obj)
        finally:
            seen.discard(id(v))

    return copy_node(value, 0)


def _binding(v: Any) -> Any:
    """``workflow-region-proposal.ts:67-73``。"""
    o = _object(v)
    kind = o.get("kind")
    if kind == "literal":
        _fields(o, ("kind", "value"))
        return freeze({"kind": "literal", "value": o["value"]})
    if kind == "context":
        _fields(o, ("kind", "slot"))
        return freeze({"kind": "context", "slot": _slot_name(o["slot"])})
    if kind == "result":
        _fields(o, ("kind", "node", "slot"))
        return freeze({"kind": "result", "node": _id(o["node"]), "slot": _slot_name(o["slot"])})
    return _reject()


def node_proposal(v: Any, limits: Any) -> Any:
    """``workflow-region-proposal.ts:74-83``；input 键名逐个过 ``slotName``（:78）。"""
    o = _object(v)
    _fields(o, ("alias", "capability", "input"), ("initial",))
    input_obj = _object(o["input"])
    entries = list(input_obj.items())
    if len(entries) > limits["maxBindings"]:
        _reject()
    input_frozen = freeze({_slot_name(key): _binding(value) for key, value in entries})
    initial_raw = o.get("initial", UNDEFINED)
    if is_undefined(initial_raw):
        initial = None
    else:
        initial = freeze([node_proposal(x, limits) for x in _list(initial_raw)])
    if initial is not None and len(initial) > limits["maxNodes"]:
        _reject()
    out: dict[str, Any] = {
        "alias": _id(o["alias"]), "capability": _id(o["capability"]), "input": input_frozen,
    }
    if initial is not None:
        out["initial"] = initial
    return freeze(out)


def _edit(v: Any, limits: Any) -> Any:
    """``workflow-region-proposal.ts:84-95``。"""
    o = _object(v)
    kind = o.get("kind")

    def before() -> dict[str, Any]:
        raw = o.get("before", UNDEFINED)
        return {} if is_undefined(raw) else {"before": _id(raw)}

    if kind == "insert":
        _fields(o, ("kind", "gap", "node"), ("before",))
        return {**{"kind": "insert", "gap": _id(o["gap"])}, **before(), "node": node_proposal(o["node"], limits)}
    if kind == "reuse":
        _fields(o, ("kind", "gap", "template", "alias"), ("before",))
        return {
            "kind": "reuse", "gap": _id(o["gap"]), "template": _id(o["template"]),
            "alias": _id(o["alias"]), **before(),
        }
    if kind in ("skip", "remove"):
        _fields(o, ("kind", "node"))
        return {"kind": kind, "node": _id(o["node"])}
    if kind == "move":
        _fields(o, ("kind", "node"), ("before",))
        return {**{"kind": "move", "node": _id(o["node"])}, **before()}
    if kind == "rebind":
        _fields(o, ("kind", "node", "input", "to"))
        return {"kind": "rebind", "node": _id(o["node"]), "input": _slot_name(o["input"]), "to": _binding(o["to"])}
    return _reject()


def proposal(v: Any, limits: Any) -> Any:
    """``workflow-region-proposal.ts:96-104``。"""
    o = _object(candidate(v, limits))
    _fields(o, ("runId", "regionId", "planRevision", "factRevision", "edits", "action"))
    action = o.get("action")
    if action not in ("continue", "finish", "clarify", "stop"):
        _reject()
    edits_raw = _list(o["edits"])
    if len(edits_raw) > limits["maxEdits"]:
        _reject()
    out = _Frozen({
        "runId": _id(o["runId"]), "regionId": _id(o["regionId"]),
        "planRevision": _number(o["planRevision"]), "factRevision": _number(o["factRevision"]),
        "action": action,
        "edits": tuple(freeze(_edit(e, limits)) for e in edits_raw),
    })
    return out
