# `domain_harness.query`（B03 有限检索）

本包移植固定 TS 基线 `7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5` 的：

- `packages/domain-harness/src/standard-query.ts`（`BoundedQueryElement` 及 3 个相关类型）
- `packages/domain-harness/src/standard-vector-graph.ts`（`VectorQueryElement`、`GraphQueryElement` 及 9 个相关类型）

共 15 项 API.tsv（`task == "B03"`）声明：运行值 3（class）/ 类型 12。
根包 `domain_harness` 的公共汇总导出属于 G01，本包只通过 `domain_harness.query` 导出，不修改根 `__init__.py` 与 `pyproject.toml`。

- 实现文件：`__init__.py`（导出 15 项，`__all__` 恰为这 15 个名字）、`_bounded.py`、`_vector.py`、`_graph.py`、`_errors.py`、`_js.py`。
- 运行依赖：仅标准库（`math`、`inspect`、`asyncio`、`functools`、`contextlib`、`collections.abc`、`typing`）与前置 A02 的 `domain_harness.base`；不新增第三方运行依赖，不 import `dh_oracle`、不访问 Node/网络/文件/子进程。
- 三个 Element 都是同步纯计算、无状态（实例不保存查询状态，每次调用新建局部容器）。

## 1. 公开接口与类型映射

| TS 名 | Python 名 | kind | Python 方法签名 / 类型形态 |
|---|---|---|---|
| `BoundedQueryElement` | `BoundedQueryElement` | class | `select(self, source, predicate, limits)` |
| `VectorQueryElement` | `VectorQueryElement` | class | `search(self, source, query, in_scope, options)` |
| `GraphQueryElement` | `GraphQueryElement` | class | `search(self, edges, options)` |
| `BoundedQueryLimits` | `BoundedQueryLimits` | type | `TypedDict`：`maxVisited: int`、`maxReturned: int` |
| `BoundedQueryResult` | `BoundedQueryResult` | type | `TypedDict(Generic[T])`：`items`、`visited`、`complete`、`truncated` 必填，`truncationReason: NotRequired[...]` |
| `BoundedQueryTruncationReason` | `BoundedQueryTruncationReason` | type | `Literal["VISIT_LIMIT", "RESULT_LIMIT"]` |
| `VectorCandidate` | `VectorCandidate` | type | `TypedDict(Generic[T])`：`id: str`、`vector: list[float]`、`item: T` |
| `VectorQueryOptions` | `VectorQueryOptions` | type | `TypedDict`：`topK`、`maxVisited`、`dimension`、`metric: Literal["COSINE", "L2"]` |
| `VectorMatch` | `VectorMatch` | type | `TypedDict(Generic[T])`：`id`、`item`、`distance: float` |
| `VectorQueryResult` | `VectorQueryResult` | type | `TypedDict(Generic[T])`：`matches` 等，`truncationReason` 可选 |
| `TypedGraphEdge` | `TypedGraphEdge` | type | 函数式 `TypedDict("TypedGraphEdge", {"from": str, "to": str, "type": str})`（`from` 是 Python 关键字，字段名仍保持 `"from"`） |
| `GraphQueryLimits` | `GraphQueryLimits` | type | `TypedDict`：`maxDepth`、`maxVisited`、`maxReturned` |
| `GraphQueryOptions` | `GraphQueryOptions` | type | `TypedDict`：`start`、`direction: Literal["OUT", "IN", "BOTH"]`、`limits` 必填；`target`、`relationTypes` 为 `NotRequired` |
| `GraphPath` | `GraphPath` | type | `TypedDict`：`nodes: list[str]`、`edgeTypes: list[str]` |
| `GraphQueryResult` | `GraphQueryResult` | type | `TypedDict`：`paths`、`visited`、`complete`、`truncated` 必填；`truncationReason` 可选 |

约定（L2 §1、§9 补充说明）：

