# domain_harness.session — 会话和预算（W02 · Issue #1968）

移植 TS 基线 `7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5` 的五个文件：

- `workflow-managed-contract.ts` → `_types.py`（纯类型）
- `workflow-resource-control.ts` → `_resource.py`（账本/票据/时钟）
- `workflow-managed-runtime.ts` → `_runtime.py`（ManagedRuntime）
- `workflow-managed-node.ts` → `_node.py`（节点准入与执行）
- `native-workflow-composition.ts` → `_composition.py`（组合层与根导出）

根导出恰为 API.tsv W02 的 22 项：运行值 4（`NativeWorkflowContext`、`StandardWorkflowSession`、
`route_workflow_outcome`、`run_recognition_handling`），类型 18。资源原语、ManagedRuntime、
节点执行器为内部接缝，通过 `domain_harness.session` 的私有子模块提供，不进入
`domain_harness` 顶层包根导出。依赖方向仅指向已完成前置（`base`/`actor`/`decision`），未新增
第三方运行依赖。

## 验证入口

```
python -m pytest -q python/tests/session/
```

实测（3.13.12，Windows，HYG2-A 轮 + version/python-v0.1.0@1f96e237 合并后）：
`python/tests/session/` 492 passed、0 警告、约 5s；`python/validation/oracle/` 238 passed；
整树用 `python -m pytest -q -p no:cacheprovider python` 一次收集。整树项数随版本分支每次集成变化，以命令的实际输出为准，不在本 README 固定。

## TS 参照与手工期望交叉核对

- 参照：`python/tests/session/reference/ts-record-a|b.jsonl`（190 条 = 首轮 160 + 第二轮 16 +
  RV2-W02-6 轮 4 + HYG2 轮 8 + HYG2-A1 轮 2，a/b 逐字节相同，sha256
  `8191aec1abb5b0c1a9deb1cb42c8b5f4de820e9436e3ecba6f51b085b4fc56e7`；族直方图 route 19 /
  recognition 22 / context 40 / resource 14 / node 36 / runtime 47 / model 12）。HYG2 轮按
  两步协议：A `ffd7c471`（8 条 control null 形态用例 + 初版手工期望，先于录制、不动
  `reference/`）→ B `079e78ea`（两个独立 Node v22.23.3 进程各录一次，`manual_mismatch`
  即为空）；HYG2-A1 轮同法：A `fdd87168`（2 条 maxWallMs 用例 + 初版期望）→ B `41c6110c`
  （重录 190 条，`manual_mismatch` 为空）。每一轮的前置记录都按 id 逐字节相同、相对顺序
  不变（比对脚本核实），新条目整块追加在 session-runtime 族尾。
  第二轮（R2 协议，按协议顺序重排后的正式历史）：A′ `d2a0cff7`（16 条新用例含 model 限额
  修复 + 初版手工期望，先于任何录制）→ B″ `1efe4f49`（首录 a/b，`manual_mismatch` 如实列出
  **3 条**：2 条 id/receipt 的 result 槽位笔误 + overrun 的 fx 计数）→ C′ `60e91751`（只改
  手工期望，全部带 `CORRECTION:` 与 TS 依据）→ D′ `3a2a561f`（重录，`manual_mismatch` 清空）。
  本轮（RV2-W02-6）：A′ `01373924`（4 条 trim 语义用例 + 初版手工期望）→ B′ `99128706`
  （重录 180 条，首录 `manual_mismatch` 即为空，两步协议）。
  不提交的比对脚本证明：B″↔D′ 的 `expected` **逐条相同（176/176）**，差异只在被修正 3 条的
  `manual`/`digest`；首轮 160 条与 `2dcca338` 逐条相同（160/160）；本轮重录的前 176 条与
  D′ `3a2a561f` 逐条相同（176/176），仅追加 4 条 trim 用例。
  （重排说明：草稿/首轮提交中的首次录制曾因场景缺 model 限额出现 9 条不符，场景修复并按
  协议重排后才得到本首录；旧 B′/D′ 参照 SHA-256 分别为
  `6800de81211ad2146231b9e60b641976a37612223990bc869816de7a60254f7f` 与
  `fd1b9acec7a9ec9c8b8c90918007bbd753e8749a55f039f9d56035e32e4e4a1c`。）
