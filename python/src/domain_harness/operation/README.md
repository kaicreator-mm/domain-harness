# domain_harness.operation — D02 操作意图和权威回读（Issue #1974）

移植固定 TS 基线 `7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5` 的
`packages/domain-harness/src/durable-operation.ts`（恰好 56 行；对照行号见各 docstring）。
依赖方向只指向已完成前置：`domain_harness.codec`（D01，PR #2009）与
`domain_harness.session`（W02）的 `snapshot_outcome`；只 import，不重写它们的语义。

## 公开接口与类型映射（API.tsv 1 项 = `__all__`）

- `execute_durable_operation` ← `executeDurableOperation`（durable-operation.ts:54，
  `Promise<StandardWorkflowOutcome<O>>` → async 函数，awaitable）。
- 非根导出的内部接缝（包属性可导入、不进 `__all__`，D03 对接面）：
  `operation_intent`（:15）、`classify_operation`（:33）、`attach_durable_operations`（:47）、
  `operation_unknown`（:13）与类型 `OperationIntent`（:7-9，TS interface → `TypedDict`，
  六个必填键 `ref` / `input` / `descriptor` / `descriptorJson` / `descriptorDigest` /
  `descriptorCodec`）。D03 的 runner 依次调 `operation_intent` → 持久化 →
  `adapter.dispatch` → `adapter.readback` → `classify_operation`（original 实参是
  `make_readback` 产出的 readback `{original: ref, descriptor}`）→ 结算。

## 失败通道（三态齐备，互不混淆）

- `operation_intent` 全部失败都是 `rejected(code)`：登记+键 → `PIN_MISMATCH`；编码/解码
  失败原样透传其 rejected（`CODEC_INVALID` / `BOUND_EXCEEDED`）；资源命名空间/键非法 →
  `INVALID_DEFINITION`；整个函数体在 try 内，任何异常 → `rejected("CODEC_INVALID")`（:30）。
  `decode` 内部的 `OWNER_BUSY` 等适配器拒绝被归一为 `CODEC_INVALID`，不透传原码。
- `classify_operation` 守卫失败与异常返回 DurableReply 第三变体
  `{kind: "unknown", code: "PROVIDER_UNKNOWN"}`（:38,42）——不是 rejected、不是六态；
  守卫之后的输出编码/解码失败走 rejected 通道（:39-40）。
- `execute_durable_operation` 只路由：无 runner 的根返回六态
  `{status: "UNKNOWN", reason: {code: "WORKFLOW_OPERATION_UNKNOWN", message: "Original
  operation not authoritatively settled"}}`（:13）；runner 六态透传（REJECT/ASK/WAIT/
  FAILED/UNKNOWN/COMPLETE），异常原样传播。**dispatch 成功不等于权威证据**：快照非
  `COMPLETE` 一律 UNKNOWN，不产生 COMPLETE。

## 关键语义核对（与 TS 源码逐行对齐）

- **操作身份**（:22）：`operationId = durable_digest(JSON.stringify(["dh-operation-v1",
  rootId, occurrenceId, slot]))`——数组文本用 A02 `base` 的 `json_quote` 逐字节复现
  （紧凑分隔符、非 ASCII 不转义）；只绑逻辑三元组，不随执行 incarnation（根对象）或调用者
  变化：同一 `(root, occurrence, slot)` 重复执行得到相同 `operationId`/`inputDigest`
  （幂等身份，崩溃恢复沿用原身份；参照 `operation-recovery/reply-lost-then-authoritative-
  recovery` 用 `effect-counter` 计数钉住 runner/dispatch 各执行两次）。
- **`key(v,p)`**（:12）：字符串、ECMAScript trim 非空、无 NUL、UTF-8 字节 ≤
  `p.maxKeyBytes`。trim 用模块私有的 JS 空白集合常量（含 U+FEFF/U+00A0/U+2000–U+200A/
  U+2028/U+2029/U+202F/U+205F/U+3000，不含 U+0085 与 U+001C–U+001F），长度按
  `Buffer.byteLength`（UTF-8 字节，非码点数）。
- **校验顺序**（:17-28）：登记+键（PIN_MISMATCH）→ 输入编码 → 解码复核 → 资源键
  （INVALID_DEFINITION）→ `make_readback` → 描述符编码/解码 → `descriptorCodec` →
  输入**再次**编码逐字节相同 **且** 适配器仍已登记（对象身份；encode 期间变异 `adapterPin`
  或第三次编码不稳定 → PIN_MISMATCH）。登记检查是 `WeakKeyDictionary` 式对象身份，结构相同
  的替身不通过（参照 `adapter-not-registered` 用浅克隆钉住）。