- 方法名与回调形参转蛇形（`inScope` → `in_scope`）；数据字段名保持原样（`maxVisited`、`topK`、`truncationReason` 等不改成蛇形，序列化直接对齐 TS 字段名）。
- 可选字段“缺失 ≠ null”：未截断的返回 `dict` **不含** `truncationReason` 键（不是 `None`）；`GraphQueryOptions.target` / `relationTypes` 的键缺失或值为 `base.UNDEFINED` 表示未提供，传 `None`（对应 JS `null`）非法并抛 `GRAPH_INPUT`。
- 三个定义 `TypedDict` 的模块不使用 `from __future__ import annotations`：若使用，`NotRequired[...]` 在类创建时是字符串，`TypedDict` 无法把它计入 `__optional_keys__`，会导致运行时 `__required_keys__` 把可选键误列为必填。该模块内所有类型注解引用的名字均已提前定义，直接求值即可同时满足静态检查与运行时 `get_type_hints` / `__required_keys__` / `__optional_keys__` 核对。

## 2. 错误模型

TS 抛 `new TypeError('DH_STD_QUERY_<后缀>')`，无自有可枚举字段。Python 定义 `QueryError(TypeError)`（位于 `domain_harness.query._errors`，并以属性形式挂在 `domain_harness.query.QueryError`，不进 `__all__`）：

- 继承 Python `TypeError`（`isinstance(exc, TypeError)` 为 `True`）；
- `name = "TypeError"` 为类属性；`message` 为只读 `property`（返回 `args[0]`）；实例 `__dict__` 为空（`vars(exc) == {}`）；
- 因此 `str(exc) == exc.message == exc.args[0] == 'DH_STD_QUERY_<后缀>'`，oracle TV 编码为 `{"t":"err","v":{"name":"TypeError","message":"<code>","fields":[]}}`，与 TS 逐字段一致。

错误码全集（均由参照覆盖）：

- `BoundedQueryElement.select`：`DH_STD_QUERY_INVALID_INPUT`（`source` 非数组、谓词不可调用、`limits` 非 object 或限额非安全整数/负数；`bool` 在 JS `Number.isSafeInteger` 下为 false，Python 中也拒绝 `True`/`False`）、`DH_STD_QUERY_INVALID_PREDICATE_RESULT`（谓词是 `async def` 协程函数，或返回值非 `bool`）。谓词自身抛出的业务异常原样向外传播，不包装成六态或 `QueryError`。
- `VectorQueryElement.search`：`VECTOR_INPUT`、`VECTOR_DIMENSION`、`VECTOR_VALUE`、`VECTOR_ZERO_NORM`、`VECTOR_OVERFLOW`、`VECTOR_CANDIDATE`、`SCOPE_RESULT`、`VECTOR_ID`、`VECTOR_SOURCE_CHANGED`（以上 9 个均加前缀 `DH_STD_QUERY_`）。`in_scope` 自身抛出的异常原样传播。
- `GraphQueryElement.search`：`DH_STD_QUERY_GRAPH_INPUT`、`DH_STD_QUERY_GRAPH_EDGE`。

## 3. 关键语义核对（以源码与参照为准）

- `BoundedQueryElement.select`（`standard-query.ts:51-103`）：
  1. 入口形态校验 → 一次性解构 `maxVisited`/`maxReturned`（各读一次）并校验 → `isAsyncFunction` 拒绝（所以 async 谓词 + 非法预算时抛 `INVALID_INPUT`）→ 快照 `length = len(source)`；
  2. 空源先于零限额判断返回 `complete`；非空源 `maxReturned == 0` 优先于 `maxVisited == 0`；
  3. 循环头先查 `visited >= maxVisited` 再取 `source[index]` 调谓词；谓词非 `bool` 时处理 Promise 后抛错，`visited` 不增加；谓词通过后才 `visited += 1`；
  4. 只有 `len(items) >= max_returned` 且 `index < length - 1` 才 `RESULT_LIMIT`（末元素恰好填满仍 `complete=True`）；保留源顺序与元素对象引用。