- 手工期望协议在正式工位按四步提交重走（草稿区的首录未保留）：
  - 提交 B（首录）`f90bc95c`：初版手工期望 + 首次录制，`manual_mismatch` 如实列出 **37 条**；
  - 提交 C（修正）`a674ce69`：只替换 `manual/expectations.json` 为修正版（37 条 `note` 追加
    `CORRECTION:`，写明原值与依据），参照文件不动；
  - 提交 D（重录）`2dcca338`：以修正版手工期望重录，`manual_mismatch` 清空。
  - 不提交的比对脚本证明：B 与 D 两份 `ts-record-a.jsonl` 的 `expected` **逐条完全相同
    （160/160）**，差异恰好只在那 37 条的 `manual`/`digest`。
- 活文件 ↔ 记录内嵌 manual 的精确交叉核对：`test_reference_integrity.py::
  test_live_manual_file_equals_embedded_manual_exactly`（逐条结构完全相等含 note、键集合不多
  不少、条数 = manual_total、重算不符清单 = manual_mismatch），并附四种负例自证
  （改 value / 改 note / 删顶层键 / 多顶层键都必须失败）。
- manifest 族映射交叉核对（RV2-W02-2）：`test_reference_integrity.py::
  test_manifest_families_equal_record_histogram` 把 `manifest.json` 的 `families`、按
  `record.scenario` 统计的族直方图与 `EXPECTED_FAMILIES` 常量、`EXPECTED_CASES` 总数四方钉死；
  录制器（`ts/record.mjs`）每次录制都按本次场景重算并写入 `families`，不再「manifest 存在即
  跳过」；附陈旧族计数负例自证（把 `session-node` 改回 28 必须失败）。

## 失败通道（三通道分开）

- `failure(code)`（组合层，`native-workflow-composition.ts:33-35`）：FAILED，message 固定
  `Workflow could not complete`。
- `managed_failure(code)`（运行时，`workflow-managed-runtime.ts:21-23`）：FAILED，message 固定
  `Managed workflow did not complete`。
- `stale()`（节点，`workflow-managed-node.ts:16`）与生命周期 `checked`
  （`native-workflow-composition.ts:144`）：UNKNOWN，message 分别为
  `Managed node result not accepted` / `Managed result not accepted`；
  运行时 `unknown(code)` 为 `Managed workflow result not accepted`。
- 同步异常（`throw Error('X')`）只出现在构造期参数错误与结构性误用；业务结果一律走六态。
  任何取消、超时、停止、未验证结果或异常都不得变成 COMPLETE。

## 关键语义核对

- **可选字段「键缺失 ≠ `null`」（HYG2，CTRL-OBS-10）**：TS 用 `=== undefined`/`!== undefined`/
  `?.`/`?? x` 判「有没有」，JSON `null` 是显式提供的值，必须走进校验或按 `??` 归一。本模块
  取值口径：控制对象的可选字段一律用 `js_prop`（`obj.key` 等价物：undefined/null 读取抛
  V8 同文案 `TypeError`，缺失得 `UNDEFINED`）/`js_opt_prop`（`?.`）读；「有没有」只用
  `not is_undefined(v)` 判；`?? x` 对应缺失、undefined、null 三者同值（账本 `limits?.x ?? 0`
  经 `_opt_zero`）；对象展开（`snapshot_control`）按 JS 字面量语义：null/undefined 无条目、
  字符串/数组得下标键、数字/布尔无自有可枚举属性。显式 null 的可观测形态：`snapshotControl`
  把 null 归一为 `{}`（键仍在）→ `valid_managed_control` 拒绝 → composition 捕获为
  `WORKFLOW_INVALID_LIMIT`；账本 truthy 原始值 `model` 的 `'maxReservedTokens' in model`
  在同位抛 V8 同文案 `TypeError`；`charge.reservedTokens: null` 是「已提供的保留额」→
  `WORKFLOW_INVALID_LIMIT`；`limits.maxWallMs: null` 是已提供的非法限额 → 时钟构造抛
  `Invalid workflow clock limit`（resource-control.ts:293-294 只豁免 undefined，时钟参数
  缺席哨兵为 `UNDEFINED`），不得静默当作无 wall（HYG2-A1）。直构 `ManagedRuntime` 的
  `control.limits` / `l.maxActiveMs` / `l.maxSettlementMs` 缺键与 null 经 `js_prop` 抛 V8
  同文案 `TypeError` / `Invalid workflow clock limit`（runtime.ts:283-285，HYG2-A2）；
  `reserve_scope` 的 `region.knowledge` 缺键/为 null 同口径（runtime.ts:549-551，
  HYG2-A3）。HYG2-A 轮并修正 `execution_flow()` 在无 control 时的崩溃：旧实现
  `_composition.py` 对 `_control is None` 直接 `.get` 抛 `AttributeError`，现对齐 TS
  `this.control?.executionFlow === undefined ? 'disabled'`（`_composition.py:1326-1334` ↔
  native-workflow-composition.ts:832）。RootBudget 的 `control?.limits`（composition.ts:61-63）
  两种形态经 Node 直测账本可区分：`{limits: null}` → managed 零预算 →
  `reserve({calls:1,steps:1,work:1})` = `WORKFLOW_WORK_BUDGET`；`{}`（缺键）→ 非托管 →
  `WORKFLOW_INVALID_LIMIT`（round-3 Validation (g) 补测）。账本 `model` 为数组时 JS `in`
  按属性查找、元素永不命中（RV-HYG2-3）。TS 声明为 void 的宿主回调不受此条影响
  （Controller 裁定：回调返回 `None` 即 void）。参照：`session-runtime/hyg2-*` 10 条 +
  语义测试 `test_hyg2_null_shapes.py`。
