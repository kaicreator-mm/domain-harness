# `domain_harness.decision`（I01 证据与决策）

本包移植固定 TS 基线 `7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5` 的：

- `packages/domain-harness/src/standard-evidence.ts`（`resolve_evidence`、`invalidate_evidence` 及 8 个相关类型）
- `packages/domain-harness/src/standard-decision.ts`（`select_next_decision` 及 3 个相关类型）
- `packages/domain-harness/src/standard-candidates.ts`（`prepare_candidates` 及 5 个相关类型）
- `packages/domain-harness/src/semantic-data.ts`（私有语义数据基础）
- `packages/domain-harness/src/interaction-protocol.ts` 的类型声明子集

共 21 项 API.tsv（`task == "I01"`）声明：运行值 4（函数）/ 类型 17。
根包 `domain_harness` 的公共汇总导出属于 G01，本包只通过 `domain_harness.decision` 导出，
不修改根 `__init__.py` 与 `pyproject.toml`。

- 实现文件：`__init__.py`（导出 21 项，`__all__` 恰为这 21 个名字）、`_evidence.py`、`_decision.py`、
  `_candidates.py`、`_semantic.py`、`_protocol.py`、`_js.py`。
- 运行依赖：仅标准库与前置 A02 的 `domain_harness.base`、前置 B03 的 `domain_harness.query`
  （`prepare_candidates` 直接复用 `BoundedQueryElement.select`，不重写有界查询）；
  不新增第三方运行依赖，不 import `dh_oracle`、不访问 Node/网络/文件/子进程，
  不反向导入根包、不导入 `domain_harness.actor`。

## 1. 公开接口与类型映射

| TS 名 | Python 名 | kind | 说明 |
|---|---|---|---|
| `resolveEvidence` | `resolve_evidence` | function | `(requirements, observations, context, policy, max_items)` |
| `invalidateEvidence` | `invalidate_evidence` | function | `(keys, changed, declarations, limits)` |
| `selectNextDecision` | `select_next_decision` | function | `(decisions, limits)` |
| `prepareCandidates` | `prepare_candidates` | function | `(source, current, policy, limits)` |
| `EvidenceOrigin` | `EvidenceOrigin` | type | `Literal["authority", "user", "derived", "default", "recommendation"]` |
| `EvidenceObservation` | `EvidenceObservation` | type | `TypedDict(Generic[K, V])`；`value` 为 `NotRequired`（`known` 必带） |
| `EvidenceRequirement` | `EvidenceRequirement` | type | `TypedDict(Generic[K])`：`key`、`accepts` |
| `EvidenceContext` | `EvidenceContext` | type | `TypedDict`：`scope`、`revisions: dict[str, str]`、`asOf: NotRequired[float]` |
| `EvidenceResolution` | `EvidenceResolution` | type | 失败/成功联合收敛：`reason`/`items` 为 `NotRequired` |
| `EvidenceDependency` | `EvidenceDependency` | type | `TypedDict(Generic[K])`：`key`、`dependsOn` |
| `EvidenceInvalidation` | `EvidenceInvalidation` | type | 失败/成功联合收敛：`stale`/`retained` 为 `NotRequired` |
| `DecisionCondition` | `DecisionCondition` | type | `Literal["yes", "no", "unknown", "conflict"]` |
| `DecisionDescription` | `DecisionDescription` | type | `TypedDict(Generic[K])`：四态 + `dependsOn` + 有限 `priority` |
| `DecisionSelection` | `DecisionSelection` | type | 失败/成功联合收敛：`rows`/`status`/`key` 为 `NotRequired` |
| `CandidateEntry` | `CandidateEntry` | type | `TypedDict(Generic[T])`：`id`/`scope`/`revision`/`value` |
| `CandidateSource` | `CandidateSource` | type | `TypedDict(Generic[T])`；`entries` 为 `NotRequired` |
| `CandidateAssessment` | `CandidateAssessment` | type | `TypedDict`：`status` + `reason: NotRequired[str]` |
| `CandidateProjection` | `CandidateProjection` | type | `TypedDict`：`label`/`priority`/`cells` 必填，其余 `NotRequired` |
| `CandidatePreparation` | `CandidatePreparation` | type | 失败/成功联合收敛：全部结果键为 `NotRequired` |
| `InteractionCandidate` | `InteractionCandidate` | type | `TypedDict`：`id`/`label` 必填，`reason`/`scope`/`recommended` 可选 |
| `InteractionField` | `InteractionField` | type | TS 判别联合收敛为单一 `TypedDict` + `NotRequired`（`_protocol.py`） |

