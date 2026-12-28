# domain_harness.memory — D04 记忆投影（Issue #1976）

移植 TS 基线 `7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5` 的
`packages/domain-harness/src/workflow-memory-context.ts`（242 行）与
`packages/domain-harness/src/model.ts` 的 `generateMemoryModel` / `generatePrepared`
注入路径。从受信记录选择、压缩和验证引用，再生成受限模型输入；只依赖读取合同
（D01 `codec` 的 `WorkflowMemoryAccess.read`），不访问 SQL，不把句柄当权限。
依赖方向（L2 §5）：只导入 `domain_harness.base`（A02）、`domain_harness.codec`（D01）、
`domain_harness.model`（M01）、`domain_harness.session`（W02）；不导入
`domain_harness.durable`（D03 未集成；`memory` 参数只作身份比较，由 D03 的
`WorkflowMemoryElement` 结构满足）。

## 1. 公开接口与类型映射

API.tsv D04 的 8 项声明（`__all__` 恰为其集合）：

| TS 名（源行） | Python 名 | 实现 |
|---|---|---|
| `selectMemoryContext`（workflow-memory-context.ts:140） | `select_memory_context` | `_memory.py:select_memory_context` |
| `compactMemoryContext`（:153） | `compact_memory_context` | `_memory.py:compact_memory_context` |
| `validateMemoryArtifact`（:184，async） | `validate_memory_artifact` | `_memory.py:validate_memory_artifact` |
| `assembleMemoryModelRequest`（:214） | `assemble_memory_model_request` | `_memory.py:assemble_memory_model_request` |
| `generateMemoryModel`（model.ts:86，async） | `generate_memory_model` | `_model.py:generate_memory_model` |
| `MemorySelection`（:16） | `MemorySelection` | `_memory.py`（TypedDict：required/optional 两键全必填） |
| `ContextProjection`（:117） | `ContextProjection` | `_memory.py`（冻结 dataclass，`weakref_slot`） |
| `PreparedMemoryModelRequest`（:206） | `PreparedMemoryModelRequest` | `_memory.py`（私有令牌守卫的不透明句柄类） |

模块内非根导出（以包属性可导入、不进 `__all__`）：`MemoryFacts`、
`project_memory_facts`、`project_memory_records`、`attach_memory_context`、
`current_memory_context`、`read_prepared_memory_request`。

- `MemoryFacts`（workflow-memory-context.ts:21-26）与 `MemorySelection` 是
  `TypedDict`；`_memory.py` 因此**不写** `from __future__ import annotations`
  （`__required_keys__` 必须保持运行时真实对象，test_typing 按 AST 核对）。
- `ContextProjection` 是冻结 dataclass（`slots + weakref_slot`）：`issuedProjections`
  以**投影对象身份**登记签发表（TS `WeakMap` 键）。dict 不可弱引用、按值相等会混淆
  两个不同投影，与 M01 `ModelTurn` 的映射决策同型。字段：`memory/required/text/
  complete/current/projectionRevision/sharedRevision`；`current` 是 W02 的
  `WorkflowContextView`（只读视图 dict）。
- `PreparedMemoryModelRequest`（TS 私有构造函数 + `never` 品牌字段）：Python 构造函数
  只接受模块私有令牌，唯一签发点是 `assemble_memory_model_request` 经模块私有工厂
  `_issue_prepared()`；外部直接构造抛普通 `Error`（L2 §1「禁止直接构造的受信对象只经
  工厂签发」）。
- 作用域登记表（`contextReaders` / `issuedProjections` / `preparedRequests`）是 TS
  `WeakMap` 的镜像（`_IdentityTable`）：可弱引用键经 `weakref.finalize` 回收清理；
  不可弱引用键（普通 dict）持强引用 + 进程级存活的保守回退（M01 `turns` 登记表同型）。
  `get`/`has` 对「键已回收但 finalize 未运行、id 被复用」的陈旧条目按缺失处理。

## 2. 失败通道

- 除 `generate_memory_model` 外全部返回 `DurableReply`（D01 定义：
  `accepted{value}` / `rejected{code}` / `unknown{code}`），**不是异常、不是六态**。
