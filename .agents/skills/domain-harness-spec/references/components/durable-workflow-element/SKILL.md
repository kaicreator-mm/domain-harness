---
name: dh-core-durable-workflow-element
description: "持久 Run 启动、恢复、等待与结果；DurableWorkflowElement，@kaicreator/domain-harness 0.11.11。"
---

# DurableWorkflowElement

## 选择与边界
持久 Run 启动、恢复、等待与结果。
factory-only；到期观察不是推进许可，不自动重复效果。
相近替代：`ClientWorkflowStoreElement`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { DurableWorkflowElement } from "@kaicreator/domain-harness";
```
仅通过真实 factory 或拥有者获得，不直接 new。
由 store.bind 获取；start/resume 按已绑定定义；readResult/acknowledgeResult；pendingWait/listPendingWaits 与 acknowledgeWaitPublication/resolveWait 依真实事件。

## 实际声明与成员
安装包声明位置：`dist/durable-workflow.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
无公开构造调用签名。
- `acknowledgeResult` — `(runId: string, resultRevision: number) => DurableReply<RunView>`；调用：`(runId: string, resultRevision: number): DurableReply<RunView>`
- `acknowledgeWaitPublication` — `(runId: string, waitId: string, expectedRevision: number) => DurableReply<void>`；调用：`(runId: string, waitId: string, expectedRevision: number): DurableReply<void>`
- `listPendingWaits` — `(runId: string, limit: number, cursor?: string) => DurableReply<Readonly<{ records: readonly PendingWaitView[]; complete: boolean; nextCursor?: string; }>>`；调用：`(runId: string, limit: number, cursor?: string): DurableReply<Readonly<{ records: readonly PendingWaitView[]; complete: boolean; nextCursor?: string; }>>`
- `pendingWait` — `(runId: string, waitId: string) => DurableReply<PendingWaitView>`；调用：`(runId: string, waitId: string): DurableReply<PendingWaitView>`
- `readResult` — `(runId: string) => DurableReply<DurableResultView<O>>`；调用：`(runId: string): DurableReply<DurableResultView<O>>`
- `resolveWait` — `(runId: string, event: WaitEvent) => Promise<DurableReply<RunView>>`；调用：`(runId: string, event: WaitEvent): Promise<DurableReply<RunView>>`
- `resume` — `(runId: string, expectedRevision: number) => Promise<DurableReply<RunView>>`；调用：`(runId: string, expectedRevision: number): Promise<DurableReply<RunView>>`
- `start` — `(requestKey: string, input: I, limits?: Readonly<Partial<DurableStoreLimits>>) => Promise<DurableReply<RunView>>`；调用：`(requestKey: string, input: I, limits?: Readonly<Partial<DurableStoreLimits>>): Promise<DurableReply<RunView>>`

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
factory-only；到期观察不是推进许可，不自动重复效果。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际消费者/测试源](https://github.com/kaicreator-mm/domain-harness/blob/d3f4c152a33d0cc3f6a97a3466d2427e96b2683c/packages/domain-harness/tests/core/durable-foundation-integration.test.ts#L94)。沿该用例查看后续实际调用及断言；此为历史源码见证，不代表本次重跑。
[完整签名及合同类型](../../capabilities.md#durableworkflowelement) · [场景指南](../../capabilities/workflow.md)
