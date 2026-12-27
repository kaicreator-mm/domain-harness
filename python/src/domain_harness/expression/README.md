# `domain_harness.expression`（B04 · 受限表达式）

本包移植 `packages/domain-harness/src/standard-expression.ts`（固定 TS 基线 `7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`）的受限纯 JSON 表达式求值器。按 L3 卡片要求只做 AST 结构化表达式的标量求值，不解析中缀文本、不加载 Package、不执行领域代码、不访问宿主对象属性。

- 写集：`python/src/domain_harness/expression/` 与 `python/tests/expression/`。根包 `domain_harness/__init__.py` 不在本任务写集内，公共根导出由 G01 按 `API.tsv` 统一汇合。
- 运行依赖：仅 Python 标准库与内部前置模块 `domain_harness.base`（A02）。不引入新的第三方运行依赖，运行时也不导入测试专用的 `dh_oracle`。
- 发行：`python/pyproject.toml` 的 wheel 包声明为 `packages = ["src/domain_harness"]`，因此 `domain_harness/expression/` 作为子包随 wheel 分发，`py.typed` 生效。

## 1. 公开表面（`API.tsv` `task == "B04"`，共 3 项）

| TS 名 | Python 名 | kind | Python 形态 |
|---|---|---|---|
| `BoundedExpressionElement` | `BoundedExpressionElement` | `class` | 公开无参直接构造（`__slots__ = ()`，无实例状态），实例方法 `evaluate` |
| `ExpressionLimits` | `ExpressionLimits` | `type` | `TypedDict`，6 个必需 `int` 字段（键名保持原样，不用延后注解字符串） |
| `ExpressionScalar` | `ExpressionScalar` | `type` | `TypeAlias = str \| int \| float \| bool \| None`（PEP 604 联合类型别名） |

另在包内定义 `ExpressionError(TypeError)` 供 Python 调用方精确捕获（API.tsv 之外的辅助异常类型，不进入根包）。

### 签名

```python
BoundedExpressionElement.evaluate(
    self,
    ast_json: str,
    input_json: str,
    options: Mapping[str, object] | Undefined = base.UNDEFINED,
) -> ExpressionScalar
```

- `options` 对应 TS `options?: Partial<ExpressionLimits>`：接受 `dict`（含只有部分限额键的 `dict`）或 `UNDEFINED`。省略参数或显式传 `UNDEFINED` 都等价于 TS 传入 `undefined` 触发默认参数 `{}`；显式传 `None`（对应 JS `null`）不触发默认值，按 `limitsOf` 规则抛 `EXPRESSION_INPUT`。
- 实例无状态：每次调用的限额、AST、输入文档与运算计数均为局部变量，同一实例可跨领域多次复用，不修改调用方传入的 `options` 或字符串对象。

### 错误对象契约

TS 在 `fail(code)`（`standard-expression.ts:23`）抛出 `new TypeError(code)`：`name == "TypeError"`、`message == code`、自有可枚举属性为空、**没有 `.code` 字段**。Python 的 `ExpressionError`：

- 继承 `TypeError`（`isinstance(exc, TypeError)` 为 True），`__slots__ = ()` 且 `__init__` 不写入任何实例属性，`vars(exc) == {}`；
- 类属性 `name = "TypeError"`，`super().__init__(code)` 使 `str(exc)` 与 `exc.args[0]` 都恰为错误码；
- 不设置 `.code` 属性（与 TS `TypeError` 实例一致），错误码通过 `str(exc)` 读取；
- 经 `dh_oracle.tagged.encode(exc)` 编码为 `{"t":"err","v":{"name":"TypeError","message":"<code>","fields":[]}}`，与 TS 参照逐字段一致。

四个错误码（全部为 `ExpressionError`，消息即下列字符串之一）：