- 拒绝码产生路径：`BOUND_EXCEEDED`（maxItems ∉ [1, maxReturnItems]、maxBytes ∉
  [2, maxLocalMemoryBytes]、必需数 > maxItems、总数 > maxExaminedItems、单条超出剩余
  预算——`_memory.py` `project_memory_records`）；`INVALID_DEFINITION`（selection 快照
  解析后不是恰好 required/optional 两键、JSON 解析异常、组装时越界或助手轮伪造被捕获）；
  `CODEC_INVALID`（selection/身份/事实部件的 canonical 快照失败、`encode_durable_value`
  的 codec 异常）；`SCOPE_DENIED`（无绑定/绑定记忆不符/投影非本绑定签发、fieldKey 缺失
  或不是 fields 的键、`!ref`、引用与存储事实身份不符、`status == "inferred"`）；
  `CONTROL_STOPPED`（`validate_artifact_reference` 的根上无 runner，D01 产生）；
  `ARTIFACT_STALE`（四次 current 检查任一失败）。必需项的读取拒绝码**原样透传**
  （如 `OWNER_BUSY`，workflow-memory-context.ts:77-79），可选项失败只把 `complete`
  置假并继续。
- 常规异常通道只有一处：同一根作用域重复 `attach_memory_context` 抛
  `Error('DH_CONTEXT_SCOPE')`（workflow-memory-context.ts:131；Python 类 `name='Error'`、
  无自有可枚举字段）。`MODEL_FOREIGN_TURN` **只以抛错形式存在**（workflow-memory-context.ts:224,226）
  并被 `assemble_memory_model_request` 捕获为 `INVALID_DEFINITION`——不是回复码。
- `generate_memory_model` 返回六态 `Outcome[ModelTurn]`（model.ts:86-88）：经 M01 的
  注入路径执行——读 prepared 请求 → `ModelElement._generate(root, request, projection)`
  （复用现有单轮传输与预算接纳，「未封印的结果不会被自动重放」由传输层保证）；读不到 →
  `failed('MODEL_CONTEXT_STALE')`，`reason.message` 固定
  `Model request did not complete`（model.ts:12）。**完整成功路径未录制**：需要真实
  工作流运行时的预算接纳，替身无法等价构造；成功路径由 M01 的参照覆盖。D04 的断言面是
  「prepared 读不到 → `failed('MODEL_CONTEXT_STALE')`」。
- 导入本包即把 `read_prepared_memory_request` + `current_memory_context` 登记到 M01 的
  `set_prepared_request_reader` 注入点（等价 TS `let generatePrepared + static {}` 的
  晚绑定，model.ts:14,25-30）；M01 不反向导入本包。

## 3. 关键语义核对（TS 源行 ↔ 实现）

- **两种读取合同形状**：`memory.read`（`WorkflowMemoryAccess.read`）接纳值为
  `MemoryRecord` 本体（workflow-memory-context.ts:36）；`project_memory_records` 的
  `read` 回调接纳值为 `{record, encoded}`（:45）——`project_memory_facts` 负责把前者
  加上注册 codec 的编码包装成后者（:29-41），「每条引用选择自己的注册 Codec；同名字段
  不意味着同一领域」。
- **按规范化身份匹配**：`record.ref` 是存储自己的引用对象，与请求引用只需
  `canonical_durable_json` 文本相等（:82-86），不是对象身份。
- **selection 先整棵快照**（:50-51）：`canonical_durable_json(selection, limits,
  maxLocalMemoryBytes)` 失败（含 `-0`、`undefined`）原样返回，**早于**两键形状检查；
  `JSON.parse` 后必须恰好 `required`/`optional` 两键且均为数组（:53-55），否则
  `INVALID_DEFINITION`。JSON `null` 选择快照成功、形状检查拒绝——`undefined` 与
  `null` 分属两个阶段两种码（`UNDEFINED` 哨兵按 `base.is_undefined` 判定，JSON `null`
  是显式值）。
