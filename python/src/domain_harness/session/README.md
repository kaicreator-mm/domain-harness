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

实测（3.13.12，Windows）：`python/tests/session/` 435 passed、0 警告、约 5s；
`python/validation/oracle/` 238 passed；整树一次收集 5358 passed、0 警告（版本分支
a9592cd8 的 5274 + 累计净增 84）。

## TS 参照与手工期望交叉核对

- 参照：`python/tests/session/reference/ts-record-a|b.jsonl`（180 条 = 首轮 160 + 第二轮 16 +
  本轮 4，a/b 逐字节相同，sha256 `8765447c0e0435afe9ea715b8b49293485ff21e03936ae626878c0219753fd2c`）。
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
14. **`limits.model` 为非 dict 的垃圾值**（Controller 裁定：登记，不改产品代码）：TS
    `snapshotControl`（workflow-managed-runtime.ts:100-107）以对象展开规范化——`{...'x'}`
    得 `{0:'x'}`、数字得 `{}`，下游 `limits?.model?.maxCalls ?? 0`（workflow-resource-control.ts:155）
    归零，会话照常完成；Python `snapshot_control`（_runtime.py:164-165）对非 dict 的
    `limits["model"]` 调 `dict(...)` 抛 ValueError/TypeError，构造（StandardWorkflowSession
    构造器，composition.ts:824-826）即失败。可观测条件：仅当 `control.limits.model`
    传入字符串/数字等类型非法值（合同上 `model` 是对象）。不影响的依据：Python 在构造边界
    拒绝，不会把任何取消/超时/停止/未验证/异常变成 COMPLETE，且比 TS 更严格；合法 `model`
    对象（含缺 `maxOutputTokens`）两端行为一致（RV-W02FIX-3 用例钉住）。
15. **`capture_flow` 元数据 `reason` 的空串归一**（RV-W02FIX-1，登记不修）：TS
    （workflow-managed-runtime.ts:317/:318/:320 的 `record.reason ?? null`）保留空串；Python
    （_runtime.py:1570/:1586/:1618/:1624 的 `x is not None and x or None`）把空串归一为
    None。可观测条件：仅当到达 capture_flow 的记录 `reason` 为空字符串。不影响的依据：
    能到达该处的 `reason` 只有固定字面量码（scope/node 记录构造）、模型 decision 的 reason
    （`bounded_text` + ≤1024 字节校验，_runtime.py:1106）与模型调用 reason（composition.ts:345
    的 `_js_trim` 非空 + 字节校验），空串不可达。
16. **`capture_decision` 的 limit 早退**（RV-W02FIX-2，登记不修）：TS
    （workflow-managed-runtime.ts:349-351）`limit === undefined` 直接 ok 返回、null 走
    `x >= null` 数值化归 0 丢弃，且 limit 检查在 try 之外；Python（_runtime.py:1675-1680）
    对 `executionFlow` 缺失或 `maxRecords` 为 None 一律静默 ok(None)（`executionFlow` 存在而
    `maxRecords` 键缺失会 KeyError）。可观测条件：仅当 `control.executionFlow.maxRecords`
    缺失或为 null/None。不影响的依据：control 先经 `snapshot_control` 快照并在
    ManagedRuntime 构造期由 `valid_managed_control` 校验（_runtime.py:192-193 ↔
    workflow-managed-runtime.ts:116：`maxRecords` 必须为合法安全整数且 > 0），能到达
    capture_decision 的运行时其 `maxRecords` 已合法，分歧不可达。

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

- `python -m pytest -q python/tests/session/` → **435 passed**（含 180 条参照重放），0 警告。
- `python -m pytest -q python/validation/oracle/` → **238 passed**。
- 整树一次收集 → 全绿（版本分支 a9592cd8 的 5274 + 累计净增 84：第三轮 57——新测试文件
  34+11+6、完整性断言 +2、参照 180 条重放 +4；第四轮 27——VAL-W02FIX-1 节点级负例 1、
  RV-W02FIX-3 分支用例 2、json_stringify 一致性用例 24），0 警告。
- Python 3.12 任务入口 → 435 passed、0 警告。

### 变异自证小表

| 条目 | 变异 | 被抓住的测试 | 结果 |
|---|---|---|---|
| VAL-W02FIX-1 | 停用 `_node.py:557` 的 outstanding 检查 | `test_r2_fixes.py::test_node_run_outstanding_invoke_staled_by_close_attempt` | 1 failed, 408 passed（修复后全绿） |
| RV-W02FIX-3 | `_resource.py` 的 `is_undefined(self._output_limit)` 改回 `is None` | `test_resource_primitives.py::test_reserve_model_calls_without_output_limit_denied_and_not_charged` | 1 failed, 30 passed（修复后全绿） |
| RV-M01-2 (a) | 浮点改回 `repr` | `test_json_stringify_js.py::test_json_stringify_float_semantics`（9 个参数） | 9 failed（修复后全绿） |
| RV-M01-2 (b) | 键序改回插入序 | `test_json_stringify_js.py::test_json_stringify_object_key_rules`、`::test_json_stringify_nested_numbers_and_key_order` | 2 failed（修复后全绿） |
| RV-M01-2 (c) | int 超范围改回 `str` | `test_json_stringify_js.py::test_json_stringify_int_semantics`（4 个参数） | 4 failed（修复后全绿） |
