# domain_harness.typed — 有限决策（TypedDecisionElement）

移植 `packages/domain-harness/src/standard-typed-decision.ts`（TS 基线 `7775242a`，
L3 实施卡：有限决策 · AC07 · AGENT · Issue #1970）。单次有界非对话推理；使用原根
Workflow 预算与记录，不增加模型 token 账本。

## 公开接口（`__all__` 恰为 API.tsv 的 M02 五项声明）

| TS 名 | Python 名 | 形态 | TS 声明位置 |
|---|---|---|---|
| `TypedDecisionElement` | `TypedDecisionElement` | class（异步 `decide` 方法） | standard-typed-decision.ts:53 |
| `TypedDecisionAdapter` | `TypedDecisionAdapter` | `@runtime_checkable Protocol`（结构类型） | :37 |
| `TypedDecisionProjection` | `TypedDecisionProjection` | `TypedDict` | :11 |
| `TypedDecisionRequest` | `TypedDecisionRequest` | `TypedDict`（扩展 Projection） | :21 |
| `TypedDecisionResult` | `TypedDecisionResult` | 判别联合 `TypedDecisionChoice \| TypedDecisionAbstain` | :31 |

内部接缝（可导入、不在 `__all__`）：失败码常量 `TYPED_DECISION_*`、`TypedDecisionAdapterInvalidError`、
宿主窄 Protocol `DecisionHost`（仅 `signal` / `invoke_outcome` / `record_decision` 三成员，
依赖只指向已完成前置 W02，不导入 `domain_harness.session`）、`TypedDecisionSignal`、
`TypedDecisionCandidate`、`TypedDecisionLimits`、`TypedDecisionChoice`、`TypedDecisionAbstain`、
`TypedDecisionRecord`。字段名保持 TS 原样（`decisionId`、`factsRef`、`planRef`、`assetRefs`、
`candidateId`、`scoreSemantics`、`requestBytes`/`responseBytes`/`timeoutMs`）。

## 裁决顺序与失败通道（`reason.code == reason.message == 码`）

1. `root.signal.aborted` → `FAILED/TYPED_DECISION_CANCELLED`（:66）。
2. `current()` 不严格为真（`is True`；抛错也视为不新鲜）→ `UNKNOWN/TYPED_DECISION_STALE`（:65-67）。
3. `snapshot_json(request, limits.requestBytes)`（A02 base）或结构校验失败
   （五个 id 字段、`assetRefs` 数组及项、`candidates` 非空数组且项合法、id 不重复、`context` 键必须存在）
   → `FAILED/TYPED_DECISION_REQUEST_INVALID`（:70-77）。投影只带 `decisionId/goal/context/candidates[{id,definition}]`（:75-76）。
4. `invoke_outcome` 内复查取消与新鲜度（:79-80）；`occurrenceRef = uuid4()`（:81）；
   selected 记录（`reason="typed-inference-admitted"`，:82-84）非 `COMPLETE`
   → `FAILED/TYPED_DECISION_CONTROL_REQUIRED`，**提前返回，verification 记录不发生**（:85）。
5. 超时信号 = 根信号与 `AbortSignal.timeout(timeoutMs)` 合并（:86）；`infer` 恰好调用一次（:90）；
   结算优先级 根已取消 → `CANCELLED`、超时 → `FAILED/TYPED_DECISION_TIMEOUT`、不新鲜 → `STALE`（:91-93）。
6. 响应快照 `snapshot_json(raw, limits.responseBytes)`（:95）：`{kind:"abstain"}` 恰好一键 →
   `COMPLETE(abstain)`（:96）；`kind:"choice"` 键 ⊆ {kind,candidateId,score}、candidateId 在候选内、
   带 `score` 时必须已声明 `scoreSemantics` 且分值有限 → `COMPLETE(value)`（:97-99）；
   其余 → `UNKNOWN/TYPED_DECISION_INVALID_RESULT`（:100）。
   **CTRL-ERR-8：非有限 `score`（NaN/±Infinity）与 null/undefined/cyclic/超限结果在响应快照层
   （`model-json.ts:76-81`）即被拒绝，被 catch 归为 `FAILED/TYPED_DECISION_INFERENCE_FAILED`，
   不是 `UNKNOWN`**；`null.kind` 的 TypeError 同路径（:96,102-104）。
7. catch 失败码优先级：取消 > 超时 > `TYPED_DECISION_INFERENCE_FAILED`（:102-104）。
8. 无论成败写 verification 记录（`phase:"verification"`、`verification:"unknown"`、
   `selected`=COMPLETE 时 choice 取 candidateId / abstain 取 `"abstain"`、其余取适配器 id、
   `reason`=COMPLETE 时 `"typed-result-contract-valid"` 否则失败码、`outcomeStatus`=结果状态，
   :105-108）。两条记录共享同一 `occurrenceRef`。

六态约束：弃权是 `COMPLETE(abstain)`；未知候选与无语义带分是 `UNKNOWN`；取消/超时/请求非法是
`FAILED`；任何取消、超时、停止、未验证结果或异常都不得变成 `COMPLETE`。元素不执行任何动作
（测试断言宿主动作映射回调零调用），也不调用任何计费/用量接口。

## 与 TS 的已解释差异