约定（L2 §1、§9 补充说明）：

- 方法名与回调形参转蛇形；数据字段名保持原样（`asOf`、`maxItems`、`dependsOn`、
  `incompleteReasons` 等不改成蛇形，序列化直接对齐 TS 字段名）。
- `EvidenceValidity` 因字段 `from` 是 Python 关键字，用函数式
  `TypedDict("EvidenceValidity", {"from": float, "until": float})` 保持字段名。
- 定义 `TypedDict` 的模块不使用 `from __future__ import annotations`（A02/B03 先例：
  避免 `NotRequired` 在类创建时是字符串，导致 `__required_keys__`/`__optional_keys__` 失真）。

## 2. 失败通道（不是工作流六态）

四个函数都是同步纯计算，对域级非法输入**不抛异常**，返回冻结的失败对象：

- `resolve_evidence` / `invalidate_evidence`：`{"complete": False, "reason": ...}`；
  `reason ∈ {LIMIT, INVALID_EVIDENCE, INVALID_DEPENDENCY, POLICY_FAILED}`（按各自子集）。
- `select_next_decision`：`{"complete": False, "reason": "LIMIT" | "INVALID_DECISION" | "INVALID_DEPENDENCY"}`。
- `prepare_candidates`：`{"status": "failed", "complete": False, "reason": FailureCode}`。

返回结构中的可选字段（`key`、`reason`、`value`、`scope`、`recommended`、`validity`）缺失时不带键
（缺失 ≠ `None`）。未知不能视为否：`unknown` / `conflict` / `missing` 都不折叠成「否」。

只有 TS 引擎的结构性误用会按 V8 文案抛 `TypeError`（如读取 `undefined` 属性：
`Cannot read properties of undefined (reading 'validity')`），供参照 throw 场景逐字段比对。

错误/失败码全集（均由参照覆盖）：

- `resolve_evidence`：`LIMIT`（`max_items` 非 `[0, 4096]` 安全整数或 requirements/observations/
  `context.revisions` 条数超限）、`INVALID_EVIDENCE`（scope 空白、`asOf` 非有限、需求键空白/重复、
  `accepts` 为空/超 4 项/含重复/含 `recommendation` 等不可接受来源、观察键未声明、`origin`/`state`
  非法、`known` 缺 `value` 或值为 `undefined`、`validity` 非有限或 `from >= until`）、
  `POLICY_FAILED`（`equal`/`rank` 为 async 函数、`rank` 返回 Promise 或非有限数、`equal` 返回
  Promise 或非布尔、循环内任何异常）。
- `invalidate_evidence`：`LIMIT`（`maxItems ≤ 4096`、`maxDependencies ≤ 16384`、各长度、累计边数）、
  `INVALID_DEPENDENCY`（keys 重复/空白、`changed` 重复或不在 keys 内、声明键未知/重复声明、
  `dependsOn` 重复/含未知键/有环）。
- `select_next_decision`：`LIMIT` → `INVALID_DECISION`（键空白/重复、`priority` 非有限、条件非四态）
  → `INVALID_DEPENDENCY`（重复/未知/有环/累计边数），校验顺序按源码。
- `prepare_candidates`：`LIMIT`（`maxVisited ≤ 4096`、`maxReturned ≤ 256`、`comparisonLabels ≤ 32`、
  `entries ≤ 4096`、`{options, comparison}` 的 JSON 字节数 ≤ 65536）、`INVALID_CANDIDATE`
  （scope/revision 文本、标签空白/重复、候选 id 非法或重复、缺自有 `value`）、`STALE_SOURCE`、
  `STALE_CANDIDATE`、`SOURCE_FAILED`、`ASSESSMENT_FAILED`、`PROJECTION_FAILED`。

## 3. 关键语义核对（以源码与参照为准）

- 适用性过滤（`standard-evidence.ts:116`）：`source.scope == context.scope` 且
  `context.revisions[source.id] == source.revision` 且（无 `validity`，或 `asOf` 已定义且
  `from <= asOf < until`）。**有 `validity` 但没有 `asOf` 的观察不适用**。
- `proposals` = 适用且 `known` 且来源为 `recommendation` 或 `default` 的观察；选择循环跳过
  `recommendation` 与未被接受的来源；`rank` 缺省按 0；取最高 rank 的全部并列项为 `evidence`。
