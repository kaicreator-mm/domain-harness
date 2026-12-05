# DomainHarness Ext Data

可选 Node >=22.12 的轻量数据能力，无额外运行时依赖，SDK 不依赖本包。

- `contentFingerprint(value,maxBytes)`：对受信普通 JSON/历史 undefined 数据进行排序 SHA256，保留历史 Catalog 指纹格式。深度、项数、字节有界；不接受循环、访问器、非有限数或特殊对象。不同数据类型不得仅以摘要作为授权或身份。
- `fileFingerprint(path,maxBytes)`：流式读取普通文件的 SHA256，限制读取字节并检查可观察变化，路径/权限及并发写入控制由宿主负责；不是可信文件系统事务或匿名化。

```ts
import { contentFingerprint, fileFingerprint } from '@kaicreator/dh-ext-data';
const fingerprint = contentFingerprint({ revision:'r1', quantity:2 },4096);
const fileDigest = await fileFingerprint('result.json',1024*1024);
```

实际组合消费由 Workshop/Catalog source-evidence witness 验证。原 SDK-only 业务入口不强制引入本包。

## Common data operations
parseCsv(text,limits), formatCsv(rows,limits) operate on bounded literal string cells (comma, quotes and CRLF/LF). No formula escaping or implicit numeric conversion; business owns spreadsheet safety and schema. diffRecords(before,after,maxRows?) compares unique string IDs using bounded stable fingerprints; returns added/removed/changed/unchanged IDs.

- summarizeNumbers(values,maxRows?), aggregateGroups(rows,maxRows?,maxGroups?): finite numeric count/sum/min/max/mean; no coercion; empty summary has null min/max/mean. validateRecord(value,fields,allowUnknown?): explicit flat required/optional scalar fields, no getters, coercion or full JSON Schema.
