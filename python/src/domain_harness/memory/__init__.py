"""DomainHarness 记忆投影模块（D04 · Issue #1976）。

移植固定 TS 基线 ``7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`` 的
``packages/domain-harness/src/workflow-memory-context.ts``（全 242 行）与
``packages/domain-harness/src/model.ts`` 的 ``generateMemoryModel`` / ``generatePrepared``
注入路径。从受信记录选择、压缩和验证引用，再生成受限模型输入；只依赖读取合同，
不访问 SQL，不把句柄当权限。

API.tsv D04 的 8 项声明（``__all__`` 恰为其集合，运行值 5 / 类型 3）：

- 函数：``select_memory_context`` / ``compact_memory_context`` /
  ``validate_memory_artifact`` / ``assemble_memory_model_request``（同步，返回
  ``DurableReply``）与 ``generate_memory_model``（awaitable，返回六态
  ``Outcome[ModelTurn]``）。
- 类型：``MemorySelection``（TypedDict）、``ContextProjection``（冻结 dataclass，
  ``weakref_slot``——``issuedProjections`` 以投影对象身份登记，与 M01 ``ModelTurn``
  同型）、``PreparedMemoryModelRequest``（私有签发的不透明句柄，构造函数只接受模块
  私有令牌）。

模块内非根导出（不进 ``__all__``，供测试与 M01 接线按名导入）：``MemoryFacts`` /
``project_memory_facts`` / ``project_memory_records`` / ``attach_memory_context`` /
``current_memory_context`` / ``read_prepared_memory_request``。

结果通道：除 ``generate_memory_model``（六态）外全部返回 ``DurableReply``
（``accepted{value}`` / ``rejected{code}`` / ``unknown{code}``，D01 定义），不是异常、
不是六态；作用域重复登记抛 ``Error('DH_CONTEXT_SCOPE')`` 是唯一的常规异常通道，
``MODEL_FOREIGN_TURN`` 只以抛错形式存在并被捕获为 ``INVALID_DEFINITION``。

导入本包即完成对 M01（``domain_harness.model``）注入点的登记
（``read_prepared_memory_request`` + ``current_memory_context``）；M01 不反向导入本包。
"""
from domain_harness.memory._memory import (
    ContextProjection,
    MemoryFacts,
    MemorySelection,
    PreparedMemoryModelRequest,
    assemble_memory_model_request,
    attach_memory_context,
    compact_memory_context,
    current_memory_context,
    project_memory_facts,
    project_memory_records,
    read_prepared_memory_request,
    select_memory_context,
    validate_memory_artifact,
)
from domain_harness.memory._model import generate_memory_model

__all__ = [
    "ContextProjection",
    "MemorySelection",
    "PreparedMemoryModelRequest",
    "assemble_memory_model_request",
    "compact_memory_context",
    "generate_memory_model",
    "select_memory_context",
    "validate_memory_artifact",
]
