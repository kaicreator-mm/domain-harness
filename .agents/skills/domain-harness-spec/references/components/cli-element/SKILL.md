---
name: dh-core-cli-element
description: "执行受信前台命令；CliElement，@kaicreator/domain-harness 0.11.11。"
---

# CliElement

## 选择与边界
执行受信前台命令。
无 shell，不拼接用户命令；非沙箱，不保证所有后代停止。
相近替代：`HttpElement`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { CliElement } from "@kaicreator/domain-harness";
```
公开构造器，按下列签名传参。
使用受信 executable 和参数数组、超时输出限额、AbortSignal；验证退出和结果。

## 实际声明与成员
安装包声明位置：`dist/standard-cli.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `(timeoutMs?: number, maxOutputBytes?: number): CliElement`
- `run` — `(file: string, args: readonly string[], options?: CliRunOptions) => Promise<string>`；调用：`(file: string, args: readonly string[], options?: CliRunOptions): Promise<string>`

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
无 shell，不拼接用户命令；非沙箱，不保证所有后代停止。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际示例源](../../examples/cli.mts)，第 3 行。既有示例，非本轮重复执行。
[完整签名及合同类型](../../capabilities.md#clielement) · [场景指南](../../capabilities/cli.md)
