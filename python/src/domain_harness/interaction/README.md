# domain_harness.interaction（I02 · 澄清与交互）

移植固定 TS 基线 `7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5` 的
`packages/domain-harness/src/{interaction-protocol,standard-clarification,standard-interaction,standard-interactive-recognition}.ts`。
依赖方向：消费 `domain_harness.decision`（I01）与 `domain_harness.session`（W02），无反向导入。

## 公开接口与类型映射（API.tsv I02 全部 14 项）

| TS | Python | 位置 |
|---|---|---|
| `ClarificationElement` | `ClarificationElement`（class，静态 `prepare`） | `_clarification.py` |
| `ClarificationField` / `ClarificationPreparation` / `ClarificationResponse` | 同名 TypedDict（判别联合收敛为单一 TypedDict + `NotRequired`） | `_clarification.py` |
| `InteractionElement` | `InteractionElement`（class：`current`/`cancel`/`submit` 同步，`run`/`run_in` 异步） | `_element.py` |
| `InteractionDecision` / `InteractionEvent` / `InteractionScope` | 同名 TypedDict / `Protocol` | `_element.py` |
| `InteractionPrompt` / `InteractionPromptSpec` / `InteractionRecord` / `InteractionResponse` / `InteractionSubmitResult` | 同名 TypedDict | `_protocol.py` |
| `runInteractiveRecognitionHandling` | `run_interactive_recognition_handling`（async） | `_recognition.py` |

内部接缝（包属性可导入、不进 `__all__`）：`make_prompt` / `read_response` / `response_data`
（TS `interaction-protocol.ts`，任务补充说明 §9 指定由 I02 实现）、`build_clarification` /
`map_clarification_response`（TS `standard-clarification.ts`）、`_clarification_data`
（TS `clarificationData` 符号静态读取器的等价物，经类属性 `_read_binding` 在调用点解析）。

## 失败通道与停止码

- 交互结果通道是工作流六态：`REJECT`/`FAILED` 的 reason message 恒为
  `Interaction could not continue`（`standard-interaction.ts:40-42`）；`UNKNOWN` 的
  `INTERACTION_UNJOINED_WORK` message 为 `Interaction has unjoined work`（:217）。
  `REJECT`：`CANCELLED`、`INTERACTION_REJECTED`；`FAILED`：`INTERACTION_NOT_RUNNING`、
  `INTERACTION_RESOLVE_ACTIVE`、`INTERACTION_CLARIFICATION_BINDING_FAILED`、
  `INTERACTION_INVALID_PROMPT`、`INTERACTION_DECISION_FAILED`、`INTERACTION_ALREADY_RUN`、
  `INTERACTION_NOTIFICATION_FAILED`（码表见 `standard-interaction.ts:87`；这些停止码是
  冻结合同数据，会照常出现在参照与手工期望里）。
- 协议层失败抛 `Error('INTERACTION_INVALID_DATA')`（`interaction-protocol.ts:91`）；Python
  侧为 `InteractionError`（`name = 'Error'`，与 TS `new Error` 的 V8 观察一致）。
- 澄清失败对象（不抛异常）：`LIMIT` / `INVALID_MAPPING` / `EVIDENCE_FAILED` / `DECISION_FAILED` /
  `CANDIDATE_FAILED` / `STALE_CANDIDATES` / `INVALID_PROMPT` / `PREFILL_FAILED`；
  未决：`DECISION` / `FIELD_APPLICABILITY` / `EVIDENCE_NOT_APPLICABLE` / `NO_FIELDS` / `NO_SUBMISSION`。

## 关键语义核对（逐条对齐源码行号）

- 裁决顺序逐条复现 `standard-clarification.ts:50-108`（证据→决策→ready→状态+DECISION→LIMIT→
  INVALID_MAPPING→逐绑定→NO_SUBMISSION→NO_FIELDS→最终 `make_prompt` 预览校验，
  预览身份 `00000000-0000-0000-0000-000000000000` + `Number.MAX_SAFE_INTEGER`）。