- 根 charge（`managed_root_charge`，runtime:159-165）：`work = 4 + 3*EVENT_SCAN_WORK +
  finalCalls + kScan(maxItems) + (8+reads)*fScan(maxItems) + floor(maxEvents/4)`；
  `EVENT_SCAN_WORK = 33024`。最小根（maxItems 0/maxEvents 100/无 observer/无 reads）work = 99111。
- 借用 charge（runtime:563-567 默认分支）：无 completion/actor/region 时 calls=0、steps=1、
  `work = 4 + 3*E + 4*frameChainCost(parent)`（maxItems 0 时 99080）；节点 charge
  （node:108-122）无 knowledge/context/terminalReads、有 cleanup 时 N=5、work=132188。
  父子竞争最后一份局部预算：所有祖先局部余额与根余额同步检查后才统一扣除——只有一方成功，
  失败方无任何扣账（resource-control:207-265）。
- `reserve_call`（runtime:631-646）：扣费 `{calls, steps:calls, work: units + 4*calls*frameChainCost}`，
  扣费后立即关票据再取帧；不可用 → `WORKFLOW_STOPPED`；帧取不到 → `WORKFLOW_CURRENTNESS`。
- 观察记录的 `outcome` 一律经 `redact`（runtime:53-59）：非成功改为
  `WORKFLOW_NON_SUCCESS / Workflow result not accepted`，不泄漏业务值与错误文本。
- 关闭唯一裁定顺序（runtime:734-768）：候选交付 → 事件额度 → criticalFailed → 当前性 →
  第二张事件 → 持久钩子 → 关票据 → closed 记录（reason = OBSERVER_FAILED / ACCEPTED / NOT_ACCEPTED）。
- `after_join`（composition:186-191）：已脱离调用方的操作把 COMPLETE 改为
  `WORKFLOW_UNJOINED_WORK`；先等待真实结算再保留原非成功。
- 会话构造复制 limits 三字段（composition:820-826），构造后改写原对象不能越过已复制的上限。
- 模型请求 `reason` 的非空判定用 ECMAScript trim 空白集合（composition:345）：U+FEFF-only
  判 `MODEL_INVALID_REQUEST`，U+0085(NEL) / U+001C-only 非空放行；字节上限按未裁剪原串
  （RV2-W02-6；模块私有 `_js_trim`，`test_rv2_js_trim.py` 与参照 4 条钉死）。
- `json_stringify`（_runtime.py；RV-M01-2）与 JS ``JSON.stringify`` 逐字节一致：数字一律经
  `base._numbers.js_number_to_string`（``1e-7`` 非 ``1e-07``；``-0`` → ``0``）；超安全范围
  int 先按 binary64 舍入再输出（``2**53+1`` → ``9007199254740992``，溢出到 ±Infinity →
  ``null``）；对象键按 JS ``ToString``（``True``/``None`` → ``"true"``/``"null"``），规范数组
  索引键（``"0"``..``"4294967294"``）升序在前、其余按插入序，ToString 重名键保留后写入的值；
  `_node.py` 的 safeDetail source 字节核算走同一 `_json_object`。TS 侧无独立函数，对应
  ``JSON.stringify`` 调用点：native-workflow-composition.ts:375-377（stamp）、
  workflow-managed-node.ts:31/:55/:63/:188/:213/:275（safeDetail）、
  workflow-managed-runtime.ts:702（deliver 的 65536 上限）。期望值全部取自 Node v22.23.3
  实测（`test_json_stringify_js.py`）。

## 与 TS 的已解释差异（含两端行号）

