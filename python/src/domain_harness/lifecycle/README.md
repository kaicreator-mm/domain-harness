# `domain_harness.lifecycle`（B01 生命周期，Issue #1961）

本包是 `packages/domain-harness/src/kernel-lifecycle.ts`（固定 TS 基线 `7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`）的 Python 原生移植，直接前置为已集成的 A02（`domain_harness.base`）。写集仅限 `python/src/domain_harness/lifecycle/` 与 `python/tests/lifecycle/`。

- 运行时依赖：仅 Python 标准库（`asyncio`、`collections.abc`、`inspect`、`re`、`typing`、`weakref` 等）与同仓前置 `domain_harness.base`（仅用于识别 `UNDEFINED` 哨兵），不依赖第三方运行库、不依赖 `dh_oracle`、不使用 Node 子进程。
- 根包策略：8 个公开名从 `domain_harness.lifecycle` 导出（`__all__` 恰为这 8 项）；不修改 `domain_harness/__init__.py`，顶层根导出由 G01 汇合。内部异常类 `LifecycleClosingError` 可从本包导入以便捕获，但不属于 API.tsv 的 8 项根导出。

## 1. API.tsv 的 8 项声明映射

| TS 名 | Python 名 | kind | Python 运行时形态 | 成员 / 字段 |
|---|---|---|---|---|
| `CorePackageMetadata` | `CorePackageMetadata` | type | `TypedDict`（全必填：`id`/`role`/`order`） | `role: Literal["core"]`，`order: int \| float` |
| `DomainAppContext` | `DomainAppContext` | type | `TypedDict`（必填 `appId`） | `appId: str` |
| `KernelLifecycle` | `KernelLifecycle` | class | `class KernelLifecycle(Generic[ContextT])` | `start`、`execute`、`run`、`aclose`（对应 `[Symbol.asyncDispose]`），另有异步上下文管理器 `__aenter__`/`__aexit__` |
| `LifecycleInitContext` | `LifecycleInitContext` | type | `TypedDict`（`DomainAppContext` 子类，`appId` 与 `enter` 均必填） | `enter: Callable[..., Awaitable[None]]` |
| `LifecycleLogRecord` | `LifecycleLogRecord` | type | `TypedDict`（必填 `event`/`stage`/`message`，`NotRequired` 三个可选字段） | 可选 `componentId: str`、`entryIndex: int`、`reasonCode: Literal["EXIT_HOOK_FAILED"]`；未出现时不带键 |
| `LifecycleLogger` | `LifecycleLogger` | type | `Protocol` | `error(record: LifecycleLogRecord)`，同步或返回 awaitable 均可 |
| `PackageInitElement` | `PackageInitElement` | type | `Protocol` | `start`（可同步或异步）、`aclose`（运行时可选探测，缺失跳过） |
| `StaticCorePackage` | `StaticCorePackage` | type | `TypedDict`（必填 `packageMeta`，`NotRequired` `Init`） | `Init` 为无参工厂 `Callable[[], PackageInitElement] \| None`；运行时同时接受 `init_factory` 键/属性别名 |

`PackageInitElement` 中 `start` 的签名注解为 `Callable[..., Awaitable[None] | None]`，使同步 `def start`（返回 `None`）和 `async def start`（返回协程）两种实现都满足同一静态类型形状；`aclose` 在 TS 中是可选的 `[Symbol.asyncDispose]?`，运行期由 `KernelLifecycle` 用属性探测并跳过 `None`/`UNDEFINED`，不强制每个 Element 实例实现它。

## 2. 逐行对齐的 TS 语义（对应 `kernel-lifecycle.ts` 行号）

