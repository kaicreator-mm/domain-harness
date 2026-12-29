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
  `operation_unknown`（:13）与类型 `OperationIntent`（:9-11，TS interface → `TypedDict`，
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
- **`key(v,p)`**（:12）：字符串、ECMAScript trim 非空、无 NUL、UTF-8 字节数与
  `p.maxKeyBytes` 的 **ECMAScript 抽象关系比较**（`count <= bound`）。trim 用模块私有的
  JS 空白集合常量（含 U+FEFF/U+00A0/U+2000–U+200A/U+2028/U+2029/U+202F/U+205F/U+3000，
  不含 U+0085 与 U+001C–U+001F）；长度按 `Buffer.byteLength`（UTF-8 字节，非码点数）；
  关系比较按 D01 `_in_base_gt` 同款移植：右操作数 ToPrimitive（hint number）→ `JsBigInt`
  按 int 数值比（关系比较允许 BigInt/Number 混比，不抛）→ ToNumber 全文法（trim、
  `0x`/`0o`/`0b`、`Infinity`、十进制；数组 join；对象 valueOf/toString 含映射键形态），
  NaN → false，用户回调异常原样穿出。与 Node v22.23.3 直调 dist 的 25 形态 bound 矩阵
  （`" 256 "` / `"0x100"` / `".1e3"` / `[256]` / valueOf / toString / `256n` / `1n` /
  `true` / `Infinity` 通过；`NaN` / `null` / `undefined` / `"256n"` / `{}` / `false` /
  `-1` / `0n` 不通过；numObj/strObj 无 Python 模型标 N/A）逐形态一致——见
  `test_key_bound_follows_ecmascript_relational_comparison` 与
  `test_key_bound_end_to_end_matches_node_classify_probe`（守卫通过的非安全整数 bound 端到
  端落在 canonical bounds 的 BOUND_EXCEEDED，与 Node classify 直调观察相同）。
- **校验顺序**（:17-28）：登记+键（PIN_MISMATCH）→ 输入编码 → 解码复核 → 资源键
  （INVALID_DEFINITION）→ `make_readback` → 描述符编码/解码 → `descriptorCodec` →
  输入**再次**编码逐字节相同 **且** 适配器仍已登记（对象身份；encode 期间变异 `adapterPin`
  或第三次编码不稳定 → PIN_MISMATCH）。登记检查按对象身份（结构相同的替身不通过，参照
  `adapter-not-registered` 用浅克隆钉住）。
- **路由弱表与真值**（:46,55）：`liveRunners` 是 TS `WeakMap`——键按**对象身份**（不用
  哈希/相等）：值相等的两个不同根各登各的、不可哈希但可弱引用的根可正常登记、同一根二次
  登记抛 `DH_OPERATION_SCOPE`、根被回收由 `weakref` 回调删条目（防 id 复用串号）。
  `executeDurableOperation` 的 `runner ?` 是 **JS 真值判断**：登记假值 runner（`0` / `''` /
  `false` / `null` / `undefined` / `NaN` / `0n`）与未登记一样解析为 `operationUnknown()`；
  真值但不可调用抛 `TypeError('runner is not a function')`（Node 实测文案）。
- **`ref` 冻结**（:22）：`Object.freeze` → 写入抛 `TypeError` 的 `_Frozen` dict（codec/region
  先例）。HYG5 起 `_Frozen` 与 `_FrozenOutcome` 各自声明 `__dh_frozen_mapping__ = True`
  （`is_plain_mapping` 只认自有类标记），保持 TS 普通冻结对象可通过公开 canonical 的接缝。
