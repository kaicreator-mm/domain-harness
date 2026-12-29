"""M01 合同类型（移植 ``packages/domain-harness/src/model-contract.ts``）。

本模块刻意不写 ``from __future__ import annotations``：``TypedDict`` 的
``NotRequired``/``Required`` 标记必须在运行时保持真实对象，字符串化注解会破坏
``__required_keys__`` 的判定（任务书 §4.3）。

类型映射（API.tsv M01 的 6 个类型声明）：
- ``ModelProfile`` / ``ModelRequest`` / ``ModelToolDescription`` / ``ModelToolCall`` /
  ``ModelToolResult`` 为 ``TypedDict``（调用方按对象字面量构造，字段名保持 TS 原名）。
- ``ModelTurn`` 是运行中被 ``turns`` 登记表以**对象身份**持有与续接的值（TS ``WeakMap`` 键），
  因此使用可弱引用、按身份比较的冻结 dict 子类；映射投影仍遵守 TS 普通对象的 JSON 形状。

字段名保持 TS 原名（``requestId``、``maxOutputTokens``、``inputSchema``、``callId``、
``prompt_tokens`` 等）；只做结构匹配，不做运行时类型拒绝——类型拒绝按 L2 §1 只发生在
显式列出的边界上。
"""
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, NotRequired, TypedDict


class ModelFeatureFlags(TypedDict):
    """``ModelProfile.features`` 的子形状（model-contract.ts:13）。"""

    tools: bool
    jsonSchema: bool
    toolsWithJsonSchema: bool


class ModelTransportLimits(TypedDict):
    """``ModelProfile.limits`` 的子形状（model-contract.ts:14）。"""

    requestBytes: int
    responseBytes: int
    maxOutputTokens: int
    timeoutMs: int


class ModelProfile(TypedDict):
    """可信调用方显式声明协议、模型、认证来源、能力和有限传输上限（model-contract.ts:7-15）。"""

    id: str
    protocol: str  # "openai-chat" | "anthropic-messages"（capture_profile 按值拒绝其它取值）
    endpoint: str
    model: str
    credential: Any  # () -> str | awaitable[str]；TypedDict 不表达调用形，运行时按 callable 校验
    thinking: NotRequired[str]  # 仅允许 "disabled"
    tokenField: NotRequired[str]  # "max_tokens" | "max_completion_tokens"（仅 openai-chat）
    anthropicVersion: NotRequired[str]  # YYYY-MM-DD（仅 anthropic-messages）
    features: ModelFeatureFlags
    limits: ModelTransportLimits


class ModelToolDescription(TypedDict):
    """模型可提出的工具描述，不是执行注册表（model-contract.ts:20）。"""

    name: str
    description: str
    inputSchema: Any  # StandardJsonValue


class ModelToolCall(TypedDict):
    """真实模型响应中的有限工具候选（model-contract.ts:25）。"""

    id: str
    name: str
    input: Any  # StandardJsonValue


class ModelToolResult(TypedDict):
    """调用方实际执行后提供的结果，与原始工具 ID 对应（model-contract.ts:30）。"""

    callId: str
    value: Any  # StandardJsonValue
    error: bool


class _ModelUserTurn(TypedDict):
    role: str  # 字面量 "user"
    text: str


class _ModelAssistantTurn(TypedDict):
    role: str  # 字面量 "assistant"
    turn: Any  # ModelTurn（以对象身份参与 turns 登记与 prefix 校验）


class _ModelToolResultsTurn(TypedDict):
    role: str  # 字面量 "tool-results"
    results: list[Any]  # ModelToolResult 列表


class ModelRequestOutput(TypedDict):
    """``ModelRequest.output`` 的形状（model-contract.ts:49）；strict json 另带 schema。"""

    kind: str  # "text" | "json"
    strict: NotRequired[bool]
    schema: NotRequired[Any]  # strict 为真时必带


class ModelRequest(TypedDict):
    """单轮请求；显式续接、重试或 fallback，不自动执行工具（model-contract.ts:43-52）。"""

    system: str
    input: list[Any]  # _ModelUserTurn | _ModelAssistantTurn | _ModelToolResultsTurn
    tools: list[Any]  # ModelToolDescription 列表
    output: ModelRequestOutput
    maxOutputTokens: int
    requestKey: str
    action: str  # "initial" | "retry" | "fallback" | "continue"
    reason: str


def _immutable(*args: Any, **kwargs: Any) -> Any:
    raise TypeError("frozen model value")


class _FrozenObject(dict):
    """只读 JSON 对象；保留 dict 原生读路径供 A02 快照严格检查。"""

    __slots__ = ()
    __dh_frozen_mapping__ = True
    __init__ = _immutable
    __setitem__ = __delitem__ = __ior__ = _immutable
    clear = pop = popitem = setdefault = update = _immutable


class _FrozenArray(list):
    """JSON 数组必须以 list 表达，不能用 tuple 传给 snapshot_json。"""

    __slots__ = ()
    __init__ = _immutable
    __setitem__ = __delitem__ = __iadd__ = __imul__ = _immutable
    append = clear = extend = insert = pop = remove = reverse = sort = _immutable


def _freeze_json(value: Any) -> Any:
    """对已经通过协议检查的本地 JSON 值递归冻结，不改写来源对象。"""
    if isinstance(value, dict):
        obj = dict.__new__(_FrozenObject)
        dict.__init__(obj, ((key, _freeze_json(item)) for key, item in value.items()))
        return obj
    if isinstance(value, list):
        items = list.__new__(_FrozenArray)
        list.__init__(items, (_freeze_json(item) for item in value))
        return items
    return value


_ABSENT = object()


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False, init=False)
class ModelTurn(_FrozenObject):
    """已接纳轮次。映射保留可选键及数组形态，属性保留 M01 的 tuple 调用视图。

    身份而非值决定续接资格。仅 ModelElement 可在工作流接纳后登记该身份。
    """

    __dh_frozen_mapping__ = True
    requestId: str
    attempt: int
    text: str
    calls: tuple
    usage: Mapping
    json: Any

    def __init__(self, requestId: str, attempt: int, text: str, calls: tuple = (),
                 usage: Mapping | None = None, json: Any = _ABSENT) -> None:
        if self:
            _immutable()
        if usage is None:
            usage = {"input": None, "output": None, "total": None, "kind": "unavailable"}
        frozen_calls = _freeze_json(list(calls))
        frozen_usage = _freeze_json(dict(usage))
        dict.__init__(self, requestId=requestId, attempt=attempt, text=text,
                      calls=frozen_calls, usage=frozen_usage)
        if json is not _ABSENT:
            # decode 已冻结模型回包。显式传入的提案保留对象身份，供 W03 单次消费。
            dict.__setitem__(self, "json", json)
        object.__setattr__(self, "requestId", requestId)
        object.__setattr__(self, "attempt", attempt)
        object.__setattr__(self, "text", text)
        object.__setattr__(self, "calls", tuple(frozen_calls))
        object.__setattr__(self, "usage", frozen_usage)
        object.__setattr__(self, "json", None if json is _ABSENT else json)

    def __eq__(self, other: object) -> bool:
        return self is other

    def __ne__(self, other: object) -> bool:
        return self is not other

    def __hash__(self) -> int:  # type: ignore[override]  # 冻结值按身份散列，不能继承 dict 的 None。
        return object.__hash__(self)
