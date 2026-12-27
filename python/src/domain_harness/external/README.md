# domain_harness.external（N01 · 跨工作流通信 · Issue #1972）

对应 TS `packages/domain-harness/src/standard-external-workflow.ts` 与
`standard-workflow-http.ts`（基线 `7775242a`）。8 项根导出：运行值
`WorkflowEndpointElement` / `ExternalWorkflowElement` / `http_workflow_transport`，类型
`WorkflowIdentity` / `WorkflowCall` / `WorkflowReply` / `WorkflowEndpointOptions` /
`WorkflowTransport`。

## 公开接口与类型映射

| TS | Python | 说明 |
|---|---|---|
| `WorkflowEndpointElement(options)` | `WorkflowEndpointElement(options)` | 宿主入口；`handle(raw)` 异步，异常通道 |
| `ExternalWorkflowElement(identity, transport)` | 同名 | 父任务侧调用；`invoke(root, input, current, verify)` 返回六态 dict |
| `httpWorkflowTransport(http, url, headers?)` | `http_workflow_transport(http, url, headers=UNDEFINED)` | 返回 async 传输函数 `(request, signal)` |
| `WorkflowIdentity` / `WorkflowCall` / `WorkflowReply` | `TypedDict`（后两者继承前者三字段） | 字段名保持 TS 原样 |
| `WorkflowEndpointOptions` | `TypedDict` | `identity` / `limits` / `authorize` / `handle` |
| `WorkflowTransport` | `runtime_checkable Protocol`（`__call__(request, signal)`） | 返回 awaitable |

运行依赖只有标准库与已集成模块：`domain_harness.base`（`snapshot_json` / `parse_json` /
`js_number_to_string` / `json_quote` / `js_object_keys` / `utf16_length` / `UNDEFINED`）、
`domain_harness.session`（`StandardWorkflowSession`，只 import 不复制语义）、
`domain_harness.http`（`HttpElement` 类型标注）。

## 失败通道

- 端点用**异常通道**：构造校验失败 `Error('WORKFLOW_ENDPOINT_CONFIG')`；`handle(raw)` 的
  快照（`snapshot_json(…, 65536)`）`MODEL_*` 异常**不捕获**；身份不匹配、关联字段非法、缺
  `input` 或 `authorize(request)` 为假值 → `Error('WORKFLOW_REQUEST_DENIED')`；子运行
  `childRun`/`childScope` 为空或结果不是合法六态 → `Error('WORKFLOW_CHILD_OUTCOME')`。
- `invoke` 返回六态：STALE / REPLY_UNPROVEN / RESULT_UNPROVEN / TRANSPORT_UNPROVEN 一律
  `UNKNOWN`（`stop()` 口径 `message == code`）；`invoke_outcome` 自身的预算/会话级拒绝在
  action 之外，返回 `FAILED`（`WORKFLOW_CALL_BUDGET` / `WORKFLOW_STEP_BUDGET`，message
  `'Workflow could not complete'`，无副作用）。独立错误通道不统一包装成六态；任何取消、
  超时、停止、未验证或异常都不得变成 COMPLETE。

## 关键语义核对（TS 行号以基线 `7775242a` 为准）

- 端点校验（`standard-external-workflow.ts:50-64`）：身份三字段严格相等；correlation/
  parentRun/parentScope 过 `id`（UTF-16 长度 1..1024）；`hasOwn(input)`；`authorize(q)`
  传入快照。子会话经 `StandardWorkflowSession(limits).run(...)`；run 的 limits 校验与预算
  拒绝发生在 root 创建之前，此时 `childRun` 仍为 `''` → 同样落入
  `WORKFLOW_CHILD_OUTCOME`（参照 `external-endpoint/child/limits-*`）；业务 handle 抛异常
  被 run 捕获 → 回执 outcome 为 `FAILED/WORKFLOW_EXECUTION_FAILED`（不抛）。
- `authorize` 是**假值判断**（`:57` `!o.authorize(q)`）：返回 `1`、`'yes'` 等任何真值都
  放行；`current()` / `verify()` 是严格 `!== true`（`:81`、`:85`、`:87`）——两侧不对称
  （CTRL-ERR-9 (1)），参照两侧都有用例。
