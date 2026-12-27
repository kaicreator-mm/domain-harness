"""M01 合同类型（移植 ``packages/domain-harness/src/model-contract.ts``）。

本模块刻意不写 ``from __future__ import annotations``：``TypedDict`` 的
``NotRequired``/``Required`` 标记必须在运行时保持真实对象，字符串化注解会破坏
``__required_keys__`` 的判定（任务书 §4.3）。

类型映射（API.tsv M01 的 6 个类型声明）：
- ``ModelProfile`` / ``ModelRequest`` / ``ModelToolDescription`` / ``ModelToolCall`` /
  ``ModelToolResult`` 为 ``TypedDict``（调用方按对象字面量构造，字段名保持 TS 原名）。
- ``ModelTurn`` 是运行中被 ``turns`` 登记表以**对象身份**持有与续接的值（TS ``WeakMap`` 键），
  因此映射为 ``weakref_slot`` 冻结 dataclass 而非 dict：dict 不可弱引用、按值相等会混淆
  两个不同的轮次对象（已解释差异，见包 docstring 与 README）。

字段名保持 TS 原名（``requestId``、``maxOutputTokens``、``inputSchema``、``callId``、
``prompt_tokens`` 等）；只做结构匹配，不做运行时类型拒绝——类型拒绝按 L2 §1 只发生在
显式列出的边界上。
"""
from dataclasses import dataclass, field
from typing import Any, Mapping, NotRequired, TypedDict

from domain_harness.session import ModelUsage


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


@dataclass(frozen=True, slots=True, weakref_slot=True)
class ModelTurn:
    """SDK 已接纳的一轮模型结果，不等价于业务授权（model-contract.ts:35-38）。

    冻结 dataclass（``weakref_slot``）：``prepare`` 的续接校验与 ``ModelElement`` 的接纳登记
    都以**对象身份**判定（TS ``WeakMap`` 键），因此必须是可弱引用、不可变的具名对象；
    两个字段完全相等的轮次是两个不同的轮次。``json`` 在 TS 里是可选属性（未解析时无键），
    这里以 ``None`` 表示同一状态（已解释差异）。
    """

    requestId: str
    attempt: int
    text: str
    calls: tuple = ()
    usage: Mapping = field(default_factory=lambda: {"input": None, "output": None, "total": None, "kind": "unavailable"})
    json: Any = None
