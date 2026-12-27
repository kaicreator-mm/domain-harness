"""同根识别兼处理的入口移植（``standard-interactive-recognition.ts:8-21`` @ ``7775242a``）。

``run_interactive_recognition_handling`` 为 API.tsv 根导出函数；复杂业务仍可直接组合原
``InteractionScope``；已进入处理的结果原样返回，再次澄清由领域在同 scope 的明确 checkpoint 组织。
"""
from typing import Any

from domain_harness.interaction._element import InteractionElement
from domain_harness.session import WorkflowLimits

__all_recognition_types: list[str] = []


async def run_interactive_recognition_handling(
    interaction: InteractionElement,
    limits: WorkflowLimits,
    initial: Any,
    decide: Any,
    handle: Any,
) -> Any:
    """TS ``runInteractiveRecognitionHandling``：同根识别兼分析、必要澄清、处理。"""

    async def work(scope: Any) -> Any:
        recognized = await scope.resolve(initial, decide)
        if recognized["status"] != "COMPLETE":
            return recognized
        return await scope.step(lambda: handle(recognized["value"], scope))

    return await interaction.run(limits, work)
