"""D04 受控记忆模型调用（移植 ``packages/domain-harness/src/model.ts:82-88`` 的
``generateMemoryModel`` 与 ``model.ts:14,25-30`` 的 ``generatePrepared`` 注入路径，
TS 基线 ``7775242a``）。

``generate_memory_model`` 经 M01 的注入路径执行：读取 prepared 请求 → ``ModelElement``
的内部单轮生成（携带投影；复用现有单轮传输与预算接纳），读不到 → 六态
``failed('MODEL_CONTEXT_STALE')``（message 固定 ``Model request did not complete``）。
「未封印的结果不会被自动重放」由 M01 的传输层保证；模块导入时把
``read_prepared_memory_request`` / ``current_memory_context`` 登记到 M01 留出的
``set_prepared_request_reader`` 注入点（等价 TS ``let generatePrepared + static {}`` 的
晚绑定），M01 不导入 ``domain_harness.memory``（L2 §5 依赖方向）。

``generate_memory_model`` 的完整成功路径需要真实工作流运行时的预算接纳，替身无法等价
构造（成功及异步撤权由 test_issuance 的真实会话验证）；D04 还覆盖「prepared 读不到 →
``failed('MODEL_CONTEXT_STALE')``」。
"""
from typing import Any

from domain_harness.model import ModelElement, set_prepared_request_reader
from domain_harness.model._element import failed_outcome
from domain_harness.session import NativeWorkflowContext

from ._memory import PreparedMemoryModelRequest, current_memory_context, read_prepared_memory_request

__all__ = ["generate_memory_model"]


async def generate_memory_model(root: NativeWorkflowContext, model: Any,
                                prepared: PreparedMemoryModelRequest) -> dict:
    """``model.ts:86-88`` ``generateMemoryModel``：受控记忆模型调用复用现有单轮传输；
    返回六态 ``Outcome[ModelTurn]``（不是 DurableReply）。"""
    request = read_prepared_memory_request(root, prepared)
    if request is None:
        return failed_outcome("MODEL_CONTEXT_STALE")
    # TS 私有方法固定分派，禁止外部对象或子类覆盖截取签发的请求。
    if not issubclass(type(model), ModelElement):
        raise TypeError("Receiver must be an instance of class ModelElement")
    return await ModelElement._generate(model, root, request.request, request.projection)


# 晚绑定登记（model.ts:25-30 static 块的 Python 侧对应）：M01 的内部生成经这里拿到
# D04 的 prepared 读取器与上下文新鲜度检查器。
set_prepared_request_reader(read_prepared_memory_request, context_check=current_memory_context)
