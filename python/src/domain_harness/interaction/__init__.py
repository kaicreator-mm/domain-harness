"""DomainHarness Python 交互模块（I02）。

移植固定 TS 基线 ``7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`` 的：

- ``packages/domain-harness/src/interaction-protocol.ts`` 的运行时语义（``make_prompt`` /
  ``read_response`` / ``response_data`` 为非根导出的内部函数，语义以 TS 为准）
- ``packages/domain-harness/src/standard-clarification.ts``（``ClarificationElement`` 根导出，
  ``build_clarification`` / ``map_clarification_response`` 内部接缝）
- ``packages/domain-harness/src/standard-interaction.ts``（``InteractionElement`` 根导出）
- ``packages/domain-harness/src/standard-interactive-recognition.ts``（``run_interactive_recognition_handling``）

共 14 项 API.tsv（``task == "I02"``）声明：运行值 3（``ClarificationElement``、
``InteractionElement``、``run_interactive_recognition_handling``）/ 类型 11。
根包 ``domain_harness`` 的公共汇总导出属于 G01，本包只通过 ``domain_harness.interaction`` 导出，
不修改根 ``__init__.py`` 与 ``pyproject.toml``。

结果通道是工作流六态：``REJECT`` / ``FAILED`` 的 reason message 恒为
``Interaction could not continue``，``UNKNOWN`` 的 ``INTERACTION_UNJOINED_WORK`` message 为
``Interaction has unjoined work``；任何取消、停止、未验证结果或异常都不得变成 ``COMPLETE``。
合同停止码 ``INTERACTION_NOT_RUNNING`` 等属于冻结码表数据。
"""
from domain_harness.interaction._clarification import (
    ClarificationElement,
    ClarificationField,
    ClarificationPreparation,
    ClarificationResponse,
    build_clarification,
    map_clarification_response,
)
from domain_harness.interaction._element import InteractionDecision, InteractionElement, InteractionEvent, InteractionScope
from domain_harness.interaction._protocol import (
    InteractionPrompt,
    InteractionPromptSpec,
    InteractionRecord,
    InteractionResponse,
    InteractionSubmitResult,
    make_prompt,
    read_response,
    response_data,
)
from domain_harness.interaction._recognition import run_interactive_recognition_handling

__all__ = [
    "ClarificationElement",
    "ClarificationField",
    "ClarificationPreparation",
    "ClarificationResponse",
    "InteractionDecision",
    "InteractionElement",
    "InteractionEvent",
    "InteractionPrompt",
    "InteractionPromptSpec",
    "InteractionRecord",
    "InteractionResponse",
    "InteractionScope",
    "InteractionSubmitResult",
    "run_interactive_recognition_handling",
]
