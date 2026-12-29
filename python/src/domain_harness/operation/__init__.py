"""DomainHarness Python 操作意图和权威回读模块（D02 · Issue #1974）。

移植固定 TS 基线 ``7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`` 的
``packages/domain-harness/src/durable-operation.ts``：按 root、occurrence、slot 生成稳定操作
身份（``operation_intent``），先记录意图和回读描述，再通过适配器判定效果
（``classify_operation``，适配器仅接触宿主受控替身——它看到的是 ``snapshot_outcome`` 快照），
原始外部操作只路由给已接纳持久根作用域的 runner（``attach_durable_operations`` /
``execute_durable_operation`` / ``operation_unknown``）。

API.tsv 本任务 1 项根导出：``execute_durable_operation``（TS ``executeDurableOperation``，
durable-operation.ts:54），``__all__`` 恰为其集合。模块内其余是非根导出的内部接缝（以包属性
可导入、不进 ``__all__``）：``operation_intent``、``classify_operation``、
``attach_durable_operations``、``operation_unknown`` 与类型 ``OperationIntent``。

与 D03 的对接：runner 由 D03 提供，「先持久化意图并权威读回」在 runner 里（D03 依次调
``operation_intent`` → 持久化 → ``adapter.dispatch`` → ``adapter.readback`` →
``classify_operation`` → 结算；classify 的 original 实参是 ``make_readback`` 产出的
readback）；本模块只做意图身份、分类守卫与按根作用域的路由。依赖方向只指向已完成前置：
从 ``domain_harness.codec``（D01）导入结果通道与编解码合同，从
``domain_harness.session``（W02）导入 ``snapshot_outcome``；禁止 D01/D04 导入 D03。

失败通道纪律：意图失败全部是 ``rejected(code)``（异常 → ``CODEC_INVALID``）；分类守卫失败与
异常是 DurableReply 第三变体 ``{kind: "unknown", code: "PROVIDER_UNKNOWN"}``；无 runner 的根
得到六态 ``UNKNOWN``（``WORKFLOW_OPERATION_UNKNOWN``）。dispatch 成功不等于权威证据——无权威
读回保持 UNKNOWN，不产生 COMPLETE。
"""
from domain_harness.operation._runtime import (
    OperationIntent,
    attach_durable_operations,
    classify_operation,
    execute_durable_operation,
    operation_intent,
    operation_unknown,
)

__all__ = [
    "execute_durable_operation",
]