- **分类守卫**（:38）：`operationId` 与 `original.original.operationId` **JS 严格相等**
  （`!==` 取反：两个 JS number 数值判等——NaN 不等、`+0` == `-0`；其余按 SameValue 形状
  ——对象按身份、bool/BigInt/number 跨类型恒不等。不能用 Python `!=`：dict/list 按值相等、
  `True != 1` 为 False）+ `kind !== 'unknown'` + `receiptRef` 合法键 +
  快照 `COMPLETE` 四条件，任一失败 → PROVIDER_UNKNOWN；先 `snapshot_outcome`（:35）并
  按 `snapshotOutcome`（workflow-managed-runtime.ts:50-51）**冻结外壳与 `reason`**——适配器
  看到的是快照（多余字段丢弃、对象身份不同），不是原 outcome；`value` 业务载荷不递归复制、
  不冻结。适配器对 `status` / `reason.code` 的赋值、更新、严格删除均抛 TypeError 并落
  PROVIDER_UNKNOWN，不能把 UNKNOWN/FAILED 提升为权威结论。`kind === 'unknown'`
  守卫有独立落点：其余三条件全部干净时仅它触发（参照 `adapter-kind-unknown`，Node
  v22.23.3 直调 dist 实测同形输入 → `{kind:'unknown', code:'PROVIDER_UNKNOWN'}`）。
- **undefined ≠ null**（#1986）：`classify` 的 outcome 键**缺失**（`{status:"COMPLETE"}`）→
  快照 FAILED/WORKFLOW_INVALID_OUTCOME → UNKNOWN；`value: null` 是显式提供的值 → 输出
  编码为 `"null"` 并 accepted。intent 输入 `undefined` → CODEC_INVALID；JSON `null` →
  accepted 且 `inputDigest` 为 `"null"` 的 sha256。全部缺失/空值分岔用
  `base.UNDEFINED` 哨兵（含 oracle 还原单例）判断，不用 `None`。

## 已解释差异（两端实测）

以下差异都已两端实测（Node v22.23.3 直调 dist@`7775242a` ↔ Python 3.13.12），没有
「Python 误收」方向的差异：

1. **根对象可弱引用性**（`attach_durable_operations` 唯一真正的表达差异）：TS `WeakMap`
   接受任意对象键；Python 弱表（`id(root) → (weakref.ref, runner)` 身份键）要求键可弱引用。
   实测对照（`test_non_object_roots_match_weakmap_semantics` 与
   `test_runners_table_is_identity_keyed_like_weakmap` 钉住）：
   - 可弱引用对象（含不可哈希的普通数据类实例）：TS hook returned / Python hook returned
     （一致；身份键不用哈希，`test_runners_table_is_identity_keyed_like_weakmap` 钉住值相等
     的不同根各登各的）。
   - dict / list：TS 的 `{}` 普通对象等价物在仓库表达里从来不是普通 dict（canonical JSON、
     清单登记都要求可弱引用或纯数据 dict），而 Python dict 实例不可弱引用 → attach 抛
     `TypeError('Invalid value used as weak map key')`——**TS 接受、Python 拒绝**（保守
     方向）；生产方传入可弱引用的根对象（测试支撑 `_support._Root` 先例，D03 同）。
   - 非对象键（`1` / `"x"` / `null`）：两端都抛 `TypeError`，文案逐字一致（见下）。
   - `execute` 非对象键：两端都返回已解决的 `operation_unknown()`（`WeakMap.get` 非对象键
     得 undefined，不抛错）。
2. **WeakMap 错误文案**（Node v22.23.3 实测，提交 `f0b0ec7b`）：`WeakMap.set` 非对象键
   Node 22.23.3 实测抛 `TypeError: Invalid value used as weak map key`（不是旧文案
   `Invalid value used in weak map`）；Python 按实测文案对齐。`attach(1)` /
   `attach("x")` / `attach(null)` 两端输出逐字一致。
3. **freeze 表达**：TS `Object.freeze(ref)` 后严格模式写入抛 TypeError；Python `_Frozen`
   dict 写入抛 TypeError（观测等价）；`Object.isFrozen` 类检查没有 TS 场景触及，未移植。
