# `domain_harness.database`（B05 · Issue #1963）

移植 TS `packages/domain-harness/src/standard-sqlite.ts`（固定基线 `7775242a`）。运行时依赖仅 Python 标准库（`sqlite3`、`inspect`、`weakref`、`re` 等）和前置 A02 的 `domain_harness.base`（仅用 `UNDEFINED`、`is_safe_integer`、`to_well_formed` 公开值语义），**不导入测试专用 `dh_oracle`，不修改包根 `domain_harness/__init__.py`**（包根公开导出由 G01 按 API.tsv 装配）。

## 1. 公开表面（9 项，与 `API.tsv` `task == "B05"` 逐项对应）

- 运行值（`class`）：`SQLiteDatabaseElement`、`SQLiteDatabaseError`。
- 类型（`type`）：
  - `SQLiteScalar: TypeAlias = str | float | int | bytes | None`
  - `type SQLiteNonThenable[T] = T`（TS 条件类型 `T extends PromiseLike<unknown> ? never : T` 在 Python 类型系统无对应条件运算符，用泛型恒等别名 + 运行时拒绝异步结果表达）
  - `SQLiteTransaction`（`Protocol`：`active: bool`、`run`、`get`）
  - `SQLiteDatabaseOptions`（`TypedDict`：`readOnly?`、`busyTimeoutMs?`，字段名保持原样）
  - `SQLiteTerminalFailureDetails`（`TypedDict`：`primaryCode?`、`rollbackCode?`）
  - `SQLiteErrorCode`（16 个字面量的 `Literal`）
  - `SQLiteFailureOrigin`（`SQLiteErrorCode` 16 值 + `'BUSINESS'` 共 17 值的扁平 `Literal`）

方法/函数签名：

- `SQLiteDatabaseElement(path: str, options: SQLiteDatabaseOptions | Mapping | Undefined = UNDEFINED)`
  - `select(sql: str, parameters: list[SQLiteScalar], limit: int) -> list[dict[str, Any]]`
  - `transaction(work: Callable[[SQLiteTransaction], T]) -> T`
  - `close() -> None`（幂等；非 `busy` 时调用；`poisoned` 状态下也会真正关闭底层句柄）
- `SQLiteDatabaseError(code, stage, details=UNDEFINED, options=UNDEFINED)`
  - `name == 'SQLiteDatabaseError'`；`str(err) == err.message == f'DH_STD_SQLITE_{code} ({stage})'`。
  - 实例 `__dict__`（对应 JS 自有可枚举属性）插入序：`code`、`stage`，`details` 中对应键存在且非 `undefined` 时依次追加 `primaryCode`、`rollbackCode`（未提供时实例上不存在该属性，`hasattr`/`in vars(err)` 均为假）。
  - `name` 为类属性（对应 JS `Error` 非可枚举语义），`__cause__`（来自 `options['cause']` 或 `raise ... from`）不进 `__dict__`；`message` 类属性 property 读写 `args[0]`，也不进 `__dict__`。

## 2. 事务、授权器与错误归类（与 TS 对齐的关键点）

- **无隐式事务与无语句缓存**：`sqlite3.connect(..., isolation_level=None, cached_statements=0)`。`isolation_level=None` 保证事务只由 SDK 的 `BEGIN IMMEDIATE` / `COMMIT` / `ROLLBACK` 显式驱动；`cached_statements=0` 关闭 CPython 预编译语句缓存——因为 SQLite authorizer 只在 `sqlite3_prepare` 时执行，若缓存开启，某条在 `control`/`write` 模式下编译过的语句会在后续 `read` 模式命中缓存而**绕过 authorizer**。禁用缓存也保证每次调用后游标关闭即无残留语句句柄。
- **外键默认值**：TS 驱动 `@photostructure/sqlite` 默认 `PRAGMA foreign_keys=1`，Python `sqlite3` 默认关闭；构造时在安装 authorizer 前以内部控制语句 `PRAGMA foreign_keys=ON` 打开（durable 复核 `foreign_keys=1` 也依赖此项）。
- **只读 URI 与超时**：`readOnly=True` 用 `file:...?mode=ro`（`uri=True`，路径经 `Path.as_uri()` 编码；`:memory:` 用 `file::memory:?mode=ro`）；`busyTimeoutMs` 以 `timeout=busyTimeoutMs/1000` 传给连接（默认 `0` 而非 Python 默认的 5 秒）。
- **Authorizer 模式**（`standard-sqlite.ts:195-204`）：
  - `idle`：拒绝一切（防御非 SDK 窗口操作）；
  - `read`（`select`、`tx.get`）：仅放行 `SQLITE_SELECT / SQLITE_READ / SQLITE_FUNCTION / SQLITE_RECURSIVE`；
  - `write`（`tx.run`）：拒绝 `SQLITE_TRANSACTION / SQLITE_SAVEPOINT / SQLITE_ATTACH / SQLITE_DETACH / SQLITE_PRAGMA`；
  - `control`（内部 BEGIN/COMMIT/ROLLBACK 与打开期 PRAGMA）：放行全部。
