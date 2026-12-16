---
name: dh-core-run-recognition-handling
description: "同根的识别→处理两阶段；runRecognitionHandling，@kaicreator/domain-harness 0.11.11。"
---

# runRecognitionHandling

## 选择与边界
同根的识别→处理两阶段。
非通用动态图或持久等待协议；复杂任务用 Session。
相近替代：`runInteractiveRecognitionHandling`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { runRecognitionHandling } from "@kaicreator/domain-harness";
```
从包根导入并直接调用，不构造类。
给出足够额度（成功路径2次调用5步骤1深度）及真实 recognize/handle；只在识别 COMPLETE 时处理。

## 实际声明与成员
安装包声明位置：`dist/native-workflow-composition.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `<Intent, Output>(limits: WorkflowLimits, recognize: () => StandardWorkflowOutcome<Intent> | Promise<StandardWorkflowOutcome<Intent>>, handle: (intent: Intent) => StandardWorkflowOutcome<Output> | Promise<StandardWorkflowOutcome<Output>>): Promise<StandardWorkflowOutcome<Output>>`
无独立实例成员；使用上述调用合同。

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
非通用动态图或持久等待协议；复杂任务用 Session。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际消费者/测试源](https://github.com/kaicreator-mm/domain-harness/blob/d3f4c152a33d0cc3f6a97a3466d2427e96b2683c/packages/domain-harness/tests/core/language-native-recognition-handling.test.ts#L13)。沿该用例查看后续实际调用及断言；此为历史源码见证，不代表本次重跑。
[完整签名及合同类型](../../capabilities.md#runrecognitionhandling) · [场景指南](../../capabilities/workflow.md)