1. **run 先置 started 再校验限额**（TS `native-workflow-composition.ts:848-856`）：
   非法限额之后的第二次 `run` 返回 `WORKFLOW_ALREADY_RUN`，不是 `INVALID_LIMIT`。
   Controller 勘误 (1)；Python 照 TS 实现（`_composition.py` `StandardWorkflowSession.run`）。
2. **WorkflowClock 无 `now` 注入点**（TS `workflow-resource-control.ts:277/:308` 硬编码
   `performance.now()`）。Controller 勘误 (2)：Python 的 `WorkflowClock`（内部、非根导出）
   提供仅关键字参数 `now=`，缺省为 `time.perf_counter()*1000` 毫秒单调钟，缺省行为与 TS
   一致；这是 Python 特有测试接缝，不是公共合同，未写进任何 `TypedDict`/公开签名。
   覆盖注入时钟的测试：`test_resource_primitives.py`（published wait 暂停 active、wall 不暂停、
   结算窗口不重置、stop/finish 一次性、外部取消、0 限额截止）。
3. **路由缺键抛 `TypeError`**（V8 文案 `exits[outcome.status] is not a function`），不是
   `KeyError`。Controller 勘误 (3)；Python 复刻同文案（`_composition.py`
   `route_workflow_outcome`），参照按原样录制。
4. **`elapsedMs`**：`captureFlow`（runtime:307-344）对 scope/node/model 记录写入真实时钟差值。
   参照投影剔除该键（非确定性）；Python 实现保留行为（内部字段），测试不对其断言。
5. **`safeDetail` 的 Python 拒绝面**（node:22-65）：JS 的 Proxy/访问器属性/包装对象在 Python
   无对应物；Python 对 `dict`/`list` 之外的容器、循环引用、非 `str` 键、`float('nan')`/`inf`
   返回 `WORKFLOW_PROJECTION_INVALID`（`_node.py` `safe_detail`）。
6. **异步回调判定**：TS `types.isAsyncFunction` 只识别原生 async 函数；Python 用
   `inspect.iscoroutinefunction` 判定 async 函数、`inspect.isawaitable` 判定 Promise 等价物
   （runtime:376-387 `guarded`、evidence/observe 交付、完成观察、终止读取 action）。
   `route_workflow_outcome`/完成观察/终止读取对同步返回与 awaitable 一律分流等待。
7. **`Object.freeze`**：TS 冻结快照对象；Python `remaining()` 返回 `MappingProxyType`
   （写入抛 `TypeError`，对应 TS 冻结对象的写入 TypeError），ManagedScope 等内部可变结构不冻结。
8. **`WeakMap` 键语义**：TS 按对象身份；`LocalWorkQuota` 用 `@dataclass(frozen=True, eq=False)`
   保持身份哈希——若用默认值相等语义，配额在 `WeakKeyDictionary` 中塌缩为同一键。
9. **`WorkflowTerminalContext.read`** 对同步返回与 awaitable 均接受（TS `await action(signal)`
   对非 Promise 直接放行）；`close()` 用在途 Future 全量等待，不靠超时丢弃任务（node §「不靠
   取消 await 推定底层动作已终止」）。
10. **字节边界口径修正（R2）**：`node id` / `receiptId` / 模型 `reason` 的上限是**原始 UTF-8 字节**
    （node.ts:91/:271、runtime.ts:671，如 1023 字符 reason 应交付）；`boundedText` 的长度是
    **UTF-16 码元数**（runtime.ts:28 `s.length`，astral 字符按 2 码元计）——两把尺子独立生效
    （如 512 个 emoji 的 goal 恰好 1024 码元通过）。`admit_node` 对缺失的
    `knowledge.maxItems` 照 TS 在准入拒绝（node.ts:93 `valid(undefined)`），先于扣账。
    非绑定 `initial()` 返回 awaitable 照 TS 判非法（node.ts:173-174 accept 同步快照）。
    持久 finish 语义（runtime.ts:752-760）：外层守卫 `check(frame)` 不带 resolution；
    durable child/actor/region 未登记 finisher 时经 `?.()` 得 undefined →
    `WORKFLOW_DURABLE_ADMISSION`，绝不虚报 COMPLETE。
    `json_stringify` 对 NaN/±Infinity 一律 `null`（JS `JSON.stringify` 语义）。
    abort 链路保留 reason（`signal.reason`：`workflow-scope-stopped` / 时钟原因）。