- **单语句与重入**：
  - 连接非空闲：公开 `select`/`transaction` 重入抛 `REENTRANT`/`connection`，`close` 重入抛 `REENTRANT`/`close`；连接非 `open`（`closed` 或 `poisoned`）抛 `CLOSED`/`connection`。
  - 语句模式非 `idle`（参数枚举期间发生语句级重入）抛 `REENTRANT`/`statement`；参数只物化一次（`list(parameters)`，对应 `[...parameters]`；Python `Mapping` 对应 JS 不可迭代的普通对象，抛错经归类为 `SQL`/当前模式）。
  - SQL 文本非字符串、为空、仅含 JS 空白（精确 JS trim 字符集）、含 `;` 或含 `\0` → `INVALID_INPUT`/`statement`（在 prepare 前）；绑定字符串含 `\0` → `INVALID_INPUT`/`statement`（在 prepare 前、物化参数后）。注释-only SQL（编译零条语句）由“本次执行期间 authorizer 调用数为 0”识别并归为 `SQL`/当前模式（对应 TS 驱动 `prepare` 拒绝 `ERR_INVALID_ARG_VALUE` → `providerError`）。
  - 仅注释/缺绑定参数时，SQLite 原生把未绑定位置参数视为 NULL；CPython 客户端绑定器对缺参抛 `ProgrammingError`（无 `sqlite_errorcode`），本实现在确认失败发生在 `sqlite3_step` 之前后用 NULL 补齐重试（多参仍按 `SQL`/模式拒绝，不产生部分执行）。
- **`select` 行数上限**：`limit` 必须为 `0 <= limit <= 2^53-1` 的安全整数（`bool` 不算），否则 `INVALID_INPUT`/`select`（在 SQL 文本校验之前、`#assertIdle` 之后）；迭代取行，第 `limit + 1` 行存在时抛 `LIMIT`/`select`（不返回部分结果）。游标在所有成功/异常路径显式关闭。
- **事务同步回调**：
  - `work` 不可调用或 `inspect.iscoroutinefunction(work)` → `ASYNC_TX`/`callback`（业务体不进入，也不占用连接）。
  - 回调返回 awaitable/协程/Future、`weakref.proxy` 代理、`Mapping` 中含 `'then'` 键或静态属性含 `'then'`（用 `inspect.getattr_static` 判定，绝不触发 property getter / `__getattr__` / `__getattribute__`）→ 回滚后抛 `ASYNC_TX`/`callback`；未启动协程经 `.close()` 显式释放帧，不产生 unawaited-coroutine 警告。TS 对 Promise 附加 no-op rejection handler 防止宿主崩溃；Python 不 await 协程并关闭它，等价地避免宿主出现未处理异步拒绝。
  - 返回前复核 `conn.in_transaction`（如 `INSERT OR ROLLBACK` 已使 SQLite 隐式回滚则抛 `INACTIVE_TX`/`transaction`，不误报 `COMMIT_UNKNOWN`）；然后 `COMMIT` 并返回原结果。
  - 业务异常原样重抛（对象身份、原 `__cause__` 与公开属性均保留）；事务仍活动时先 `ROLLBACK`：回滚成功→原样重抛业务/原 SDK 错误；回滚失败→连接进入 `poisoned`，抛 `ROLLBACK_FAILED`/`transaction`，同时携带 `primaryCode`（可信 SDK 码或 `BUSINESS`）与 `rollbackCode`（回滚归类码），`__cause__` 只放按私有快照重建的脱敏 `SQLiteDatabaseError`；若已 `BEGIN` 且进入 `COMMIT` 后连接已不在事务中（提交返回丢失）→ 抛 `COMMIT_UNKNOWN`/`transaction` 并 `poisoned`（`rollbackCode` 不存在），不自动重试。`poisoned` 后读写照常抛 `CLOSED`/`connection`，直至显式 `close()`。
- **可信元数据**：模块私有 `_errors._TRUSTED` 以 `id(error)` + `weakref`（校验引用身份）保存创建时刻的 `(code, stage)` 不可变快照，不使用 `__eq__`/`__hash__`。公开构造器不写入该表；只有内部 `_sdk_error` 与 `_terminal_error` 写入。因此业务用公开构造器自建、伪造原型/子类、包装代理、改写实例公开属性的实例，其 `failureOrigin` 均为 `BUSINESS`，终态 `cause` 恒为重新构造的干净 SDK 错误。