- **构造与阶段**：`created → starting → running → stopping → stopped`。保存 `cores` 引用、浅拷贝后按 `packageMeta.order` **数值升序稳定排序**（`sorted(list(self._cores), key=...)`，Python Timsort 稳定且不改原列表顺序）。
- **可选字段「键缺失 ≠ `null`」（HYG2，CTRL-OBS-10）**：`core.Init === undefined`（`kernel-lifecycle.ts:142`）只豁免缺失/undefined；显式 null（Python `None`）是「已提供的非法工厂」，照 TS `new core.Init()`（`:143`）的失败形态抛 `TypeError: core.Init is not a constructor`（Node v22.23.3 实测），经 `start` 的兜底记 `DH_KDP_UNHANDLED` 后原样重抛；`init_factory` 别名仅在 Init 缺失时生效（Python 特有扩展）。`logger` 参数默认值 `= console`（`:110`）只替换 undefined：显式 null 保留为空记录器，`log()` 里的属性失败被 `:285-290` 的 try/except 吞掉 → 全程静默（init 失败与 Exit 失败的日志都不落、原始错误照常重抛）。TS 声明为 void 的宿主回调不受此条影响（Controller 裁定）。参照：`lifecycle/init-null-start-rejects-typeerror`、`lifecycle/logger-null-silent` + 语义测试 `test_hyg2_null_shapes.py`。
- **`start`（TS 114–132）**：阶段非 `created` 立即返回携带普通 `Error('Domain App lifecycle can only start once')`（`name='Error'`、无自有可枚举额外字段）的已拒绝 awaitable，不登记 `initFlight` 也不记日志。阶段置 `starting` 后立即登记 `initFlight`（`startCores` 任务），随后返回外层受保护 flight。`startCores` 构造 `initContext = {**context, "enter": ...}`（覆盖伪造的 `context.enter`），每轮循环**先 `ensureStarting()` 再检查 `Init` 是否缺省**，再调用零参工厂构造 Element 并 `await enter(...)`；循环结束再次 `ensureStarting()` 后才置 `running`。
- **启动失败兜底**：非 `LifecycleClosingError` 的异常先记一条 `DH_KDP_UNHANDLED`/`init`（固定 message `A Core Init raised an unhandled error`），随后 `await self.aclose()`，再抛出**原异常对象**（`is` 身份不变）。`LifecycleClosingError` 不记 `UNHANDLED` 日志。`new Init()` 构造期抛错发生在 `enter` 之前，该包从未进入栈，**零清理**；`start` 抛错发生在压栈之后，该包**会收到 Exit**。
- **`enter`（TS 153–184）**：只在 `starting` 接受，否则返回拒绝 `LifecycleClosingError`。`component_id` 按 TS `??` 语义处理：`None`、`UNDEFINED` 或省略时回退到 `type(element).__name__`。ID 用 `re.fullmatch(r"[a-zA-Z0-9._-]{1,100}", ...)` 校验（与 JS `/^[a-zA-Z0-9._-]{1,100}$/u` 一致，均拒绝尾随换行），不匹配记为 `'unknown-component'`（只影响日志标识，不阻止进入）。**先压入 `entered`（`index = len(entered)`）再同步调用 `element.start(context)`**，同步抛错转为被拒绝的 flight；所有在途 flight 登记在 `pending` 并在收敛回调中移除。
- **`execute`（TS 190–213）**：非 `running` 直接拒绝 `LifecycleClosingError` 且不调用 `business`。业务返回值（包括 `UNDEFINED`、`None`、`0`、`False`、`-0.0`、六态结果字典、`DurableReply` 类字典等任意普通对象）原样返回；业务抛错记入一条 `DH_KDP_UNHANDLED`/`business`（固定 message `An unhandled business execution error reached KDP`，不带任何可选字段）后原样重抛原异常对象，不包装成六态。`execute` 本身不触发 Exit。
- **`run`（TS 216–223）**：`await start(context)` 在 `try` 之外；随后 `try: return await execute(business)` `finally: await aclose()`。因此启动失败时业务不执行，业务失败时 Exit 已在 `run` 拒绝前执行完。
- **关闭屏障 `aclose()`（TS 229–275）**：普通 `def`，首次调用**同步**把阶段置为 `stopping`（先于任何 Exit 钩子），并缓存同一个 `_exit_flight`；重复/重入调用返回**同一个对象**（`k.aclose() is k.aclose()`），不产生第二次 Exit。`closeEntered` 依次：吞掉 `initFlight` 异常地等待其收敛 → 循环 `while pending` 用 `asyncio.wait` 等待全部在途 Init 收敛 → 循环 `while business_flights` 等待全部已登记业务体（注意等的是业务体 flight 而非外层 `run` 的 finally，避免自等死锁）→ 按进入栈**逆序**遍历并用 `id(element)` 身份集合去重（同一实例只释放一次，不同但 `__eq__` 相等的实例各自释放；同实例多次进入时以最高 `entryIndex` 的那次记录执行 Exit）→ Exit 抛错记 `DH_KDP_EXIT_FAILED`/`exit` 并继续 → 清空 `entered` → `finally` 置 `stopped`。
- **`log`（TS 277–288）**：`logger.error` 同步抛错被吞掉；若返回 awaitable（协程或 `Future`），仅安排/挂接异常消费回调而不阻塞主流程，拒绝被观察吞掉，绝不覆盖主异常或阻断 Exit。缺省 logger 对应写 `sys.stderr` 的 `_ConsoleLogger`（对应 TS `console`；HYG2：该缺省只替换 undefined/省略，显式 `None` 保留为 null 记录器并全程静默）。