- `VectorQueryElement.search`（`standard-vector-graph.ts:86-139`）：
  1. 入口先拒绝非数组 `source`、不可调用或 `async def` 的 `in_scope`、非 object 的 `options`（均 `VECTOR_INPUT`）；随后一次性快照四个 options 字段并校验；
  2. 查询向量 `snapshot`（含维度/分量有限/COSINE 零范数）与首次 `check_source` 在“空源提前 complete”和 `topK == 0` 判断**之前**（空源 + 零范数查询仍抛 `VECTOR_ZERO_NORM`，空源 + `topK=0` 返回 `complete`）；
  3. 非空源 `topK == 0` → `RESULT_LIMIT`（不调 scope）；`maxVisited == 0` 在循环头一次迭代触发 `VISIT_LIMIT`（scope 零调用）；
  4. 每个候选：先判候选是 object（数组也满足 JS `typeof [] === 'object'`，随后 `id` 缺失走 `VECTOR_ID`）→ `visited += 1` → 读一次 `item` → 调 `in_scope` → 非 `bool` 抛 `SCOPE_RESULT`（此判断先于 `check_source()`）→ `check_source()` → 被排除（`False`）则 `continue`（不读 `id`/`vector`）→ 检查 `id`（先于 `vector` 快照）→ 候选向量 `snapshot` → `check_source()` → 计算距离、插入并按 `distance` → JS UTF-16 `id` 序 → `sourceIndex` 排序，长度超 `topK` 弹末尾；
  5. 排序键的 `id` 比较用 `base` 的 UTF-16 码元序列（`base._utf.utf16_units`），不是 Python 码点序（`U+10000` 首码元 `0xD800` 排在 `U+E000` 前，码点序则相反）；
  6. `topK` 弹出多余命中**不产生** `truncationReason`：访问完全部候选即 `complete=True`、`truncated=False`。
- 向量距离逐位一致（`standard-vector-graph.ts:49-79`）：
  - `_hypot2(x, y)` 复刻 V8 两参 `Math.hypot`：`ax, ay = abs(x), abs(y)`；任一 `isinf` 返回 `inf`（优先于 NaN，故 `Math.hypot(Inf, NaN) == Infinity`）；任一 `isnan` 返回 `nan`；取 `hi = max(ax, ay)`、`lo = min(ax, ay)`，`hi == 0` 返回 `+0.0`；否则 `r = lo / hi`，返回 `hi * math.sqrt(1.0 + r * r)`。明确不使用 `math.hypot`（已在 Node 22 `v22.23.3` 上用 1200 万+ 随机位串/次正规数/极端比例样本校准零差异，并由参照的 `num` 位串记录断言）。
  - `snapshot`：先检查数组与维度（`VECTOR_DIMENSION`），逐分量校验有限数（`bool`、`JsBigInt`、字符串、NaN、±Inf、超 float64 的巨整数均 `VECTOR_VALUE`）并转 `float`；`scale` 为最大绝对分量；COSINE 下 `scale == 0` 抛 `VECTOR_ZERO_NORM`（含全 `±0` 向量），否则按 `value / scale` 缩放、迭代 `_hypot2` 求范数再相除。
  - `distance`：L2 迭代 `_hypot2(result, a[i] - b[i])`，循环结束后非有限抛 `VECTOR_OVERFLOW`；COSINE 顺序累加 `similarity += a[i] * b[i]`（不做 FMA），非有限抛 `VECTOR_OVERFLOW`，返回 `1.0 - max(-1.0, min(1.0, similarity))`（有限数域上 Python `min`/`max` 与 `Math.min`/`Math.max` 结果一致）。