- 已确定（resolved）非选择字段直接跳过（:77-78）；resolved 选择字段算出 prefill 后仍跳过（:95）；
  prefill 只在 `unknown` + `NO_ACCEPTED_ORIGIN` + 恰一提案（:82-83）路径进入表单；
  `source = observation.origin + ':' + projected.source`（:91）。
- `map_clarification_response`：恒等比较（`latest.response is event.response`）、重建表单与
  current 逐字节相等（JS `JSON.stringify` 口径）、绑定与 current 字段一一对应（:113-129）。
- submit 顺序与「同一等待只可捕获一次」（`standard-interaction.ts:78-95`）：通知中重复递交 →
  `ALREADY_SETTLED`；等待结束（pending 清空）后再递交 → `NO_PENDING`；递交时
  `response_data` 快照隔离调用方后续修改。
- 取消优先于已捕获响应（`#wait` :115-117 的 abort 分支先于 captured）；任何取消、停止、
  过期、未验证结果或异常不得变成 `COMPLETE`。
- 每轮 `root.invoke_outcome` 在副作用前预留 1 call + 1 step（W02 账本，只 import 不重写）；
  修订（revise）使全部记录失效，submit 只失效同一 `decisionKey`（:191-193）；`invalidate`
  列表按键过滤（:127-130）。
- 未汇合的 scope 操作 → `UNKNOWN`/`INTERACTION_UNJOINED_WORK`，`finally` 中取消并等待真实
  结算（:220-222）；`run` 只能执行一次（:226）。
- `run_in` 经 `borrow_interaction_scope`（W02）附着受控子作用域：信号双向 once 连接、本地
  取消不伤父根、自身取消且结果 `COMPLETE` 时改判 `REJECT`/`CANCELLED`（:239-258）。

## `.trim()` / `.length` 口径（勘误对齐）

- ECMAScript `String.prototype.trim()` 的空白集合 ≠ Python `str.strip()`。本模块在
  `_protocol.py` 定义 `JS_TRIM_CHARS`（U+0009–000D、U+0020、U+00A0、U+1680、U+2000–200A、
  U+2028、U+2029、U+202F、U+205F、U+3000、U+FEFF；不含 U+0085 与 U+001C–001F），所有 TS
  `.trim()` 移植处一律 `value.strip(JS_TRIM_CHARS)`：
  - `_protocol.py` `_str()`（`interaction-protocol.ts:99`：`title`/`label`/选项
    `label`/prefill `source`/响应 `text` 的非空校验）；
  - `_clarification.py` 预填 `source` 校验（`standard-clarification.ts:90`）。
  边界：U+FEFF-only 字符串 TS 判空；U+0085 / U+001C–001F-only TS 不去 → 非空——
  `test_semantics.py::test_str_uses_ecmascript_trim_character_set` 用这四类边界钉住
  （含预填 `source` 同口径的正反例），改回 `str.strip()` 即失败。
- TS `.length` 是 UTF-16 码元数：字段值长度界（`_protocol.py` `_value_matches` 的
  `minLength`/`maxLength`，`interaction-protocol.ts:141-143`）使用
  `domain_harness.base._utf.utf16_length`，非 BMP 字符（如 emoji）按 2 个码元计量；
  `test_semantics.py::test_value_matches_counts_utf16_units_not_code_points` 钉住
  （emoji 2 码元过 minLength 2、`a` + emoji + `bc` = 5 码元超 maxLength 4），
  改回 `len()` 即失败。UTF-8 字节口径（65536 上限）仍用 `utf8_byte_length`。
  参照侧同口径边界由 6 条 `protocol-boundary/*utf16*`/`*bom*`/`*nel*`/`*separator*`
  与 1 条 `clarification-fields/prefill-source-bom-only-failed` 记录覆盖（见下节）。

## 冻结约定