## 3. 与 TS 的已解释差异清单

1. **结构类型运行时形态与访问方式**：TS interface/type 映射为 `TypedDict` / `Protocol`（本模块所在 `_types.py` 不写 `from __future__ import annotations`，保证 `NotRequired` 在运行期是真实标记，`__required_keys__`/`__optional_keys__` 与 `inventory.json` 逐项一致）。`LifecycleInitContext` 运行时是普通 `dict`，所以 Python 用 `ctx["appId"]` 和 `ctx["enter"](element, component_id)` 访问（TS 为 `ctx.appId` / `ctx.enter(...)`）。`StaticCorePackage` 的 `Init` 工厂在 Python 直接 `factory()` 调用（类本身就是零参工厂可调用，也可传 lambda 工厂）；除 `Init` 外也接受 `init_factory` 键或属性别名，以及带属性的冻结 dataclass 包对象。
2. **方法形态与返回 awaitable**：为同时满足「同步阶段屏障」与「Promise → 可等待对象」，四个方法都是普通 `def`，返回内部 `_Flight`（实现 `collections.abc.Coroutine` ABC，包装共享 `asyncio.Task`/`Future`）。它支持 `await`、`asyncio.run(...)`（包括同一对象连续多次 `asyncio.run`）、`asyncio.create_task`、`asyncio.gather`，也可被重复 `await` 而不重复执行底层任务。`aclose()` 缓存并返回同一 `_Flight` 实例；`start`/`execute`/`aclose` 的阶段检查与同步前缀在方法调用当下同步执行，对齐 TS 非 async 的 `start`/`[Symbol.asyncDispose]` 以及 `async execute` 的同步前缀。若静态代码注解检查，方法返回类型标注为 `Coroutine[Any, Any, ...]`（本身是 `Awaitable`）。
3. **JS `Symbol.asyncDispose` 映射**：`aclose()` + `__aenter__`/`__aexit__`（`__aexit__` 等待 `aclose()` 且不抑制上下文体内异常，对齐 TS `await using`/finally dispose 后重抛语义）。`PackageInitElement.aclose` 在 Protocol 注解中列出签名，但运行时按可选成员处理。
4. **可选字段「缺键」与「值为 None」区分**：日志记录 dict 只放实际存在的字段。`DH_KDP_UNHANDLED` 只有 `event/stage/message` 三键；`DH_KDP_EXIT_FAILED` 有六个键。测试与比较器均显式验证了多一个 `componentId: None` 键会被判为 `extra` 差异。
5. **异步调度与取消模型（每等待者代理隔离取消）**：JS Promise 无取消语义，Python `await` 默认会把外层取消沿 `_fut_waiter` 链传播给被等 Task。本实现四个方法返回的 `_Flight`（`_kernel.py:116-142`）在共享 Task/Future 尚未收敛时，把每个等待者（每次 `await` 迭代或每个 `send`/`throw` 驱动 Task）挂在一个**私有代理 Future** 上；共享 Task 收敛后由 `_mirror` 回调把结果/异常**单向**搬运到所有仍存活的代理（异常原对象逐字透传，代理自身也挂异常检索回调）。因此某个等待者被取消（`asyncio.Task.cancel()`、`asyncio.wait_for` 超时）只取消自己的代理，共享的启动/关闭/业务 Task 继续跑到自然结束，阶段照常走到 `running`/`stopped`，Exit 顺序与未取消时一致；同一 `_Flight` 可被重复/并发 `await`、传给 `asyncio.run`/`asyncio.create_task`/`asyncio.gather`，多个等待者拿到同一结果/同一异常原对象。`aclose()` 仍返回同一个 `_Flight`。所有内部 Task 与代理都挂了异常检索回调（`task.exception()`），即使调用方完全放弃返回的 awaitable 也不会触发事件循环未检索异常报告。显式取消隔离用例见 `python/tests/lifecycle/test_cancellation.py`（8 项，含 `wait_for` 超时后内核仍可用的场景）。异步业务钩子（`async def start`）在 Python 中首次调度时开始执行函数体（JS 在调用时同步执行到首个 `await`），所有参照场景与单测都通过显式 gate/事件 `await` 同步因果点，从而消除任何跨端微任务调度差异（36 条记录连续 10 轮重放 + 36 条独立参数化测试全部 `diffs == []` 且零警告）。
6. **日志 logger 的 Promise 检测**：TS 用 `util.types.isPromise` 识别原生 Promise 并用 `.then` 挂拒绝吞没回调；Python 用 `inspect.isawaitable` 覆盖协程、`Future` 及通用 awaitable，达到同样的「不等待、不阻断、拒绝不逃逸」效果。对挂起的 logger `Future` 只挂回调而不创建额外后台 Task。
7. **`LifecycleClosingError` 的 `err` TV `fields` 编码桥接（已解释、参照零改动）**：TS 构造函数写 `this.name = 'LifecycleClosingError'`，按 ECMAScript 规范产生**自有可枚举**的 `name` 属性，因此 `tagged.mjs` 的 `Object.keys(value)` 把 `name` 同时放进 envelope 和 `fields`（`fields` 为 `[['name', TV('LifecycleClosingError')]]`）。Python `tagged.py` 对普通异常固定从 `vars(exc)` 排除 `name`（正常自定义异常 `name` 在类属性上）。库内 `LifecycleClosingError` 保持正确的 `name` 与 message（`vars(exc)` 为空）；在测试驱动层 `helpers.py` 中，仅在逃逸出场景的 `LifecycleClosingError` 交给 `observe` 编码前桥接为 `TsError(exc.name, str(exc), {"name": exc.name})`，使其 TV 编码与 TS 逐字段一致。`reference/` 与 `dh_oracle` 完全未改；`LifecycleClosingError` 本身的行为断言（`name`、`str()`、类型、`isinstance`）在直接单测里独立验证。
8. **抛出值域与 `err` 线码往返**：JS 可抛出字符串/数字等非 Error 原始值，Python 只能 `raise BaseException`。本任务的场景输入错误统一用线码 `err` TV（经 `dh_oracle.decode` 得到 `TsError`），业务或 Init 直接 `raise args[i]` 即可把自定义 `name`（如 `TypeError`）及自有 `fields`（如 `code`）原样透传并完整还原为同一 `err` TV，零差异。场景内构造的普通 JS `Error(msg)` 在 Python 侧用 `JsError`（`name='Error'`、空实例 `__dict__`）产生同样的 `err` TV（`fields=[]`）。
9. **`packageMeta.order` 缺失时 Python 以 `TypeError` 拒绝（RV-B01-2）**：`CorePackageMetadata.order` 在 TS interface（`kernel-lifecycle.ts:7-10`）与 Python `TypedDict`（`_types.py`）里都是必填定型字段。TS `kernel-lifecycle.ts:140` 的比较器 `a.packageMeta.order - b.packageMeta.order` 在 `order` 缺失时得到 `NaN`，JS `Array.prototype.sort` 把 NaN 视为 0，**保持输入原序且不抛错**（隐式吞掉类型违约）；Python `_kernel.py:314` `sorted(list(self._cores), key=_core_order)` 对缺失键取到 `None`，`None` 与数值比较即抛 `TypeError`。按 L2 §1「应拒绝的调用」口径：缺失 `order` 属于类型违约，Python 以 `TypeError` 拒绝而不是静默按原序启动。
10. **非字符串 `componentId` 时 Python 记 `unknown-component`（RV-B01-3）**：`enter` 的 `componentId` 合同类型是 `string | undefined`（`kernel-lifecycle.ts:156`）。JS `kernel-lifecycle.ts:162,165` 经 `RegExp.prototype.test` 的 ToString 强转把非字符串（如数字 `123` 变 `"123"`）隐式参与匹配，类型违约被宽松吞掉；Python `_kernel.py:340-341` 用 `isinstance(raw_id, str)` 显式定型，非字符串（`None`/`UNDEFINED` 按 TS `??` 语义先回退类名，不属于违约）一律记 `'unknown-component'`（只影响日志标识，不阻止进入）。与 B06 对非 str 参数的按类型拒绝处理同一口径。
11. **`execute` 无运行中事件循环时同步抛 `RuntimeError`（RV-B01-4）**：TS `execute` 是 `async` 方法（`kernel-lifecycle.ts:190`），函数体在**调用当下**同步执行到第一个 `await`，其中同步调用了 `business()`（`kernel-lifecycle.ts:194` `flight = Promise.resolve(business())`）。Python 为保持「业务体在调用当下同步执行」这一 TS 对齐语义，必须在调用时就有运行中的事件循环来创建承载业务结果的 Task/Future，因此 `execute`（`_kernel.py:369`）在无运行中循环时同步抛 `RuntimeError`——这是 Python 特有的调用前置条件，而不是与 `_start_on_loop` 延迟绑定的不一致：`start`/`aclose`/`run` 不在调用时同步执行用户代码（业务/关闭体都封装后交给 Task），才能经 `_Flight(factory)` 延迟到首次 `await` 时再绑定事件循环。

