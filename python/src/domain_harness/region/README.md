# domain_harness.region — 槽位与动态区域（W03，Issue #1973）

移植固定 TS 基线 `7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5` 的五个文件：
`workflow-slots.ts`、`workflow-capabilities.ts`、`workflow-region-contract.ts`、
`workflow-region-proposal.ts`、`workflow-region.ts`。冻结合同见
`docs/implementation/python/0.1.0/{L3.md,L2.md,API.tsv}`（`task == "W03"`）。

## 公开接口与类型映射

`__all__` 恰为 API.tsv 的 16 项声明（运行值 4 / 类型 12）：

| TS | Python | 形态 |
|---|---|---|
| `createWorkflowSlot` | `create_workflow_slot` | 同步工厂（workflow-slots.ts:53） |
| `bindWorkflowFunction` | `bind_workflow_function` | 同步工厂（workflow-capabilities.ts:121） |
| `bindWorkflowRegion` | `bind_workflow_region` | 同步工厂（workflow-capabilities.ts:130） |
| `runWorkflowRegion` | `run_workflow_region` | async（TS `Promise`，workflow-region.ts:663） |
| 12 项类型 | `WorkflowSlot` / `WorkflowSlotReader` / `WorkflowSlotWriter` / `WorkflowSlotBinding` / `WorkflowNodeProposal` / `WorkflowEdit` / `WorkflowRegionProposal` / `WorkflowRegionLimits` / `WorkflowRegionView` / `WorkflowFunctionBinding` / `WorkflowCapability` / `WorkflowRegionDefinition` | `_contract.py`：`TypedDict` / `Protocol` / `TypeAlias` |

模块划分（TS 文件 → Python 子模块）：

- `_slots.py` ← workflow-slots.ts：`create_workflow_slot`、`slot_declarations`、
  `SlotLeaseScope`（frame/execute/entriesCurrent/literal/retain/viewLease/read/write/
  resultEntries/contextEntries）。
- `_capabilities.py` ← workflow-capabilities.ts：`bind_workflow_function`、
  `bind_workflow_region`、内部接缝 `capability_data` / `invoke_capability`。
- `_proposal.py` ← workflow-region-proposal.ts：内部接缝 `candidate` / `node_proposal` /
  `proposal`。
- `_region.py` ← workflow-region.ts：`run_workflow_region`、内部入口
  `run_declared_workflow_region`（D01/D02/D03 复用）、`Region` 运行时。
- `_contract.py` ← workflow-region-contract.ts 的 12 项类型。

内部入口（不在 16 项里，后续任务从已集成结果 import）：
`region._region.run_declared_workflow_region`、`region._capabilities.capability_data` /
`invoke_capability`、`region._slots.SlotLeaseScope` / `slot_declarations`、
`region._proposal.candidate` / `node_proposal` / `proposal`。

只 import 已集成模块、不重写其语义：W02（`session` 的 `StandardWorkflowSession`、
`NativeWorkflowContext`、`execute_bound_node`、`region_operation`、`borrow_region_scope`、
`guard_bound_factory`、`capture_region_structure`、`region_disposition`、
`verify_region_proofs`、`region_replay_safe`、`prepare_region_proofs`、
`prepay_region_proofs`、`region_observation_sequence`、`has_flow_decision`、
`managed_failure`、`snapshot_outcome`、`json_stringify`、`valid`、`lease_scan_work`、
`knowledge_scan_work`、`safe_detail`、`PredecessorFence`、`BoundNodePreparation`）、
M01（`model._wire` 的 `begin_model_plan` / `end_model_plan` / `model_plan` /
`register_model_json` / `is_model_json` / `consume_model_json` / `consumed_model_origin`）、
I01（`decision` 的 `resolve_evidence` / `invalidate_evidence` / `opaque_id` / `valid_limit`
/ `dense`）、semantic-data 与 I02（`interaction.InteractionElement`）。

## 失败通道（三通道分离）

- **受控 FAILED**：`fail(code)` = `managedFailure(code)`；默认码
  `WORKFLOW_SLOT_INVALID`（slots）、`WORKFLOW_BINDING_INVALID`（capabilities）、
  `WORKFLOW_REGION_INVALID`（region）。
