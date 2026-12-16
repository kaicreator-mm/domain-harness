---
name: dh-core-external-workflow-element
description: "父任务调用独立外部 Workflow；ExternalWorkflowElement，@kaicreator/domain-harness 0.11.11。"
---

# ExternalWorkflowElement

## 选择与边界
父任务调用独立外部 Workflow。
无自动重试或跨宿主 exactly-once。
相近替代：`WorkflowEndpointElement`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { ExternalWorkflowElement } from "@kaicreator/domain-harness";
```
公开构造器，按下列签名传参。
绑定精确 identity 和 transport；invoke 校验关联、当前性和响应，超时未知不得猜测。

## 实际声明与成员
安装包声明位置：`dist/standard-external-workflow.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `(identity: WorkflowIdentity, transport: WorkflowTransport): ExternalWorkflowElement`
- `invoke` — `(root: NativeWorkflowContext, input: StandardJsonValue, current: () => boolean, verify: (value: StandardJsonValue, reply: WorkflowReply) => boolean) => Promise<StandardWorkflowOutcome<StandardJsonValue>>`；调用：`(root: NativeWorkflowContext, input: StandardJsonValue, current: () => boolean, verify: (value: StandardJsonValue, reply: WorkflowReply) => boolean): Promise<StandardWorkflowOutcome<StandardJsonValue>>`

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
无自动重试或跨宿主 exactly-once。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际消费者/测试源](https://github.com/kaicreator-mm/domain-harness/blob/d3f4c152a33d0cc3f6a97a3466d2427e96b2683c/scripts/verify-sdk-composition.mjs#L56)。沿该用例查看后续实际调用及断言；此为历史源码见证，不代表本次重跑。
[完整签名及合同类型](../../capabilities.md#externalworkflowelement) · [场景指南](../../capabilities/workflow.md)