- `EXPRESSION_INVALID`：AST 非字符串、AST JSON 语法错误、AST 非普通对象（record）、`exact` 两键规则失败、未知/非字符串 `op`、参数个数非法、`get` 路径非数组或为空、路径段非字符串或属于禁用键、字面量非标量或数值不合法。
- `EXPRESSION_LIMIT`：原始 JSON 文本 UTF-16 码元长度或 UTF-8 字节长度超限（AST 用硬上限 32768，输入用 `maxInputBytes`）；`options` 限额值非数值、非安全整数、负数或超硬上限；AST 节点数超 `maxAstNodes` 或深度超 `maxAstDepth`；路径段数超 `maxPathSegments`；任意标量字符串 UTF-8 字节数超 `maxStringBytes`；运行时运算步数达到 `maxOperations`。
- `EXPRESSION_INPUT`：`options` 非普通对象/代理/访问器描述符；输入文本非字符串或 JSON 语法错误；输入任意层对象键属于 `__proto__`/`prototype`/`constructor`（且键自身字节长度未先超 `maxStringBytes`）；输入任意层数值非有限/`-0`/非安全整数；输入字符串值超 `maxStringBytes` 以外的非允许标量类型；`get` 路径中途遇到非普通对象或缺失自有键、`get` 最终结果不是标量。
- `EXPRESSION_EVALUATION`：`not`/`and`/`or` 参数非严格布尔；`eq`/`ne` 两侧 JS `typeof` 或空值性不一致（如 `1` 与 `'1'`、`null` 与 `false`、`true` 与 `1`）；`lt/le/gt/ge/add/sub/mul/div` 任一操作数非数值；`div` 除数为 `0`（含 `-0`）；算术结果不是合法标量数值（`±Infinity`、`-0`、超出安全整数范围的整值结果）。

## 2. 词法与 JSON 解析（`_json_parse.py`）

`evaluate` 只接受字符串，先按原始文本做长度检查，绝不序列化或遍历调用方对象（对应 TS `standard-expression.ts:41` 注释）：

1. 原始文本长度双口径：`utf16_length(text) > max_bytes`（JS `text.length` 码元数）**或** `utf8_byte_length(text) > max_bytes`（Node `Buffer.byteLength(text, 'utf8')` 字节数）即抛 `EXPRESSION_LIMIT`。AST 解析恒传 `hard.maxInputBytes = 32768`，不受 `options.maxInputBytes` 缩小影响；输入解析传 `limits.max_input_bytes`。
2. 原生迭代式 JSON 解析器按 ECMAScript `JSON.parse` 文法扫描：
   - 空白仅接受 `U+0020`、`U+0009`、`U+000A`、`U+000D`（拒绝 NBSP、BOM `U+FEFF`、垂直制表符、换页符等）。
   - 数字严格匹配 `-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?`，随后用 `float(token)` 转成 IEEE-754 binary64（与 V8 同为 round-to-nearest-even）：大整数令牌先按 binary64 舍入再判安全整数（例如 `9007199254740993` 舍入到 `2^53` 后因非安全整数被拒）；溢出得 `±inf` 不在解析阶段抛错（与 `JSON.parse` 一致），交给 `validNumber` 拒绝；`1e-400` 下溢为 `+0` 合法，`-1e-400` 下溢为 `-0` 被 `validNumber` 拒绝；`-0` 保留符号。不接受 `NaN`/`Infinity`/`+1`/`01`/`.5`/`1.`/`0x10`/下划线分隔符。
   - 字符串拒绝未转义的 `< 0x20` 控制字符，只接受双引号、反斜杠、正斜杠以及 b/f/n/r/t/u（后接恰好 4 位 ASCII 十六进制）转义。解析出的字符串统一把合法高+低 UTF-16 代理对合并为单个 Python 码点、原样保留孤立代理项；键在写入对象字典前先规范化，因此转义代理对键与原始非 BMP 字符键按同一 JS 字符串键去重。
   - 对象重复键遵循 `CreateDataProperty`：后值覆盖前值，保留首次插入位置；关闭对象时按键的 JS 迭代序排列（规范数组索引键 `0..2^32-2` 数值升序在前，其余字符串键按插入序），使后续 `dict.items()` 与 JS `Object.entries` 顺序完全一致。
   - 拒绝尾逗号、单引号、未加引号的键、注释、缺冒号、根值后的多余非空白字符、`undefined` 字面量等。
