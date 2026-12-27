# domain_harness.actor（W01 · Issue #1966）

终态与 Actor 模块：移植 `packages/domain-harness/src/standard-workflow.ts`（TS 基线 `7775242a`），提供六态判别联合、`WorkflowElement` 抽象类、`XStateWorkflowElement` 标准元素，以及本模块自有的 Python 原生 Actor 协议与最小状态表执行器（不移植 XState 通用库、不调用 Node/子进程、不反向导入 W02 会话）。

## 1. 公开声明（API.tsv W01，共 3 项）

根包 `domain_harness` 的顶层导出由 G01 统一装配；本任务 Python 名从 `domain_harness.actor` 导入（`domain_harness/__init__.py` 未改动）。

| TS 声明 | Python 名 | kind | 成员映射（字段名保持原样，方法名蛇形） |
|---|---|---|---|
| `StandardWorkflowOutcome` | `StandardWorkflowOutcome` | `type` | `TypedDict` 联合；`WorkflowComplete[Output]` / `WorkflowNonComplete` / `WorkflowReason` |
| `WorkflowElement` | `WorkflowElement` | `class` | `abc.ABC` + `abstract async def run(self, input)`；不可直接实例化 |
| `XStateWorkflowElement` | `XStateWorkflowElement` | `class` | `run(input)` -> `run`；`runIn(...)` -> `run_in(input, root, options)` |

- `StandardWorkflowOutcome` 精确形态：
  - `{ "status": "COMPLETE", "value": output }` —— **只有真实 `done` 经 `map_output` 映射后才可能产生**；
  - `{ "status": "REJECT" | "ASK" | "WAIT" | "UNKNOWN" | "FAILED", "reason": {"code": str, "message": str} }`。
- `XStateWorkflowElement(logic, map_output)` 参数保留映射名 `map_output`；实例持有 `definitionId = str(uuid.uuid4())`（TS `randomUUID()` 对应 Python `uuid.uuid4()`，字段名 `definitionId` 保持原样），只在带 `attached` 作用域（`run_in` / `run_actor`）的投影回调 `attached.project(self.definitionId, ...)` 中对外传递。

## 2. 原生 Actor 协议（非根导出）

定义于 `_protocol.py` 并由 `domain_harness.actor` 再导出：

- `Actor`（`Protocol`）：`start()`、`stop()`、`get_snapshot()`、`subscribe(observer) -> 句柄(unsubscribe())`。
- `Observer`（`Protocol`）：`next(snapshot)` / `error(error)` / `complete()`；`NativeActor.subscribe` 同时兼容只实现部分方法的对象、含同名键的 `dict` 或纯 `callable`（视作 `next`）。
- `Subscription`（`Protocol`）：`unsubscribe()`（幂等）。
- `ActorLogic`（`Protocol`）：`get_initial_snapshot(actor_scope, input)`、`transition(snapshot, event, actor_scope)`，可选 `start(snapshot, actor_scope)`。
- `Snapshot`（`TypedDict`）：`status: Required["active"|"done"|"error"|"stopped"]`，可选 `output` / `error` / `value` / `context` / `input`。
- `CancellationSignal`（`Protocol`）：`aborted: bool` 属性、`add_event_listener("abort", listener, *, once=False)`、`remove_event_listener("abort", listener)`；另提供原生 `AbortController` / `AbortSignal`（同步按注册序派发、`once` 先移除再回调、重入 `abort()` 只派发一次、派发中被移除的监听不再触发、重复 `abort()` 无副作用）。

所有 `Protocol` 均为结构化类型（鸭子类型），不强制继承；`@runtime_checkable` 协议支持 `isinstance` 检查，不能直接实例化。

## 3. XState v5 通知时序核对结果（custom XState `5.33.2-dh.1`）

核对依据：`node_modules/xstate` 中 `Actor` 类（`update` / `start` / `_process` / `_stop` / `_stopProcedure` / `_complete` / `_reportError` / `_initState` / `subscribe`）、`Mailbox` 链表实现、`macrostep` / `microstep` / `getInitialSnapshot` 与 TS 运行时探针、75 条录制参照的双端轨迹比对。结论如下：