11. **记录键序按 TS 字面量顺序**（RV2-W02-5）：scope/node/model/decision 记录、区域结构流
    记录、完成视图（含 `remaining` 内 clock 键先于 `localWork`）与 captureFlow 元数据的键序
    逐处对齐 TS 对象字面量顺序（node.ts:147-153、runtime.ts:320/:363/:370/:681/:692/:832、
    composition.ts:369），`test_rv2_key_order.py` 逐处钉死；`json_stringify`（会话内部）以
    `base._utf.json_quote` 保证字符串序列化与 ES2019 `JSON.stringify` 一致（deliver 的 65536
    字节检查口径）。
12. **未移植的内部入口**：`region_operation`/`managed_model_call`/`borrow_*`/`guard_live_memory`/
    `execute_declared_*`/`create_admission_bound_session` 等内部接线按源码移植（非根导出），
    供 W03/I02/M01/D03 按前置方向导入；其中持久模式的实际存储语义属 D03，本模块只提供
    登记表与接纳边界钩子。
13. **模型 stamp 的 revisions 排序**（RV2-W02-4，已解释差异）：TS（composition.ts:376）用
    `a.localeCompare(b)`（ICU 整理、宿主默认区域）；Python（`_composition.py`
    `managed_model_call`）用码点序 `sorted(...)`。纯 Python 无 ICU 整理（`PyICU` 属第三方
    依赖，本模块不引入），且 TS 行为本身依赖宿主区域设置，故记录差异而不硬改。可观测条件：
    仅当 knowledge frame 的 `revisions` 键集含码点序与 ICU 主级序不同的字符（如混合大小写
    `a`/`B`、变音符号、可变权重标点）时，传给 `prepare`/`action` 回调的 stamp 字符串两端
    不同（Node v22.23.3 en-US 实测：`['a','B']` localeCompare → `a,B`，码点序 → `B,a`）；
    stamp 不进入本模块的任何记录/投影/预算，参照 session-model 12 条用例亦不断言 stamp。
14. **`limits.model` 的快照口径（HYG2 已消除本差异；取代 RV-W02FIX-1「登记不改代码」的
    裁定）**：TS `snapshotControl`（workflow-managed-runtime.ts:100-107）以对象展开规范化——
    `{...'x'}` 得 `{0:'x'}`、数字/布尔得 `{}`、null 得 `{}`（键仍在）、数组得下标键，下游
    `limits?.model?.maxCalls ?? 0`（workflow-resource-control.ts:155）归零。HYG2 起
    Python `snapshot_control`（_runtime.py:254 起）按同一 JS 展开语义实现（`js_spread`）；
    `limits.model` 为 truthy 原始值时账本 `#valid`（workflow-resource-control.ts:165）的
    `'maxReservedTokens' in model` 在同位抛 V8 同文案 `TypeError`（Node v22.23.3 实测
    `in x`/`in 5`/`in true`），falsy（null/''/0/False）、数组与合法对象行为不变；
    参照 `session-runtime/hyg2-control-limits-model-string-spread-normalized`、
    `…-model-null-spread-empty-object` 与 `test_hyg2_null_shapes.py` 钉住。两端不再有
    可观测分歧。
15. **`capture_flow` 元数据 `reason` 的空串归一**（RV-W02FIX-1，登记不修）：TS
    （workflow-managed-runtime.ts:317/:318/:320 的 `record.reason ?? null`）保留空串；Python
    （_runtime.py:1705/:1721/:1753/:1759 的 `x is not None and x or None`）把空串归一为
    None。可观测条件：仅当到达 capture_flow 的记录 `reason` 为空字符串。不影响的依据：
    能到达该处的 `reason` 只有固定字面量码（scope/node 记录构造）、模型 decision 的 reason
    （`bounded_text` + ≤1024 字节校验，_runtime.py:1233）与模型调用 reason（composition.ts:617
    的 `_js_trim` 非空 + 字节校验），空串不可达。
16. **`capture_decision` 的 limit 早退**（RV-W02FIX-2，登记不修）：TS
    （workflow-managed-runtime.ts:349-351）`limit === undefined` 直接 ok 返回、null 走
    `x >= null` 数值化归 0 丢弃，且 limit 检查在 try 之外；Python（_runtime.py:1811-1815）
    对 `executionFlow` 缺失或 `maxRecords` 为 None 一律静默 ok(None)（`executionFlow` 存在而
    `maxRecords` 键缺失会 KeyError）。可观测条件：仅当 `control.executionFlow.maxRecords`
    缺失或为 null/None。不影响的依据：control 先经 `snapshot_control` 快照并在
    ManagedRuntime 构造期由 `valid_managed_control` 校验（_runtime.py:282 起 ↔
    workflow-managed-runtime.ts:116：`maxRecords` 必须为合法安全整数且 > 0），能到达
    capture_decision 的运行时其 `maxRecords` 已合法，分歧不可达。
