---
name: dh-core-kernel-lifecycle
description: "启动静态 Core Package，按既定 Order 进入，逆序退出；KernelLifecycle，@kaicreator/domain-harness 0.11.11。"
---

# KernelLifecycle

## 选择与边界
启动静态 Core Package，按既定 Order 进入，逆序退出。
不要用于加载任意 Package 或替代 Workflow；退出等待在途初始化。
相近替代：`StandardWorkflowSession`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { KernelLifecycle } from "@kaicreator/domain-harness";
```
公开构造器，按下列签名传参。
准备真实静态 core 和 context；start 后 execute/run；finally 使用 asyncDispose，失败仍释放已进入资源。

## 实际声明与成员
安装包声明位置：`dist/kernel-lifecycle.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `<Context extends DomainAppContext = DomainAppContext>(cores: readonly StaticCorePackage<Context>[], logger?: LifecycleLogger): KernelLifecycle<Context>`
- `[Symbol.asyncDispose]` — `() => Promise<void>`；调用：`(): Promise<void>`
- `execute` — `<T>(business: () => T | Promise<T>) => Promise<T>`；调用：`<T>(business: () => T | Promise<T>): Promise<T>`
- `run` — `<T>(context: Context, business: () => T | Promise<T>) => Promise<T>`；调用：`<T>(context: Context, business: () => T | Promise<T>): Promise<T>`
- `start` — `(context: Context) => Promise<void>`；调用：`(context: Context): Promise<void>`

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
不要用于加载任意 Package 或替代 Workflow；退出等待在途初始化。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际消费者/测试源](https://github.com/kaicreator-mm/domain-harness/blob/d3f4c152a33d0cc3f6a97a3466d2427e96b2683c/packages/domain-harness/tests/core/cross-version-foundation.test.ts#L39)。沿该用例查看后续实际调用及断言；此为历史源码见证，不代表本次重跑。
[完整签名及合同类型](../../capabilities.md#kernellifecycle) · [场景指南](../../capabilities/lifecycle.md)