- **同步异常**：守卫/定义/布局/提案解析的构造期 throw（`_RegionError` /
  `_ProposalError`，message 即停止码）——在区域边界（`region_operation` 的 try/except
  或 `guard_bound_factory`）被吞成 `WORKFLOW_REGION_INVALID` /
  `WORKFLOW_BINDING_INVALID`，或穿透到节点 envelope。
- **明文 UNKNOWN**：`stale()` = `{status: 'UNKNOWN', reason: {code:
  'WORKFLOW_REGION_STALE', message: 'Current region obligations not accepted'}}`
  （workflow-region.ts:22）——保持 UNKNOWN，绝不转 FAILED/COMPLETE。

任何失败、未知、取消、未验证结果都不是 COMPLETE。测试对
`region-failure-channels/stale-wrong-fact-revision` 断言记录状态是 UNKNOWN。

## 关键语义核对（源码行号）

- epoch 校验是 `valid(n, max) = Number.isSafeInteger(n) && n >= 0 && n <= max`
  （workflow-managed-runtime.ts:27 → `session._resource.valid`）：**epoch = 0 合法**
  （CTRL-ERR-10，以源码为准）；非整数（1.5）抛 `WORKFLOW_SLOT_CURRENTNESS`。
- `runDeclaredWorkflowRegion`（workflow-region.ts:668）定义校验失败直接返回
  `FAILED` / `WORKFLOW_REGION_INVALID`（:677、:694 的 `fail()`，默认码 :21）——
  不是「COMPLETE 包装」（CTRL-ERR-10）；Python 内部入口
  `run_declared_workflow_region(root, definition, input, occurrence_id, capture)`。
- 模型输出标记走 `model-wire` 的 `register_model_json` + `model_plan`（TS 参照侧
  `registerModelJson` + `modelPlan`），Python 侧为 `domain_harness.model._wire`
  内部函数，不是根导出；区域只接纳已消费且来源匹配的模型 json。
- `stale()` 的三条触发线：edit 的 runId/regionId/planRevision/factRevision 不符
  （:360）、choose 的 `frame.epoch !== factRevision`（:540）、execute 预备的
  义务/数据流不当前（:443）。
- 资源票务公式逐项照抄 :104-113 与各阶段公式（refresh/probe/choose/edit/execute/finish/
  feedback）；每阶段结束 `validate(now)` 重检 `obligationsCurrent(now)`。
- 编辑批次在 `commit` 前只改副本（:361-415）：任何校验失败时区域状态、revision、
  事件轨迹保持不变（`region-proposal/invalid-batch-atomic` 参照钉住）。
- 视图元数据字节上限只算结构名称（:166-168），不含 knowledge 与 reader。
- 能力身份按对象同一性（`WeakKeyDictionary` + 身份哈希 `_Frozen`），不按名称查找；
  `slotDeclarations` 接受 `__proto__` 键名（TS-OBS-6，`region-slot/declarations/proto-key`
  参照记录 size=1）。
- `sync()`（workflow-slots.ts:14-22）：async 函数回调抛 `WORKFLOW_SLOT_ASYNC`；
  返回 awaitable 的回调先安静消费（协程 `close()`，不留 "never awaited" 警告）再抛。
- 字符串口径：`trim()` 用模块私有 `_JS_TRIM_CHARS`（ECMAScript 集合，≠ Python
  `strip()`）；长度按 UTF-16 码元（`base._utf.utf16_length`）；字节按 UTF-8
  （`base._utf.utf8_byte_length`）。语义测试钉住 U+FEFF / U+0085 / U+001C–U+001F /
  非 BMP emoji 四类边界，每类改回 `strip()` / `len()` 即失败。
- `undefined ≠ null`（#1986 RV2-W02-3 / RV-I02-1）：TS `=== undefined`、`?? x` 与
  可选字段键缺失一律用 `base` 的 `UNDEFINED` 哨兵判断（如 `_proposal` 的
  `before/initial`、`_capabilities` 的 `model`、`_slots` 的 `validity`/`asOf`）；
  JSON `null` 是显式值，走它自己的路径（抛 TypeError 或拒绝）。TS 声明为 `void`
  的宿主回调（如 `onPrompt`）返回 `None` 即 void——`None` 只在「数据」上表示
  JSON `null`。