TS 的 `Object.freeze`（对象）/冻结数组在 Python 表达为 `MappingProxyType` / `tuple`
（`make_prompt`、`response_data`、`build_clarification`/`prepare` 的结果，`prompt`
子对象与 `bindings`）；`ClarificationElement` 实例构造后属性赋值抛 `TypeError`。
可变性差异不影响观察等价（oracle 比较按键集合/下标进行，见 I01 README 同款说明）。

## 可选字段缺失 ≠ `null`（RV-I02-1 取值口径）

外部 JSON 对象的可选字段一律经模块私有 `_get(obj, key)` 取值：键缺失 → `UNDEFINED`，
显式 JSON `null` **原样返回**（它是调用方显式提供的值）。判断「有没有」只用
`not is_undefined(v)`；`null` 必须走进后续校验并被拒，或在 TS 同一个 `catch` 对应的
`except` 里变成相同失败码（如 `projectPrefill: null` 调用时抛 `TypeError` →
`PREFILL_FAILED`，`invalidate: null` 传入 `#invalidate` 后 `null.includes` 抛
`TypeError` → `INTERACTION_DECISION_FAILED`——零记录时 `map` 不执行 `includes`，
与 TS 实测一致为 `COMPLETE`）。`?? default`（如 `minLength ?? 0`）移植为
`_nullish(v, default)`：undefined 与 null 都取默认（`interaction-protocol.ts:143`）。
TS 显式 falsy 判断（如 SC:71 `!binding.candidates`）移植为 `_js_falsy(v)`
（undefined/null/false/0/NaN/空串为 falsy；空数组/空对象为 truthy）。
同一口径只适用于**数据**：JSON 对象的可选字段与返回数据的回调。`onPrompt` 的契约是
`=> void`（`standard-interaction.ts:59,67`）——它不返回数据，Python 的 void 回调
自然返回 `None` 即 JS 的 undefined，因此 `#wait`（`_element.py` `_wait`）以
`returned is not None and not is_undefined(returned)` 判「有无返回值」；类型正确的
Python 回调（`Callable[..., None]`）
不会触发 `INTERACTION_ASYNC_NOTIFICATION`（由
`test_void_on_prompt_returning_none_proceeds` 钉住）。

## 已解释差异（TS 宽松、Python 类型拒绝/等价构造）

1. TS 快照按「描述符必须有 value 且可枚举」拒绝访问器对象；Python dict 无访问器，
   等价负例用非普通对象实例（`_WithGetter`），观察（`INTERACTION_INVALID_DATA`）一致
   （`interaction-protocol.ts:126-127` ↔ `_protocol.py` `_snapshot` 的精确 dict/list 判定）。
2. JS 数组的额外命名属性/稀疏空洞（`own.length !== value.length + 1`）在 Python list 无对应
   构造；等价负例为含 oracle `HOLE` 哨兵的列表（稀疏）与含非字符串键的 dict（符号键）。
3. JS `Symbol` 键：Python 用非字符串 dict 键等价触发「非字符串自有键拒绝」
   （`interaction-protocol.ts:118-119`）。
4. `ClarificationElement` 私有构造：Python 工厂令牌是模块私有对象，`__init__` 之外的
   `object.__new__` 伪造实例在 `_read_binding` 读私有数据时抛 `AttributeError`，被
   `#resolve` 捕获为 `INTERACTION_INVALID_PROMPT`（与 TS 品牌检查 TypeError 同观察）。
5. TS `#private` 字段不是自有属性（`Object.keys` 为空）；Python 以 `_data`/`_sealed`
   下划线私有属性承载，表面测试按「过滤下划线后的自有键」等价映射。
6. TS `Promise` 返回值观察：`async-reject`/`then-getter` 的 Python 等价为协程/`__await__`
   抛错对象，经 `asyncio.ensure_future` + done-callback 只观察拒绝。
7. `await` 的微任务再入：JS 对任何值的 `await` 至少一次微任务再入；Python 等待未挂起协程
   不切换事件轮。`_element.py` `_await` 统一「等待值 + 让步一轮」，`_root_invoke_outcome`
   与 `_wait` 尾部各让步一次，保证与 TS 记录的轮次敏感采样（如 `response-snapshot-isolated-once`
   的第二次递交采样点）逐字节对齐。
