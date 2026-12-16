---
name: dh-core-bounded-query-element
description: "有限集合的可信同步过滤；BoundedQueryElement，@kaicreator/domain-harness 0.11.11。"
---

# BoundedQueryElement

## 选择与边界
有限集合的可信同步过滤。
不能将截断结果当全量证明；不是 SQL。
相近替代：`SQLiteDatabaseElement`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { BoundedQueryElement } from "@kaicreator/domain-harness";
```
公开构造器，按下列签名传参。
调用 select，使用可信谓词和有限扫描/输出额度，处理截断并保持源顺序。

## 实际声明与成员
安装包声明位置：`dist/standard-query.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `(): BoundedQueryElement`
- `select` — `<T>(source: readonly T[], predicate: (item: T) => boolean, limits: BoundedQueryLimits) => BoundedQueryResult<T>`；调用：`<T>(source: readonly T[], predicate: (item: T) => boolean, limits: BoundedQueryLimits): BoundedQueryResult<T>`

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
不能将截断结果当全量证明；不是 SQL。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际消费者/测试源](https://github.com/kaicreator-mm/domain-harness/blob/d3f4c152a33d0cc3f6a97a3466d2427e96b2683c/packages/domain-harness/tests/core/standard-query.test.ts#L6)。沿该用例查看后续实际调用及断言；此为历史源码见证，不代表本次重跑。
[完整签名及合同类型](../../capabilities.md#boundedqueryelement) · [场景指南](../../capabilities/query.md)
