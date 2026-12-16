---
name: dh-core-durable-rebind-manifest
description: "受信持久定义重新绑定清单；DurableRebindManifest，@kaicreator/domain-harness 0.11.11。"
---

# DurableRebindManifest

## 选择与边界
受信持久定义重新绑定清单。
factory-only；注册器回调退出即失效，不接受模型构造定义。
相近替代：`ClientWorkflowStoreElement`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { DurableRebindManifest } from "@kaicreator/domain-harness";
```
仅通过真实 factory 或拥有者获得，不直接 new。
使用静态 declare 同步回调注册真实定义，再 definitionDigest 固定身份。

## 实际声明与成员
安装包声明位置：`dist/durable-codec.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
无公开构造调用签名。
- `static declare` — `(build: (registry: DurableDeclarationRegistry) => void) => DurableRebindManifest`；调用：`(build: (registry: DurableDeclarationRegistry) => void): DurableRebindManifest`
- `static definitionDigest` — `<I, M extends object, S, O, C extends string>(definition: DurableWorkflowDefinition<I, M, S, O, C>, limits?: DurableStoreLimits) => DurableReply<string>`；调用：`<I, M extends object, S, O, C extends string>(definition: DurableWorkflowDefinition<I, M, S, O, C>, limits?: DurableStoreLimits): DurableReply<string>`

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
factory-only；注册器回调退出即失效，不接受模型构造定义。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际示例源](../../examples/durable-context.mts)，第 19 行。既有示例，非本轮重复执行。
[完整签名及合同类型](../../capabilities.md#durablerebindmanifest) · [场景指南](../../capabilities/workflow.md)