## 4. TS 疑点与上游观察（不阻塞本任务，均已保留证据）

1. **`LifecycleClosingError.name` 的可枚举性**（见 §3.7）：TS 类用赋值设置 `name` 导致其成为自有可枚举字段，使同一个错误经 `tagged.mjs` 编码出的 `fields` 比 `tagged.py` 多一项 `name`；这是 A01 线码编码器在 `Object.keys`/`vars` 对 `name` 处理上的已知差异，通过驱动层显式 `TsError` 投影对齐，TS 源码与参照未改。
2. **`packageMeta.id` 本身不校验正则**：`enter` 的 ID 正则清洗作用于 `componentId ?? constructor.name`，而 `startCores` 传的是 `core.packageMeta.id`。若生成者给出的 `packageMeta.id` 含空格/非 ASCII/超长/换行，`start` 与 Exit 仍正常执行，但 `EXIT_FAILED` 日志里的 `componentId` 会变成 `'unknown-component'`。这是 TS 源码注释「顺序的结构合法性由生成者检查」一致的设计，本实现忠实保留（参照 `lifecycle/package-id-invalid-sanitized-in-log` 覆盖）。
3. **父 `start` 未 `await` 的子 `enter` 与 `running` 的关系**：`startCores` 只 `await` 顶层 Core 的 `enter` flight，不等待 `pending` 集合清空就置 `running`；此后（`running` 阶段）再调用迟到的 `ctx.enter` 会被拒绝（`enter` 只接受 `starting`）。而关闭屏障 `closeEntered` 会显式 `while pending` 抽干所有在途子 `enter`。本实现完全复现这一行为，并分别用参照记录和专门单测覆盖。
4. **A01 `load_api_tsv` 文件句柄未显式关闭**：`dh_oracle/inventory.py:70` 直接 `Path(path).open(...)` 传给 `csv.DictReader` 而没有 `with`，在把警告全部升级为异常的额外严格运行模式下，文件对象延迟终结会产生来自 A01 的 `ResourceWarning` 归因到无关测试。按任务规则未修改 A01 只读文件，也未添加任何项目级警告过滤；规定的默认 pytest 入口零警告、全部通过。