4. **快照冻结的 dict 对应物**（RV-D02-1，20 行 Node ↔ Python 矩阵逐项一致）：`_FrozenOutcome`
   冻结外壳与 `reason`，不复制/冻结 `value`。赋值、`update`（`Object.assign` 对应物）与
   `del`（严格 `delete` 对应物）抛 TypeError；`Reflect.deleteProperty` 返回 false、不抛错也
   不改动，映射为 `pop()` 无操作返回 `False`（不是严格 `delete`，后续仍可 accepted）。
   `Object.defineProperty` 把 COMPLETE 的 `status` 重定义为同一个值在 TS 不抛错；Python 没有
   同名 dict API，矩阵按「同值不操作 / 改值走拒绝写入」映射。语义测试另钉住业务 `value`
   保持身份且仍可被可信适配器修改，防止误做深冻结。**非管理 outcome 的回退差异（RV-D02-4）**：
   TS `managedFailure` 回退未 freeze，候选统一冻结；只有非法 outcome 且适配器主动篡改时可观察，
   候选一律 PROVIDER_UNKNOWN（更保守），不复刻 TS 可能把伪造回退提升为 committed 的行为。
5. **Promise → awaitable**：`executeDurableOperation` 返回 Promise；Python 为 `async`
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

- 场景 59 条、4 族（operation-intent 26 / operation-classify 20 / operation-route 11 /
  operation-recovery 2），手工期望 59 条（全部 case 逐条带源码行号 note）；初始 54 条由提交
  `16ef1905`（场景 + 替身白名单 + 录制器 + 手工期望，先于录制）带入；首录提交 `6d0d56bf`
  （两个独立 Node v22.23.3 进程重录 a/b），a/b SHA-256
  `a6a4571e82760e27de08fbfe00e87e5679792b1626d3c486504a5ffb4894347e`（逐字节相同，且与
  预备阶段草稿参照逐字节一致），`manual_mismatch` 为空。
- 送审复核补钉第一轮（`c.kind === 'unknown'` 守卫独立覆盖缺口）：A′ 提交 `0aed11fb` 追加
  场景 `operation-classify/adapter-kind-unknown`（classify mode `unknown-kind`：分类值为
  `{kind:'unknown', operationId 与 original 相等, receiptRef:'receipt-1'}`，快照 COMPLETE，
  只有 :38 的 kind 守卫允许触发）与手工期望（先于录制）；B′ 提交 `af4089c5` 重录 a/b
  `70fafd3443d0e7a0732fcb7dde021c7934acb94d1684a5e07b5fe46d9c0040a1`（原 54 条按 id 逐字节
  不变，新记录追加在文件末尾；手工期望首录即符）。
- 送审复核补钉第二轮（:55 `runner ?` 真值覆盖）：A″ 提交 `879b678b` 追加
  `operation-route/falsy-runner-unknown`（登记假值 runner `false` → 与未登记一样解析为
  `operationUnknown`）与手工期望；首录暴露推导笔误（克隆了裸 outcome 值形，缺 `result`
  包装），CORRECTION 提交 `2d11f49b` 按协议修正（note 追加 `CORRECTION:` 写明原值与
  依据）；B″ 提交 `15b6de53` 重录 a/b，最终 a/b SHA-256
  `ba851a0cb6f89cab1df3cda5925cdb28606e5e25b1a8ca5825d04d6d1a0d7ae4`（逐字节相同；原 55
  条按 id 逐字节不变、相对顺序不变，新记录追加在文件末尾一行；`manual_total: 56`、
  `manual_mismatch` 为空）。每一轮原参照都保留逐字节前缀，录制器 `ts/record.mjs` 必填
  `--sdk`（或 `DH_TS_SDK`），无本机默认路径；manifest.json 每轮重录前删除重建（已存在的
  manifest 会把旧 `families` 原样带过，Node 录制器只在新建时计算 families）。
- 独立 Review RV-D02-1 修复轮（快照冻结）：修复提交 `8284bb6c`；A‴ 提交 `8fc8cb27` 追加
  `adapter-tamper-status-unknown-outcome` / `adapter-tamper-delete-value` /
  `adapter-tamper-reflect-delete-value` 三条声明式场景与手工期望（先于录制、不含参照）；
  B‴ 提交 `a659f928` 由两个独立 Node v22.23.3 进程重录 a/b，SHA-256
  `fb298da9ac091b9da7b83a128ac4347c296711d70a06a68abb3ab107b27c4703`（逐字节相同，
  首录即 `manual_mismatch: []`，无 CORRECTION）。旧 56 条前缀逐字节不变、顺序不变，新 3 条
  追加文件末尾；`manual_total: 59`，族计数 classify 17 → 20。
