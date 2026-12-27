"""澄清移植（逐行对齐 TS ``packages/domain-harness/src/standard-clarification.ts`` @ ``7775242a``）。

``build_clarification`` / ``map_clarification_response`` 为非根导出的内部函数；
``ClarificationElement`` 为 API.tsv 根导出。构造函数经模块私有工厂令牌签发
（L2 §1「禁止直接构造的受信对象只经工厂签发」），外部直接构造抛
``Error('INTERACTION_INVALID_PROMPT')``；``_clarification_data`` 是 TS ``clarificationData``
符号静态读取器的 Python 等价（模块私有访问函数，``InteractionElement`` 经类属性
``_read_binding`` 在调用点解析读取，不调用外部对象提供的同名方法）。
"""
import asyncio
import inspect
from types import MappingProxyType
from typing import Any, Generic, Literal, NotRequired, TypedDict, TypeAlias, TypeVar

from domain_harness.base._sentinel import is_hole, is_undefined
from domain_harness.decision import dense
from domain_harness.decision._protocol import (
    InteractionAction,
    InteractionField,
    InteractionPrefill,
    InteractionValue,
)
from domain_harness.interaction._protocol import (
    InteractionError,
    JS_TRIM_CHARS,
    _JS_TRIM_SET,
    MAX_SAFE_INTEGER,
    PREVIEW_INTENT_ID,
    _js_json_text,
    _str,
    make_prompt,
    read_response,
    response_data,
)

_E = TypeVar("_E", bound=str)
_V = TypeVar("_V")

_APPLICATION_CONDITIONS = ("yes", "no", "unknown", "conflict")
_CONFIRMATIONS = ("accepted", "user")


# ---------------------------------------------------------------- 类型（API.tsv I02 声明）

class ClarificationField(TypedDict, Generic[_E, _V]):
    """领域字段与证据键的显式映射（``standard-clarification.ts:17``）。"""

    field: InteractionField
    evidenceKey: _E
    applicable: Literal["yes", "no", "unknown", "conflict"]
    confirmation: Literal["accepted", "user"]
    projectPrefill: NotRequired[Any]  # (observation) => Prefill | undefined
    candidates: NotRequired["ClarificationCandidates"]


class ClarificationCandidates(TypedDict):
    """候选组绑定具体选择字段（``standard-clarification.ts:23``）。"""

    current: dict[str, str]
    result: Any  # domain_harness.decision.CandidatePreparation


class ClarificationBinding(TypedDict):
    """发布表单字段与证据键的绑定（``standard-clarification.ts:28``）。"""

    fieldId: str
    key: str


class RawClarificationPreparation(TypedDict, Generic[_E]):
    """内部纯准备结果（``standard-clarification.ts:26-28`` 判别联合收敛为单一 TypedDict）。"""

    status: Literal["failed", "ready", "unresolved", "blocked", "conflict", "prompt"]
    reason: NotRequired[
        Literal[
            "LIMIT", "INVALID_MAPPING", "EVIDENCE_FAILED", "DECISION_FAILED",
            "CANDIDATE_FAILED", "STALE_CANDIDATES", "INVALID_PROMPT", "PREFILL_FAILED",
            "DECISION", "FIELD_APPLICABILITY", "EVIDENCE_NOT_APPLICABLE", "NO_FIELDS", "NO_SUBMISSION",
        ]
    ]
    prompt: NotRequired[dict[str, Any]]
    bindings: NotRequired[list[ClarificationBinding]]


class ClarificationValue(TypedDict, Generic[_E]):
    """显式用户表达（``standard-clarification.ts:35``）。"""

    key: _E
    origin: Literal["user"]
    value: InteractionValue


class ClarificationResponse(TypedDict, Generic[_E]):
    """显式用户响应的映射结果（``standard-clarification.ts:33`` 判别联合收敛）。"""

    status: Literal["failed", "other", "values"]
    reason: NotRequired[Literal["INVALID_RESPONSE"]]
    action: NotRequired[InteractionAction]
    values: NotRequired[list[ClarificationValue[_E]]]


