---
name: dh-core-yaml-reader
description: "复用有界 YAML 文本转换；YamlReader，@kaicreator/domain-harness 0.11.11。"
---

# YamlReader

## 选择与边界
复用有界 YAML 文本转换。
不执行 YAML 标签/任意代码，不隐式读写磁盘。
相近替代：`readYaml`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { YamlReader } from "@kaicreator/domain-harness";
```
公开构造器，按下列签名传参。
new YamlReader，read/write；将外部文件 I/O 留给授权宿主，检查结果。

## 实际声明与成员
安装包声明位置：`dist/standard-files.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `(): YamlReader`
- `read` — `(source: string) => StandardFileOutcome<StandardJsonValue>`；调用：`(source: string): StandardFileOutcome<StandardJsonValue>`
- `write` — `(value: StandardJsonValue) => StandardFileOutcome<string>`；调用：`(value: StandardJsonValue): StandardFileOutcome<string>`

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
不执行 YAML 标签/任意代码，不隐式读写磁盘。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际示例源](../../examples/structured-data.mts)，第 3 行。既有示例，非本轮重复执行。
[完整签名及合同类型](../../capabilities.md#yamlreader) · [场景指南](../../capabilities/structured-data.md)