1. **`create_actor` 即计算初始快照**：`get_initial_snapshot` 在 actor 构造期调用，抛错被捕获为 `{status: "error", ...}` 快照（因此 `logic=None` 或 `{}` 不会从 `create_actor` 抛出，而是在 `start()` 时走 `error` 通道）。
2. **inline 动作延迟 vs 内建动作立即执行**：非内建用户动作（`entry`/`exit`/迁移 `actions` 中的普通 callable）在 actor 尚未 `Running` 时经 `action_executor` 进入 `_deferred` 队列，推迟到 `start()` 的 `update()` 执行；`assign` 立即合并 `context`，`raise_event` 立即推入内部队列在同一宏步内消化。因此 `create_actor` 后未 `start` 前，`context` 已含初始 `assign` 结果，而 inline `entry` 副作用尚未执行（与 TS 探针一致）。
3. **`start()` 立即发出初始快照**：`subscribe` 本身不发任何通知；`start()` 将 `_processing_status` 置为 `running`，若初始快照已是 `done` 直接 `update`（执行初始延迟动作后发 `next(done)` 再 `complete`），若是 `error` 直接 `_error`；普通 `active` 先执行 `logic.start`（若有）与延迟动作，再发 `next(active)` 并启动邮箱冲刷。重复 `start()`（已 `running`）是空操作。
4. **`done` 先 `next` 后 `complete`**：`update` 收到 `status == "done"` 快照时，先向当前观察者发 `next(snapshot)`，再 `_stop_procedure()`，再 `_complete()`（向剩余未退订观察者发 `complete()` 并清空观察者集合）。若 `XStateWorkflowElement` 的 `observe` 在 `next` 内完成结算并退订，`complete` 回调不会再发给已退订的它；`get_snapshot()` 与 `next` 收到的是同一快照对象（`is` 身份相同）。
5. **主动 `stop()` / `self.stop()` 与 `stopped` 快照的通知通道**：`stop()` 排入 `xstate.stop` 邮箱事件，`macrostep` 生成 `status: "stopped"` 快照，`update` 的 `switch` 只对 `active`/`done`/`error` 分支处理，**`stopped` 快照本身不通过 `next` 发出**；随后 `_process` 末尾执行 `_stop_procedure()` + `_complete()`，通过 `complete` 通知，观察者内读 `get_snapshot()["status"] == "stopped"`。若在初始 `entry` 中同步 `self.stop()`，邮箱尚未启动，当前 `update` 先发一次 `next(active)`，待 `mailbox.start()` 冲刷 `xstate.stop` 后再发 `complete`（这就是 TS 注释「complete 同时代表 done 和主动 stop，必须看快照」的原因）。
6. **重复 `stop()` 无副作用**：`_stop()` 在 `_processing_status == "stopped"` 时立即返回；`_stop_procedure()` 非 `running` 时不重复执行。
7. **`error` 快照只经 `error` 通道，不经 `next`**：`status == "error"` 调用 `_error` -> `_stop_procedure` + `_report_error`，向观察者发 `error(err)` 后清空观察者，**不发 `complete`**（与 `done` 区分）。`logic.transition` 同步抛错同样转为 `status='error'` 快照并走 `_error`。
8. **`start` 前 `stop()`（`not_started` 状态）**：置 `_processing_status = "stopped"`，不修改当前快照的 `status`（仍为 `"active"`），不发通知；此后再 `subscribe`（已 `stopped` 且快照 `active`）不补发任何回调（对齐 XState `subscribe` 的 Stopped 分支只有 `done` 补 `complete`、`error` 补 `error` 两路）。
9. **观察者退订与清理次数**：`finish` 只执行一次（`settled` 守卫）；`subscription.unsubscribe()` 在 `finish` 或「subscribe 期间已结算」分支执行且总计最多一次。

## 4. `XStateWorkflowElement` 串行裁决规则（逐条对齐 `standard-workflow.ts`）

- `run(input)` 返回 coroutine（awaitable，对应 TS `Promise`）；执行主体在 `_run_actor` 中，所有常规失败以 resolve 返回的 `FAILED` 结果表达，不向外抛出：
  - `WORKFLOW_EXECUTION_FAILED` / `"Workflow execution failed"`：创建 actor 外层异常、订阅/启动/读快照同步异常、`status == "error"`、`error` 通知、投影返回 `False`（含 `project` 回调抛错或返回 Promise/awaitable、超额）、`map_output` 为 async 函数（不调用）、`map_output` 同步抛错、`map_output` 返回 Promise/awaitable（只观察其拒绝）。
  - `WORKFLOW_STOPPED` / `"Workflow stopped before completion"`：`attached.signal.aborted` 在订阅前已为真（不订阅不启动，仅执行 `finish` 清理）、取消信号触发 `aborted` 监听、`status == "stopped"`、`complete` 通知时快照观察后仍未结算（或 `_run_actor` 常规清理路径中的停止状态）。