class ClarificationPreparation(TypedDict, Generic[_E]):
    """当前证据及决策对应的澄清准备（``standard-clarification.ts:135`` 判别联合收敛）。"""

    status: Literal["failed", "ready", "unresolved", "blocked", "conflict", "prompt"]
    reason: NotRequired[str]
    clarification: NotRequired["ClarificationElement"]


__all_clarification_types: list[str] = []


# ---------------------------------------------------------------- 内部帮助（SC:37-44）

def _failure(reason: str) -> Any:
    """TS ``failure``：``Object.freeze({status: 'failed', reason})``（``standard-clarification.ts:38``）。"""
    return MappingProxyType({"status": "failed", "reason": reason})


def _frozen(mapping: dict[str, Any]) -> Any:
    """TS ``Object.freeze``（对象）的 Python 等价表达。"""
    return MappingProxyType(mapping)


def _frozen_list(items: list[Any]) -> Any:
    """TS ``Object.freeze``（数组）的 Python 等价表达。"""
    return tuple(items)


def _is_choice(field: Any) -> bool:
    """TS ``choice``：``kind === 'choice' || kind === 'multi-choice'``（``standard-clarification.ts:39``）。"""
    return field["kind"] in ("choice", "multi-choice")


def _current_choice(field: Any, value: Any) -> bool:
    """TS ``currentChoice``（``standard-clarification.ts:40-44``）：预填值必须是当前候选。"""

    def has(option_id: Any) -> bool:
        return isinstance(option_id, str) and any(option["id"] == option_id for option in field["options"])

    if field["kind"] == "choice":
        return has(value)
    if not isinstance(value, list) or len(value) > 256 or not dense(value):
        return False
    if field.get("required") is True and len(value) == 0:
        return False
    if len(set(value)) != len(value):
        return False
    return all(has(item) for item in value)


def _present(value: Any) -> bool:
    """TS ``!== undefined``：键存在且值非 undefined（缺失与 undefined 等价）。"""
    return value is not None and not is_undefined(value)


def _find_known(observations: Any, origin: Any = None) -> Any:
    """``evidence.find(o => o.state === 'known' && (origin === undefined || o.origin === origin))``。"""
    for observation in observations:
        if is_hole(observation):
            continue
        if observation.get("state") == "known" and (origin is None or observation.get("origin") == origin):
            return observation
    return None


# ---------------------------------------------------------------- build_clarification（SC:46-109）