3. 整个解析器使用显式容器栈迭代，不做 Python 递归，也不调用或修改 `sys.setrecursionlimit`：32,768 字节上限内最深可达 16,384 层的 `[[...]]` 输入 JSON 能正常解析，并由迭代 `validateInput` 校验通过（与 TS 一致）。
4. 语法错误只在 `parse` 层捕获内部 `JsonParseSyntaxError`，转换为当前参数对应的错误码（AST → `EXPRESSION_INVALID`，输入 → `EXPRESSION_INPUT`），不外泄解释器异常。

## 3. 阶段顺序、优先级与求值语义

### 求值阶段固定顺序（`standard-expression.ts:149-152,174`）

1. `limits_of(options)`：限额选项校验；
2. AST `parse`（原始字节/码元上限恒为 32768，再解析 JSON）；
3. `validate_ast`：整棵 AST 校验（包括运行时会被短路的子树）；
4. 输入 `parse`（上限 `limits.max_input_bytes`，再解析 JSON）；
5. `validate_input`：全输入文档迭代校验；
6. `run_ast`：按运算计费口径求值并返回标量。

因此多错误源并存时抛出的错误码与 TS 一致：例如限额选项错误优先于坏 AST 文本；AST 结构非法优先于输入语法错误（报 `EXPRESSION_INVALID` 而非 `EXPRESSION_INPUT`）；输入校验错误优先于求值预算耗尽或 `get` 缺失键。

### “优先级”口径（树嵌套、左先右后与短路）

本表达式语言是显式前缀树 AST，没有中缀运算符记号，因此不存在隐式优先级表：

- 优先级与结合顺序由 JSON 树的嵌套结构显式表达，例如 `add(mul(2,3),4) = 10` 与 `mul(add(2,3),4) = 20`；`sub(sub(10,3),2) = 5` 与 `sub(10,sub(3,2)) = 9`。
- `validateAst` 对 `args` 按下标从左到右深度优先访问（`map` 顺序）。
- 求值时二元运算先 `run(args[0])` 再 `run(args[1])`（JS 函数实参左到右求值），左参数抛错或耗尽预算时右参数不会执行。
- `and`/`or` 逐个参数执行 `boolean(run(arg))`：非布尔参数立即抛 `EXPRESSION_EVALUATION`（`0`/`''` 不会触发真假短路）；`and` 在首个 `false` 返回 `False`，`or` 在首个 `true` 返回 `True`，未执行分支不计费也不做运行时 `get` 查找（但已在 `validateAst` 中通过结构/限额校验）。

### 深度口径（AST 与输入分开）

- AST 节点深度：根节点从 `visit(root, 1)` 起算深度为 **1**；`not.arg` 与每个 `args[i]` 的深度为父节点深度 **+1**。例如 15 层 `not` 包裹 `literal` 时最内层叶深度为 16（在默认 `maxAstDepth = 16` 下合法），16 层 `not` 时叶深度为 17（抛 `EXPRESSION_LIMIT`）。
- 每次 `visit` 先执行 `nodes += 1`，然后检查 `nodes > maxAstNodes or depth > maxAstDepth` 抛 `EXPRESSION_LIMIT`，**先于** `record` 与普通对象形状检查：所以 `maxAstDepth: 0` 下即使是数字根 `1` 也抛 `EXPRESSION_LIMIT` 而不是 `EXPRESSION_INVALID`；反之若 AST 文本不是合法 JSON（如 `'not json'`），`parse` 阶段已先抛 `EXPRESSION_INVALID`。
- `maxAstDepth` 与 `maxAstNodes` 硬上限分别为 16 与 128；`options` 中调大它们超过硬上限会在 `limitsOf` 阶段直接抛 `EXPRESSION_LIMIT`。
- 输入 JSON 的容器嵌套深度不受 `maxAstDepth` 限制：`maxAstDepth` 只管表达式 AST。输入嵌套受 `maxInputBytes`（≤32768）与字符串/标量规则约束，`validateInput` 用显式 LIFO 栈迭代遍历，不受 Python 递归深度限制。
- 求值 `run` 的递归深度受已校验 AST 深度限制，最多不超过 `maxAstDepth`（≤16）层。

