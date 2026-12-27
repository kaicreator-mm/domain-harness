"""DomainHarness 槽位与动态区域模块（W03，Issue #1973）。

移植固定 TS 基线 ``7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`` 的：

- ``workflow-slots.ts``（``create_workflow_slot`` 根导出；``SlotLeaseScope`` /
  ``slot_declarations`` 为内部接缝）
- ``workflow-capabilities.ts``（``bind_workflow_function`` / ``bind_workflow_region``
  根导出；``capability_data`` / ``invoke_capability`` 内部接缝）
- ``workflow-region-contract.ts``（12 项类型根导出）
- ``workflow-region-proposal.ts``（``candidate`` / ``node_proposal`` / ``proposal`` 内部接缝）
- ``workflow-region.ts``（``run_workflow_region`` 根导出；
  ``run_declared_workflow_region`` 为 D 层内部入口）

共 16 项 API.tsv（``task == "W03"``）声明：运行值 4 / 类型 12。``__all__`` 恰为这 16 项；
内部入口经子模块（``domain_harness.region._region`` 等）提供，不写入根包导出。

失败通道三分离：受控 FAILED（stop）/ 同步异常（构造期 throw，在区域边界被吞成
``WORKFLOW_REGION_INVALID``）/ 明文 UNKNOWN（``WORKFLOW_REGION_STALE``）。任何失败、
未知、取消都不是 COMPLETE。
"""
from domain_harness.region._capabilities import bind_workflow_function, bind_workflow_region
from domain_harness.region._contract import (
    WorkflowCapability,
    WorkflowEdit,
    WorkflowFunctionBinding,
    WorkflowNodeProposal,
    WorkflowRegionDefinition,
    WorkflowRegionLimits,
    WorkflowRegionProposal,
    WorkflowRegionView,
    WorkflowSlot,
    WorkflowSlotBinding,
    WorkflowSlotReader,
    WorkflowSlotWriter,
)
from domain_harness.region._slots import create_workflow_slot
from domain_harness.region._region import run_workflow_region

__all__ = [
    "WorkflowCapability",
    "WorkflowEdit",
    "WorkflowFunctionBinding",
    "WorkflowNodeProposal",
    "WorkflowRegionDefinition",
    "WorkflowRegionLimits",
    "WorkflowRegionProposal",
    "WorkflowRegionView",
    "WorkflowSlot",
    "WorkflowSlotBinding",
    "WorkflowSlotReader",
    "WorkflowSlotWriter",
    "bind_workflow_function",
    "bind_workflow_region",
    "create_workflow_slot",
    "run_workflow_region",
]