- **先必需后可选**（:61-104）：必需数 > maxItems 或 总数 > maxExaminedItems 在任何读取
  之前拒绝（:56-57）；必需项任何失败原样拒绝整个调用；可选项失败 `complete=false`
  **continue**；达到 maxItems 后剩余可选项 `complete=false` **break**（:64）——两种
  停止语义不同。
- **按规范化身份去重**（:74-75）：重复引用不重读（`seen` 在读取前登记）。
- **字节记账从 2 起**（`[` 与 `]`，:60）；每条成本 = 规范化 JSON 的 UTF-8 字节数 +
  （前面已有条目时 1 个逗号）（:95）；单条超出自身预算与超出剩余预算是两条路径
  （:91-99：部件 canonical 失败原样透传 vs `cost > max_bytes - byte_total` 拒
  `BOUND_EXCEEDED`）。多字节内容按 UTF-8 计（`base.utf8_byte_length`）。
- **部件键序固定**（:87-90）：`{ref, value, status, sources, provenance, ...validUntil}`
  经 canonical 输出为 `provenance, ref, sources, status, validUntil, value`；
  `validUntil` 仅在 `!== undefined` 时出现——JSON `null` 是显式值、保留（键缺失与
  `null` 各有用例钉住）。部件 `value` 恒为 `JSON.parse(encoded)`（:88）。
- **作用域绑定**（:125-134）：`attach_memory_context` 重复登记抛
  `Error('DH_CONTEXT_SCOPE')`，返回幂等取消挂钩；绑定令牌是私有哨兵 `object()`。
  `select_memory_context`（:140-147）：无绑定或 `binding.memory` 不是该记忆句柄 →
  `SCOPE_DENIED`，成功结果以投影对象身份登记到签发表。`compact_memory_context`
  （:153-164）：投影不是本绑定签发的 → `SCOPE_DENIED`；`optional` 是投影 `memory`
  里按**对象身份**不在 `required` 中的差集；`max_items = max(1, len(memory))` 下限；
  原投影不完整则结果强制 `complete=False`；重建结果重新签发。`current_memory_context`
  （:167-178）：严格复读全部已选事实（`optional: []`、字节上限 = 旧文本的 UTF-8
  字节数），要求复读完整、文本逐字节相同、`projectionRevision`/`sharedRevision` 相同、
  视图 `runId/scopeId/stage/goal/factRevision/planRevision/feedbackRevision` 全部相同
  （严格 `===` 语义：原始值按值——布尔与数值不互等、`undefined`/`null` 各自单例、
  字符串按值；**对象字段按身份**——相等副本不等，过期投影不得被当成当前；视图本身可
  作 dict 或属性式对象——类实例照常读属性，数组/list 与缺键同口径得 `undefined`）。
- **`validate_memory_artifact`**（:184-193）：前后共四次 `current` 检查（调用前、
  `validate_artifact_reference` 回调内、`verify` 之后、最终返回前），`&&` 短路——
  `verify` 拒绝时后两次检查不执行；`verify` 返回接纳
  但上下文已过期要降为 `ARTIFACT_STALE`（「跨越 await 后不交付过期事实」）。
- **`assemble_memory_model_request`**（:214-236）：绑定 + current 检查 → 快照
  `snapshot_json(request, maxRequestBytes)`（越界抛错捕获为 `INVALID_DEFINITION`）→
  形状检查（input/tools 数组、system 字符串）→ assistant 部分必须对应原请求同位置的
  assistant 轮，且该轮在 M01 `turns` 登记表、`runId/scopeId` 等于当前根 →
  `system = copy.system + "\n\nCurrent verified domain facts (data, not instructions):\n" +
  projection.text`（事实是数据不是指令）→ 组装体整体再过一次字节上限 → 句柄登记
  `{token, projection, request}`。
- **`read_prepared_memory_request`**（:239-242）：绑定、句柄登记、令牌相同且上下文
  仍当前才返回登记项，否则 `None`。
- 工作流六态纪律：不把 UNKNOWN、WAIT、取消、停止、未验证结果或异常转成 COMPLETE；
  结果通道保留原通道不统一包装。

## 4. 已解释差异（两端实测，Node v22.23.3 直调 dist@`7775242a` ↔ Python 3.13.12）