- `GraphQueryElement.search`（`standard-vector-graph.ts:197-260`）：
  1. 一次性快照 `options` 五个字段与 `limits` 三个字段并校验（`budget` 为非负安全整数；`target`/`relationTypes` 仅当不是 `undefined` 时校验非空字符串/非空字符串数组）；
  2. `target === start` 特例在空边/`maxDepth`/`maxReturned` 判断之前：`maxReturned == 0` → `RESULT_LIMIT`，否则返回单节点路径（`nodes=[start], edgeTypes=[]`、`visited=0`）且 `complete=True`；
  3. 空边、`maxDepth == 0`、`relationTypes` 为空列表 → `complete=True` 且无路径（即使 `maxReturned == 0` 或存在坏边）；随后 `maxReturned == 0` → `RESULT_LIMIT`；
  4. BFS 队列按发现序展开：`seen` 集合保证每个节点最多发现一次（环、自边、已发现节点的平行边被跳过但仍计 `visited`）；`item.types` 长度 `>= maxDepth` 的节点直接 `continue` 不展开（其边不计入 `visited`）；
  5. 展开节点时扫描全部原始边：`visited >= maxVisited` 检查在读取/校验该条边之前 → 不满足预算直接 `VISIT_LIMIT`（未检查到的坏边不报错）；`visited += 1` 对每条被检查的原始边计数（含方向、`relationTypes` 不匹配的边及重复扫描）；随后才惰性校验 `from`/`to`/`type` 非空字符串（短路顺序 `from` → `to` → `type`，抛 `GRAPH_EDGE`）；
  6. 指定 `target` 时中间节点照常入队但不产出路径；发现路径时先查 `paths.length >= max_returned`（溢出路径不入列表，返回的 `paths` 长度恰为 `max_returned`），`target` 一旦找到立即 `finish(True)`（后续未检查的坏边不再读取）。

## 4. 与 TS 的已解释差异（契约内语言映射，非语义放宽）

1. **冻结返回值 vs 新分配的 `dict`/`list`**：TS 对结果数组/对象调用 `Object.freeze`；Python 返回新分配的 `dict`/`list`（每次调用独立，不复用内部累加列表），元素 `item` 保持调用方对象引用与身份（与 TS 浅拷贝语义一致）。
2. **`TypeError` 表达**：用 `QueryError(TypeError)` 承载（见 §2），外部既可用 `pytest.raises(TypeError)`/`except TypeError` 捕获，也可得到与 TS 完全相同的 `name/message/fields` TV。
3. **Promise 只观察拒绝不等待 vs 协程关闭/Future 拒绝标记**：TS 对非 `bool` 返回值中 `types.isPromise(x)` 为真的 Promise 调用 `Promise.prototype.then.call(x, undefined, ...)` 挂拒绝处理但不 `await`。Python 同步方法不 `await` 业务回调结果：对返回的协程调用 `.close()`（未启动的协程关闭后不执行任何业务体，也不会在 GC 时发出未 await 警告，宿主保持干净），对已完成的 `asyncio.Future` 调用 `.exception()` 标记拒绝已观察；对普通带 `then` 属性的对象完全不读取 `then`（对应 `types.isPromise` 不把普通 thenable 当 Promise）。
4. **`undefined` 哨兵**：生产代码使用 A02 `base.UNDEFINED`（`is_undefined` 同时识别 `base.UNDEFINED` 与 oracle 的 `UNDEFINED` 单例），数组空洞（oracle `HOLE`）经 `array_at` 还原为 `base.UNDEFINED`（对应 JS `source[i]` 读空洞得 `undefined`，而不是保留数组空洞）。测试驱动器仅在把返回值交给 `dh_oracle.tagged.encode`（该编码器按身份比较自己的单例）前把 `base.UNDEFINED` 映射为 oracle 的 `UNDEFINED`，不改变任何值语义。
5. **JS number 与 Python `int`/`float`**：预算/维度接受原生 `int` 与整数值 `float`（如 `1.0`、`-0.0`），拒绝 `bool`、`JsBigInt`、非整数与非安全整数；`dh_oracle.decode` 把 `num` 统一解码为 `float`，内部在通过 `isSafeInteger` 校验后用 `int(dimension)` 做循环上界、其余限额用数值比较（Python `int` 与整数 `float` 比较精确）。
6. **稀疏数组与 `length`**：TS `select` 用 `for (index < length)` 按索引读取（空洞传 `undefined` 给谓词），`length` 在循环前快照；Python 以 `length = len(source)` + `range(length)` 配 `array_at`（越界或 `HOLE` 给 `base.UNDEFINED`）对齐。`Vector` 的 `for (i < inputLength)` 同样是调用前快照长度，并在 scope 后与向量快照后做 `check_source` 长度复核。
7. **录制脚本中 `loadInventory` 的位置**：任务书 §5 示例写了从 `../../../validation/oracle/ts/record.mjs` 导入 `loadInventory`，但 A01 的 `record.mjs` 只导出了 `DOUBLES`、`makeContext`、`observe`、`buildRecord`、`toLine`、`main`，`loadInventory` 是未导出的私有函数。B03 的薄 CLI `python/tests/query/ts/record.mjs` 直接复用 A01 导出的 `observe`、`buildRecord`、`toLine`，并在本地按 A01 `record.mjs:74-83` 完全相同的逻辑实现 `loadInventory`（产物 `inventory.json` 与 A01 提交的 `reference/inventory.json` 逐字节相同）。