### 运算步数计费口径（`standard-expression.ts:153-174`）

- 计数器 `operations` 初值为 0；`charge()` 先判断 `operations >= limits.max_operations`，满足则抛 `EXPRESSION_LIMIT`（失败的那次不自增、立即中止），否则 `operations += 1`。
- 每执行到一个 AST 节点，进入该节点的 `run` 时计费 **1 次**（`literal`/`get`/`not`/`and`/`or`/所有二元运算均一样）。
- `get` 的**每个路径段**在循环内额外各计费 **1 次**，且该段 `charge()` 先于 `record(value)` 与 `Object.hasOwn` 检查：因此预算耗尽会先于该段的缺失键 `EXPRESSION_INPUT` 或中途非对象 `EXPRESSION_INPUT` 抛出。
- 短路未访问的子树不计费。`validateInput` 遍历输入文档不计 `operations`（它由字节上限与标量规则约束）。

精确示例（输入均合法可取值时）：`literal` 需 1 步；`not(literal)` 需 2 步；`get` 一段路径需 `1 + 1 = 2` 步，三段路径需 `1 + 3 = 4` 步；`add(lit,lit)` 需 3 步；`add(get('a'), get('b','c'))` 需 `1 + 2 + 3 = 6` 步；`and(lit(false), <任意子树>)` 在 `maxOperations = 2` 时返回 `False`。

### 标量与数值规则

`scalar(value, limits, code)`（`standard-expression.ts:52-60`）：

- `None`（JS `null`）与严格 `bool` 原样接受（`bool` 永不当成 `int`/`number`）。
- 数值须满足 `validNumber`（复用 A02 `base.valid_number`）：有限、不是 `-0`（`Object.is(v, -0)` 为假），若 `Number.isInteger` 为真（含所有 `|x| >= 2^52` 以上的 binary64 数）则必须是安全整数（`|x| <= 2^53 - 1`）。非整数小数值（如 `1e-300`、`5e-324`）只要有限且非 `-0` 即合法；整值浮点如 `1e300`、`1e21` 因非安全整数拒绝。
- 字符串按 UTF-8 字节长度检查（孤立代理项经 WHATWG 替换为 U+FFFD 计 3 字节，与 Node `Buffer.byteLength` 一致），若超过 `limits.max_string_bytes` **恒抛 `EXPRESSION_LIMIT`**（即使调用方传入的 `code` 是 `EXPRESSION_INVALID` 或 `EXPRESSION_INPUT`）。
- 其他类型（对象、数组、未定义值等）抛传入的 `code`。
- `validateInput` 对对象键先执行 `scalar(key, ..., INPUT)` 再查 `forbidden(key)`（键长字节先超限会得 `EXPRESSION_LIMIT`），而 AST `get` 路径段先查类型/`forbidden` 再 `scalar(key)`（禁用键恒得 `EXPRESSION_INVALID`）——两处先后顺序差异严格按源码保留。
- `validateInput` 使用 LIFO 栈：数组子元素与对象值按 `Object.entries` 正序压栈、`pop()` 逆序弹出，因此多个输入位置同时有错时先报哪一个也与 TS 一致。

### 运算符全集与类型检查

语言只有源码列出的封闭运算符集合，共 17 种 `op`，额外键由 `exact` 拒绝（`Object.keys` 数必须恰为 2）：