- 逐键结论优先顺序：已知值互不相等或选中项含 `not-applicable` → `conflict`；否则选中项含
  `unknown` → `EXPLICIT_UNKNOWN`；否则有已知值 → `resolved`（第一个已知值）；否则选中项非空 →
  `not-applicable`；否则该键完全无观察 → `missing`；否则 `NO_APPLICABLE_EVIDENCE`/`NO_ACCEPTED_ORIGIN`。
- 快照只复制元数据：`snapshot` 仅保留 `source` 的 `id`/`scope`/`revision`/`validity`
  （`validity` 仅 `from`/`until`），丢弃任何额外凭据字段；业务 `value` 按引用保留、绝不复制。
- 失效传播：失效集合 = `changed` ∪（`changed` 非空时**所有没有声明的键**）∪ 沿依赖向下游传播的
  全部后代；`stale`/`retained` 按 `keys` 原顺序输出。
- 决策行求值按拓扑序：`applicable == "no"` → `skipped/NOT_APPLICABLE`；非 `yes` →
  `conflict`（当值为 conflict）或 `unresolved/APPLICABILITY`；`required == "no"` →
  `skipped/NOT_REQUIRED`（且 `satisfied == "yes"` 且无阻塞时加入 `available`）；非 `yes` →
  `NECESSITY`；`satisfied ∈ {unknown, conflict}` → `SATISFACTION`；有未就绪依赖 →
  `blocked/DEPENDENCY`（`blockedBy` 按 `dependsOn` 顺序）；`satisfied == "yes"` →
  `satisfied/SATISFIED`（加入 `available`）；否则 `eligible/NEEDS_DECISION`。
  同优先级取输入顺序第一个 `eligible`；无 `next` 时状态依次 `conflict` > `unresolved` >
  `blocked` > `ready`。
- 候选：谓词内按访问顺序校验（id 非法或重复 → `INVALID_CANDIDATE`；scope/revision 不符 →
  `STALE_CANDIDATE`；`assess` 返回 `eligible` 选中，`excluded`/`unknown` 记入 `issues` 并保持
  访问顺序）；`incompleteReasons` 入列顺序固定（`SOURCE_INCOMPLETE`、`QUERY_VISIT_LIMIT`、
  `QUERY_RESULT_LIMIT`、`ASSESSMENT_UNKNOWN`）；投影按 `priority` 降序稳定排序；
  `options` 只在 `complete` 时保留 `recommended: true`；`comparison` 为每行标签到
  `{候选 id: 单元格}` 的映射（键按选中顺序）。

## 4. 与 TS 的已解释差异

- TS 返回 `Object.freeze` 的只读对象；Python 返回全新普通 `dict`/`list` 副本（A02/B03 先例：
  Python 无深冻结约定，oracle 比较按键集合/下标进行，可变性差异不影响观察等价）。
- 业务 `value`（证据值、候选 `value`）按引用保留，不做复制或深拷贝。
- `context.revisions` 在 TS 参照中是 `ReadonlyMap`；线码两端都传普通对象（TS 场景侧包成
  `Map`，Python 侧保持 `dict`），`size`/`get` 语义逐字段等价。
- `dense` 对 Python list 恒真；oracle 线码把 JS 稀疏数组还原为含 `HOLE` 哨兵的 list，因此仍逐位
  检查空洞。`dependencyOrder`/`validLimit`/`opaqueId` 为逐行移植（`opaque_id` 的 `$` 锚与 JS 一致，
  允许串尾换行前匹配）。
- 非列表形状的结构性误用（如给数组形参传普通 dict）在 TS 里以「方法不存在」抛错，Python 侧的
  异常类型/文案未必逐字一致；参照场景只覆盖数组形输入与已录制的 nullish throw 路径。

## 5. 参照与手工期望交叉核对

测试以 `dh_oracle.loads_strict` 严格读取活文件 `python/tests/decision/manual/expectations.json`，逐条断言其与 `reference/ts-record-a.jsonl` 记录内嵌的 `manual` 结构完全相等（含 `note`），顶层键集合与带 `manual` 的 case 集合恰好一致、条数等于 `manifest.json` 的 `manual_total`、`dh_oracle.diff_manual` 重算的不符清单等于 `manual_mismatch`，活文件因此与 `reference/` 一样受 `.gitattributes` 的 `-text`（LF 精确字节）与该交叉核对双重保护。
