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
   HYG2：`:99` 的「已声明」是 `a.scoreSemantics !== undefined`——只豁免缺失，显式 null 是
   「已声明但非法」在构造期（`:58`）即抛；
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

## 可选字段「键缺失 ≠ `null`」取值口径（HYG2，CTRL-OBS-10）

TS `adapter.scoreSemantics !== undefined`（standard-typed-decision.ts:58）与
`...(adapter.scoreSemantics === undefined ? {} : {scoreSemantics: …})`（`:60`）、
`a.scoreSemantics !== undefined && Number.isFinite(value.score)`（`:99`）都以「键缺失 →
undefined」为唯一豁免。Python 取值口径：`_declared_semantics` 缺失/undefined 返回
`UNDEFINED` 哨兵（未声明），显式 `None`（JSON null）原样透传 → 构造期 `:58` 判定
`!id(null)` 成立即抛 `Error('TYPED_DECISION_ADAPTER_INVALID')`（Node v22.23.3 实测 T1），
冻结副本只携带非 undefined 值；`_classify` 的计分门槛同口径。TS 声明为 void 的宿主回调
不受此条影响（Controller 裁定）。参照：`typed-decision-id/adapter-score-semantics-null-invalid`
+ 语义测试 `test_hyg2_null_shapes.py`。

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
   `cancel()`（不影响已发生的中止；TS 侧定时器自然走完，观察等价）。结算后组合信号还会
   `unsubscribe()`——从提供监听 API 的部件（长生命周期的根信号）上退订注册的回调，对齐
   TS 原生 `AbortSignal.any` 内部弱引用、不在被组合信号上累积监听的语义（监听注册与退订
   共用同一绑定方法引用，部件按恒等移除；无监听 API 的部件本就只做属性查询；取消传播
   语义不变——「同一根连续 decide 监听数不增长」有专项测试与无退订变异自证）。
3. **`scoreSemantics?: string`**（:41 可选属性）：Python Protocol 声明为 `str | None`，
   未声明以 `None` 或省略属性表示（`getattr` 缺省一致处理）。
4. **构造期异常**（:59 `Error('TYPED_DECISION_ADAPTER_INVALID')`）：Python 抛
   `TypedDecisionAdapterInvalidError(ValueError)`，`name = "Error"` 类属性 + `__slots__`
   使 oracle `err` 编码为 `{name:"Error", message:码, fields:[]}`，与 TS 普通 `Error` 逐字段一致。
5. **`await` 语义**（:90 `await a.infer(...)`）：JS 对普通返回值原样通过；Python 用
   `inspect.isawaitable` 解包——适配器可返回协程或普通值，观察一致。
6. **严格真值**（:65 `current() === true`）：Python `current() is True`——返回 `1`/真值对象
   一律视为不新鲜（有专项测试）。
7. **`r.context === undefined`**（:74）：该分支**可达**——唯一可达路径是请求**缺 `context` 键**
   （JS 读缺失属性得到 undefined → 校验失败）；而 `context` 的**值**为 undefined 时在更早的
   快照层就被拒（`model-json.ts:81`，轮不到 ：74）。Python 对应「键必须存在」（null 是合法
   JSON 值，允许；投影端 `_build_projection` 以未定义哨兵镜像 TS 读缺失属性，有专项测试：
   缺键 → `REQUEST_INVALID`，变异删掉该分支 → 缺键请求被放行为 COMPLETE）。
8. **类型边界拒绝**（L2 §1）：Python 侧按 TypedDict/注解的形状由 `snapshot_json` 与结构校验
   拒绝；TS 因 JS 隐式转换而宽松的输入（如布尔限额、字符串 `goal`）两端同判
   （`Number.isSafeInteger`/`typeof` 已由 A02 的 JS 对齐数值语义覆盖，布尔不是数）。
9. **id 的三条件逐字对齐**（:45 `typeof v==='string' && v.trim().length>0 && v.length<=1024`）：
   长度按 **UTF-16 码元**（`base._utf.utf16_length`）且量的是**未裁剪的原串**；`trim` 用
   ECMAScript 空白集合（模块私有常量 `_JS_TRIM_CHARS`，与 `decision/_js.py` 同集合：TAB/VT/FF/
   SP/NBSP/ZWNBSP/Zs 类 + LF/CR/LS/PS）。与 Python `str.strip()` 缺省集合**双向不同**：
   ECMAScript 集合去 U+FEFF、不去 U+0085 与 U+001C–U+001F（Python 恰好相反）。
   参照钉住：512/513 个 U+1F642（1024/1026 码元）、BOM-only（拒）、BOM 包裹（收）、
   NEL-only 与 U+001C-only（收）、`"a"+1023/1024 空格`（原串 1024 收 / 1025 拒——裁剪后只有 1，
   若量裁剪串即漏）。`id()` 只校验不回写，投影与元数据保留未裁剪原串（有专项测试；
   `scoreSemantics`、`decisionId`、`goal`、候选 `id` 等全部走同一判据）。
10. **构造期属性读取的 JS 口径**（:57-58；RV3-M02-OBS-1 + HYG4 RV-HYG3b-1，畸形适配器逐形态
    Node v22.23.3 实测）：缺 `id`/`revision`/`infer` 属性 → 同一合同错误（不是原生
    AttributeError）；`limits` 缺失（undefined）/ null → V8 同文案裸 `TypeError`；
    `limits` 为**非 dict**（字符串 / 数字 / 布尔 / 数组 / 函数 / 任意无该属性的对象）时
    `limits.requestBytes` 是 JS 属性读取、读出 undefined → `positive(undefined)` 假 →
    `TYPED_DECISION_ADAPTER_INVALID`（Python 与 `getattr(adapter, name, UNDEFINED)` 同口径：
    dict 含子类 `.get(name, UNDEFINED)`，装箱原始值 / `list` / `tuple` → `UNDEFINED`，
    其它对象 → `getattr` 缺省）。