8. TS `onPrompt` 显式返回 `null` -> `returned !== undefined` 成立 ->
   `FAILED` / `INTERACTION_NOTIFICATION_FAILED`（`standard-interaction.ts:110`，
   dist@`7775242a` 实测）；Python 的 void 回调返回 `None` 即 JS 的 undefined
   （`test_semantics.py::test_void_on_prompt_returning_none_proceeds`，
   `_element.py` `_wait`），JS 的 null 返回值在 Python 侧不可达——登记为已解释差异。
9. `_invalidate` 的 `null` 键：TS `null.includes` 抛 `TypeError` 进外层 `catch` ->
   `INTERACTION_DECISION_FAILED`（`standard-interaction.ts:128,196`）；Python `in None`
   同样抛 `TypeError` 被同一个 `except` 接住——但零记录时两侧的 `map`/`for` 都不执行
   `includes`，结果均为 `COMPLETE`（dist@`7775242a` 与 Python 双端实测一致）。

## 参照与手工期望交叉核对

- 参照（终版）：`python/tests/interaction/reference/ts-record-{a,b}.jsonl`——**226 条、5 族**
  （`protocol-boundary` 83、`clarification-fields` 63、`clarification-validate` 18、
  `interaction-submit` 40、`interactive-recognition` 22），a/b 逐字节一致，SHA-256
  `53dd93b201253c80bdf3e0581053167739225b86aeba3dbcd50b6199fa57570b`；TS 基线
  `7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`。三次录制均有手工期望先于录制的提交：
  - **首录（210 条）**：A `cb36f226`（场景 + 初版手工期望 210 条，不含 `reference/`）→
    B `5446c5d5`（首录 210 条，零不符；与预备草稿参照 `cmp` 逐字节相同，
    草稿 SHA `1f97ed1b6fe473c49d27b69825257cdb7111f5b5b2417a25a68bf48a18512497`）。
  - **勘误补录（+7 条 → 217 条）**：A′ `5e09b145`（+7 条场景与初版期望，先于录制）→
    B′ `919ce1e8`（217 条，零不符，`0bdf3cb2…`；原 210 条按 id 逐条逐字节相同、
    相对顺序不变，7 条新记录插在各自族内）。
  - **null 负例补录（+9 条 → 226 条）**：A″ `c703a449`（+9 条场景与初版期望，先于录制；
    覆盖第一轮 Review 的 10 处分歧中 TS 参照可确定性驱动的 7 处 + description/required
    两条一致钉）→ CORRECTION `e491771f`（`build-choice-comparison-null` 期望修正为
    INVALID_PROMPT，推导笔误）→ B″ `d04a0bec`（226 条，零不符，
    `53dd93b2…`；原 217 条按 id 逐条逐字节相同、相对顺序不变，9 条新记录插在各自族内）。
    剩余 3 处分歧（read_response `?? 0`、onPrompt 返回 null、invalidate null）按 r2c
    口径处理（期望从 TS 源码行推导，dist@7775242a 实测核对）：
    `test_semantics.py::test_read_response_treats_null_bounds_as_nullish_defaults`（#5，
    read_response 的 `?? 0` / `?? MAX_BYTES` / ToNumber(null)=0）、
    `::test_void_on_prompt_returning_none_proceeds`（#9 按裁定改写：Python void 回调
    返回 `None` 即 void，正常进行；JS 侧返回 `null` 的失败路径在 Python 不可达，
    见已解释差异 #8）、
    `::test_invalidate_null_raises_decision_failed_after_publish`（#10，
    含零记录 `COMPLETE` / 有记录 `DECISION_FAILED` 两半）。
- 手工期望：`python/tests/interaction/manual/expectations.json`（210 + 7 + 9 = 226 条，逐条 `note`
  带源码行号），活文件 ↔ 记录内嵌 `manual` 的精确交叉核对与四种负例自证见
  `test_reference_integrity.py`。