- 回执校验（`:84`）在 `json(reply)` **之后**：非法 JSON 值回执（含 undefined 属性、
  自引用、超限）先在快照处失败 → `UNKNOWN/WORKFLOW_TRANSPORT_UNPROVEN`（catch-all，
  非 REPLY_UNPROVEN；verify 抛异常同样落此通道）。校验只做**各自对应**比较：`childRun`
  对 `parentRun`、`childScope` 对 `parentScope`，没有交叉比较（`childRun == parentScope`
  放行，CTRL-ERR-9 (2)）。校验失败时 `current()` 只被调用 1 次（`:84` 先于 `:85`）。
- 传输（`standard-workflow-http.ts:10-12`）：固定 POST、`{...headers,
  'content-type': 'application/json'}`（调用方 content-type 被字面量覆盖）、body 用
  JS `JSON.stringify` 口径（`js_number_to_string` + `json_quote` + `js_object_keys`，
  与 A01 校准投影同源）；`status != 200` → `WORKFLOW_HTTP_UNPROVEN`（B07 不跟随重定向，
  3xx 亦然）；否则 `parse_json(body, 65536)`。凭据由宿主经 `headers` 提供，不属于
  Workflow 证据——测试只用明显测试标记（如 `local-test-not-a-secret`）。
- 不确定性：传输超时/断连/抛错/非法 JSON → `UNKNOWN`；**没有自动重试**——每条失败用例
  断言 transport 恰被调用 1 次（HTTP 端到端再加服务端请求计数 = 1）。
- 请求体构造：`q = {...identity, correlation: uuid4(), parentRun: root.runId,
  parentScope: root.scopeId, input: snapshot_json(input, 65536)}`；`correlation` 是随机
  UUID v4——对照时按形式归一化（`<uuid4>` + 布尔事实），随机值不进参照记录。

## 已解释差异（TS → Python）

1. **根取消（signal 分支）**：TS `:81`/`:85` 的 `root.signal.aborted` 在 native 会话不可达
   （native `ScopeLifetime` 无 upstream，signal 永不 abort，
   `native-workflow-composition.ts:113-124`），因此 TS 参照只能经 `current()` 表达根取消；
   照合同实现了 signal 分支，由 Python 测试覆盖。TS 侧：`standard-external-workflow.ts:81,85`；
   Python 侧：`_caller.py:41`（传输前首查）与 `:70`（应答后复核）。两种形态都有测试点名：
   传输前取消 → `UNKNOWN/WORKFLOW_CALL_STALE`（stub 根直接钉住第一析取支，
   `test_behavior.py::test_invoke_pre_transport_cancelled_root_yields_stale_with_zero_transport_calls`，
   transport 0 次）；真实会话里同一检查被准入遮蔽——预 abort 的根 → `FAILED` /
   `WORKFLOW_SCOPE_CLOSED` 且 transport 0 次
   （`test_behavior.py::test_invoke_pre_aborted_root_yields_failed_scope_closed_without_side_effects`）；
   传输**中途** abort 根 signal 的 signal 分支本身 → `UNKNOWN/WORKFLOW_CALL_STALE`
   （`test_behavior.py::test_invoke_signal_branch_returns_stale_when_root_aborted_midflight`）。
2. **TypeError 文案**：`validIdentity(null)` / `options === null` 等在 TS 里是 V8
   `TypeError`（如 ``Cannot read properties of null (reading 'contract')``），不是
   `WORKFLOW_*_CONFIG`。Python 复刻同一文案口径并抛 `TypeError`（`_checks.py` /
   `_endpoint.py`）；参照记录含 null 与 undefined 两种文案（`external-endpoint/ctor/*`、
   `external-run/ctor/identity-null`）。其余非 dict 的 identity 在 TS 里经包装对象读出
   `undefined` → 走 CONFIG；Python 以 `isinstance(..., dict)` 等价处理。
3. **冻结 vs 拷贝**：TS 构造器 `Object.freeze({...})`；Python 存浅拷贝（dict 不可冻结），
   字段集合一致。
4. **类型化边界的拒绝**：TS 经 JS 隐式转换宽松接受的形态（如非函数的 `authorize` 数字
   `42`、缺键 options）在 Python 里由相同的运行时检查拒绝并抛同一错误码；identity 为
   数字/字符串等包装对象时 TS 读出 `undefined` → `WORKFLOW_*_CONFIG`，Python
   `isinstance(dict)` 检查等价拒绝（两端行号：TS `:32-33,50-51,74-75`；Python
   `_checks.py::valid_identity`、`_endpoint.py`/`_caller.py` 构造器）。