17. **模型 stamp 的 revisions 形状**（RV-W02R4-1，登记不修；在差异 13 的排序口径之外，
    形状本身两端也不同）：TS（native-workflow-composition.ts:375-377）`[...f.context.revisions]`
    把 Map 展开为**键值对数组**再 `sort(([a],[b])=>a.localeCompare(b))`——Node v22.23.3 实测
    `new Map([['a','1'],['B','2']])` 得 `[["a","1"],["B","2"]]`（外层 stamp 形如
    `[[epoch,scope,[["a","1"],["B","2"]]]]`）；Python（_composition.py:692）用
    `sorted(f["context"]["revisions"].keys())` 是**仅键数组**（`["a","B"]` 或码点序
    `["B","a"]`，排序口径见差异 13）。因此 `revisions` 非空时两端 stamp 逐字节必然
    不同。不修的依据：stamp 只传给 `prepare`/`action` 回调做续接校验（同端自洽即可，
    Python 侧登记表按对象身份五字段全等判定），stamp 不进入本模块的任何记录 / 投影 /
    预算 / 参照断言（参照 session-model 12 条用例亦不断言 stamp），跨端字面值无合同意义。
18. **contextBytes / safeDetail 的字节核算口径**（RV-W02R4-2，登记不修）：
    `context_bytes`（node:188 ↔ _node.py:442-444）TS 按逐项
    `Buffer.byteLength(JSON.stringify(item)) + 1`——JSON.stringify 含引号与括号
    （Node v22.23.3 实测 `{"k":"pä"}` = 11 字节、字符串项 `'pä'` 含引号 = 5 字节）；
    Python 用裸 UTF-8 长度 + 1（`_string_bytes(item) + 1`，不含引号）——字符串项少算
    2 字节、对象/数组项少算括号字节。同类 safeDetail（node:22-65 的逐项保守记账：
    bool = 5、number = 32、键 = `Buffer.byteLength(JSON.stringify(k)) + 2`）Python
    （_node.py:57-123）不做逐项扣减，只在投影完成后按最终精确序列化
    `utf8_byte_length(json_stringify(result)) > limit` 一次核算（RV-M01-2 的
    `json_stringify` 与 JS `JSON.stringify` 已逐字节一致，故这是精确值 vs TS 的保守
    上界近似）。可观测条件：仅当恰好触 65536 / limit 边界（逐项近似先越界而精确值
    未越界）时两端判定不同，Python 方向更宽松。不影响的依据：预算校验只要求
    「非法不得 COMPLETE」，Python 的精确核算不会放过 TS 拒绝的**超限**输入——
    精确值 ≥ 实际线上字节，`> limit` 仍在精确值越界即拒；TS 保守近似多拒的只有
    「近似越界但实际不越界」的边界输入，两端对该输入都不产生错误结果（Python 放行
    的输入其真实字节确实未超限）。VAL-W02R4-1（R4-6 把 safeDetail 字节核算改回手写
    拼接）是行为保持变换：五个键无重名、全为 str、固定插入序、无数组索引键，与
    `_json_object` 输出逐字节等价——无可补的测试，登记。

## 参照未覆盖的时间敏感行为（由注入时钟的 Python 测试覆盖）

参照只能确定性录制；下列行为在参照中以确定性形态出现或完全由 Python 测试覆盖：

| 行为 | 参照形态 | Python 测试 |
|---|---|---|
| active 截止（真实流逝） | 0 限额构造期触发（`session-resource/deadline-active-zero`） | `test_resource_primitives.py::test_clock_zero_active_deadline_stops_at_construction`（注入 now） |
| wall 截止（真实流逝） | 0 限额构造期触发（`session-resource/deadline-wall-zero`） | `test_clock_wall_deadline_fires_even_when_active_paused`（注入 now） |
| published wait 暂停 active | 未收录（依赖真实流逝） | `test_clock_wall_deadline_fires_even_when_active_paused` |
| 结算窗口不重置 / finish 一次 | 未收录 | `test_clock_settlement_window_is_not_reset_and_finish_is_once` |
| 外部信号取消 / 0 限额 | `session-resource/clock-limit-invalid-negative`（仅非法限额） | `test_clock_external_cancel_and_zero_limits` |
| `elapsedMs` 元数据 | 投影剔除（`execution-flow-complete-root` 等） | 不断言（内部字段，非合同） |
| 真实挂钟下的 wall 超时传播 | 未收录 | `test_semantics_managed.py` 截止用例以 0/真实短窗双形态覆盖构造期与运行期传播（`run_managed` → `WORKFLOW_STOPPED`） |
| idle（无活动叶子且无已发布等待）时 active 继续累计（VAL-W02-1） | 未收录 | `test_resource_primitives.py::test_clock_idle_without_published_wait_keeps_accruing_active`（注入 now） |
| 模型重试/回退状态机（RV-W02-4） | `session-model/*` 8 条（retry/fallback/attempt-invalid/overrun） | `test_r2_fixes.py::test_model_retry_*` / `test_model_fallback_*`（引用身份语义） |

