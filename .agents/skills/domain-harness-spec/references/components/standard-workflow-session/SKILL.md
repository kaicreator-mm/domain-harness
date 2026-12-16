---
name: dh-core-standard-workflow-session
description: "创建一次原生根任务会话；StandardWorkflowSession，@kaicreator/domain-harness 0.11.11。"
---

# StandardWorkflowSession

## 选择与边界
创建一次原生根任务会话。
每次任务独立，不用同一个会话当持久库或 KDP。
相近替代：`DurableWorkflowElement`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { StandardWorkflowSession } from "@kaicreator/domain-harness";
```
公开构造器，按下列签名传参。
配置真实 WorkflowLimits/控制策略，run 内用 root 工作，校验终态并读取 dispositions/executionFlow。

## 实际声明与成员
安装包声明位置：`dist/native-workflow-composition.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `(limits: WorkflowLimits, control?: WorkflowControlOptions): StandardWorkflowSession`
- `dispositions` — `() => readonly WorkflowObservation[]`；调用：`(): readonly WorkflowObservation[]`
- `executionFlow` — `() => ExecutionFlowSnapshot`；调用：`(): ExecutionFlowSnapshot`
- `run` — `<T>(action: WorkflowHandler<T>, completion?: WorkflowCompletionPolicy<T>) => Promise<Result<T>>`；调用：`<T>(action: WorkflowHandler<T>, completion?: WorkflowCompletionPolicy<T>): Promise<Result<T>>`

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
每次任务独立，不用同一个会话当持久库或 KDP。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际示例源](../../examples/managed-region.mts)，第 31 行。既有示例，非本轮重复执行。
[完整签名及合同类型](../../capabilities.md#standardworkflowsession) · [场景指南](../../capabilities/workflow.md)