## 5. 参照、手工期望与提交账本

### 5.1 场景与替身

- `python/tests/lifecycle/ts/scenarios.mjs` 导出 `scenarios = [{ name: 'lifecycle', cases: [...38 个用例...] }]`，case 名形如 `lifecycle/<slug>`，覆盖：Order 稳定升序/并列保持输入序、跳过无 Init、空包列表、`context` 浅拷贝与 `enter` 覆盖、组件 ID 清洗边界、构造函数失败零清理 vs `start` 失败有 Exit、异步 Init 富字段错误透传、嵌套子 `enter` 失败、三个包第二个初始化失败并并发关闭（L3 卡片原文验收）、启动挂起时并发关闭拒绝 `LifecycleClosingError` 且无 `UNHANDLED`、在途 Init 阻塞关闭完成、并行直接依赖失败后孙组件 `enter` 拒绝、并发多业务与关闭屏障、外部关闭等待失败业务保留主因、多个 Exit 失败继续清理与脱敏、重入/重复关闭单次释放、同一实例重复进入只释放一次、可选 Exit 缺失、二次 `start`、关闭后 `start` 与 `execute`、非 `running` 拒绝且不调用业务、`execute` 错误透传与业务日志、`undefined`/`null`/`UNKNOWN` 原样返回、并发多次 `execute` 各自错误与各自日志、`run` 正常/失败路径、四种 logger 故障隔离（同步抛错、异步拒绝、永不 resolve）、`undefined`/`null` 组件 ID 回退类名、`packageMeta.id` 清洗、负数/小数 order、非 `starting` 阶段 `ctx.enter` 拒绝。
- **替身**：`ts/doubles.json` 只登记 A01 内置白名单中的 3 项（`recording-log`、`effect-counter`、`fault-at`），参数定义与 A01 `scenarios/doubles.json` 完全一致；所有场景记录实际使用的角色只有 `log`（`recording-log`，既作 `logger` 接收器记录 `['log', TV(record)]`，也记 `trace` 因果标签）与 `fx`（`effect-counter`，记录 `<id>:start`、`<id>:exit`、日志次数等计数），没有任何族级新增替身，两端都由 `makeContext` / `dh_oracle.doubles.Context` 原生构造。