## 类型化边界的拒绝（L2 §1「应拒绝的调用」）

- `route_workflow_outcome` 的 `exits` 缺键/非调用：TS 因 JS 宽松对象而运行期抛 TypeError；
  Python 对 dict 缺键同样抛 `TypeError`（复刻 V8 文案），handler 非可调用同样抛。
- `safe_detail` 见差异 5。
- `remaining()` 写入：TS 冻结对象抛 TypeError；Python `MappingProxyType` 同样抛 TypeError。
- `leaf` 钩子非可调用、`node` 必填回调非可调用：两端一致在准入处拒绝（node:91-100）。

## 实测数字

- `python -m pytest -q python/tests/session/` → **495 passed**（含 190 条参照重放），0 警告
  （HYG2 基线 435 + 参照重放 10 + 语义测试 `test_hyg2_null_shapes.py` 50）。
- `python -m pytest -q python/validation/oracle/` → **238 passed**。
- 整树一次收集：`python -m pytest -q -p no:cacheprovider python`（exit 0、0 警告）。{NOTE}
- Python 3.12 任务入口 → 495 passed、0 警告（3.12.13）。

### 变异自证小表

| 条目 | 变异 | 被抓住的测试 | 结果 |
|---|---|---|---|
| VAL-W02FIX-1 | 停用 `_node.py:557` 的 outstanding 检查 | `test_r2_fixes.py::test_node_run_outstanding_invoke_staled_by_close_attempt` | 1 failed, 408 passed（修复后全绿） |
| RV-W02FIX-3 | `_resource.py` 的 `is_undefined(self._output_limit)` 改回 `is None` | `test_resource_primitives.py::test_reserve_model_calls_without_output_limit_denied_and_not_charged` | 1 failed, 30 passed（修复后全绿） |
| RV-M01-2 (a) | 浮点改回 `repr` | `test_json_stringify_js.py::test_json_stringify_float_semantics`（9 个参数） | 9 failed（修复后全绿） |
| RV-M01-2 (b) | 键序改回插入序 | `test_json_stringify_js.py::test_json_stringify_object_key_rules`、`::test_json_stringify_nested_numbers_and_key_order` | 2 failed（修复后全绿） |
| RV-M01-2 (c) | int 超范围改回 `str` | `test_json_stringify_js.py::test_json_stringify_int_semantics`（4 个参数） | 4 failed（修复后全绿） |
| HYG2 `?? 0` | `_opt_zero` 改回 `.get(k, 0)`（null 不归零） | `test_rv2_fixes.py::test_ledger_null_vs_missing_model_fields`（4 个参数） | 4 failed（修复后全绿） |
| HYG2 vmc | `executionFlow`/`evidence` 分支回退 `is None` 豁免 | `test_hyg2_null_shapes.py::test_vmc_null_property_reads_raise_v8_typeerrors`、`::test_runtime_construction_rejects_null_observe_and_sections` | 2 failed（修复后全绿） |
| HYG2 snapshot | nullish 段回退「省键/不归一」 | `test_hyg2_null_shapes.py::test_snapshot_control_nullish_optional_sections_keep_empty_object_key`（另 37 条参照重放连坐） | 39 failed（修复后全绿） |
| HYG2 deliver | observe/evidence 分支回退 `is not None` | `test_hyg2_null_shapes.py::test_deliver_null_observe_sets_diagnostic_and_still_delivers`、`::test_deliver_null_evidence_marks_failed_then_required_read_raises` | 2 failed（修复后全绿） |
| HYG2 node 准入 | `replay`/`planRevision`/回调字段 null 检查回退 | `test_rv2_fixes.py::test_admit_node_still_admits_when_optional_fields_absent`、`::test_node_project_null_receipt_id_rejected` | 2 failed（修复后全绿） |
| HYG2 capture_decision | `!== undefined` 过滤回退 `is not None` | `test_rv2_fixes.py::test_capture_decision_null_fields_drop_flow[domain-null]` | 1 failed（修复后全绿） |
| HYG2 Init | `_core_factory` 回退 None 合并缺失（lifecycle） | `test_hyg2_null_shapes.py::test_start_rejects_non_constructor_init_with_v8_message[None]`、参照 `lifecycle/init-null-start-rejects-typeerror` | 2 failed（修复后全绿） |
| HYG2 logger | null 回退选 console（lifecycle） | `test_hyg2_null_shapes.py::test_null_logger_is_kept_not_replaced_by_console` | 1 failed（修复后全绿） |
| HYG2 scoreSemantics | `_declared_semantics` 回退 None 合并缺失（typed） | `test_hyg2_null_shapes.py::test_constructor_rejects_null_semantics_accepts_undefined_and_missing`、参照 `typed-decision-id/adapter-score-semantics-null-invalid` | 3 failed（修复后全绿） |
| HYG2 headers | null 回退视同无头（http） | `test_hyg2_null_shapes.py::test_serialize_headers_null_is_a_provided_init_that_fails`、参照 `http/headers/null-headers-transport-failed` | 2 failed（修复后全绿） |
| HYG2 reservedTokens | null 回退豁免 | `test_hyg2_null_shapes.py::test_charge_reserved_tokens_null_is_provided_and_denied` | 1 failed（修复后全绿） |
| HYG2 model 原始值 | 账本 `in` TypeError 分支删除 | `test_hyg2_null_shapes.py::test_ledger_model_truthy_primitive_in_operator_raises_v8_typeerror`（4 个参数） | 4 failed（修复后全绿） |
| HYG2-A1 maxWallMs | 时钟豁免回退 `is not None` + 构造读回退 `.get` | `test_hyg2_null_shapes.py::test_clock_null_max_wall_ms_is_rejected_not_fail_open`（等 5 例）+ 参照 `hyg2-wallms-null-run-invalid-limit` | 6 failed（修复后全绿） |
| HYG2-A2 直构归属 | `js_prop(control, "limits")` 回退 `control["limits"]` | `test_hyg2_null_shapes.py::test_runtime_null_or_missing_limits_key_raises_v8_typeerror`、`::test_runtime_control_none_raises_v8_typeerror_reading_limits` | 2 failed（修复后全绿） |
| HYG2-A3 region | `js_prop(js_prop(region, "knowledge"), "maxItems")` 回退 `region["knowledge"].get(...)` | `test_hyg2_null_shapes.py::test_reserve_scope_region_knowledge_nullish_raises_v8_typeerror`（2 个参数） | 2 failed（修复后全绿） |
| HYG2-A4 headers（http） | ToString/sequence 回退为「仅 str record」 | `test_hyg2_null_shapes.py::test_serialize_headers_*`（7 例）+ 参照 `http/headers/{num,null}-value-*`、`sequence-form-pairs` | 10 failed（修复后全绿） |
| HYG2 (g) RootBudget | `limits_arg` 回退旧实现 `UNDEFINED if _absent(control) or control.get("limits") is None else control["limits"]`（null→非托管） | `test_hyg2_null_shapes.py::test_root_budget_null_limits_is_managed_zero_budget`（reserve 得 `WORKFLOW_INVALID_LIMIT` ≠ 期望的 `WORKFLOW_WORK_BUDGET`） | 1 failed（修复后全绿） |
| HYG2 (g) RootBudget 反向 | 缺键形态回退成 managed 零预算（缺键→None） | `test_hyg2_null_shapes.py::test_root_budget_empty_control_limits_key_missing_is_unmanaged`（`WORKFLOW_WORK_BUDGET` ≠ 期望的 `WORKFLOW_INVALID_LIMIT`） | 1 failed（修复后全绿） |
| RV-HYG2-3 | list 分支回退元素相等（`"maxReservedTokens" not in model_value`） | `test_hyg2_null_shapes.py::test_ledger_model_array_element_is_not_a_property_admits`（单个非参数化测试，内含 2 种数组形态的循环；RV-HYG2-5 勘误：原文误写「2 个参数」「2 failed」，实测变异还原后恰 1 failed） | 1 failed（修复后全绿） |
| RV-HYG2-4（http） | `_js_tostring` 的 undefined 分支删除（回退兜底失败） | `test_hyg2_null_shapes.py::test_serialize_headers_undefined_value_tostring` | 1 failed（修复后全绿） |
