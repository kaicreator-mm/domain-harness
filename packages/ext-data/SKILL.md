# Ext Data
- 包根：@kaicreator/dh-ext-data；Node >=22.12；零额外 npm 运行时依赖。
- contentFingerprint(value:FingerprintValue,maxBytes?):string：受信普通数据稳定 SHA256。
- fileFingerprint(path:string,maxBytes:number):Promise<string>：实际普通文件限额摘要。
- 数据来源、权限、语义验证仍由 Business 决定；摘要不等于可信来源。
- 示例、限制见 README.md。

- parseCsv(text,limits) / formatCsv(rows,limits): bounded literal CSV, explicit bytes/rows/columns. No implicit header or scalar coercion, caller handles formula-injection policy.
- diffRecords(before,after,maxRows?): unique keyed records, fingerprint equality, added/removed/changed/unchanged.

- summarizeNumbers(values,maxRows?), aggregateGroups(rows,maxRows?,maxGroups?): finite numeric count/sum/min/max/mean; no coercion; empty summary has null min/max/mean. validateRecord(value,fields,allowUnknown?): explicit flat required/optional scalar fields, no getters, coercion or full JSON Schema.