5. **undefined 哨兵**：TS `undefined` 在 Python 由 `base.UNDEFINED` 表示；`$undefined`
   场景标记在驱动里映射为该哨兵，`snapshot_json` 照常拒绝（`MODEL_INVALID_JSON`）。

### 已知重复与不可达分支

- **重复**：`_endpoint.py:28-42` 的 `_identity_checked` 与 `_checks.py:27-39` 的
  `valid_identity` 校验体逐行相同。无行为差异：`None`/`undefined` 两端最终产出的
  TypeError 文案逐字相同（`_identity_checked` 的 None 分支 + `property_read_undefined_error()`
  与 `valid_identity` 经 `property_read_type_error` 的 null/undefined 显示分支同串）；非 dict
  一律 `False`；dict 分支的判定序列一致。保留原因：两处对应 TS 的两个不同调用点
  （`:33` 身份校验与 `:50` 构造器），各自的文件内 TS 行号映射保持局部；收敛为纯委托
  需删除 13 行（超过预先核定的 ≤ 10 行），故不动代码。
- **不可达分支**：`_checks.py:82-96` `property_read_type_error` 的
  bool/int/float/str 显示分支（`:88-93`）从调用点不可达——全部三个调用点
  （`_checks.py:29-30`、`_endpoint.py:30-31`、`_endpoint.py:54-55`）都在调用前把实参
  收窄到 None/undefined。保留原因：这是共享的 V8 文案格式化器，收窄只在当前调用点成立，
  函数本身按完整 V8 口径实现（与 TS `String(x)` 语义对齐），删除分支会让未来的调用点
  静默产出错误文案。

## 参照与手工期望交叉核对

- 协议顺序四步提交（本工位 `task/python-v0.1.0-N01`）：
  - 提交 A `245ce859`：最终版场景/录制器/替身白名单 + **初版**手工期望（177 条 + 1 条
    后补用例的诚实注记），先于任何录制；
  - 提交 B `59734772`：**首录**（a/b sha256
    `14ea4d71a7f586d7618d9e91a96f53d2c23b20ee5e5d7ac330fd056a8b209ea2`），与初版手工期望
    的 31 条不符**原样保留**（manifest `manual_mismatch` 有清单）；
  - 提交 C `70a8c21e`：**CORRECTION**（只改 `manual/expectations.json`，31 条修正，原值
    与依据留在 git 历史，note 追加 `CORRECTION:`）；
  - 提交 D `24deb105`：**重录**（a/b sha256
    `f765d6388842c120b5ed0e81fabe2eb3a90ef2c2b4c9c5f943cbdd2e0d76073a`，
    `manual_mismatch` 清零）；
  - 后续提交（见 git log）：为两条预算用例的 note 补上依据文件引用并重录（a/b sha256
    `f39e5d6da9329b96f53db77cf94448eb251fb7b353efa42622d806bc2cfda1f1`，`expected` 与
    提交 D 逐条相同，仅该两条 `manual`/`digest` 变化，`manual_mismatch` 保持为空）。
- 第二轮（VAL-N01-1，回应独立 Validation「202 当成功」注入未被覆盖）按同一协议重走：
  提交 A′ `3fc195fe`（场景补 `external-transport/response/status-202`——`status-204`
  已在参照中——+ 初版手工期望，note 引用 `standard-workflow-http.ts:10-12`，先于录制）；
  提交 B′ `668cbec5`（首录 179 条：a/b sha256
  `d9d460e0456153ea3b02bab04a253d899c989c49577c6b2fa2a7346cb607331c`，`manual_mismatch`
  为空，一次命中）。族直方图：external-endpoint 59 / external-transport 41 /
  external-run 62 / external-boundary 17。原有 178 条的 `expected` 与提交
  `7f2961fc` 终版逐条相同（比对脚本输出见汇报）。
