"""DomainHarness Python 受限表达式模块（B04，对应 TS ``standard-expression.ts``）。

公开契约（``API.tsv`` ``task == 'B04'``）：
- ``BoundedExpressionElement``：含实例方法 ``evaluate(ast_json, input_json, options=UNDEFINED)``。
- ``ExpressionLimits``：六个限额字段的 ``TypedDict``。
- ``ExpressionScalar``：``str | int | float | bool | None`` 类型别名。

另提供 ``ExpressionError``（``TypeError`` 子类，``name == 'TypeError'``，``str(exc)`` 为四个
``EXPRESSION_*`` 错误码之一），便于 Python 调用方与测试捕获。

根包 ``domain_harness`` 的导出由 G01 统一汇合，本包不修改根包 ``__init__.py``。
"""
from ._errors import ExpressionError
from ._element import BoundedExpressionElement
from ._types import ExpressionLimits, ExpressionScalar

__all__ = [
    "BoundedExpressionElement",
    "ExpressionError",
    "ExpressionLimits",
    "ExpressionScalar",
]