### 5.2 录制顺序与双录一致

- 手工期望与场景/录制器先提交，再录制参照：
  1. `f5b06243`：`manual.json`（33 条手工期望）、`scenarios.mjs`、薄 `record.mjs`、`doubles.json`、`__init__.py`、`.gitattributes`。
  2. `cf68ece5`：修复场景夹具中 `initContext` 形参遮蔽外层 double `ctx` 的问题（在任何正式参照录制之前）。
  3. `552aaa54`：正式 TS 参照首录（Node `v22.23.3`，两个独立进程 `--label a` / `--label b`，`--sdk <录制时本机的 TS 基线 sdk 临时目录>`）写入 `reference/` 并提交。首录即双录逐字节一致（`cmp` 退出码 0，`manifest.equal == true`），`manual_total=33`、`manual_mismatch=1`（`lifecycle/same-element-twice-disposed-once`）。当时尚无任何 Python 实现。
  4. `0925c3c3`：按 `README.md` §7 / `PROTOCOL.md` §7.3 协议，在单独提交中修正该条手工期望并在 `note` 末尾追加 `CORRECTION:`（说明初稿漏算第二次 `ctx.enter` 仍会在 `kernel-lifecycle.ts:172` 执行 `start`），重录仅更新内嵌 `manual` 与 `digest`。已用脚本逐条比较重录前后全部 36 条 `expected`：**`expected` 与 `552aaa54` 完全一致（True）**。最终 `manifest` 经 `dh_oracle.manifest.verify_manifest` 校验通过：`equal=True`、`manual_total=33`、`manual_mismatch=0`。
  5. `3a14df58`：提交 `python/src/domain_harness/lifecycle/` 实现（先于测试里程碑提交）。
  6. `2f48805a`：提交全部 pytest 测试与类型样例（随后文档提交在分支末端）。
  7. HYG2 轮（两步协议）：A `75646549`（2 条 null 形态用例 `lifecycle/init-null-start-rejects-typeerror`、`lifecycle/logger-null-silent` + 初版手工期望 + `scenario_scripts.py` 镜像，先于录制、不动 `reference/`）→ B `e2a5cfe8`（两个独立 Node v22.23.3 进程各录一次）。38 条记录（a/b sha256 `daec2293dcda2d4f7f6f8d24937af7845e8ccd3e52cdbe0acb72f393600c1eb1` 逐字节一致），原 36 条按 id 逐字节相同、相对顺序不变（比对脚本核实），新 2 条整块追加在族尾；`dh_oracle.manifest`：`equal=True`、`manual_total=35`、`manual_mismatch=0`（两条初版手工期望即中）。