def build_clarification(evidence: Any, selection: Any, template: Any, fields: Any) -> Any:
    """TS ``buildClarification``：根据本轮真实证据组织当前必要决策的原生语义表单。

    不执行领域规则或业务；返回冻结的内部纯准备结果（可选键缺失不带键）。
    """
    if not evidence.get("complete"):
        return _failure("EVIDENCE_FAILED")
    if not selection.get("complete"):
        return _failure("DECISION_FAILED")
    if selection.get("status") == "ready":
        return _frozen({"status": "ready"})
    selection_status = selection.get("status")
    if selection_status != "next":
        return _frozen({"status": selection_status, "reason": "DECISION"})
    if len(fields) > 256 or len(evidence["items"]) > 4096 or len(selection["rows"]) > 4096:
        return _failure("LIMIT")
    if (
        not dense(fields)
        or not dense(evidence["items"])
        or not dense(selection["rows"])
        or template["decisionKey"] != selection["key"]
        or not any(
            row["key"] == selection["key"] and row["disposition"] == "eligible" for row in selection["rows"]
        )
    ):
        return _failure("INVALID_MAPPING")
    try:
        items = {item["key"]: item for item in evidence["items"]}
    except TypeError:
        return _failure("INVALID_MAPPING")
    if len(items) != len(evidence["items"]):
        return _failure("INVALID_MAPPING")
    ids: set[str] = set()
    keys: set[str] = set()
    active: list[Any] = []
    bindings: list[dict[str, str]] = []
    for binding in fields:
        field = binding["field"]
        key = binding["evidenceKey"]
        item = items.get(key)
        if (
            not isinstance(key, str)
            or item is None
            or field["id"] in ids
            or key in keys
            or "prefill" in field
            or binding.get("applicable") not in _APPLICATION_CONDITIONS
            or binding.get("confirmation") not in _CONFIRMATIONS
        ):
            return _failure("INVALID_MAPPING")
        ids.add(field["id"])
        keys.add(key)
        if binding["applicable"] == "no":
            continue
        if binding["applicable"] != "yes":
            status = "conflict" if binding["applicable"] == "conflict" else "unresolved"
            return _frozen({"status": status, "reason": "FIELD_APPLICABILITY"})
        if item["status"] == "not-applicable":
            return _frozen({"status": "unresolved", "reason": "EVIDENCE_NOT_APPLICABLE"})
        if _is_choice(field):
            candidates = binding.get("candidates")
            if not _present(candidates) or len(field["options"]) != 0 or _present(field.get("comparison")):
                return _failure("INVALID_MAPPING")
            current = candidates["current"]
            result = candidates["result"]
            if result["status"] == "failed":
                return _failure("CANDIDATE_FAILED")
            if result["scope"] != current["scope"] or result["revision"] != current["revision"]:
                return _failure("STALE_CANDIDATES")
            field = {
                **field,
                "options": result["options"],
                "comparison": result["comparison"],
                "completeness": "complete" if result["complete"] else "incomplete",
            }
        elif _present(binding.get("candidates")):
            return _failure("INVALID_MAPPING")
        resolved = item["status"] == "resolved" and (
            binding["confirmation"] == "accepted"
            or any(o.get("origin") == "user" and o.get("state") == "known" for o in item["evidence"])
        )
        if resolved and not _is_choice(field):
            continue
        prefill = None
        observation = None
        if item["status"] == "resolved":
            user_observation = _find_known(item["evidence"], "user") if binding["confirmation"] == "user" else None
            observation = user_observation if user_observation is not None else _find_known(item["evidence"])
        elif (
            item["status"] == "unknown"
            and item.get("reason") == "NO_ACCEPTED_ORIGIN"
            and len(item["proposals"]) == 1
        ):
            observation = item["proposals"][0]
        if observation is not None and observation.get("state") == "known" and _present(binding.get("projectPrefill")):
            project_prefill = binding["projectPrefill"]
            if inspect.iscoroutinefunction(project_prefill):
                return _failure("PREFILL_FAILED")
            try:
                projected = project_prefill(observation)
                if inspect.isawaitable(projected):
                    _observe_rejection_only(projected)
                    return _failure("PREFILL_FAILED")
                if projected is not None and not is_undefined(projected):
                    source = projected.get("source")
                    # TS ``!projected.source.trim()``（standard-clarification.ts:90）：ECMAScript 空白集合。
                    if not isinstance(source, str) or len(source.strip(_JS_TRIM_SET)) == 0:
                        return _failure("PREFILL_FAILED")
                    projected_value = projected.get("value")
                    if not _is_choice(field) or _current_choice(field, projected_value):
                        prefill = {"value": projected_value, "source": observation["origin"] + ":" + source}
            except Exception:
                return _failure("PREFILL_FAILED")
        if resolved and _is_choice(field) and prefill is not None:
            continue
        if (
            field.get("required") is True
            and _is_choice(field)
            and len(field["options"]) == 0
            and len(template["actions"]) == 1
            and template["actions"][0] == "submit"
        ):
            return _frozen({"status": "unresolved", "reason": "NO_SUBMISSION"})
        active.append(field if prefill is None else {**field, "prefill": prefill})
        bindings.append({"fieldId": field["id"], "key": key})
    if len(active) == 0:
        return _frozen({"status": "unresolved", "reason": "NO_FIELDS"})
    try:
        validated = make_prompt({**template, "fields": active}, PREVIEW_INTENT_ID, MAX_SAFE_INTEGER)
    except Exception:
        return _failure("INVALID_PROMPT")
    prompt = {"decisionKey": validated["decisionKey"], "title": validated["title"]}
    if "description" in validated:
        prompt["description"] = validated["description"]
    prompt["fields"] = validated["fields"]
    prompt["actions"] = validated["actions"]
    return _frozen({"status": "prompt", "prompt": _frozen(prompt), "bindings": _frozen_list(bindings)})