## 3. 值域与参数绑定口径（TS 参照实测确认）

- 参数绑定（TS 驱动行为已通过 `SELECT ? AS v, typeof(?) AS t` 与无类型列表 `untyped` 实测录制）：
  - JS `number` ↔ Python `float` 或普通 `int`（非 `bool`、非 `JsBigInt`）：绑定为 **REAL**（`float(value)`，与 TS `sqlite3_bind_double` 一致——`typeof(?)` 对 `1` 也是 `'real'`，存进 INTEGER 亲和列由 SQLite 亲和无损转 INTEGER）。`NaN` → NULL，`±Infinity` → REAL `±inf`。
  - JS `bigint` ↔ `JsBigInt`（`dh_oracle.JsBigInt` 等 `int` 子类，按 MRO 类名识别，运行时不导入 `dh_oracle`）：绑定为 **INTEGER**（int64），超出 `[-2^63, 2^63-1]` 归类为 `SQL`/当前模式（对应 TS `BigInt value is too large to bind.` 无 sqliteCode）。
  - `bool` → INTEGER `1`/`0`；`None` → NULL；`bytes`/`bytearray`/`memoryview` → BLOB；`str` → TEXT（孤立代理项经 `base.to_well_formed` 替换为 U+FFFD，与 Node UTF-8 有损转换一致）。
  - 其他类型（`UNDEFINED`、`dict`、`list` 元素值等）绑定失败 → `SQL`/当前模式。`parameters` 本身非可迭代（含 `Mapping`）→ `SQL`/当前模式。
- 结果列读取：
  - TEXT 用 `conn.text_factory` 以 `errors='replace'` 解码 UTF-8（无效 UTF-8 字节变 U+FFFD，与 TS 一致；不影响 BLOB 返回 `bytes`）。
  - REAL → `float`（保留 `inf`、`-inf`、直接查询的 `-0.0` 位模式）；BLOB → `bytes`；NULL → `None`。
  - INTEGER：`[-(2^53-1), 2^53-1]` 内返回 Python `int`（TV 编码与 TS `num` 完全一致）；**超出 JS 安全整数范围（如 `2^53`、`2^53+1`、`2^63-1`、`-2^63`）TS 驱动不是舍入而是抛 `RangeError`**，SDK 归类为 `SQL`/`read`（本实现按参照同样拒绝，不静默截断或近似）。`tx.run` 对 `RETURNING` 行只步进到完成、丢弃列不解码（与 TS `Statement.run` 一致）。
  - `tx.get` 无匹配行返回 `base.UNDEFINED`（对应 JS `undefined`，不返回 `None`）；重名列后者覆盖（参照记录 `database/literal/dup-col`：`SELECT 1 AS a, 2 AS a` 两端 select 与 tx.get 均为后出现的列胜出；Python 侧另由源码驱动断言 `test_database_behavior.py::test_duplicate_column_names_last_column_wins` 钉住——Python 行构造在 `_element.py:331`（`_use_get`）与 `:549`（`select`）的字典推导按列序赋键，与 TS `standard-sqlite.ts:326`（`tx.get` 透传 node:sqlite 行对象）及 `:281-294`（`select` 行收集）一致）；每次返回新构造的 list/dict。

## 4. 持久库守卫与内部 durable 接缝（供 D 任务对接）

`durableApplicationId = 0x44484c31`（`1145588785`）。普通连接（非 durable 标记）打开 `application_id == 0x44484c31` 的数据库 → `AUTH`/`open`（含只读打开）。

durable 打开成功后在该连接上完成 `initializeDurableConnection`（`create-new` 要求 `application_id==0` 且 `sqlite_schema` 为空，写 magic id、文件库切 `journal_mode=WAL`；`open-known` 要求 magic id；统一设 `synchronous=FULL`、`temp_store=MEMORY`，复核 `application_id / foreign_keys=1 / synchronous=2 / temp_store=2`，`journal_mode` 须为 `memory`（`:memory:`）或 `wal`，否则 `AUTH`/`open` 或 `SQL`/`open`），并在私有登记表注册控制对象。

**内部接口位于 `domain_harness.database._durable`（非 `domain_harness.database.__all__` 成员，也不进包根）**，D 任务直接从这里导入：