- JSON 字节序列化复用 session/base 的 JS 口径（CTRL-OBS-9）：`json_stringify` /
  `json_quote`（`captureStructure` 的 `JSON.stringify`、`_edit` 的 rebind 文本比较、
  `_view` 的元数据字节上限），不另写 `json.dumps` / `repr`。
- 宿主知识条目的属性读取是 JS 语义（HYG4 A1/A3，workflow-region.ts:270/290、
  workflow-capabilities.ts:64-65）：``r.key`` / ``r.accepts`` 对 ``null`` /
  ``undefined`` 条目抛 V8 同文案 ``TypeError``（经 region_operation 收敛为
  ``WORKFLOW_REGION_INVALID``）；非映射条目（数组 / 原始值装箱读取）静默为
  ``UNDEFINED``（随后走 ``WORKFLOW_REGION_KNOWLEDGE``）；``accepts`` 的可迭代性按
  JS（有 ``@@iterator``）判定——JS 普通对象（Python ``dict`` 镜像）不可迭代，
  字符串按码点展开（``_capabilities._read_js_prop`` / ``_js_spread_items``，
  Node v22.23.3 逐形态实测）。

## 已解释差异（TS → Python）

1. **`Object.freeze` → `_Frozen`**（`_common.py`）：拒绝写入的 `dict` 子类，
   `__hash__` 按对象身份，支持 `weakref`（`database._durable._FrozenOptions` 先例）。
   冻结数组以 `tuple` 表达。原因：`MappingProxyType` 不可弱引用也不可哈希，而 W03
   的 `WeakSet`/`WeakMap`/`Set` 全部按对象身份登记。
2. **访问器属性拒绝（workflow-slots.ts:91 `!d || !('value' in d)`）**：Python dict 键
   全部是自有数据属性；带 `property` 的类实例不是普通对象，由 `is_plain_object` 门
   先行拒绝（同一停止码 `WORKFLOW_SLOT_INVALID`，可观察行为一致）。
3. **TS-OBS-6（照 TS 实际行为复刻）**：返回 awaitable 的回调其
   `WORKFLOW_SLOT_ASYNC` 在 `execute` 的 catch 被吞成 `WORKFLOW_SLOT_INVALID`
   （async 函数回调才是原样 ASYNC）；proposal/编辑层的细粒度码在区域边界塌缩为
   `WORKFLOW_REGION_INVALID`（`region-failure-channels/sync-throw-swallowed/*`
   参照钉住）；`slotDeclarations` 接受 `__proto__` 键名；公开签名
   `runWorkflowRegion` 不转发子证明 → region encode 处 `WORKFLOW_CHILD_PROVENANCE`
   （workflow-capabilities.ts:95，`region-bind/region-runner-proof-required` 参照钉住）。
4. **viewLease 与 read 的 LIMIT 码不同通道**（workflow-slots.ts:200 vs 228）：
   `view_lease` 的 `WORKFLOW_SLOT_LIMIT` 以同步异常穿出；`read` 的 `reader.read`
   超限回调内返回 Outcome `WORKFLOW_SLOT_LIMIT`，整体 Outcome 收敛为
   `WORKFLOW_SLOT_CURRENTNESS`。
5. **M01 提案表的寿命（#1986 RV-M01-5，Controller 裁定为已解释差异）**：TS 的模型
   提案表以 json 值对象为 WeakMap 键；Python（M01）的登记表以**可弱引用的
   `ModelTurn` dataclass**（`domain_harness.model.ModelTurn`）为弱引用锚——turn 被
   回收（`del` + GC）后登记表条目随之消失，带模型标记的 JSON 不再被接纳
   （`consume_model_json` 返回 False）。W03 在 `choose`（`source == 'model'`）把模型
   产出的 json 交给 `consume_model_json` 时，登记侧（测试驱动与生产适配器）必须
   保留拿到提案时的那个 `ModelTurn` 对象本身（不要只保留 `turn.json`）；
   `region_test_support` 把每次 `register_model_json` 的**真 `ModelTurn`** 保存在
   `RegionEnv.turns` 贯穿用例（该保留是**载重的**：去掉后区域运行中提案即失效，
   `region-run/async-refresh-*` 之外的 `region-model/model-plan-success` 参照会失败）；
   `test_model_turn_lifetime_held_turn_keeps_proposal_usable` 以真 `ModelTurn` 钉住
   「持有 turn → 提案可用 / 释放 turn + `gc.collect()` → 提案失效」两个方向。
