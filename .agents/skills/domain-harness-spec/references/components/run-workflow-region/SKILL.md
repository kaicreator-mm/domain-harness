---
name: dh-core-run-workflow-region
description: "执行有界原生可调整区域；runWorkflowRegion，@kaicreator/domain-harness 0.11.11。"
---

# runWorkflowRegion

## 选择与边界
执行有界原生可调整区域。
不能运行任意模型生成函数或超出父预算。
相近替代：`bindWorkflowFunction`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { runWorkflowRegion } from "@kaicreator/domain-harness";
```
从包根导入并直接调用，不构造类。
在真实 root 上传 definition/input/initial；通过预绑定 capability 验证节点与编辑，传播 outcome。

## 实际声明与成员
安装包声明位置：`dist/workflow-region.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `<I, O>(root: NativeWorkflowContext, definition: WorkflowRegionDefinition<I, O>, input: I, initial?: readonly WorkflowNodeProposal[]): Promise<StandardWorkflowOutcome<O>>`
无独立实例成员；使用上述调用合同。

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
不能运行任意模型生成函数或超出父预算。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际示例源](../../examples/managed-region.mts)，第 37 行。既有示例，非本轮重复执行。
[完整签名及合同类型](../../capabilities.md#runworkflowregion) · [场景指南](../../capabilities/workflow.md)