| Python 函数 / 常量 | TS 对应（`durable-contract.ts`） | 语义 |
|---|---|---|
| `DURABLE_APPLICATION_ID` | `durableApplicationId` | `0x44484c31` |
| `durable_connection_options(mode, busy_timeout_ms)` | `durableConnectionOptions(mode, busyTimeoutMs)` | 返回冻结 `{'busyTimeoutMs': ...}` 映射并写入一次性模式标记（值域校验在元素构造器进行） |
| `take_durable_connection_mode(options)` | `takeDurableConnectionMode(options)` | 一次性消费标记，返回 `'create-new'` / `'open-known'` / `None`（构造器内部调用） |
| `register_durable_connection(db, control)` | `registerDurableConnection` | 重复登记抛普通 `Exception("DH_DURABLE_CONNECTION")`；`control` 支持方法对象或含三键的映射 |
| `forget_durable_connection(db)` | `forgetDurableConnection` | 注销（`close()` 成功关闭时内部调用） |
| `durable_sqlite_length(db)` | `durableSQLiteLength` | 调 `control.length()`；SDK 实现先 `_assert_idle()`，返回 `SQLITE_LIMIT_LENGTH` 默认 `1_000_000_000` |
| `set_durable_busy_timeout(db, ms)` | `setDurableBusyTimeout` | 校验安全整数 `1 <= ms <= 0x7fffffff` 后调 `control.busy(ms)`；未登记/参数非法抛 `Exception("DH_DURABLE_CONNECTION")` |
| `durable_sqlite_geometry(db)` | `durableSQLiteGeometry` | 调 `control.geometry()` → `{'pageSize', 'pageCount'}`；仅 `state=='open' and busy and mode=='idle' and in_transaction` 允许，否则 `INACTIVE_TX`/`connection` |

**durable 请求入口待 D 任务接入**：TS `durable-store.ts` 中组装 `durableConnectionOptions(mode, busyTimeoutMs)` 并调用 `durableSQLiteLength` / `setDurableBusyTimeout` / `durableSQLiteGeometry` 的上层 durable-store 逻辑属于 D 任务写集，本任务不实现、不导入尚不存在的模块。

## 5. 已解释的语言/参照差异清单（实现与测试中保持一致的口径）