- `finish(result)` 严格顺序（`standard-workflow.ts:91-104`）：
  1. `settled` 已为真则直接返回；置 `settled = True`；
  2. `attached` 存在时：先从信号移除 `aborted` 取消监听，再调用 `attached.stop(status != "COMPLETE")`（`COMPLETE` 传 `cancel=False`，其余五态全部传 `cancel=True`，`attached.stop` 调用仅一次）；
  3. `subscription` 存在则 `unsubscribe()`；
  4. `try: actor.stop()` —— 若抛错，**仅当 `attached` 存在（借用作用域路径）且原结果 `status == "COMPLETE"` 时改判 `WORKFLOW_EXECUTION_FAILED`**；普通 `run()` 与一切非成功终态保持原结果不变；
  5. 将结果写入 future 供 await 返回。
- `observe(snapshot)`（`standard-workflow.ts:106-143`）：已结算或非 Mapping 快照忽略；`attached` 与 `project` 都存在时按快照对象身份（`is`）去重，同一快照对象只投影一次（`hasSnapshot`/`lastSnapshot` 语义），`attached.project` 返回假值立即 `finish(FAILED)` 且不进入 `map_output`；`status == "done"` 才调用 `map_output`（`attached.map` 包装仅在 `attached` 存在时使用），映射结果原样交给 `finish`（可以是六态任何一种，`FAILED` 的业务 code/message 不被改写）。
- `error` 通知回调：仅当 `attached` 存在时先 `observe(actor.get_snapshot())`（消耗/执行 error 快照投影），再 `finish(WORKFLOW_EXECUTION_FAILED)`（幂等）。`complete` 通知回调：先 `observe(actor.get_snapshot())`，仍未结算则 `finish(WORKFLOW_STOPPED)`。
- 先订阅后启动：`actor.subscribe(...)` -> 若订阅期间已结算则 `subscription.unsubscribe()` 并跳过 `start`；否则 `actor.start()`，随后 `observe(actor.get_snapshot())`。整段同步异常由 `catch` 捕获并 `finish(FAILED)`。

### 语言映射说明（已解释差异）

- 方法名蛇形（`runIn` -> `run_in`），字段名保持 TS 原样（`definitionId`、`WorkflowActorOptions.maxProjections`）；`WorkflowActorOptions` 为 `TypedDict`（`project` / `maxProjections`），`run_in` 同时兼容 Mapping 或属性式 `options` 对象。
- `run` / `run_in` 为 `async def`（TS `runIn` 非 async 但立即返回 `Promise.resolve(...)`，Python coroutine 被 await 时立即返回该结果，外部可观察的返回值/异常通道一致）。
- TS `types.isAsyncFunction` -> `inspect.iscoroutinefunction`（支持普通 async 函数、绑定 async 方法、`functools.partial` 包装的 async 函数；不把普通可调用实例误判为 async 函数）。
- TS `types.isPromise(mapped)` -> `inspect.isawaitable(mapped)`（按任务书补充说明将 Promise 泛化为 Promise/awaitable）。对返回的 awaitable 通过后台 task / Future `done_callback` 消费异常（等价 `Promise.prototype.then.call(mapped, undefined, () => undefined)` 只观察拒绝的意图），保证不产生「coroutine was never awaited」或「Task exception was never retrieved」告警，也不改动已结算结果；**不使用任何项目级 warning 过滤**。
- TS `mapOutput` 读取 `observed.output`（缺失即 `undefined`）；Python 用 `snapshot.get("output", UNDEFINED)`（`domain_harness.base.UNDEFINED` 哨兵）表达缺失，与 `None`（`null`）区分。
- 根作用域借用入口：TS `runIn` 调模块级函数 `borrowActorScope(root, maxProjections, action)`（内部靠 `WeakMap` 查 `NativeWorkflowContext`）。Python 不反向导入 W02 会话，按任务书在窄根作用域 Protocol 上定义 `borrow_actor_scope(max_projections, action)` 方法（兼容 `borrowActorScope` 属性名），`run_in` 仅调用并透传其结果/异常。

## 5. 最小原生状态表执行器与 `create_actor`