6. **请求体 / 观察元数据的 JSON 字节口径（#1986 CTRL-OBS-9）**：W03 需要字节精确
   序列化处一律复用 session/base 的 JS 口径（`json_stringify` / `json_quote`），
   不另写 `json.dumps` / `repr`。
7. **async 回调的同步前缀必须在租约内显式启动（RV-W03-1）**：JS async 函数一调用
   就同步执行到首个 await；Python 协程创建不执行函数体——`refresh` 的写回调对协程
   以 `send(None)` 在写租约内启动同步前缀（同步前缀 put 成功），挂起后的剩余部分经
   `asyncio.ensure_future` 交给事件循环（挂起协程 `cr_await` 非空，直接 `await` 会
   抛 "coroutine is being awaited already"）。async 函数在首个 await 前抛出等价于
   rejected promise → `.catch(() => fail())` → `WORKFLOW_REGION_INVALID`；同步回调
   的抛出无 catch、穿出 execute → `WORKFLOW_SLOT_CLOSED`（RV-W03-2）。其余回调
   （`plan` / `admit` / `canSkip` / `canRebind` / `complete`）在 `withView` 内同步
   调用、不在写租约内，`await` 后的时序与 TS 一致，无同类时序差。
8. **W02 节点绑定的混合接缝**：`execute_bound_node` 的 runner 读 `binding["input"]`
   （dict 键），节点接纳/执行内部读属性（`binding.maxBindings` 等）；W03 以
   `_HybridBinding`（dict 子类 + 同名属性）同时满足两者。
9. **`admit_node` 的 `requiredKnowledge` 须为 `list`**：W02 以
   `isinstance(required, list)` 校验节点声明；`node_snapshot` 保持 `list`（逐项
   `_Frozen`），TS 的「冻结数组」语义由逐项冻结表达。
10. **`predecessorFence` 复用 W02 的 `PredecessorFence` 数据类**：节点接纳以属性
    （`.work` / `.check`）读取 fence，不自造 dict 形状。
11. **TS `.trim()` / `.length` 口径**：ECMAScript trim 空白集合与 Python `strip()`
    互有出入（去 U+FEFF、留 U+0085 与 U+001C–U+001F）；字符串长度按 UTF-16 码元。
    语义测试钉住四类边界。
12. **`read()` 的 `seen` 按身份去重**（RV-W03-7 对齐）：TS `Set<SlotEntry>` 按
    对象身份（workflow-slots.ts:223,247）；Python 以 `id()` 键登记。内容相等的不同
    entry 在值相等去重下会被误并（当前不可观察，按 TS 直接对齐）。
13. **数组判定接受 `(list, tuple)` 是冻结数组表达的必然结果**（HYG4 A2，不改行为）：
    TS 侧判定是 `Array.isArray`（workflow-slots.ts:351 的 `keys`、
    workflow-region-proposal.ts:21 的 `list`），而 TS 类型与冻结不改变该判定——
    `slotEvidence` 声明为 `readonly string[]`（workflow-slots.ts:329），
    `Object.freeze(['a'])` 仍 `Array.isArray === true`（Node v22.23.3 实测）。
    Python 冻结数组的表达是 `tuple`（`_common.freeze`；`domain_harness.base` 没有
    freeze），因此同一判定必须同时接受 `list`（未冻结 JSON 数组）与 `tuple`
    （冻结数组）。内部路径实际传入 tuple：`proposal` / `node_proposal` 都先经
    `candidate` 深拷贝（数组冻结为 tuple），即 `_region.initLayout` 的
    `node_proposal(candidate(...))` 与 `proposal` 的 `o = _object(candidate(...))`
    → `_list(o["edits"])`；`context_entries` 的 `keys_list` 来自可信 refresh 回调
    返回值（宿主按冻结惯例返回即得 tuple，`_region.refresh` 原样转发）。
    JSON 面不可达：这两处都不是 JSON 文本解析入口（`candidate` 边界先把 JSON
    `list` 转成 tuple；`slotEvidence` 不是文本解析产物），纯 JSON 输入只会产生
    `list`。

