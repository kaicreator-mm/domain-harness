---
name: dh-core-execute-durable-operation
description: "持久任务中的实际外部效果；executeDurableOperation，@kaicreator/domain-harness 0.11.11。"
---

# executeDurableOperation

## 选择与边界
持久任务中的实际外部效果。
非持久根不可用；不声称 exactly-once 或自动重试。
相近替代：`DurableWorkflowElement`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { executeDurableOperation } from "@kaicreator/domain-harness";
```
从包根导入并直接调用，不构造类。
在已接纳持久 root 内调用，adapter 持久意图、权威读回及真实结果校验；不确定状态保持 UNKNOWN。

## 实际声明与成员
安装包声明位置：`dist/durable-operation.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `<I, D, O>(root: NativeWorkflowContext, operationSlot: string, input: I, adapter: OperationAdapter<I, D, O>): Promise<StandardWorkflowOutcome<O>>`
无独立实例成员；使用上述调用合同。

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
非持久根不可用；不声称 exactly-once 或自动重试。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际消费者/测试源](https://github.com/kaicreator-mm/domain-harness/blob/d3f4c152a33d0cc3f6a97a3466d2427e96b2683c/packages/domain-harness/tests/core/durable-run.test.ts#L2139)。沿该用例查看后续实际调用及断言；此为历史源码见证，不代表本次重跑。
[完整签名及合同类型](../../capabilities.md#executedurableoperation) · [场景指南](../../capabilities/workflow.md)