- `literal`（唯一键 `value`）与 `get`（唯一键 `path`）：
  - `literal.value` 必须是 `scalar`（超字节字符串仍抛 `EXPRESSION_LIMIT`）；
  - `get.path` 必须是非空数组，长度 `> maxPathSegments` 抛 `EXPRESSION_LIMIT`（非空检查在段数检查之前），每段为字符串且非禁用键、字节数不超 `maxStringBytes`。
- `not`（唯一键 `arg`）：参数结果须为布尔，返回逻辑非。
- `and` / `or`（唯一键 `args`）：`args` 为数组且长度 **1..8**，逐项 `boolean()` 检查并短路。
- 二元运算（唯一键 `args`，长度恰为 2）：`eq`、`ne`、`lt`、`le`、`gt`、`ge`、`add`、`sub`、`mul`、`div`：
  - `eq`/`ne`：要求两侧 `typeof` 相同且 `(a === null)` 与 `(b === null)` 相同，否则抛 `EXPRESSION_EVALUATION`；通过后做严格相等（不做任何隐式转换，`True` 不等于 `1`）。两类型/空值相同时合法返回布尔（`eq(null, null)` 为 `True`、`ne(null, null)` 为 `False`）。
  - `lt`/`le`/`gt`/`ge`/`add`/`sub`/`mul`/`div`：两个操作数都必须是数值（字符串之间也不做字典序比较、布尔不转数值）。
  - `add`/`sub`/`mul`/`div` 的结果经过 `numericResult` → `validNumber` 复核；`div` 额外先判 `b == 0` 抛 `EXPRESSION_EVALUATION`。Python `float` 与 JS `number` 同为 IEEE-754 binary64，`+ - * /` 与比较结果逐位一致。

## 4. 宿主调用为零的保证

1. `get` 的数据来源只有本次 `JSON` 解析出的 `input_doc`：每一步要求 `type(value) is dict`（数组 `list` 也不是 record，因此 `get('x','0')` 在数组上抛 `EXPRESSION_INPUT`），且只用 `dict.__contains__` / `dict.__getitem__` 访问解析所得普通字典的自有键，从不使用 `getattr`、Python 属性查找或列表下标。最终值还要通过 `scalar` 才能返回。
2. AST 路径段与输入对象键都禁用 `__proto__`、`prototype`、`constructor`（分别抛 `EXPRESSION_INVALID` 与 `EXPRESSION_INPUT`）。其他名字（如 `toString`、`valueOf`、`__class__`、`__globals__`）在输入 JSON 没有同名自有键时一律 `EXPRESSION_INPUT`；只有当调用方输入的 JSON 文档本身就含同名自有键时才读取那份 JSON 数据（与 TS `Object.hasOwn` 语义完全一致）。
3. 不使用 `eval`/`exec`/`compile`/`__import__`/`open`，不导入 `subprocess`、`socket`、`os`、网络或进程库，不修改全局递归上限，运行时也不导入 `dh_oracle`。生产模块导入根仅限 `__future__`、`typing`、`collections`、`re` 与 `domain_harness.base`（测试中的静态 AST 审计逐文件强制检查）。
4. `limits_of` 用 `issubclass(type(options), dict)` 与 `dict` 基类 C 方法读取字典项，不做会回退读取实例 `__class__` 的 `isinstance` 判断，也不调用子类覆写的 `keys`/`items`/`__contains__`/`__getitem__`；非 `dict` 普通对象一律在触碰实例属性前拒绝。
5. 测试从四个层面验证：
   - 478 条 TS 参照（A01 114 + 本任务 364）逐例对照 `diff_observation == []`，且每条候选观察的 `events`/`effects`/`cost`/`clock`/`ids`/`authz` 均为空（并有篡改注入证明比较器能捕获任何伪造轨迹）；
   - 进程内 `__class__` 伪装对象、`__getattr__`/`__getattribute__`/映射覆写全埋雷对象在三种参数位置上均零钩子触发；
   - 静态 AST 扫描生产源码确认无动态代码执行内建与越界导入；
   - 独立子进程（`python -I -B`，环境设 `PYTHONDONTWRITEBYTECODE=1`）注册 `sys.addaudithook`（预热 Python 标准库 UTF-16 编解码器缓存后布防）：执行合法求值、深嵌套输入、路径注入键、命令执行样式字符串与全部四类拒绝路径时，全程零 `open`/`import`/`compile`/`exec`/`socket`/`subprocess`/`os.system` 等审计事件，金丝雀文件不存在，源码包内无新增字节码缓存。