- `create_machine(config) -> StateMachine`：扁平状态表子集（非通用 XState 移植），支持：
  - `id`（可选）、`initial`、`context`（dict 或 `input -> dict`）、`output`（常量或 `ActionInfo -> value`）；
  - `states[name]`：`type="final"`（可选）、`entry`、`exit`、`on`（事件名到迁移或迁移列表，支持 `target`/`guard`/`actions`，`target` 省略或空字符串表示内部迁移不退出/重入当前状态）、`always`、终态 `output`（可选）；
  - 动作：`Callable[[ActionInfo], None]`（延迟/立即按 `action_executor` 语义）、`assign({...} | callable)`（立即合并 context）、`raise_event(event | callable)`（宏步内立即内部事件）；
  - `ActionInfo` 字段：`context`、`event`、`actor`（当前 `NativeActor` 句柄，可调 `info.actor.send(...)` / `info.actor.stop()` / `info.actor.get_snapshot()`）。
  - 宏步 `while status == "active"` 按 `always`（带防纯事件循环标志）与内部队列顺序消化，每个外部事件最多产生一次 `update`/`next`（对齐 XState `StateMachine.transition` 返回单个 `macrostep(...).snapshot`）。
- `create_actor(logic, input=UNDEFINED)`：
  - `logic` 为 `ActorLogic` -> 包装为 `NativeActor(logic, input=input)`；
  - `logic` 已是 `Actor` 句柄（含 `start`/`stop`/`get_snapshot`/`subscribe`）-> 原样返回；
  - `logic` 为可调用工厂 -> `logic(input)` 的返回值按上两条处理，工厂同步抛错向外传播（由 `XStateWorkflowElement._run_actor` 外层 `try` 收敛为 `FAILED`）；
  - 其余值（如 `None`/`{}`）包装为 `NativeActor`，由 `_init_state` 捕获初始逻辑异常为 `status="error"` 快照（与 XState `createActor` 行为一致）。
- `NativeActor` 另提供 `send(event)` 投递事件对象；已 `stopped` 后 `send` 为无操作。

## 6. `run_in` 窄作用域接口与 W02 需要实现的内容

`run_in(input, root, options)` 不导入会话/`native_workflow_composition`（AST 测试强制校验）。接口定义在 `_protocol.py`：

1. `WorkflowActorOptions`（`TypedDict`）：`project: Callable[[Snapshot], Any]`（必须同步，不得 async 函数）、`maxProjections: int`。
2. `run_in` 自己的前置检查（`standard-workflow.ts:68-71`）：
   - `options` 缺失/`UNDEFINED`/`None`/JS 假值，或 `project` 缺失/非可调用；
   - `input` 非可调用；
   - `input` 或 `project` 任一是 `inspect.iscoroutinefunction` 为真的 async 函数。
   以上任一命中立即返回 `FAILED` / `WORKFLOW_EXECUTION_FAILED`，**不调用** `root` 借用入口、不执行 `input` 工厂。`run_in` **不检查** `maxProjections` 的 1..65536 范围（交由借用入口校验并透传其结果/异常）。
3. `root: RootWorkflowScope`：W02 的 `NativeWorkflowContext` 以结构类型满足即可——在对象上提供 `borrow_actor_scope(max_projections, action)`（或 `borrowActorScope`），实现 `RootWorkflowScope` docstring 列出的 TS `borrowActorScope` / `NativeWorkflowContext.borrow` 语义：
   - `max_projections` 非安全整数或不在 `1..65536`：resolve `FAILED` `WORKFLOW_INVALID_LIMIT`（`message: "Managed workflow did not complete"`），不调用 `action`；借用/准入失败（如 `WORKFLOW_ACTOR_ADMISSION`）同理返回 managedFailure。
   - 以 `max(0, root.remaining().maxDescendantDepth - 1)` 借用子作用域，调用并 await `action(child_scope, attached)`，原样透传其结果/异常（TS `borrow` 对 `action` 抛错的收敛规则由借用实现决定，`run_in` 不重复包装）。
   - `AttachedActorScope` 五部分：
     - `signal`：`CancellationSignal`（子作用域取消信号）；
     - `input(factory)`：准入检查（关闭抛 `WORKFLOW_SCOPE_CLOSED`）、同步非重入执行工厂（禁 async 函数与 Promise 返回 `WORKFLOW_ASYNC_POLICY`）、当前性校验（`WORKFLOW_CURRENTNESS`）；
     - `project(definition_id, callback) -> bool`：准入与投影额度/事件票据检查（额度为 0 时返回 `False` 且不执行回调）、扣减额度、同步执行并 JSON 投影（上限 `65536-1024`）、投递 actor 观察；回调抛错/返回 Promise/投影超限/投递失败返回 `False`，成功返回 `True`；
     - `map(callback) -> StandardWorkflowOutcome`：准入关闭返回 managedFailure `WORKFLOW_SCOPE_CLOSED`，否则同步执行并用 `snapshotOutcome` 复制/校验六态外壳（非法外壳转 `WORKFLOW_INVALID_OUTCOME`），异常原样抛出；
     - `stop(cancel: bool) -> None`：`stopAdmission(cancel)`（关闭准入，`cancel=True` 同时中止子信号）。