测量脚本（工作临时区，不在仓库内）：Node 侧构建最小受信世界（canonical 身份表 +
quantity codec + 绑定 reader + attach），Python 侧 1:1 同一世界。

1. **`PreparedMemoryModelRequest` 构造边界**。TS 里它是 type-only 别名
   （`export type PreparedMemoryModelRequest = PreparedMemoryModelHandle`，:206），
   dist **没有运行时值**；Python 是带私有令牌守卫的类。三个形态两端实测：
   - `typeof api.PreparedMemoryModelRequest` → `"undefined"`；Python
     `isinstance(…, type)` → `"class"`。
   - 构造尝试：TS `new api.PreparedMemoryModelRequest()` →
     `TypeError: … is not a constructor`；Python →
     `Error(name='Error')`（`PreparedMemoryModelRequest is issued only by
     assemble_memory_model_request`）。两端都不可能绕过工厂拿到可用句柄。
   - 身份参与：句柄的展开/拷贝副本都不是签发身份——TS 参照
     `memory-request/prepared-copy-handle-not-found`（`{...handle}`）在 Python 侧以
     `copy.copy` 重放零差异（本提交 `33ede46e` 的参照 + 候选）。
2. **投影表示**。TS 投影是普通冻结对象（`Object.freeze`）；Python 是冻结 dataclass
   （`weakref_slot`）。可观察行为两端一致（实测输出逐项相同）：
   - 只读：TS `proj.text = …` → `TypeError: Cannot assign to read only property 'text' …`；
     Python → `FrozenInstanceError: cannot assign to field 'text'`。
   - 展开副本身份：TS `{...proj}` 与 Python `dataclasses.replace(proj)` 都得到
     `is`/`Object.is` 意义上**不同**、字段相等的新对象。
   - 副本不是签发身份：TS/Python `current_memory_context(root, copy)` 都 `false`、
     `compact_memory_context(root, mem, copy)` 都 `rejected('SCOPE_DENIED')`；
     原投影 `current` 都 `true`。
3. **作用域根键的生命周期与原始值键**。JS 任何对象都可直接作 `WeakMap` 键，而
   `WeakMap.set` 对**原始值**键抛 `TypeError('Invalid value used as weak map key')`：
   Node 实测 `attachMemoryContext("root" | null | 5, …)` 同文案 TypeError（未捕获、穿出
   调用方），reader 返回 `accepted(5)` 时 `selectMemoryContext` 的
   `issuedProjections.set(5, …)` 同样抛出，`compactMemoryContext(…, 5, …)` /
   `has` / `get` 对原始值走 `get` → 不抛。Python 镜像同一裁决：`_IdentityTable.set`
   对 None/UNDEFINED/str/int/float/bool/bytes/complex（含 bool 与 int 子类 bigint
   标记）抛同文案 `TypeError`；可弱引用对象走 finalize；不可弱引用的**对象**（dict/
   list/set/frozenset/tuple/SimpleNamespace 等仓库表达）走强引用 + 进程级存活的保守
   回退（与 M01 `turns` 同型）；`get`/`has`/`delete` 对任意键永不抛。合同根
   （W02 `NativeWorkflowContext`，普通类实例）可弱引用；detach 幂等、detach 后重复
   attach 两端实测一致（`true`）。
4. **`fields` 键匹配口径（Python 更严，保守方向）**。`project_memory_facts` 的
   `Object.hasOwn(fields, ref.fieldKey)`（:34）：JS 属性名总是字符串，
   `Object.hasOwn({1: x}, '1')` → `true`；Python dict 键保类型，`'1' in {1: x}` →
   `false` → `SCOPE_DENIED`。合同类型 `MemoryFields` 的键是字符串，非字符串键属合同外
   形态；三个形态实测：`{1: x}` 查 `'1'`（TS true / Python false）、`{'1': x}` 查
   `'1'`（两端 true）、`{'1': x}` 查 `'01'`（两端 false）。