- 38 条记录中 `kind == 'return'` 25 条、`kind == 'throw'` 13 条（含二次 `start` 的普通 `Error`、透传业务 `Error`/`TypeError` 富字段、Init 根因、HYG2 的 `core.Init is not a constructor` 与 logger-null 的 init 失败等）；35 条带 `manual` 的记录全部与 TS 观察及 Python 候选观察一致（`diff_manual` 与 `diff_observation` 均 0 diff）。
- 测试驱动方式：不依赖 `testkit.py`（本模块自带 `helpers.py`，沿用裸名/相对导入约定），也不从 `conftest` 导入任何名字；路径常量与 `decode → Context(record.doubles) → observe → diff_observation` 四步驱动写在 `python/tests/lifecycle/helpers.py`，辅助导入全部用包内相对导入。

## 6. 测试覆盖与变异自检

验证入口 `python -m pytest -q python/tests/lifecycle/` 共 **100** 项测试（默认运行零警告；`--collect-only -q` 实测：基线 89（含 `test_close_init_flight.py` 1 条）+ 参照重放 2 + 语义测试 8 + families 直方图交叉核对 1 = 100）：

| 测试文件 | 用例数 | 覆盖重点 |
|---|---:|---|
| `test_reference.py` | 46 | 38 条 TS 参照逐字段驱动（每条同时断言 `diff_observation == []`、`diff_manual == []` 与 `recwarn` 为空、无 `asyncio` 错误日志），外加 8 项账本/manifest/双录一致/白名单/域不变量/8 类篡改定位/**families 直方图交叉核对**测试 |
| `test_hyg2_null_shapes.py` | 8 | HYG2 字段级「键缺失 ≠ null」：非构造器 Init（null/原始值）V8 同文案 TypeError、缺 Init 跳过对照组、null 记录器保留性白盒断言与缺省 console 对照、null logger 端到端静默 + 原始错误重抛 |
| `test_lifecycle.py` | 19 | 手工期望行为测试（L3 三包并发关闭、同步阶段屏障与同一 close 对象、二次启动三阶段拒绝、构造失败 vs `start` 失败、Exit 日志精确键集合与无凭据、`__eq__` 相同但不同实例均释放而同一实例只释放一次、可选/非可调用 Exit、迟到/退出中 `enter` 拒绝、未 `await` 子 `enter` 由 `pending` 屏障抽干、多并发业务错误与 `0`/`False`/`""` 透传、六态与独立通道原对象返回、`run` 清理后才传播、异步上下文释放与异常传播、四种 logger 故障不掩盖不阻塞且零未检索异常、dataclass/`init_factory` 包形态与顺序、ID 边界与回退、多业务一失败时关闭等待其余业务、context 浅拷贝与伪造 `enter` 覆盖） |
| `test_cancellation.py` | 8 | README §3.5 取消隔离承诺（`start`/`aclose`/`execute`/`run` 四个 flight 各一条：等待者被 `Task.cancel()` 只取消自己的代理，共享 Task 未取消、阶段走到 `running`/`stopped`、Exit 顺序不变、同步阶段前缀保持；`asyncio.wait_for(k.start(...))` 超时后内核仍可 `execute`/`aclose`；多等待者一个取消其余拿到同一结果对象/同一异常原对象且日志只记一次；完全放弃返回的 awaitable 六种形态零未检索异常报告，敏感性自证见下） |
| `test_surface.py` | 12 | API.tsv 8 行 `api_members` 与 `inventory.json` 成员/可选性/源码行号核对、`get_type_hints` 与 `__annotations__` 类型成员、`Literal`/`NotRequired`/`__required_keys__`/`__optional_keys__`、awaitable 实际调用、`async with`、隔离子进程（`-I -B` + `PYTHONDONTWRITEBYTECODE=1`）导入审计无网络/子进程/写文件副作用及独立运行 |
| `test_guards.py` | 4 | 本模块两目录占位/警告过滤记号零命中自检（自检文件内记号用拼接片段构造，文件本身也不含字面记号）、无 `conftest`/`testkit` 导入与裸名辅助导入、`__init__.py`/`.gitattributes`、运行源码无 `dh_oracle`/第三方导入 |
| `test_typing_assertions.py` | 1 | 执行 `typing_assertions.py`（`assert_type` ≥ 15 处、8 个公开名全引用）并 AST 核对 |
| `test_close_init_flight.py` | 1 | VAL-B01-1：`_close_entered` 必须先 `await _init_flight` 收敛再排空 `_pending` 进入 Exit——「只排空 `_pending`」的弱化实现下 exit trace 会抢在 init 收敛/`UNHANDLED` 日志之前，本用例失败；同时钉住 C 从未进入、start 以原异常对象结束、关闭屏障共享同一退出 awaitable、零警告与零事件循环异常上报 |
| `test_wheel_lifecycle.py` | 1 | 离线 `--no-isolation` 构建 wheel，检查含全部 lifecycle 文件与 `py.typed`、不含 `dh_oracle` 或测试文件，解压到独立目录在 `-I -B` 子进程中脱离源码树运行生命周期 |
| **合计** | **100** | |

此外在仓库外的临时目录对 `_kernel.py` 做了 11 个故障变异自检（取消同步 `stopping` 置位、正向而非逆序 Exit、把 `LifecycleClosingError` 也记为 `UNHANDLED`、业务日志塞 `None` 可选键、把错误原文写进 init 日志 message、去掉 `disposed` 去重、不等待 `business_flights`、降序排序、`enter` 失败不压栈、二次 `start` 抛 `LifecycleClosingError`、按 `hash` 而非身份去重）：**11/11 全部被现有测试杀死**（每个变异除触发自拷贝环境缺文件的账本路径外，均至少使 1 个以上行为或参照用例失败）。B01-r2 另对 `_Flight.__await__` 做了第 12 个变异自证——还原为修复前的直接委托 `return self._ensure().__await__()`（等待者取消经 `_fut_waiter` 链传染共享 Task）：`test_cancellation.py` 8 项中 7 项失败、全部命中「共享 Task 未取消/其余等待者拿到同一结果/同一异常原对象」的隔离断言（唯一通过的 abandoned 用例不含取消路径，符合预期），其余 81 项不受影响；验证后已还原，工作树无残留。HYG2 另做 2 个变异自检：① `_core_factory` 回退「`Init: None` 合并缺失」→ `test_hyg2_null_shapes.py::test_start_rejects_non_constructor_init_with_v8_message[None]` 与参照 `lifecycle/init-null-start-rejects-typeerror` 各 1 failed；② logger 缺省回退「`None` 选 console」→ 行为级测试不可见（console 写 stderr，oracle 不观测；参照 `lifecycle/logger-null-silent` 重放也不变），故补白盒保留性断言 `test_hyg2_null_shapes.py::test_null_logger_is_kept_not_replaced_by_console` 后 1 failed。两者验证后已还原，工作树无残留。

## 7. 复现命令

在工位根目录（仓库工作树的根目录）执行；`PY` 为装有 `pytest`、`PyYAML`、`build`、`hatchling` 的 Python 3.13 解释器，wheel 相关测试需要 `uv` 在 `PATH` 上。测试临时产物默认写在系统临时目录的 `dh-py010-b01/` 下，可用环境变量 `DH_B01_TMP_DIR` 覆盖（指向仓库树内时测试会显式失败）。整树一次运行（基线已并入 PR #1985 的测试布局修复，不再分开跑）：

```bash
export PYTHONDONTWRITEBYTECODE=1
PY=<python-3.13-venv-解释器路径>
$PY -B -m pytest -q -p no:cacheprovider python                    # 整树一次收集（整树项数随版本分支每次集成变化，以命令的实际输出为准，不在本 README 固定。）
$PY -B -m pytest -q -p no:cacheprovider python/tests/lifecycle/   # 任务入口（当前 99 passed）
$PY -B -m pytest -q -p no:cacheprovider python/validation/oracle/ # oracle 单独入口（当前 238 passed）
```

重录 TS 参照（仅在显式复核时；正式参照已提交，日常验证不需要 Node；`<临时目录>` 换成仓库外的任一空目录）：

```bash
eval "$(fnm env)" && fnm use 22.23.3
node python/tests/lifecycle/ts/record.mjs --sdk <TS 基线 sdk 目录> \
  --out <临时目录>/recheck-a --label a
node python/tests/lifecycle/ts/record.mjs --sdk <TS 基线 sdk 目录> \
  --out <临时目录>/recheck-a --label b
cmp <临时目录>/recheck-a/ts-record-a.jsonl <临时目录>/recheck-a/ts-record-b.jsonl
PYTHONPATH=python/validation/oracle $PY -B -m dh_oracle.manifest \
  --reference <临时目录>/recheck-a --whitelist python/tests/lifecycle/ts/doubles.json
```
