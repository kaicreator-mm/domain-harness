"""DomainHarness 模型协议模块（M01，Issue #1969）。

移植 ``packages/domain-harness/src/model-contract.ts`` / ``model.ts`` /
``model-wire.ts``（TS 基线 ``7775242a``）。``ModelElement`` 是唯一根导出运行值，
另有 6 个类型声明（API.tsv M01）。受控单轮：不自动执行工具、不持久化、不重试；
凭据只进 ``authorization``/``x-api-key`` 头，不进日志、事件或错误文本。

内部清单（**非根导出**，供 W03/D04 按依赖方向导入；W03 消费模型提案来源校验、
D04 读取编解码合同——语义逐条对应 TS 基线行号）：

- ``capture_profile(p)``：校验并冻结 profile；endpoint 规范化为 WHATWG href。
- ``prepare(p, request, run_id, scope_id, stamp)``：编码请求体（字节精确）并返回
  ``{body, prefix, tools, output, outputLimit, usedIds[, check]}``。
- ``usage(p, v)``：用量结算（协议化字段名、anthropic cache 三字段全在才相加）。
- ``decode(p, data, prepared, request_id, attempt, observed)``：响应解码为
  ``{"turn": ModelTurn, "wire": <回放助手消息>}``。
- ``unavailable``：``{input: None, output: None, total: None, kind: "unavailable"}``。
- ``begin_model_plan(root)`` / ``end_model_plan(root, plan)`` / ``model_plan(root)``：
  计划租约（每根一个，重复 begin 抛 ``MODEL_PLAN_REENTRY``）。
- ``register_model_json(turn, run_id, scope_id, plan)`` / ``is_model_json(value)`` /
  ``consume_model_json(value, run_id, scope_id, plan)`` /
  ``consumed_model_origin(value)``：模型 JSON 提案登记/判定/一次性消费/来源回读，
  全部以**对象身份**判定（TS ``WeakMap``；相等副本不是提案）。
- ``JS_TRIM_CHARS``：ECMAScript 空白集合常量（``_text`` 内 ``s.strip`` 用）。
- ``set_prepared_request_reader(fn, *, context_check=None)``：D04 晚绑定注入点
  （等价 TS ``let generatePrepared + static {}``），M01 不导入 ``domain_harness.memory``。

类型化边界的拒绝（Python 严格、TS 宽松）与 WeakMap 生命周期映射见 ``README.md``
的「已解释差异」。
"""
from ._contract import (
    ModelProfile,
    ModelRequest,
    ModelToolCall,
    ModelToolDescription,
    ModelToolResult,
    ModelTurn,
)
from ._element import ModelElement, set_prepared_request_reader
from ._wire import (
    begin_model_plan,
    capture_profile,
    consumed_model_origin,
    consume_model_json,
    count,
    decode,
    end_model_plan,
    is_model_json,
    model_plan,
    prepare,
    register_model_json,
    turns,
    unavailable,
    usage,
)

__all__ = [
    "ModelElement",
    "ModelProfile",
    "ModelRequest",
    "ModelToolCall",
    "ModelToolDescription",
    "ModelToolResult",
    "ModelTurn",
]