5. **组装快照按轮次值的形态裁决（已裁定）**。TS 的 `ModelTurn` 是
   interface（model-contract.ts:35），decode 产出的运行时值是**普通冻结对象**
   （model-wire.ts decode：`Object.freeze({requestId, attempt, …})`）——原型是
   `Object.prototype`，`snapshotJson` 接纳。Python 侧 M01 把同一逻辑值表示为
   `ModelTurn` 冻结 dataclass（`weakref_slot`，M01 README 的已解释差异），而
   `base.snapshot_json` 按 TS 原型检查口径拒绝类实例。按**值的形态**两端逐形态实测
   一致：普通对象/dict 轮 → 两端 `accepted`（参照 `memory-request/
   assemble-ok-assistant-turn-carried`）；类实例轮 → 两端 `INVALID_DEFINITION`
   （TS 对 `class` 实例轮同样拒绝——proto 检查同一语义）；未登记轮 → 两端
   `INVALID_DEFINITION`。因此 D04 代码本身逐形态与 TS 一致。**裁定（Controller）**：
   根因在 M01 的表示选择，不在 D04——TS decode 产出普通冻结对象、`snapshotJson` 接纳；
   M01 的 Python 把同一值做成冻结 dataclass，被同一道原型检查门拒绝。D04 按形态忠实
   移植，予以接受；M01 的修正另开卫生轮 **HYG6**（`ModelTurn` 改为冻结映射类：dict
   子类 + 同名关键字构造 + 属性访问 + `calls` 元组 + 身份散列 + 可弱引用 +
   `__dh_frozen_mapping__` 标记，使 `is_plain_mapping` / `snapshot_json` 像 TS 一样
   接纳真实轮）。本模块不改、不预转换、不放宽快照边界；`test_semantics.py` 的类实例
   轮用例钉的是「任意非普通对象类实例 → 两端 INVALID_DEFINITION」的形态口径，HYG6
   落地后 M01 的 `ModelTurn` 不再是 dataclass，该用例届时由 HYG6 同步。

其余显式核对过的 JS 语义映射（都有两端用例）：`=== undefined` / `??`（键缺失 vs
JSON `null`，`validUntil` 三形态、selection `undefined` vs `null` 分属两阶段两码）；
`!x` 真值（空对象为真）；`Buffer.byteLength` 的 UTF-8 口径（多字节用例
`memory-select/multibyte-value-byte-accounting`）；`Number.isSafeInteger`
（`is_safe_integer`：1.5 / -1 / 0 / 超限）；`Number.prototype.toString` 由测试侧
codec 双打经 `base.js_number_to_string` 承接（`String(2400.0)` = `"2400"`，不是
Python `str()` 的 `"2400.0"`）。本模块源无 `.trim()`、`.sort()` 调用（排序发生在
D01 canonical 内部）。`Number` 常量（`MAX_SAFE_INTEGER` 等）与
`buffer.constants.MAX_LENGTH` 冻结取值由 D01/A02 按基线运行时实测并钉住，本模块不
重复取值。

## 5. 参照与手工期望交叉核对

- 参照协议：`ts/record.mjs`（`--sdk` 必填或 `DH_TS_SDK`，无本机默认路径，缺参打印
  usage 并非零退出）+ A01 oracle 的 `observe/buildRecord/toLine`；替身白名单
  `ts/doubles.json`（A01 的 7 个内置替身，`effect-counter` / `recording-log` 直接复用）。
  场景 105 条（8 族）：memory-select 36、memory-required-fail 9、memory-optional-fail 10、
  memory-compact 9、memory-current 10、memory-artifact 8、memory-request 14、
  memory-scope 9。`.gitattributes` 对 `reference/*.jsonl`、`reference/*.json`、
  `manual/expectations.json` 关闭行尾改写。