## 5. TS 参照与手工期望（先于参照与实现提交）

目录 `python/tests/query/`：

- `ts/scenarios.mjs`：3 个场景族（`standard-query`、`standard-vector`、`standard-graph`），共 **301** 条用例（87 + 118 + 96）。所有回调与非线码值均以声明式 `{"$cb": ...}` / `{"$special": ...}` 描述符编码在 `input` TV 中，Python 端由 `query_test_support.py` 对称还原，谓词/作用域调用次数用 A01 内置 `effect-counter`（角色 `fx`）记录到观察的 `effects`。
- `ts/doubles.json`：替身白名单（A01 的 7 个内置替身名称与参数集）；`record.mjs` 只使用其中的 `effect-counter`。
- `ts/record.mjs`：薄 CLI，接受 `--out <dir> --label a|b --sdk <dir> [--ts-sha <40hex>]`，`ts_sha` 默认 `7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`；`--sdk` 必填（或取环境变量 `DH_TS_SDK`），两者都缺时打印 usage 并非零退出，无本机缺省路径（示例命令写成 `--sdk <固定 TS 构建目录>`）。
- `manual/expectations.json`：**89** 条手工期望（每条 `note` 标明 TS 文件:行依据），在首次成功运行录制器之前单独提交（提交 `533d5002` 与键名拼写修正 `fb423071`，不含任何期望值的改动）。
- `reference/`：`ts-record-a.jsonl`、`ts-record-b.jsonl`、`inventory.json`、`manifest.json`；由 `.gitattributes`（`reference/*.jsonl -text`、`reference/*.json -text`）锁定 LF 精确字节。`reference/inventory.json` 与 A01 的 `reference/inventory.json` 逐字节相同。
  - 双录在两个独立 Node `v22.23.3` 进程中从 `/d/xDev/_tmp/dh-py010-tsref/src` 录制，逐字节相同：301 条记录（130 条 `return`、171 条 `throw`），SHA-256 均为 `a1c7ec1c19b9d8176c05e0815cd1ba801d812f3ccd738c188cc3e72381b2b6cf`。
  - `manifest.json` 经 `dh_oracle.manifest` 更新并由 `verify_manifest` 校验：`equal: true`、`manual_total: 89`、`manual_mismatch` 为 **2** 条（89 条手工期望中 87 条与 TS 观察完全一致；2 条不符按 PROTOCOL §7.3 保留原手工期望与 TS 参照，不改写、不重录洗绿，并由测试复核重算一致）：
    1. `standard-vector/duplicate-id-tie-keeps-source-index`：该场景输入里只有被排除的第一个候选是 `getter-object`，后两个 `id='x'` 候选是普通对象（普通对象没有 getter 副作用），因此 `effects` 中 `get:item` 为 1、`get:id`/`get:vector` 不出现；手工期望误把三个候选都当成 `getter-object` 写成 `get:item=3`、`get:id=2`、`get:vector=2`。TS 行为符合源码 `standard-vector-graph.ts:120,128,130`。全为 getter 候选的读取计数另由场景 `scope-false-excluded-candidate-id-and-vector-getters-unread`（`get:item=3, get:id=2, get:vector=2`）精确覆盖并与 TS 一致。
    2. `standard-vector/query-dimension-mismatch`：该场景 `query=[1,0]` 与 `dimension=2` 长度相同（维度匹配），实际抛 `VECTOR_DIMENSION` 的是候选 `vector=[0]`（长度 1 ≠ 2），因此候选的 `inScope` 已先调用一次，`effects` 为 `scope:1`；手工期望误记为 `query` 维度不符所以 `effects` 为 `[]`。TS 行为符合 `standard-vector-graph.ts:50` 对 `query` 通过而 `:130` 对候选向量抛错的顺序。

