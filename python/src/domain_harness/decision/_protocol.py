"""内部交互协议类型（移植 ``interaction-protocol.ts`` 的声明子集；类型不从 SDK 根导出）。

按任务补充说明：``make_prompt`` / ``read_response`` / ``response_data`` 属于 I02 的语义
（I02「消费 I01」），本任务只提供 API.tsv 中 I01 声明的 ``InteractionCandidate`` 与
``InteractionField`` 类型，以及 ``snapshot`` 所需的校验口径（见 ``_semantic.opaque_id``）。
TS 的判别联合在 Python 收敛为单一 ``TypedDict`` + ``NotRequired`` 可选键；字段名保持原样。
"""
from typing import Literal, NotRequired, TypedDict, TypeAlias, Union

#: 语义表单字段类别（``InteractionField`` 的判别键）。
InteractionFieldKind: TypeAlias = Literal["string", "text", "file", "number", "boolean", "choice", "multi-choice"]

#: 客户端响应动作全集（I02 读取响应时使用，随类型一并声明）。
InteractionAction: TypeAlias = Literal["submit", "revise", "text", "no-fit", "reject", "cancel"]

#: 字段取值域：字符串、有限数、布尔或字符串数组（TS ``Value``）。
InteractionValue: TypeAlias = Union[str, float, bool, list[str]]

#: 选项组比较行：标签到候选 id 的单元格映射（TS 匿名 ``{ label, cells }``）。
class InteractionComparisonRow(TypedDict):
    label: str
    cells: dict[str, str]


class InteractionCandidate(TypedDict):
    """语义交互候选：只传输有界 JSON 数据，不解释领域规则（``reason``/``scope``/``recommended`` 缺失时不带键）。"""

    id: str
    label: str
    reason: NotRequired[str]
    scope: NotRequired[str]
    recommended: NotRequired[bool]


class InteractionPrefill(TypedDict):
    """字段预填值及其来源声明。"""

    value: InteractionValue
    source: str


class InteractionField(TypedDict):
    """原生语义表单字段（TS ``FieldBase`` 与四个 kind 分支收敛为单一 ``TypedDict``）。

    ``string``/``text``/``file`` 用 ``minLength``/``maxLength``；``number`` 用 ``min``/``max``；
    ``choice``/``multi-choice`` 必带 ``options`` 与 ``completeness``，可带 ``comparison``；
    其余可选键对该 kind 而言不应出现（TS 按分支收紧，Python 侧由调用方保证）。
    """

    id: str
    label: str
    kind: InteractionFieldKind
    required: NotRequired[bool]
    prefill: NotRequired[InteractionPrefill]
    minLength: NotRequired[int]
    maxLength: NotRequired[int]
    min: NotRequired[float]
    max: NotRequired[float]
    options: NotRequired[list[InteractionCandidate]]
    completeness: NotRequired[Literal["complete", "incomplete"]]
    comparison: NotRequired[list[InteractionComparisonRow]]


__all__ = [
    "InteractionAction",
    "InteractionCandidate",
    "InteractionComparisonRow",
    "InteractionField",
    "InteractionFieldKind",
    "InteractionPrefill",
    "InteractionValue",
]