- **`ref` 冻结**（:22）：`Object.freeze` → 写入抛 `TypeError` 的 `_Frozen` dict（codec/region
  先例）。
- **分类守卫**（:38）：`operationId` 相等 + `kind !== 'unknown'` + `receiptRef` 合法键 +
  快照 `COMPLETE` 四条件，任一失败 → PROVIDER_UNKNOWN；先 `snapshot_outcome`（:35）——
  适配器看到的是快照（多余字段丢弃、对象身份不同），不是原 outcome。
- **undefined ≠ null**（#1986）：`classify` 的 outcome 键**缺失**（`{status:"COMPLETE"}`）→
  快照 FAILED/WORKFLOW_INVALID_OUTCOME → UNKNOWN；`value: null` 是显式提供的值 → 输出
  编码为 `"null"` 并 accepted。intent 输入 `undefined` → CODEC_INVALID；JSON `null` →
  accepted 且 `inputDigest` 为 `"null"` 的 sha256。全部缺失/空值分岔用
  `base.UNDEFINED` 哨兵（含 oracle 还原单例）判断，不用 `None`。

## 已解释差异（两端实测）

以下差异都已两端实测（Node v22.23.3 直调 dist@`7775242a` ↔ Python 3.13.12），没有
「Python 误收」方向的差异：

1. **根对象可弱引用性**（`attach_durable_operations` / `execute_durable_operation`）：
   TS `WeakMap` 接受任意对象键；Python `WeakKeyDictionary` 要求键可弱引用。实测对照
   （`tests/operation/test_semantics.py::test_non_object_roots_match_weakmap_semantics`
   钉住 Python 侧三形态）：
   - 可弱引用对象：TS hook returned / Python hook returned（一致）
   - `{}` 普通对象（TS）/ 普通 dict（Python）：TS 接受并返回挂钩；Python 抛
     `TypeError('Invalid value used as weak map key')`——**TS 接受、Python 拒绝**（保守方向，
     dict 不是 TS 普通对象的合法仓库表达）；生产方传入每用例新建的可弱引用对象即可（测试
     支撑 `_support._Root` 先例）。
   - 非对象键（`1` / `"x"` / `null`）：两端都抛 `TypeError`，文案逐字一致（见下）。
   - `execute` 非对象键：两端都返回已解决的 `operation_unknown()`（`WeakMap.get` 非对象键
     得 undefined，不抛错）。
2. **WeakMap 错误文案**（Node v22.23.3 实测，提交 `f0b0ec7b`）：`WeakMap.set` 非对象键
   Node 22.23.3 实测抛 `TypeError: Invalid value used as weak map key`（不是旧文案
   `Invalid value used in weak map`）；Python 按实测文案对齐。`attach(1)` /
   `attach("x")` / `attach(null)` 两端输出逐字一致。
3. **freeze 表达**：TS `Object.freeze(ref)` 后严格模式写入抛 TypeError；Python `_Frozen`
   dict 写入抛 TypeError（观测等价）；`Object.isFrozen` 类检查没有 TS 场景触及，未移植。
4. **Promise → awaitable**：`executeDurableOperation` 返回 Promise；Python 为 `async`
   函数，runner 返回 awaitable 或普通值都透传（`inspect.isawaitable` 判定，语义与
   async-return 包装一致，`test_execute_runner_awaitable_and_plain_returns_both_pass_through`
   两形态钉住）。

## ECMAScript trim / 字节长度边界（两端实测，8 形态逐一致）

`key()` 的同一批边界串经完整 `operationIntent` 流程（Node 22.23.3 直调 dist ↔
Python 3.13.12）：

| 形态 | Node 22.23.3 | Python 3.13.12 |
|---|---|---|
| U+0085 单字符 occurrenceId | accepted | accepted |
| U+001C+U+001E 单 slot | accepted | accepted |
| U+FEFF 单 rootId | rejected PIN_MISMATCH | rejected PIN_MISMATCH |
| emoji×64（256 字节 == 上界）slot | accepted | accepted |
| emoji×65（260 字节）slot | rejected PIN_MISMATCH | rejected PIN_MISMATCH |
| U+3000+U+00A0 单 occurrenceId | rejected PIN_MISMATCH | rejected PIN_MISMATCH |
| U+2028+U+2029 单 occurrenceId | rejected PIN_MISMATCH | rejected PIN_MISMATCH |
| 纯空格 rootId | rejected PIN_MISMATCH | rejected PIN_MISMATCH |

测得 `trim("\u0085").length === 1`、`trim("\ufeff").length === 0`、`trim("\u001c").length
=== 1`、`Buffer.byteLength("😀") === 4`（Node 22.23.3）；Python 侧
`test_semantics.py::test_key_uses_ecmascript_trim_set_not_python_strip`（改回 `strip()` 即
失败）与 `test_key_counts_utf8_bytes_not_code_points`（改回 `len()` 即失败）钉住。