- **草稿区首录没有保留**（草稿历史里修正与场景修复混在同一提交，不符合手工期望协议）；
  正式工位按协议顺序重新走了一遍四步提交，首录使用初版手工期望与最终版场景。比对脚本
  证明提交 B 与提交 D 的 178 条记录 `expected` 逐条相同（178/178），仅被修正条目的
  `manual`/`digest` 不同；与预备阶段草稿参照（`3665ca17`）相比唯一字节差异是新补用例
  `external-boundary/input/nested-legal-input-fails-echo-reply` 的 `manual` 注记（正式版
  多一段如实说明「草稿区首录暴露了回显会让回执快照深度 +2 之后才补」），该条 `expected`
  相同。
- 交叉核对：`test_reference_integrity.py::test_live_manual_file_equals_embedded_manual_exactly`
  逐条结构完全相等（含 `note`）、键集合不多不少、条数 = `manual_total`、重算不符清单 =
  `manual_mismatch`，并做四种负例自证（改 value、改 note、删顶层键、多顶层键都必须失败）。

## 验证入口与实测数字（合并树 `dd67d36b`，解释器 3.13.12 / 3.12.13）

- 任务入口 `python -B -m pytest -q -p no:cacheprovider python/tests/external/`：
  **238 passed、0 警告**（3.13.12 与 3.12.13 同数）。按文件实测条数（`--collect-only -q`）：

  | 文件 | 条数 |
  |---|---|
  | `test_reference.py`（179 条逐条重放 + 套件级覆盖断言） | 184 |
  | `test_reference_integrity.py`（双录一致、manifest、活文件交叉核对 + 四负例） | 13 |
  | `test_surface.py`（API.tsv/成员/签名/TypedDict/Protocol/根公开面） | 9 |
  | `test_behavior.py`（按族语义与变异敏感断言；含 VAL-N01-1 的 202/204 边界与传输前取消） | 25 |
  | `test_typing.py`（assert_type 样例与负形状） | 7 |
  | 合计 | **238** |

- oracle `python/validation/oracle/`：**238 passed**。
- 整树一次收集 `python`：**5512 passed、0 警告**（版本分支 `a9592cd8` 基线 5274 +
  本模块 238）；3.13 与 3.12 各跑一次，同数。
- Python 3.12 环境：`uv venv --python 3.12`，装 pytest/pyyaml/build/hatchling
  （B01 wheel 测试声明的 dev extra）。
- 门禁：`python/` 无警告过滤记号；写集内无占位符记号（整词匹配）。

### 变异自证（11 处实现变异，逐处被下列测试捕获后恢复）

| # | 变异 | 捕获用例 |
|---|---|---|
| 1 | 删除应答后新鲜度复核（EW:85） | `test_reference.py[external-run/stale/current-flips-after-reply]` |
| 2 | 传输盲重发（调用两次） | `test_reference.py[external-run/budget/parallel-two-ok]`（effects 计数 2→4） |
| 3 | 传输成功当业务完成（一律改报 COMPLETE） | `test_reference.py[external-run/invoke/reject-echo]` |
| 4 | authorize 改严格 True 判断 | `test_reference.py[external-endpoint/allow/authorize-truthy-one]` |
| 5 | current 改假值判断 | `test_reference.py[external-run/stale/current-one-initial]` |
| 6 | 加交叉比较（childRun vs parentScope） | `test_reference.py[external-run/reply/childrun-equals-parentscope-passes]` |
| 7 | COMPLETE 不再要求自有 value | `test_reference.py[external-endpoint/child/outcome-complete-no-value]`、`[external-run/reply/outcome-complete-no-value]` |
| 8 | null options 报 CONFIG 而非 V8 TypeError | `test_reference.py[external-endpoint/ctor/options-null]` |
| 9 | REPLY_UNPROVEN 改 FAILED 六态 | `test_reference.py[external-run/reply/contract-mismatch]` |
| 10 | WFH:11 判定放宽为 `200 <= status < 300`（VAL-N01-1） | `test_reference.py[external-transport/response/status-202]`、`[status-201]`、`[status-204]`、`test_behavior.py::test_http_transport_202_and_204_are_2xx_but_not_success_no_retry`、`test_behavior.py::test_http_transport_non_200_invalid_json_and_http_errors`（入口实测 5 failed / 233 passed） |
| 11 | 只删传输前的 root.signal.aborted 检查（EW:81 第一析取支） | `test_behavior.py::test_invoke_pre_transport_cancelled_root_yields_stale_with_zero_transport_calls`（应答后复核仍在，其余用例不受影响——冗余防线，与 Validation 记录一致） |