1. **错误 `err` 线码中的 `name` 键差异**：TS 构造器执行 `this.name = 'SQLiteDatabaseError'` 使 `name` 成为 JS 自有可枚举键（oracle `tagged.mjs` `Object.keys` 会把它放进 `fields`），而 A01 `dh_oracle` Python 编码器固定从 `fields` 排除 `name`。为不改 oracle、又让逐条 `diff_observation == []` 成立，参照场景在 `run` 内捕获错误并显式投影为普通对象（`name`、`message`、`ownKeysNoName`、四个字段值、`hasPrimaryOwn`/`hasRollbackOwn`、`cause` 结构、`leaks` 扫描），比 `err` 线码额外核对了 `cause` 和自有字段顺序。
2. **`name` / `message` / `cause` 存放位置**：Python `name` 放类属性、`message` 放 `args[0]`（类 property 暴露 `.message`）、`cause` 放 `__cause__`（均不进 `__dict__`），所以 `vars(err)` 恰为 `['code', 'stage', ...]`；Python `void` 方法 `close()` 返回 `None`（参照场景对 void 调用显式包成 `undef` 投影）；`tx.get` 无行返回 `base.UNDEFINED`。
3. **可信表与代理对象**：JS `WeakMap` → Python `id` 键 + `weakref` 身份校验字典；JS `new Proxy(origin)` → Python `_WrappedOriginError` 包装实例（不同身份、未登记即不可信）或 `weakref.proxy`（用于非异常代理返回拒绝）；JS `'then' in obj` → `inspect.getattr_static`（对象）加 `'then' in mapping`（Python `dict` 代表 JS 普通对象）。
4. **驱动原生错误 message 与属性名**：原生非 SDK 错误（`TypeError` 解构、`Error('DH_DURABLE_CONNECTION')`）的引擎文本（V8 vs CPython）不做逐字比较，投影比较 `isSqlite`、`isTypeError` 和 `isErrorName`；所有 `SQLiteDatabaseError` 的 `name`、`message`、`code`、`stage`、`cause` 均逐字比较。驱动错误码 Python 用统一的 `sqlite_errorcode`（`sqlite3.Error` 标准属性）按 `& 255` 取主码。
5. **INTEGER 返回与参数绑定类型映射**：安全整数范围内的 INTEGER 在 Python 返回 `int`（TV `num` 位串与 TS `number` 一致）；Python 普通 `int`/`float` 都代表 JS `number` 故绑定 REAL，`JsBigInt` 代表 JS `bigint` 绑定 int64 INTEGER。超出安全整数的 INTEGER 读取按 TS 参照抛 `SQL`/`read`（并非 §9 草稿猜测的舍入）。
6. **`durableSQLiteLength` 的数值来源**：Python 标准库 `sqlite3` 不暴露 `sqlite3_limit`，返回未修改过的默认 `SQLITE_LIMIT_LENGTH`（`1_000_000_000`）；durable `geometry` 的 `pageSize`/`pageCount` 在跨端记录中投影为正整数不变量（避免不同 SQLite 小版本页计数差异），具体值在 Python 单测中检查。文件级 pragma（`application_id`、`journal_mode`）在独立裸连接上核对；连接级 pragma（`synchronous`、`temp_store`）只由打开方自身连接复核（避免裸读连接自身默认值不同的干扰）。
7. **终态故障注入方式**：TS 使用临时目录里的 `standard-sqlite.js` 单控制位点 instrumented 副本（正式 `dist` 与源码目录完全不动，进程退出清理临时目录）；Python 不往生产类加任何 hook/参数，测试在实例私有 `_conn` 上包一层委托真实 `sqlite3.Connection` 的控制代理注入 `BEGIN IMMEDIATE`/`COMMIT`/`ROLLBACK` 边界故障（与 TS 自己的 `CONTROLLED_FAULT_INJECTION` 同类，且 `COMMIT` 与 `ROLLBACK` 的真实物理效果经独立连接回读核对）。
8. **`length` 在事务内行为**：TS `length()` 内部调用 `#assertIdle()`，而事务期间 `#busy == true`，因此事务内 `durableSQLiteLength` 抛 `REENTRANT`/`connection`（参照 `lengthInside` 已录制确认），与 `geometry()` 正好相反——实现忠实保留该行为。
9. **冻结返回对象 vs 普通 `list`/`dict`**（RV-B05-r3-1）：TS 驱动对结果行与 durable `geometry()`/连接选项调用 `Object.freeze`（`standard-sqlite.ts:214` geometry、`:292` select 行数组；连接选项同理；调用方改写会被静默忽略或在严格模式下抛错）；Python 端口返回的是普通可变 `list[dict]`/`dict`（`_element.py:119` geometry、`:542`/`:549` select；每次调用新分配，与输入和后续调用不共享内部容器），只读语义靠文档约定与测试钉住（如 `test_scalar_null_bytes_bigint_and_fresh_rows` 断言「改写返回行不串改 DB 状态与后续结果」），不提供运行时冻结。
10. **构造器对 `BaseException` 只清理不映射**（RV-B05-r3-3）：构造器路径只对 `Exception` 走 `providerError` 归类映射（`_element.py:384-395`）；`except BaseException` 分支（`_element.py:396-405`；如 `KeyboardInterrupt`/`SystemExit`/取消）仅关闭已建连接、注销 durable 登记、复位 `_conn` 后**原样重抛**，不包装成 `SQLiteDatabaseError`——TS 参照会把一切异常都映射为错误对象，此处是宿主语言层面的有意差异，`Ctrl+C` 等控制流异常必须保持原类型透传。

## 6. 参照录制与验证

参照文件位于 `python/tests/database/reference/`（`.gitattributes` 中 `reference/*.jsonl -text`，保持 LF 精确字节）：

```bash
# Node 22.23.3；--sdk 指向固定 TS 构建（只读，不会向该目录写任何文件）；--sdk 必填或取环境变量 DH_TS_SDK
node python/tests/database/ts/record.mjs --out python/tests/database/reference --label a --sdk <固定 TS 构建目录>
node python/tests/database/ts/record.mjs --out python/tests/database/reference --label b --sdk <固定 TS 构建目录>
cmp python/tests/database/reference/ts-record-a.jsonl python/tests/database/reference/ts-record-b.jsonl
```

- 共 **242** 条记录（scenario 名 `database`），`ts_sha = 7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`；a/b 两次独立进程、跨目录重录均逐字节相同（sha256 `f864f859299722631c5a2d13ec507a6514b37ff11515a8a42ca885fbf682def3`）。
- `doubles` 白名单为 `ts/doubles.json`（A01 的 7 个内置替身；本族记录不依赖自定义替身）。
- 注：oracle `validation/oracle/ts/record.mjs` 的 `loadInventory` 函数并未导出（只导出了 `observe`、`buildRecord`、`toLine` 等），因此薄 CLI 复用 `observe`/`buildRecord`/`toLine`，不重复生成/提交 `inventory.json`；表面测试直接读取 `python/validation/oracle/reference/inventory.json` 与冻结 `API.tsv`。