def _observe_rejection_only(value: Any) -> None:
    """TS ``void Promise.prototype.then.call(projected, undefined, () => undefined)``。

    只观察拒绝，不等待或使用结果。无运行事件循环时同步关闭协程（无候选路径依赖此分支）。
    """
    if not inspect.isawaitable(value):
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop is None:
        if inspect.iscoroutine(value):
            value.close()
        return

    def _swallow(done: Any) -> None:
        if not done.cancelled():
            done.exception()

    future = value if asyncio.isfuture(value) else loop.create_task(value)
    future.add_done_callback(_swallow)


# ---------------------------------------------------------------- map_clarification_response（SC:111-129）

def map_clarification_response(prepared: Any, current: Any, event: Any) -> Any:
    """TS ``mapClarificationResponse``：只映射实际交互当前有效响应的显式字段。

    不写状态、不授予权威或权限；任何异常返回 invalid。
    """
    def invalid() -> Any:
        return MappingProxyType({"status": "failed", "reason": "INVALID_RESPONSE"})

    if event.get("kind") != "response":
        return invalid()
    records = event["records"]
    latest = records[-1] if len(records) > 0 else None
    if latest is None or not latest.get("valid") or latest["response"] is not event.get("response"):
        return invalid()
    try:
        expected = make_prompt(prepared["prompt"], current["intentId"], current["revision"])
        if _js_json_text(expected) != _js_json_text(current):
            return invalid()
        response = read_response(response_data(event["response"]), expected)
        if response["action"] != "submit" and not (response["action"] == "revise" and "values" in response):
            return _frozen({"status": "other", "action": response["action"]})
        by_id = {binding["fieldId"]: binding["key"] for binding in prepared["bindings"]}
        if (
            len(by_id) != len(current["fields"])
            or len(set(by_id.values())) != len(by_id)
            or any(field["id"] not in by_id for field in current["fields"])
        ):
            return invalid()
        values = [
            {"key": by_id[field_id], "origin": "user", "value": value}
            for field_id, value in response["values"].items()
        ]
        return _frozen({"status": "values", "action": response["action"], "values": _frozen_list(values)})
    except Exception:
        return invalid()


# ---------------------------------------------------------------- ClarificationElement（SC:141-172）

class _FactoryToken:
    """模块私有工厂令牌（L2 §1：禁止直接构造的受信对象只经工厂签发）。"""


_factory_token = _FactoryToken()


def _clarification_data(value: Any) -> Any:
    """仅供 SDK 内部交互边界读取真实不可变绑定（TS ``clarificationData`` 静态读取器等价）。"""
    return value._data


class ClarificationElement:
    """一次不可变澄清准备；由 ``InteractionElement`` 绑定实际发布和有效响应，不拥有交互生命周期。"""

    def __init__(self, token: Any, data: Any) -> None:
        if token is not _factory_token:
            raise InteractionError("INTERACTION_INVALID_PROMPT")
        object.__setattr__(self, "_data", data)
        object.__setattr__(self, "_sealed", True)

    def __setattr__(self, name: str, value: Any) -> None:
        """TS ``Object.freeze(this)``：实例构造后不可变（属性赋值抛 ``TypeError``）。"""
        if getattr(self, "_sealed", False):
            raise TypeError("Cannot assign to frozen ClarificationElement")
        object.__setattr__(self, name, value)

    def __delattr__(self, name: str) -> None:
        raise TypeError("Cannot delete from frozen ClarificationElement")

    @staticmethod
    def prepare(evidence: Any, selection: Any, template: Any, fields: Any) -> Any:
        """TS ``ClarificationElement.prepare``：静态工厂；表单仅由交互实例实际发布。"""
        prepared = build_clarification(evidence, selection, template, fields)
        if prepared["status"] != "prompt":
            return prepared
        return _frozen({"status": "prompt", "clarification": ClarificationElement(_factory_token, prepared)})

    @staticmethod
    def _read_binding(value: Any) -> Any:
        """固定实现读取私有字段；不调用外部对象所提供的同名方法（``SC:168-171``）。"""
        return _clarification_data(value)