- 验证入口：`python -m pytest -q python/tests/interaction/`——3.13 与 3.12 均
  **299 passed、0 警告**（`--collect-only` 按文件：`test_reference.py` 231、
  `test_reference_integrity.py` 12、`test_surface.py` 18、`test_semantics.py` 28、
  `test_typing.py` 9、`test_raise_names.py` 1）；oracle `python -m pytest -q python/validation/oracle/`
  **238 passed、0 警告**；整树一次收集 exit 0、0 警告（整树项数随版本分支每次集成变化，
  以命令的实际输出为准，不在本 README 固定；3.12 venv 需 `build` + `hatchling>=1.27` 才能跑整树 wheel 测试）。

## 变异自证（改坏实现 → 失败的测试，实测）

| 变异 | 捕获用例（举例） |
|---|---|
| M1 `make_prompt` 漏 submitOnly 必填空选项拒绝 | `test_interaction_matches_ts_reference[protocol-boundary/make-prompt-required-choice-zero-options-submit-only]`、`[interaction-submit/unsatisfiable-submit-only-rejected-before-wait]` 等 4 |
| M2 `map_clarification_response` 漏恒等比较 | `[clarification-validate/identity-copy-failed]`、`test_map_clarification_response_identity_and_binding_guards` |
| M3 `submit` 漏终态检查 | `test_duplicate_submit_two_forms_and_response_snapshot_isolation`、`test_second_run_already_run_and_stale_scope_denied` |
| M6 `#runScope` 漏 UNJOINED 检查 | `[interaction-submit/concurrent-resolve-unjoined]`、`test_concurrent_resolve_is_denied_and_unjoined_work_never_fakes_complete` |
| M7 非 COMPLETE 交给 handle | `[interactive-recognition/decide-non-complete-passthrough]`、`[interactive-recognition/binding-failed-tampered-accessor]` 等 3 |
| M9 prefill 不走 unknown+单提案路径 | `[clarification-fields/prefill-from-single-proposal]`、`[clarification-fields/prefill-async-function-rejected]` 等 9 |
| M10 invalidate 列表过滤反置 | `[interaction-submit/invalidate-listed-key-only]`、`[interaction-submit/two-rounds-monotonic-revision]` 等 4 |
| M11 `read_response` 漏 revise 空 values 拒绝 | `[protocol-boundary/read-response-revise-empty-values]` |
| M12 `_get` 改回 `.get`（缺失与 null 合并为 `None`） | 入口实测 **132 failed / 167 passed**（299 项，含 raise 名字守卫测试）；9 条 null 负例中**仅 3 条失败**（`clarification-fields/build-choice-comparison-null-invalid-mapping`、`prefill-projectprefill-null-failed`、`prefill-projected-null-failed`——缺失键并入 `None` 后 `_present`/`is_undefined` 判「有没有」的口径被破坏），6 条 `make-prompt-*-null`（`choice-comparison`/`description`/`number-min`/`prefill`/`required`/`string-minlength`）仍通过：注入的是**显式 null**，`.get` 下同为 `None`、走同一条拒绝路径，throw 期望不变 |
| M13 `_value_matches` 去掉 `?? 0`/`?? MAX_BYTES`（null 界兜底） | `test_read_response_treats_null_bounds_as_nullish_defaults` |

| M14 `#wait` 改回 r2b 写法（初值 `UNDEFINED` + `is_undefined` 判 returned） | `test_void_on_prompt_returning_none_proceeds`（void 回调被误判为有返回值 -> NOTIFICATION_FAILED） |
| M15 `#resolve` 改回 `invalidate is not None` | `test_invalidate_null_raises_decision_failed_after_publish` |

另 4 个锚点变异（cancel 先清 pending 的次序、current() 忽略 captured、
revise 改列表失效、run_in 改判）在本测试集下语义等价、无可观察差异，不计入上表；
行尾卫生变异（`str.strip()`/`len()` 回退）由上文
`test_str_uses_ecmascript_trim_character_set` /
`test_value_matches_counts_utf16_units_not_code_points` 捕获。
