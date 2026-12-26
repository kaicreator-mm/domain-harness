"""``BoundedExpressionElement``（``standard-expression.ts:143-176``）的 Python 原生实现。

本模块不使用 ``from __future__ import annotations``，使 ``evaluate`` 的公开参数与返回注解在运行时
即为真实类型对象（``typing.get_type_hints`` 亦可直接解析）。
"""
from collections.abc import Mapping

from domain_harness.base import UNDEFINED, Undefined, utf16_length, utf8_byte_length

from ._core import run_ast, validate_ast, validate_input
from ._errors import EXPRESSION_INPUT, EXPRESSION_INVALID, EXPRESSION_LIMIT, fail
from ._json_parse import JsonParseSyntaxError, parse_json_text
from ._limits import HARD_LIMITS, limits_of
from ._types import ExpressionScalar


def _parse_text(text: object, max_bytes: int, code: str) -> object:
    """``parse``（``standard-expression.ts:40-45``）。

    - 非字符串抛 ``code``（AST 为 ``EXPRESSION_INVALID``，输入为 ``EXPRESSION_INPUT``）。
    - 原始文本的 UTF-16 码元数（``text.length``）或 UTF-8 字节数（``Buffer.byteLength``）任一
      超过 ``max_bytes`` 均抛 ``EXPRESSION_LIMIT``（先于 JSON 文法解析）。
    - JSON 语法错误抛 ``code``；JSON 数字本身溢出为 ``±inf`` 属于 ``JSON.parse`` 的正常返回值，
      后续由 ``validNumber``/``scalar`` 负责拒绝。
    """
    if not issubclass(type(text), str):
        fail(code)
    if utf16_length(text) > max_bytes or utf8_byte_length(text) > max_bytes:  # type: ignore[arg-type]
        fail(EXPRESSION_LIMIT)
    try:
        return parse_json_text(text)  # type: ignore[arg-type]
    except JsonParseSyntaxError:
        fail(code)


class BoundedExpressionElement:
    """仅计算有限纯 JSON 表达式，不执行领域代码、不验证 Package。

    无实例状态（``__slots__ = ()``）：每次 ``evaluate`` 的限额、AST、输入文档与运算计数都是本次
    调用的局部量，实例可跨多次调用、跨领域复用且互不污染。
    """

    __slots__ = ()

    def evaluate(
        self,
        ast_json: str,
        input_json: str,
        options: Mapping[str, object] | Undefined = UNDEFINED,
    ) -> ExpressionScalar:
        """移植 ``evaluate(astJson, inputJson, options = {})``（``standard-expression.ts:148-175``）。

        阶段顺序（与 TS 完全一致）：
        1. ``limits_of(options)``（``options`` 为 ``UNDEFINED``/省略时取默认硬限额）；
        2. AST 原始文本长度/字节检查与 JSON 解析（上限恒为 ``hard.maxInputBytes = 32768``）；
        3. ``validate_ast``（节点数、深度、结构、路径段与字面量标量检查）；
        4. 输入原始文本长度/字节检查与 JSON 解析（上限为 ``limits.max_input_bytes``）；
        5. ``validate_input``（全输入键与值的标量/禁用键检查）；
        6. ``run_ast``（按计费口径求值并返回标量）。
        """
        limits = limits_of(options)
        ast_raw = _parse_text(ast_json, HARD_LIMITS["maxInputBytes"], EXPRESSION_INVALID)
        ast = validate_ast(ast_raw, limits)
        input_doc = _parse_text(input_json, limits.max_input_bytes, EXPRESSION_INPUT)
        validate_input(input_doc, limits)
        return run_ast(ast, input_doc, limits)