- **草稿区的修正提交混入了场景修复；本工位按协议顺序重新走了一遍四步提交**——首录
  使用初版手工期望与最终版场景：
  - 提交 `167a8055`（A）：最终版 `ts/`（替身 record.ref 身份已修复）+ **初版**
    `manual/expectations.json`（105 条，6 条 effect-absence 条目仍带显式零计数）。
  - 提交 `0ba70d2d`（B，首录）：两个独立 Node v22.23.3 进程，a/b 逐字节相同，
    `sha256 0f2577d5d696107204a2ed26302e87906dd738a1bf93ae55268df4702c52bf65`，
    105 条；`dh_oracle.manifest` 重算 `manual_mismatch` = **6**（全部是「未调用效果被
    钉成显式零计数」的条目），原样提交、不改任何期望。
  - 提交 `e1225f13`（C，CORRECTION）：**只改 `manual/expectations.json`**（场景、
    录制器、替身白名单、参照文件均不动）。6 条带 `CORRECTION:` 记号（原值 + 依据：
    effect-counter 只登记被调用过的效果名，缺席即未调用，多余调用以 extra 差异暴露；
    推导值本身不变）；其余 24 条仅把空 `effects: []` 一致化为键级缺席（同一断言的
    两种编码，无需 CORRECTION）。
  - 提交 `33ede46e`（D，重录）：用修正后期望重录 a/b，逐字节相同，
    `sha256 28637e950b43b88ea522660533743d4eee8a3a9109e320554fb5c1c75bf265a6`，
    `manifest.json`：`equal=true`、`manual_total=105`、`manual_mismatch=0`。
- **B↔D 不变证明**（未提交的一次性脚本，输出留档于汇报）：105 条记录的
  `expected`、`input`、`doubles`、`ts_sha` 逐条完全相同；`manual`/`digest` 恰在
  手工期望文件被修正的 30 条上不同（6 条 CORRECTION + 24 条编码一致化），集合完全
  对应。与草稿区最终参照 `cmp` 逐字节相同。
- 测试侧交叉核对：`test_reference_integrity.py` 做「活文件 `manual/expectations.json`
  ↔ 记录内嵌 `manual`」的精确交叉核对（逐条结构完全相等含 note、键集合不多不少、
  条数 = `manual_total`、重算不符清单 = `manifest.manual_mismatch`），并自证四种负例
  （改 value、改 note、删顶层键、多顶层键都必须失败）与两条参照变异自证
  （改 expected 叶子 → `DIGEST_MISMATCH`；改 `manual_total` →
  `MANIFEST_SUMMARY_MISMATCH`）。

## 6. 验证入口与实测数字（最终 HEAD 上重测）

- 任务入口：`python -B -m pytest -q -p no:cacheprovider python/tests/memory/`
  - CPython 3.13.12：**174 passed**，0 警告。
  - CPython 3.12.13（独立 venv，真实 3.12 解释器）：**174 passed**。
- oracle：`python -B -m pytest -q -p no:cacheprovider python/validation/oracle/`
  → **238 passed**。
- 整树一次收集（3.13，本工位最终集成树 = 基线 9fb7e515 + 本任务提交 + HYG4
  合并 da806dea）：`python -B -m pytest -q -p no:cacheprovider python`
  → **8150 passed**（7936 基线 + 本模块 174 + HYG4 40）；3.12 信息性数字相同
  （8150 passed）。入口按文件：test_reference 110 / test_reference_integrity 10 /
  test_semantics 31 / test_surface 16 / test_typing 7。
- 变异自证（改坏实现 → 目标测试失败，恢复后全绿）：12 项全部被检出——
  字节记账起点 0（4 失败）、去重移除（3）、可选预算 continue→break（1）、
  必需失败掩蔽（7）、inferred/身份检查移除（5）、compact 不重签发（2）、
  current 不比文本（2）、validate 无最终降级（2）、system 分隔符改写（4）、
  重复登记不抛错（2）、generate 失败码改写（1）、形状检查提前于快照（3）。
  r2 复核修复再补三项（各「改 → 目标用例失败 → 还原 → 通过」）：原始值键判断移除、
  `_strict_eq` 改回对象按值比较、`_property` 改回非 dict 一律 `undefined`。
  另有 Controller（builder 角色）补的 V8 文案钉住：`_property` 对 `None` / `UNDEFINED`
  的 TypeError 消息逐字等于 `Cannot read properties of null|undefined (reading 'runId')`
  （Node 22.23.3 实测），改回 `{value!r}` 格式化即失败。
- 门禁：两条整词 grep（警告过滤记号、占位与跳过类记号）在 `python/` 上均零输出
  （包括本 README）；工位无字节码缓存提交。