## 5. 与 TS 的已解释差异（契约内的 Python 表达，非语义放宽）

1. **JS `number` ↔ Python `float`**：`JSON` 数字统一以 `float` 表示（与 A02 `base.parse_json` 相同），返回数值也带 `float` 类型（如整数结果 `5.0`）。在 TV 协议中 `float` 与整数值 `int` 都编码为 `num` 的 binary64 十六进制位串，与 TS 逐位相同。`options` 的限额值在运行时接受 `int` 或整值 `float`（因为线码 `num` 解码为 `float`，而 Python 调用方通常写整数 `int`），均要求 `is_safe_integer`，并排除 `bool` 与 `JsBigInt`（对应 JS `typeof value !== 'number'`）。
2. **`undefined` ↔ `UNDEFINED` 哨兵**：`options` 省略或传 `base.UNDEFINED`（以及经 `dh_oracle.decode` 还原出的 oracle `UNDEFINED` 单例）时触发默认 `{}`（由 `base._sentinel.is_undefined` 只读识别单例，不触发实例属性钩子）。JS `null` 对应显式 `None`，不触发默认值。
3. **普通 JS 对象与属性描述符 ↔ Python `dict`**：
   - Python `dict`（含 `FrozenDict` 等普通映射副本）代表原型为 `Object.prototype` 或 `null` 的普通对象：JS 非枚举自有数据属性在 `Object.getOwnPropertyDescriptor` 下与普通字典项行为一致（`limitsOf` 从不调用 `Object.keys` 枚举 `options` 键），因此 Python 字典项完整保留了 `limitsOf` 所关心的全部信息。字典中非字符串的额外键不会匹配六个字符串限额键，等价于 JS 被忽略的非限额键/Symbol 键。
   - `limitsOf` 的六个键按源码字面量顺序 `maxAstNodes`、`maxAstDepth`、`maxInputBytes`、`maxOperations`、`maxPathSegments`、`maxStringBytes` 依次读取，先出错者先抛（对应第一个非数据描述符抛 `INPUT` 还是非法数值抛 `LIMIT` 的顺序）。
   - 产品代码零夹具知识：`limits_of` 只剩三条规则（哨兵默认、映射读键、其它一律拒绝），不含任何按测试夹具名字识别的接受路径。JS 普通对象上的访问器属性在"普通对象 = 映射"约定下没有原生对应物（映射的值只能是数据），因此 TS"限额键是访问器 → `EXPRESSION_INPUT`"在 Python 侧的对应是"传了非映射对象 → `EXPRESSION_INPUT`"，两者都在调用任何 getter 之前拒绝；而 `limitsOf` 只读六个限额键（`standard-expression.ts:36-38`），其余键上是数据还是访问器不可观察。测试参照中的两个 getter 替身只在测试边界（`python/tests/expression/helpers.py`）做一次性映射：访问器在非限额键上的替身映射为空映射 `{}`（对候选而言与不带限额键的普通对象逐条等价，走默认限额并成功），访问器在限额键上的替身原样作为非映射对象传入（抛 `EXPRESSION_INPUT`，且测试侧用记录型 property 证明其 getter 从未触发）。该映射不改变任何可观察结果。
   - 其他非 `dict` 对象（数组 `list`、函数、协程、代理替身、`Map`/`Set`/`Date`、任意类实例、装箱数值等）均对应 TS 非普通原型或 `isProxy` 为真的对象，抛 `EXPRESSION_INPUT`。