## 6. 测试与验证入口

Python 测试文件（`python/tests/query/` 含 `__init__.py` 作为包，辅助模块一律用相对导入）：

- `test_reference.py`：301 条 TS 参照逐条驱动 Python 候选，`decode` 还原输入、`Context(record.doubles)` 构造替身、`dh_oracle.observe.observe` 捕获、`diff_observation` 断言 `diffs == []`（浮点按 `num` 位串比较，错误按 `name/message/fields` 比较，回调调用次数按 `effects` 比较）。
- `test_reference_integrity.py`：双录逐字节一致、`manifest` 哈希与手工不符重算校验、输入/输出 TV 往返、全 13 个 `DH_STD_QUERY_*` 错误码覆盖、白名单拒绝未登记参数。
- `test_surface.py`：用 `dh_oracle.inventory.load_api_tsv` + `api_members` 取出并核对 API.tsv 全部 15 行，结合 `inventory.json` 核对每个类的公开成员、方法签名参数、类型注解、`get_type_hints`、`__required_keys__`/`__optional_keys__`、`Literal` 取值域及 TS 声明 `file:line`。
- `test_bounded_extra.py` / `test_vector_extra.py` / `test_graph_extra.py`：源码驱动的手工期望单元测试（正例、边界、拒绝例、异常路径、属性读取顺序与次数、源变更检测、协程/Future 处理、负零与 `bool` 拒绝、UTF-16 排序）。
- `query_typing_samples.py` + `test_typing_samples.py`：`typing.assert_type` 样例（39 处）与必填/可选键、Literal 域等 typing 负例形状断言。
- `query_test_support.py`：测试辅助（声明式描述符在 Python 侧的对称构造与候选调用；相对导入，不依赖 Node）。

验证命令（在工位根目录执行）：

```bash
PY=/d/xDev/_tmp/dh-py010-b03/venv313/Scripts/python.exe
"$PY" -B -m pytest -q python/tests/query/
"$PY" -B -m pytest -q python/validation/oracle/
"$PY" -B -m pytest -q python/tests/base/
# 合并 python/tests 一次收集（finish_task premerge 方式）也通过：
"$PY" -B -m pytest -q python/tests/
```

注意：`python/validation/oracle/tests/` 与 `python/tests/` 各自的 `conftest.py` 在单一 pytest 进程里会发生顶层模块名 `conftest` 冲突（A01 既有问题，Controller 的 `finish_task.sh` 因此固定分两次调用）；所以 oracle 与 base 回归分别运行，结果均为全绿。

参照敏感性的负向验证（在内存中临时 monkeypatch 候选，不修改源码文件，验证后立即恢复）：将 `_hypot2` 换成 `math.hypot` 会击中 5 条参照；用 Python 码点序替代 UTF-16 码元序排 `id` 击中 2 条；未截断时也输出 `truncationReason=None` 击中 13 条；`select` 用动态源长度循环击中 15 条；向量先查 `id` 再调 scope 击中 10 条；`topK` 截断误标为 `RESULT_LIMIT` 击中 32 条；图改为预先校验全部边击中 4 条；图在指定 `target` 时输出非目标中间路径击中 5 条。