## 参照与手工期望（协议）

- 场景 54 条、4 族（operation-intent 26 / operation-classify 16 / operation-route 10 /
  operation-recovery 2），手工期望 54 条（全部 case 逐条带源码行号 note），由提交
  `16ef1905`（场景 + 替身白名单 + 录制器 + 手工期望，先于录制）带入；首录提交 `6d0d56bf`
  （两个独立 Node v22.23.3 进程重录 a/b），a/b SHA-256
  `a6a4571e82760e27de08fbfe00e87e5679792b1626d3c486504a5ffb4894347e`（逐字节相同，且与
  预备阶段草稿参照逐字节一致），`manual_mismatch` 为空（54/54 全符）。录制器
  `ts/record.mjs` 必填 `--sdk`（或 `DH_TS_SDK`），无本机默认路径。
- `test_reference.py`：54 条逐条 `diff_observation == []`；b 录按族首/中/尾抽查重放；
  关键语义到参照条目的映射断言；恢复场景的幂等身份与计数断言。
- `test_reference_integrity.py`：双录字节一致、manifest 哈希与重算、活文件
  `manual/expectations.json` ↔ 记录内嵌 `manual` 的精确交叉核对（逐条完全相等、键集合
  不多不少、条数 = `manual_total`、重算不符清单 = `manual_mismatch`），以及四种负例自证
  （改 value / 改 note / 删顶层键 / 多顶层键都必须失败）。
- `reference/*.jsonl`、`reference/*.json`、`manual/expectations.json` 均带 `-text`
  git 属性（`.gitattributes`），任何检出都不改写字节。

## 验证入口与实测数字（最终 HEAD 实测）

以下数字在候选树 = 集成树（合并提交 `e483687c`：本任务提交 + 合并 HYG4 后的版本分支
`origin/version/python-v0.1.0` @ `e5e6fa8c`）上重新实测：

- 模块入口（3.13.12，工位 venv）：`python -B -m pytest -q -p no:cacheprovider
  python/tests/operation/` → **107 passed**，0 警告。
- 模块入口（3.12.13，真实 3.12 venv 同包装）：同上 → **107 passed**。
- oracle：`python -B -m pytest -q -p no:cacheprovider python/validation/oracle/` →
  **238 passed**。
- 整树一次收集：`python -B -m pytest -q -p no:cacheprovider python` → **8083 passed**
  （版本分支开工基线 7936 + 本任务 107，合并 HYG4 后 +40），0 警告（322.28s）。
- 变异自证：14 个变异（见提交说明与 `test_` 断言映射）全部被现有测试杀死，无一存活；
  每个变异至少 1 条、至多 13 条测试失败。代表例：`_js_trim`→`strip()`、
  `utf8_byte_length`→`len()`、删 NUL 检查、`<=`→`<`、删重编码逐字节比较、删再登记检查、
  删 COMPLETE 守卫、删 operationId 相等守卫、catch 改 rejected、路由恒 UNKNOWN、
  身份域分隔符改 v2、放开重复登记、弱化 UNKNOWN 文案、适配器改看原始 outcome——
  分别由 trim/长度/幂等身份/dispatch-非证据/快照纪律等测试识别。
- 门禁：`python/` 全树无警告过滤记号；写集无整词停止码记号（两条 grep 零命中）。

## TS 疑点（保留 TS 行为，不改参照迎合）

1. **TS-OBS-4（Controller 裁定照复刻）**：`classifyOperation`（:38）运行时只拒绝
   `kind === 'unknown'`；适配器返回其它非法 kind（如 `"fulfilled"`）原样透传为
   `accepted({kind: "fulfilled", …})`——TS 侧类型联合（:33 签名）在运行时未强制。
   参照 `operation-classify/bogus-kind-passes-through` 钉住事实，Python 不做 TS 没有的
   运行时拒绝。
2. `operationIntent`（:15）签名声明 `rootId/occurrenceId/slot: string`，但运行时对非字符串
   （如数字）也按 `key()` 拒绝为 PIN_MISMATCH——运行时比类型宽。参照
   `operation-intent/non-string-root-id` 钉住。
3. `classifyOperation` 的 unknown 第三变体与 `operationIntent` 的全 rejected 通道不对称
   （`durable-contract.ts:29-30` 明确第三变体属 DurableReply）；合同正文未单列，按源码复刻。
4. 描述符 codec 超界分支（codec id 巨大 → `canonicalDurableJson` BOUND_EXCEEDED，:26）未
   收录参照场景（需 ~64KB id，收益低）；该路径 Python 走 `canonical_durable_json` 的
   BOUND_EXCEEDED，语义一致。