4. **字符串内部表示**：JS 字符串是 UTF-16 码元序列，Python `str` 是码点序列。本实现把合法代理对规范为单个码点、孤立代理项原样保留（映射在 UTF-16 码元序列上双射：JS `===` 等价于规范化后 Python `str` 相等）；长度与字节检查不直接用 Python `len`，而用 `base.utf16_length`（UTF-16 码元数）与 `base.utf8_byte_length`（孤立代理项替换为 U+FFFD 后的 UTF-8 字节数），因此长度上限、字符串字节上限、`eq`/`ne` 结果以及 TV `str` 负载全部与 TS 一致。
5. **异常子类与栈安全实现**：Python 用 `ExpressionError(TypeError)` 子类承载错误（`name` 仍编码为 `"TypeError"`、`message` 与 `fields` 完全一致），便于 Python 调用方 `except ExpressionError`；Python 迭代式 JSON 解析器替代递归 `JSON.parse` 扫描，使 32,768 字节内的深嵌套输入在不改进程递归上限的前提下与 V8 原生 `JSON.parse` + 迭代 `validateInput` 行为一致。

## 6. 测试与验证入口

测试目录是 Python 包（含 `__init__.py`），模块间辅助导入全部使用相对导入（`from .helpers import ...`），不依赖上级目录共享辅助模块；路径常量与四步驱动器在 `python/tests/expression/helpers.py` 自有实现。

测试树已随 PR #1985 的测试布局包化改造收敛，`python/` **整树一次收集**即可，无需分开运行。在工位根目录执行（`PY` 为带 pytest 的 Python 3.13 解释器）：

```bash
"$PY" -B -m pytest -q -p no:cacheprovider python
```

整树项数随版本分支每次集成变化（exit 0、0 警告），以命令的实际输出为准，不在本 README 固定；其中 `python/validation/oracle/` 恒为 **238** 项（`python/tests/base/` 的 wheel 测试要求 `uv` 在 PATH 上且解释器装有 `build`、`hatchling`）。

需要额外禁止字节码写入时可在解释器层加 `-B` 或在环境变量中设 `PYTHONDONTWRITEBYTECODE=1`（`python/tests/conftest.py` 本身也会设置 `sys.dont_write_bytecode = True`）。

- `python/tests/expression/` 覆盖：
  - A01 已录 114 条 `expression` 参照（含 18 条特殊非线码输入、35 条内嵌手工期望核验）；
  - 本任务在 Node 22 下独立录制 a/b 两次、逐字节相同的 364 条边界参照（`reference/ts-record-a.jsonl` 与 `ts-record-b.jsonl`，内嵌手工期望 304 条均与源码推导一致；两个独立进程各录 a/b 与提交版逐字节相同，单 label 录制写出的 manifest 为单边结构，须按 `python/validation/oracle/README.md` §4.2 流程以 `dh_oracle.manifest` 重算合并后 `manifest.json` 才与提交版逐字节相同，并经 `verify_manifest` 验证），并提交 `ts/scenarios.mjs`、`ts/record.mjs`、`ts/doubles.json`、`manual/expectations.json` 与 `-text` 保护的 `.gitattributes`；
  - 从 TS 测试与源码直接推导的正例/边界/拒绝/异常分类测试、精确运算步数与深度边界测试；
  - `API.tsv` + `inventory.json` 表面核对与类型注解测试；
  - 宿主调用为零与审计钩子子进程测试；
  - `typing.assert_type` 类型样例与运行期类型负例。
  全部用例无跳过或预期失败标记，运行无警告（并以 `recwarn` 断言零警告）。
- 回归基线数量：`python/validation/oracle/` 恒为 238 项（已并入整树一次收集，见上）。