1. **冻结副本**（standard-typed-decision.ts:60-61,75-76 `Object.freeze`）：适配器以冻结
   dataclass（`_FrozenAdapter`/`_FrozenLimits`，`infer` 以绑定方法保存）复刻只读合同；
   投影/结果 dict 与 A02 `snapshot_json` 一致返回普通新副本而不冻结（A02 README 已解释差异），
   元素不依赖冻结行为。
2. **超时/合并信号**（:86 `AbortSignal.timeout`/`AbortSignal.any`）：Python 以
   `loop.call_later(timeoutMs/1000)` 置位 `_TimeoutSignal.aborted`、`_CombinedSignal` 组合根信号
   （`aborted` 属性 + 一次性 `add_event_listener`，与 W01/W02 `SessionAbortSignal` 同一表面）。
   元素从不抢跑协程取消适配器：适配器遵守取消信号自行收敛后按 `timer.aborted` 分类；
   适配器若无视信号晚到，晚到值被丢弃仍按超时处置（有专项测试）。未触发的到时回调在结算后
   `cancel()`（不影响已发生的中止；TS 侧定时器自然走完，观察等价）。
3. **`scoreSemantics?: string`**（:41 可选属性）：Python Protocol 声明为 `str | None`，
   未声明以 `None` 或省略属性表示（`getattr` 缺省一致处理）。
4. **构造期异常**（:59 `Error('TYPED_DECISION_ADAPTER_INVALID')`）：Python 抛
   `TypedDecisionAdapterInvalidError(ValueError)`，`name = "Error"` 类属性 + `__slots__`
   使 oracle `err` 编码为 `{name:"Error", message:码, fields:[]}`，与 TS 普通 `Error` 逐字段一致。
5. **`await` 语义**（:90 `await a.infer(...)`）：JS 对普通返回值原样通过；Python 用
   `inspect.isawaitable` 解包——适配器可返回协程或普通值，观察一致。
6. **严格真值**（:65 `current() === true`）：Python `current() is True`——返回 `1`/真值对象
   一律视为不新鲜（有专项测试）。
7. **`r.context === undefined`**（:74）：快照不会产生 undefined，缺键在 JS 读出 undefined 同样
   失败，Python 对应「键必须存在」（null 合法，有专项测试）；该分支在 TS 中不可达
   （快照层已拒 undefined，`model-json.ts:81`）。
8. **类型边界拒绝**（L2 §1）：Python 侧按 TypedDict/注解的形状由 `snapshot_json` 与结构校验
   拒绝；TS 因 JS 隐式转换而宽松的输入（如布尔限额、字符串 `goal`）两端同判
   （`Number.isSafeInteger`/`typeof` 已由 A02 的 JS 对齐数值语义覆盖，布尔不是数）。
9. **id 的空白**（:45 `v.trim()`）：JS `trim` 与 Python `str.strip` 的 Unicode 空白集合基本一致，
   参照输入使用 ASCII 空白，两端逐字节一致；`id()` 只校验不回写，投影与元数据保留未裁剪原串
   （有专项测试）。

## TS 参照与手工期望

- 场景套件 `python/tests/typed/ts/scenarios.mjs`（6 族 75 条）、替身白名单 `ts/doubles.json`
  （7 个 A01 内置替身，实际使用 `effect-counter`/`recording-log`）、薄录制器 `ts/record.mjs`
  （`--sdk`/`DH_TS_SDK` 必填，无本机默认路径）。
- 手工期望 `manual/expectations.json`（75 条，逐条 `note` 带源码行号）先于首次录制提交；
  提交 A = `2ed3edd9`（场景 + 手工期望），提交 B = `7cbd7df6`（正式录制）。
- 参照 `reference/ts-record-{a,b}.jsonl` 双录逐字节相同（SHA-256
  `47475324cdc72a9e1816c032dd7b0ae065391dd60e8b11d0793a102f67e1ca0a`），与预备草稿克隆
  （prep/M02 `6af2245f`）的参照逐字节相同；`manifest.json` `equal:true`、`manual_total:75`、
  `manual_mismatch:[]`。
- 交叉核对：`test_reference_integrity.py::test_live_manual_file_equals_embedded_manual_exactly`
  逐条结构完全相等（含 `note`）、键集合不多不少、条数 = `manual_total`、重算不符清单 =
  `manual_mismatch`；四种负例自证（改 value、改 note、删顶层键、多顶层键）都必须失败。

## 验证入口与实测数字

- 任务入口：`python -m pytest -q -p no:cacheprovider python/tests/typed/` → **180 passed、0 警告**
  （Python 3.13.12 与 3.12.13 双环境同数）。
- oracle：`python -m pytest -q -p no:cacheprovider python/validation/oracle/` → **238 passed**。
- 整树一次收集：`python -m pytest -q -p no:cacheprovider python` → **5449 passed、0 警告**
  （基线 5269 + 本模块 180；3.13 与 3.12 同数）。
- 变异自证：`test_semantics.py` 末尾 9 个刻意做错的子类（放宽语义/放行未知候选/放宽 abstain/
  跳过响应快照/放弃新鲜度/改坏 catch 优先级/无视控制层拒绝/漏写 verification/丢失超时上限），
  正确实现满足冻结期望、变异实现必然偏离——对应测试族能识别该错误实现。