- **协议留痕勘误（RV-D02-2，保留历史不改写）**：A″ 的首录未单独提交，CORRECTION
  `2d11f49b` 的父提交是 A″，B′ / B″ 提交同时包含测试文件，未严格拆成纯参照提交。原因是
  首轮补录时把场景重放断言与记录收尾放在一起，A″ 又发生手工期望外层 `result` 包装笔误；
  原始手工期望与修正注记留痕完整，确属笔误而非从候选输出反推。A‴ 已按「实现/语义测试 →
  场景+手工期望 → 双录+重放断言」分提交纠正流程。
- `test_reference.py`：59 条逐条 `diff_observation == []`；b 录按族首/中/尾抽查重放
  （含末尾追加行）；关键语义到参照条目的映射断言；恢复场景的幂等身份与计数断言。
- `test_reference_integrity.py`：双录字节一致、manifest 哈希与重算、活文件
  `manual/expectations.json` ↔ 记录内嵌 `manual` 的精确交叉核对（逐条完全相等、键集合
  不多不少、条数 = `manual_total`、重算不符清单 = `manual_mismatch`），以及四种负例自证
  （改 value / 改 note / 删顶层键 / 多顶层键都必须失败）。
- `reference/*.jsonl`、`reference/*.json`、`manual/expectations.json` 均带 `-text`
  git 属性（`.gitattributes`），任何检出都不改写字节。

## 验证入口与实测数字（最终 HEAD 实测）

以下数字在候选树 = 集成树（合并 HYG4 `e5e6fa8c`、再合并 HYG5 `99df91f6` 后叠加
D02 全部修复与 canonical 标记接缝提交）上实测：

- 模块入口（3.13.12，工位 venv）：`python -B -m pytest -q -p no:cacheprovider
  python/tests/operation/` → **128 passed**，0 警告。
- 模块入口（3.12.13，真实 3.12 venv 同包装）：同上 → **128 passed**。
- oracle：`python -B -m pytest -q -p no:cacheprovider python/validation/oracle/` →
  **238 passed**。
- 整树一次收集：`python -B -m pytest -q -p no:cacheprovider python` → **8113 passed**
  （版本分支开工基线 7936 + HYG4 +40 + HYG5 +9 + 本任务 128），0 警告（最终隔离导出实测
  耗时见本段收尾提交与 PR 复核记录）。
- 变异自证：19 个变异（含送审复核两轮）全部被现有测试杀死，无一存活。第一轮 14 个：
  `_js_trim`→`strip()`、`utf8_byte_length`→`len()`、删 NUL 检查、`<=`→`<`、删重编码逐字节
  比较、删再登记检查、删 COMPLETE 守卫、删 operationId 相等守卫、catch 改 rejected、路由
  恒 UNKNOWN、身份域分隔符改 v2、放开重复登记、弱化 UNKNOWN 文案、适配器改看原始
  outcome。第二轮 5 个：`_le_bytes` 改回简化文法（2 条失败）、operationId 改回 Python
  `!=`（1 条失败）、execute 改回 `is None`（3 条失败，含新参照场景）、弱表改回
  `WeakKeyDictionary`（2 条失败）、删 `kind === 'unknown'` 守卫子句（2 条失败，含新参照
  场景）——每个都是「改 → 失败 → 还原 → 通过」实测。RV-D02-1 修复轮新增「取消快照冻结」
  变异：4 个语义测试 + 3 个新参照用例失败，还原后全绿；最终 HEAD 另复跑 Controller 14 项
  回归变异，连同此项 15/15 全部检出。HYG5 合并接缝新增「两个冻结映射标记失效」变异：
  canonical 接缝测试与 intent 成功路径各 1 个失败，还原后全绿；累计本轮复核 16/16。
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
