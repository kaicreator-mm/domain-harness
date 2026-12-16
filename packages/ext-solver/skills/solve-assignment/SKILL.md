---
name: dh-ext-solver-solve-assignment
description: "小规模精确一对一最小成本分配；solveAssignment，@kaicreator/dh-ext-solver 0.11.11。"
---

# solveAssignment

## 选择与边界
小规模精确一对一最小成本分配。
不适用于通用容量、多资源或无界搜索。
相近替代：`solveResourceSchedule`（@kaicreator/dh-ext-solver）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { solveAssignment } from "@kaicreator/dh-ext-solver";
```
从包根导入并直接调用，不构造类。
传任务和 limits，遗漏边禁止；校验 COMPLETE 的合法分配，UNKNOWN 保留预算不足。

## 实际声明与成员
安装包声明位置：`dist/assignment.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `(tasks: readonly AssignmentTask[], limits: AssignmentLimits): StandardWorkflowOutcome<AssignmentResult>`
无独立实例成员；使用上述调用合同。

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
不适用于通用容量、多资源或无界搜索。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际消费者/测试源](https://github.com/kaicreator-mm/domain-harness/blob/d3f4c152a33d0cc3f6a97a3466d2427e96b2683c/scripts/tests/ext-practical.test.mjs#L51)。沿该用例查看后续实际调用及断言；此为历史源码见证，不代表本次重跑。
[包级说明及示例](../../README.md) · [包级导航](../../SKILL.md)