## TS 参照与手工期望

- 场景套件 `python/tests/typed/ts/scenarios.mjs`（7 族 94 条；r2 新增 `typed-decision-id` 族
  16 条 id 边界用例与「超时后根取消」结算用例；fix 轮补「缺 `context` 键」请求用例；HYG2 轮补
  `adapter-score-semantics-null-invalid`）、
  替身白名单 `ts/doubles.json`
  （7 个 A01 内置替身，实际使用 `effect-counter`/`recording-log`）、薄录制器 `ts/record.mjs`
  （`--sdk`/`DH_TS_SDK` 必填，无本机默认路径；每次录制重算 `families` 直方图）。
- 第一轮：提交 A = `2ed3edd9`（6 族 75 条场景 + 手工期望）、提交 B = `7cbd7df6`
  （首录，a/b SHA-256 `47475324…`；预备草稿录制未入版本分支、提交不可达，无从核对，不再引用）。
- 第二轮按手工期望协议四步补参照：**A′** = `64738d22`（新族场景 + 初版期望，现有条目不动）、
  **B′** = `bad47593`（首录 92 条；原有 75 条 `expected` 与 `7cbd7df6` 逐条相同；
  初版期望 13 条因构建脚本实参顺序笔误与 TS 不符，按协议原样保留并列出）、
  **C′** = `9f1ab066`（只改这 13 条，逐条 `CORRECTION:` 注明原值与依据）、
  **D′** = `8380ea0a`（重录：`expected` 与 B′ 逐条不变；a/b SHA-256
  `e71c008ff8f715f821211e1a93a8044dcd91fef2cf3cbc1754957455d5a1e886`；`manifest.json`
  `equal:true`、`manual_total:92`、`manual_mismatch:[]`、`families` = 按记录统计的族直方图
  `{valid:10, unknown:12, adapter:21, id:16, semantics:9, effects:6, request:18}`）。
- fix 轮按两步协议补 1 条：**A′** = `ff23143a`（缺 `context` 键场景 + 初版期望，现有 92 条
  条目零改动）→ **B′** = `d3575c4a`（首录 93 条，首录零不符，无 C′/D′；a/b SHA-256
  `5ca8069233958d8ac58b8e88418c6806dbd5033f088f6422d93f371a01a8ef5b`；原有 92 条按 id 逐条
  逐字节相同、相对顺序不变；`families.request` 18→19）。该用例与 `context-undefined` 的
  六态/计数/记录序列完全相同（Node 实测一致）：缺键走 `:74`（快照放行、`r.context` 读出
  undefined），值为 undefined 走快照层 `model-json.ts:81`，期望照实相同、`note` 注明路径依据。
- HYG2 轮按两步协议补 1 条：**A** = `b6ac98a4`（`adapter-score-semantics-null-invalid` 场景
  + 初版期望，现有条目零改动、`reference/` 不动）→ **B** = `b4cd1237`（首录 94 条，首录零
  不符；a/b SHA-256 `986251bbcf7619b4cd7639e5eb7bd8c85220ea1fdc56cf369d94a751c3a8d6d6`；
  原有 93 条按 id 逐条逐字节相同、相对顺序不变；`families.id` 16→17；`manifest.json`
  `equal:true`、`manual_total:94`、`manual_mismatch:[]`）。
- 交叉核对：`test_reference_integrity.py::test_live_manual_file_equals_embedded_manual_exactly`
  逐条结构完全相等（含 `note`）、键集合不多不少、条数 = `manual_total`、重算不符清单 =
  `manual_mismatch`；四种负例自证（改 value、改 note、删顶层键、多顶层键）都必须失败。

## 验证入口与实测数字

- 任务入口：`python -m pytest -q -p no:cacheprovider python/tests/typed/` → **238 passed、0 警告**
  （Python 3.13.12 与 3.12.13 双环境同数；HYG2 基线 234 + 参照重放 1 + 语义测试
  `test_hyg2_null_shapes.py` 3）。
- oracle：`python -m pytest -q -p no:cacheprovider python/validation/oracle/` → **238 passed**。
- 整树一次收集：`python -m pytest -q -p no:cacheprovider python`（exit 0、0 警告）。整树项数随版本分支每次集成变化，以命令的实际输出为准，不在本 README 固定。
- 变异自证：`test_semantics.py` 共 18 个刻意做错的子类——第一轮 9 个（放宽语义/放行未知候选/
  放宽 abstain/跳过响应快照/放弃新鲜度/改坏 catch 优先级/无视控制层拒绝/漏写 verification/
  丢失超时上限）+ 第二轮 7 个（码点长度 `CodePointStripId`、裁剪后长度 `TrimmedLengthId`、
  超时优先 `TimeoutFirst`、缺 context 分支 `NoContextCheck`，与隔离三向
  `AliasingProjection`/`AliasingResult`/`UnfrozenLimits`）+ fix 轮 2 个（畸形宿主 outcome
  读法 `KeyErrorStatusRead`、监听泄漏 `LeakyCombinedSignal`），正确实现满足冻结期望、
  变异实现必然偏离——对应测试族能识别该错误实现。
- 宿主 selected 六态畸形路径（fix 轮，Node 实测）：缺 `status` 键与原始值返回
  （字符串/数字/布尔，属性读出 undefined）→ `FAILED/TYPED_DECISION_CONTROL_REQUIRED`；
  `null`/`undefined` → 属性读取抛 `TypeError`（V8 文案）并向外传播（直通宿主整体 throw、
  W02 形态宿主由 `invoke_outcome` 收敛）。