14. **`_read_js_prop` 与 typed `limit_value` 的属性读取口径不同（RV-HYG4-1，方向 fail-closed）**：本模块 `_read_js_prop` 对非 dict 对象一律返回 `UNDEFINED`（随后按缺键处理），而 typed（`typed/_element.py` 的 `limit_value`）对其它对象用`getattr(obj, name, UNDEFINED)`——两处口径不同是有意的：region 的知识条目来自 JSON 面（dict），非 dict 条目按缺键走 fail-closed；typed 的对象面更宽。两种口径各自与其模块的参照一致。
15. **`_js_spread_items` 的可迭代面宽于 README 枚举（RV-HYG4-2）**：除数组/字符串外，实现实际接纳任何带 `__iter__` 的对象（`bytes`、`dict.keys()`、`range`、自定义迭代器）——TS 的展开语义（`[...x]`）同样接纳一切可迭代对象，该实现宽于早先 README 的枚举列举，行为无 TS 对应物的差异；此处补记以文档为准。**例外**：`dict` 虽有 `__iter__`，实现按 JS 普通对象不可迭代显式排除（`_capabilities.py:128-129`）。

## 参照与手工期望交叉核对

参照由 `python/tests/region/ts/record.mjs`（`--sdk` 必填或环境变量 `DH_TS_SDK`，
无本机默认路径）在 Node v22.23.3 下两次独立录制：`reference/ts-record-a.jsonl` 与
`ts-record-b.jsonl` 逐字节相同（sha256 见任务汇报；第二轮 B′ 录制为
`895430f317f36d8b28c703dec1262e0b8ff44d0ad183a4a7daf125c2bb1dfcb2`），170 条、8 族
（region-slot 23 / region-slot-write 16 / region-slot-read 35 / region-bind 17 /
region-run 18 / region-proposal 47 / region-model 8 / region-failure-channels 6）。

第一轮协议四步提交：**首录**（提交 `eaae3931`，使用初版手工期望，26 条不符原样保存在
`manifest.json` 的 `manual_mismatch`）→ **CORRECTION**（提交 `84442cf8`，仅替换
`manual/expectations.json`，26 条受影响条目的 `note` 末尾追加 `CORRECTION:` 说明原
值形状错误、推导值不变与依据）→ **重录**（提交 `60186dec`，`manual_mismatch: []`）。
草稿区的首录没有保留在 git 历史里；正式工位按协议顺序重新走了一遍四步提交，首录
使用初版手工期望与最终版场景。

第二轮叠加（RV-W03-1..4）：提交 `5ab4569a`（A′：+6 场景与初版期望，先于录制）→
提交 `3a625328`（B′：170 条重录；相对第一轮记录，原 164 条**逐条逐字节相同**、相对
顺序不变）→ CORRECTION（`put-conflicts/twice` 的 note 机制归因更正：maxBindings=1
下第二次 put 命中的是 `++count` LIMIT 分支而非 `values.has(name)`；期望值不变）→
重录。第一轮 26 条 CORRECTION 与本轮 twice note CORRECTION 均为 note/形状修正。

交叉核对（`python/tests/region/test_reference_integrity.py`）：

- a/b 逐字节一致、`.gitattributes`（`reference/*.jsonl -text`、`reference/*.json -text`、
  `manual/expectations.json -text`）保护字节。
- `manifest.json` 经 `dh_oracle.manifest.verify_manifest` 重校 sha256；
  `families` 与 a（及 b）记录按 `record.scenario` 统计的直方图逐项相等、各项之和 =
  记录条数 = manifest 的 cases（#1986 CTRL-OBS-15）；两条注入负例自证：某族计数 −1
  与总数不变的两族互挪都必须失败。
- 活文件 `manual/expectations.json` ↔ 记录内嵌 `manual` 精确相等（写法参照 I01 的
  `test_live_manual_file_equals_embedded_manual_exactly`），四种负例自证（改 value、
  改 note、删顶层键、多顶层键都必须失败）。

## 验证入口与实测数字

- 任务入口：`python -m pytest -q python/tests/region/` → 见任务汇报实测数字
  （Python 3.13.12；含 170 条参照、完整性、表面、语义、类型）。
- oracle：`python -m pytest -q python/validation/oracle/` → 238 passed。
- 整树一次收集：`python -m pytest -q python` → 全绿、0 警告。
- Python 3.12：任务入口在 3.12 venv 复跑（见任务汇报实测数字）；写集无 3.13 专有
  标准库 API。
