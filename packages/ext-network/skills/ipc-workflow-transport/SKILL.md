---
name: dh-ext-network-ipc-workflow-transport
description: "将 IPC 请求承载为结构化 WorkflowTransport；ipcWorkflowTransport，@kaicreator/dh-ext-network 0.11.11。"
---

# ipcWorkflowTransport

## 选择与边界
将 IPC 请求承载为结构化 WorkflowTransport。
无 SDK 依赖，不解释 Workflow 或赋权。
相近替代：`httpWorkflowTransport`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { ipcWorkflowTransport } from "@kaicreator/dh-ext-network";
```
从包根导入并直接调用，不构造类。
传 IpcElement/endpoint，给 ExternalWorkflowElement 使用；验证远端关联回复。

## 实际声明与成员
安装包声明位置：`dist/index.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `(ipc: IpcElement, endpoint: string): (request: unknown, signal: AbortSignal) => Promise<unknown>`
无独立实例成员；使用上述调用合同。

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
无 SDK 依赖，不解释 Workflow 或赋权。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[可运行包内示例](../examples/ipc-workflow.mjs)，第 23 行。本轮实际验证的有限技术示例，不是模型质量或远程授权证据。
[包级说明及示例](../../README.md) · [包级导航](../../SKILL.md)
