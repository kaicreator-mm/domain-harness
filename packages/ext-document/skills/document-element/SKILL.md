---
name: dh-ext-document-document-element
description: "读取受信文档的有限结构化文本；DocumentElement，@kaicreator/dh-ext-document 0.11.11。"
---

# DocumentElement

## 选择与边界
读取受信文档的有限结构化文本。
无 OCR、宏/公式执行或布局保真；PDF 可选 pypdf，非沙箱。
相近替代：`MediaElement`（@kaicreator/dh-ext-media）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { DocumentElement } from "@kaicreator/dh-ext-document";
```
公开构造器，按下列签名传参。
配置可信 Python 和 limits；read(path,format,signal)；验证段落/表格实际输出。

## 实际声明与成员
安装包声明位置：`dist/index.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `(python: string, limits: DocumentLimits): DocumentElement`
- `read` — `(path: string, format: DocumentFormat, signal?: AbortSignal) => Promise<DocumentResult>`；调用：`(path: string, format: DocumentFormat, signal?: AbortSignal): Promise<DocumentResult>`

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
无 OCR、宏/公式执行或布局保真；PDF 可选 pypdf，非沙箱。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际消费者/测试源](https://github.com/kaicreator-mm/domain-harness/blob/d3f4c152a33d0cc3f6a97a3466d2427e96b2683c/scripts/tests/ext-professional.test.mjs#L98)。沿该用例查看后续实际调用及断言；此为历史源码见证，不代表本次重跑。
[包级说明及示例](../../README.md) · [包级导航](../../SKILL.md)
