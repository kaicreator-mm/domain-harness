"""跨工作流通信（N01，TS ``standard-external-workflow.ts`` + ``standard-workflow-http.ts``）。

运行值：``WorkflowEndpointElement``（宿主入口，异常通道）、``ExternalWorkflowElement``
（父任务侧调用，返回六态）、``http_workflow_transport``（HTTP 传输）。类型：
``WorkflowIdentity`` / ``WorkflowCall`` / ``WorkflowReply`` / ``WorkflowEndpointOptions`` /
``WorkflowTransport``。端点校验调用身份、业务映射及相关 ID；HTTP 传输与工作流回执分开处理；
保留超时后的不确定性，任何失败或未知都不得变成 COMPLETE，没有自动重试。
"""
from ._caller import ExternalWorkflowElement
from ._endpoint import WorkflowEndpointElement
from ._http_transport import http_workflow_transport
from ._types import (
    WorkflowCall,
    WorkflowEndpointOptions,
    WorkflowIdentity,
    WorkflowReply,
    WorkflowTransport,
)

__all__ = [
    "ExternalWorkflowElement",
    "WorkflowCall",
    "WorkflowEndpointElement",
    "WorkflowEndpointOptions",
    "WorkflowIdentity",
    "WorkflowReply",
    "WorkflowTransport",
    "http_workflow_transport",
]