## 7. 目录与验证

```
python/src/domain_harness/actor/
├── __init__.py       # 公开与协议符号导出
├── _outcome.py       # StandardWorkflowOutcome 六态 TypedDict 联合与固定失败文案
├── _protocol.py      # Actor/Observer/Subscription/ActorLogic/CancellationSignal/作用域 Protocol 与 AbortController/AbortSignal
├── _machine.py       # StateMachine、NativeActor、create_machine、create_actor、assign、raise_event、Mailbox
├── _workflow.py      # WorkflowElement（ABC）与 XStateWorkflowElement
└── README.md

python/tests/actor/
├── __init__.py
├── .gitattributes    # reference/*.jsonl -text 与 reference/*.json -text
├── conftest.py       # ActorContext（扩展 actor-plan 族替身）与参照加载 fixtures
├── _driver.py        # 与 ts/scenarios.mjs 同语义、同 plan 数据的 Python 场景驱动
├── typing_assertions.py
├── test_reference.py # 75 条 TS 参照逐条 observe + diff_observation + manifest/manual 验证
├── test_surface.py   # API.tsv W01 3 项与 inventory.json 成员/kind/access/get_type_hints 核对
├── test_machine.py   # XState v5 通知时序、Mailbox 重入、assign/raise_event、AbortSignal 测试
├── test_workflow.py  # run/run_in 分支、取消竞态、资源回收仅一次、借用透传与异常通道测试
├── test_typing.py    # assert_type 类型样例执行与 AST 覆盖检查
├── manual/expectations.json   # 录制前提交的 75 条手工期望（带 TS 源码行号依据）
├── reference/        # ts-record-a.jsonl / ts-record-b.jsonl / manifest.json（LF 精确字节）
└── ts/
    ├── scenarios.mjs # 75 个声明式场景 + XState createMachine / fromPromise 参照驱动
    ├── record.mjs    # 薄 CLI（复用 A01 observe/buildRecord/toLine）
    └── doubles.json  # 白名单：A01 7 个内置替身 + 族级 actor-plan（params: ["plan"]）
```

重录参照（Node 22.23.3，`--sdk` 必填或设置环境变量 `DH_TS_SDK`，指向只读参考构建；示例中写作 `<固定 TS 构建目录>` 占位）与 manifest 校验：

```bash
eval "$(fnm env)" && fnm use 22.23.3 >/dev/null 2>&1
REF_DIR="python/tests/actor/reference"
node python/tests/actor/ts/record.mjs --sdk <固定 TS 构建目录> --out "$REF_DIR" --label a
node python/tests/actor/ts/record.mjs --sdk <固定 TS 构建目录> --out "$REF_DIR" --label b
cmp "$REF_DIR/ts-record-a.jsonl" "$REF_DIR/ts-record-b.jsonl"   # 逐字节一致
PYTHONPATH=python/validation/oracle python -m dh_oracle.manifest \
  --reference "$REF_DIR" --whitelist python/tests/actor/ts/doubles.json
```

说明：
- A01 的 `ts/record.mjs` 并未导出 `loadInventory`（任务书 §5 括号示例列出了它），本 CLI 只导入实际导出的 `observe`、`buildRecord`、`toLine`；按任务书「`inventory.json` 不必重复提交」，`record.mjs` 不写 `inventory.json`，`manifest.json` 不含 `inventory_sha256`，因此 `dh_oracle.manifest.verify_manifest` 无需 `inventory.json` 即可完整校验。
- `run_in` 录制分两类：
  1. `usePublic: true` 的用例在 TS 直接调用真实 `element.runIn`，覆盖前置拒绝（`WORKFLOW_EXECUTION_FAILED`）与真实模块级 `borrowActorScope` 对未注册 root/非法 `maxProjections` 的 `WORKFLOW_INVALID_LIMIT` 透传；Python 直接调用 `run_in` 重放同一结果与副作用轨迹。
  2. `usePublic: false` 的 attached 用例使用两端各自实现的**确定性假根作用域 + 假 `AttachedActorScope`**（任务书 §9 指定方式），TS 执行 `runIn` 回调体（`attached.input(() => input(scope))` + 真实 `element.runActor`），Python 调用公开 `elem.run_in`（内部经 `root.borrow_actor_scope` -> `action` -> `_run_actor`）；两端 `plan`、`recording-log` 事件序列与 `effect-counter` 计数逐项一致，`definitionId` 仅在假 `project` 中校验 UUID v4 形状后双射重命名为 `def-0`，不丢事件、不消除差异。
