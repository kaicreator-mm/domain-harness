# `domain_harness.files`（B02 结构化文件标准，Issue #1959）

本包移植 `packages/domain-harness/src/standard-files.ts`（TS 基线 `7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`），提供纯字符串的结构化文件解析与序列化能力（**不读写文件**，赋予 Standard 处理业务数据的能力而非 SDK 文件读写权限）。

## 1. 公开导出（与 `API.tsv` 中 B02 全部 8 项声明一一对应）

| TS 名 | Python 名 | kind | TS 来源 | Python 形态 |
|---|---|---|---|---|
| `JsonReader` | `JsonReader` | class | `standard-files.ts:148` | 类，公开无参构造；实例方法 `read(source: str)`、`write(value: StandardJsonValue)` |
| `YamlReader` | `YamlReader` | class | `standard-files.ts:156` | 类，公开无参构造；实例方法 `read(source: str)`、`write(value: StandardJsonValue)` |
| `readJson` | `read_json` | function | `standard-files.ts:127` | 函数 `(source: str) -> StandardFileOutcome[StandardJsonValue]` |
| `readYaml` | `read_yaml` | function | `standard-files.ts:132` | 函数 `(source: str) -> StandardFileOutcome[StandardJsonValue]` |
| `writeJson` | `write_json` | function | `standard-files.ts:137` | 函数 `(value: StandardJsonValue) -> StandardFileOutcome[str]` |
| `writeYaml` | `write_yaml` | function | `standard-files.ts:142` | 函数 `(value: StandardJsonValue) -> StandardFileOutcome[str]` |
| `StandardJsonValue` | `StandardJsonValue` | type | `standard-files.ts:7` | PEP 695 递归类型别名：`None \| bool \| int \| float \| str \| list[...] \| dict[str, ...]` |
| `StandardFileOutcome` | `StandardFileOutcome` | type | `standard-files.ts:16` | PEP 695 泛型类型别名：`TypedDict` 三态联合 `_SucceededOutcome[T] \| _UnknownOutcome \| _FailedOutcome` |

- 根包 `domain_harness/__init__.py` **不预导出** B02 名字（与 A02 一致，根包公共导出由 G01 汇合）；`python/pyproject.toml` 保持未改（wheel 目标 `src/domain_harness` 自动包含 `files/` 子包，`domain_harness/py.typed` 随包分发）。
- 三个 TypedDict 判别分支（内部类 `_SucceededOutcome`/`_UnknownOutcome`/`_FailedOutcome`）的**字段名原样保留**：`kind`（`Literal['SUCCEEDED'|'UNKNOWN'|'FAILED']`）、`value`、`unknownReason: {code: str, message: str}`、`failure: {code: str, message: str}`。运行时为普通 `dict`。
- 独立文件结果通道：文件三态 `SUCCEEDED` / `UNKNOWN` / `FAILED` **绝不包装或改写**为工作流六态 `COMPLETE/REJECT/ASK/WAIT/UNKNOWN/FAILED`。

## 2. 结果分类精确口径（`standard-files.ts:79-121`）

| `kind` | 字段 | `code` | `message` | 触发条件（严格以 TS 源码为准） |
|---|---|---|---|---|
| `SUCCEEDED` | `{kind, value}` | — | — | 读取：`snapshot` 成功的标准 JSON 值（含有效 `null`、空列表、空对象）；写出：序列化文本字符串（JSON 以 `"\n"` 结尾，YAML 自带结尾换行） |
| `UNKNOWN` | `{kind, unknownReason}` | `DH_STD_FILE_INPUT` | `Invalid file input` | **仅两种情形**：`read_*` 的 `source` 不是字符串（含 `None`、`bytes`、`bytearray`、数值、列表、字典、`UNDEFINED` 哨兵等）；`write_*` 的顶层 `value` 为 `undefined`（`base.UNDEFINED` 或 oracle `UNDEFINED` 单例） |
| `FAILED` | `{kind, failure}` | `DH_STD_FILE_SIZE` | `File size or complexity limit reached` | 源文本 UTF-8 字节数 `> 1,048,576`（在解析前判 SIZE，即使文本本身不是合法 JSON）；任何 `snapshot` `LimitExceeded`（字节预算、节点数、深度）；序列化结果 UTF-8 字节数 `> 1,048,576` |
| `FAILED` | `{kind, failure}` | `DH_STD_FILE_INVALID` | `Invalid or unsafe file value` | 其余一切错误：`JSON.parse` 语法错误/非有限数结果、YAML `document.errors` 或 `document.warnings` 非空、`toJS` 别名/键错误、`Not a JsonValue`（嵌套 `undefined`、非有限数、`bigint`、函数等）、`Not a plain object`、`Reserved property`（`__proto__`/`constructor`/`prototype`）、`Sparse array`、`Noncanonical array`、环引用等 |

**关键区分**：
- `None` 是合法 JSON `null`（`write_json(None) == SUCCEEDED "null\n"`），只有 `undefined` 哨兵才是 `UNKNOWN`。
- 嵌套在数组/对象里的 `undefined` 不是顶层 `value === undefined`，进入 `snapshot` 后按 `Not a JsonValue` 判 `FAILED / DH_STD_FILE_INVALID`（不是 `UNKNOWN`）。
- 有效空值不是失败：空 YAML（`""`、纯空白、纯注释）解析结果为 `SUCCEEDED` `None`（与 TS `parseDocument` 空文档 `contents` 一致）；空字符串 JSON `""` 是语法错误 `FAILED INVALID`。
- 超限（字节/深度/复杂度/输出字节）一律是 `FAILED / DH_STD_FILE_SIZE`，**不是 `UNKNOWN`**。

## 3. 实现架构与模块划分

全部运行时代码位于 `python/src/domain_harness/files/`，纯 Python 原生实现（`json`、`re`、`math` 等标准库 + `yaml` PyYAML），**没有子进程、没有 Node 调用、不 import `dh_oracle`**。

- `_types.py`：`StandardJsonValue`、`StandardFileOutcome` 类型定义。使用 Python 3.12+ PEP 695 `type` 语句（`pyproject.toml` `requires-python = ">=3.12"`）：`StandardJsonValue` 支持无字符串引号的惰性递归自引用，`get_type_hints` 与泛型订阅结果完全一致；`StandardFileOutcome[T]` 由三个 `TypedDict` 分支组成联合。
- `_snapshot.py`：逐行移植 `standard-files.ts:34-77` `snapshot`：
  - 每次进入先 `nodes += 1`（累计计数，退出不递减），`nodes > 32_768` 或 `depth > 64` 抛 `LimitExceeded`；
  - `charge(bytes)` 统一 `budget.bytes += bytes + 16` 后判 `> LIMIT(1_048_576)`；null/bool 记 5，有限数记 32，字符串记 UTF-8 字节数（孤立代理项按 U+FFFD 计 3 字节，与 `Buffer.byteLength` 一致）；
  - 容器先对自有可枚举键做局部 `preview` 计费（键字节 + 16、`count > MAX_NODES - budget.nodes`、`preview > LIMIT`），再检查 `entries.length`、稀疏数组，最后按 JS 属性迭代序逐键正式 `charge` 并递归；
  - `seen` 只记录当前递归路径上的对象（对应 TS `WeakSet` + `finally seen.delete`），因此**环引用拒绝、非环共享 DAG 允许**且每次深拷贝为新容器；`finally` 清理 `seen`；
  - 用 `issubclass(type(v), ...)`（A02 `is_type_instance`）而非 `isinstance` 做类型判定，并用 `dict.keys`/`dict.__getitem__`/`list.__len__`/`list.__getitem__` 基类描述符读取容器，**不触发恶意 `__class__` / `__getattribute__` / 子类覆写钩子**。
- `_json_io.py`：
  - `read_json` 走**原生 `JSON.parse` 口径**（不是 A02 `base.parse_json` 的受限口径）：用标准库 `json.loads` 并设置 `strict=True`、`parse_int=float`、`parse_float=float`（binary64 舍入与 V8 一致，`-0` 保持负零，避免 Python 任意精度 int 与 4300 位整数限制差异）、`parse_constant` 显式拒绝 `NaN`/`Infinity`/`-Infinity` 字面量。Python 默认空白正则正好是 `[ \t\n\r]` 四字符，与 `JSON.parse` 一致；重复键后值覆盖前值且保持首次插入位置（与 V8 一致）。
  - 当嵌套极深（如 20,000 层合法 JSON，V8 `JSON.parse` 本身采用非递归容器解析可成功）触发 C 扫描器 `RecursionError` 时，回退到本模块的**非递归严格 JSON 状态机解析器**（显式栈，完整 ECMA-404 文法校验），随后由 `snapshot` 以 `depth > 64` 判 `DH_STD_FILE_SIZE`；超深但语法不合法（如 5,000 个未闭合 `[`）仍判 `INVALID`。
  - `write_json` 自研 `json_stringify_safe`（不用 `json.dumps(indent=2)`）：数字用 `js_number_to_string`（最短往返、指数阈值 `1e-6`/`1e21`、`-0` 写 `0`、整数浮点不带 `.0`），字符串用 `json_quote`（ES2019 well-formed `JSON.stringify`，非 ASCII 不转义、孤立代理项转义 `\udxxx`），键序用 `js_object_keys`（规范数组索引 `0..2^32-2` 升序在前、其余插入序），2 空格缩进 + 结尾 `"\n"`。
- `_yaml_load.py`、`_yaml_block.py`：受限 YAML core 1.2 读取（详见 §4）。
- `_yaml_emit.py`：自研 YAML 发射器（详见 §5）。
- `_core.py`：4 个公开函数与 `JsonReader`/`YamlReader` 薄包装（`read`/`write` 直接委托对应函数，无状态、可跨资源复用）。

### 对 A02 `base` 的只读复用

复用 A02 已集成原语（**未修改 `base/` 任何文件**）：公开导出的 `UNDEFINED`、`utf8_byte_length`，以及 A02 内部子模块中的 `is_undefined`/`is_hole`（`_sentinel.py`）、`is_js_number`/`js_number_to_string`（`_numbers.py`）、`json_quote`（`_utf.py`）、`js_object_keys`（`_json.py`）、`is_type_instance`（`_pytypes.py`）。
说明：任务书 §9 指定可直接复用 `js_object_keys`、`js_number_to_string`、`json_quote`；这三个函数位于 A02 的 `_json`/`_numbers`/`_utf` 子模块（未列入 `base/__init__.py` 的 `__all__`），故从对应子模块只读导入，避免重复实现已校准逻辑；如 G01 后续将它们提升到 `base` 顶层导出，仅需调整导入路径。

## 4. YAML 读取：PyYAML 受限加载器与 core 1.2 对齐细节

TS 使用 npm `yaml@2.9.1` 的：
```ts
parseDocument(source, { schema: 'core', strict: true, uniqueKeys: true, version: '1.2', logLevel: 'silent', intAsBigInt: false })
// document.errors.length || document.warnings.length -> 'Unsafe YAML'
document.toJS({ maxAliasCount: 32 })
```
依据 L2 §1「YAML 候选为 PyYAML 的受限加载器」及任务书 §9 指定 **PyYAML 6.0.5**，实现采用 `_RestrictedCoreLoader`（**`yaml.SafeLoader` 的子类**，MRO 前置自定义 `_CoreScanner` 与 `_CoreParser`）：

1. **只消费解析器事件，不执行任何标签构造器**：事件流由 PyYAML 自身的 `Reader`/`Scanner`/`Parser` 产出纯数据事件（字符串、偏移、样式、锚点/标签文本）。类上同时设置 `yaml_constructors = {}`、`yaml_multi_constructors = {}`、core 1.2 `yaml_implicit_resolvers`，且从不调用 `get_data()` / `SafeConstructor` 方法。因此 `!!python/object/apply:...`、`!!js/function ...` 等标签**绝不可能触发任意 Python 对象构造或函数调用副作用**（有 `tmp_path` 标记文件不存在的专项测试证明）。
2. **为什么不直接用 PyYAML `yaml.load` / `SafeLoader.get_data()`**：PyYAML 默认加载器是 YAML 1.1（`yes/no/on/off` 布尔、`012` 八进制、六十进制、时间戳、`<<` 合并扁平化）；其 `Composer` 拒绝同名重复锚点、`SafeConstructor` 要求键可哈希且缓存共享对象，与 npm `yaml` 的 `toJS` 键字符串化和别名展开计数不一致。基于 `SafeLoader` 子类的事件流自建受限组合既符合 L2 的 PyYAML 受限加载器约束，又能精确对齐 TS。
3. **core 1.2 标量解析**（按 `yaml/dist/schema/core` 正则与 `schema.js` 顺序）：
   - null：`~`/`null`/`Null`/`NULL`/空（正则 `^(?:~|[Nn]ull|NULL)?$`）；
   - bool：仅 `true/True/TRUE/false/False/FALSE`（`yes/no/on/off` 为普通字符串）；
   - int：十进制 `^[-+]?[0-9]+$`（`012` 是十进制 12，非八进制）、`^0o[0-7]+$`、`^0x[0-9a-fA-F]+$`（无 `0b`、无下划线、无正负号八/十六进制、无六十进制）；数字经 JS `parseInt` 语义转 binary64（含 `-0` 负零保留、超大值转 `Infinity` 后被 `snapshot` 拒绝）；
   - float：`floatNaN`（`.inf` 各大小写与符号、`.nan` 无符号前缀）-> 非有限数被 `snapshot` 判 `INVALID`；`floatExp`（`^[-+]?(?:\.[0-9]+|[0-9]+(?:\.[0-9]*)?)[eE][-+]?[0-9]+$`，允许 `1e3`）与 `float`（含 `1.`、`.5`）经 `parseFloat` 转 binary64；
   - 显式标签按 `findScalarTagByName`：`!!str` 无 test 直接字符串；`!!int` 按 `intOct`/`int`/`intHex` test 顺序匹配（`!!int "12"` 引号内也转数值 12；`!!int "abc"` 无匹配走 warning -> `INVALID`）；`!!float 1` 因不匹配三个 float test 而产生 `TAG_RESOLVE_FAILED` warning -> `INVALID`；`!` 非特定标签按字符串；`! 123` 是字符串 `'123'`，而 `!123` 是未解析本地标签 `!123` 产生 warning -> `INVALID`；`%TAG` handle、`decodeURIComponent` 严格 UTF-8 解码按 `Directives.tagName` 实现。
4. **标签指令与 `Directives` 规则**：`%YAML` 仅接受 `'1.1'`/`'1.2'`（其余版本产生 error/warning -> `INVALID`）；`%TAG` 必须恰好两部分、重复 handle 后值覆盖（不报错）；未知 `%FOO` 产生 `BAD_DIRECTIVE` warning -> `INVALID`；有指令而无 `---` 起始符 -> `INVALID`；`%YAML 1.1` 下 `resolveKnownTags` 为 `false`（见 §8 TS 疑点）。
5. **块标量与普通标量对齐**（`_CoreScanner` 与 `_yaml_block.py`）：`scan_plain` 按 npm `parsePlainScalar` 边界规则（`:` 仅在空白/流指示符前截断、`\t` 保留在单行 plain 内、`\u0085\u2028\u2029` 不当换行、文档标记与缩进 `continueScalar` 规则）+ `unfoldLines` 折叠；`scan_block_scalar` 按 npm lexer 块标量跨度与 `resolveBlockScalar` 计算 chomp（`-`/默认 clip/`+`）、缩进指示、折叠与更缩进行规则（支持根块标量内容 0 列缩进等 PyYAML 默认不支持的 npm 行为）。
6. **`uniqueKeys` 与 `toJS` 键语义**：
   - `mapIncludes` 按节点身份或标量 JS 值 `===` 比较（`NaN !== NaN` 故两个 `.nan` 键不冲突；`-0 === 0` 冲突；`"a"` 与 `a` 值同为 `'a'` 冲突；`1`（数值）与 `"1"`（字符串）不冲突；两个内容相同但独立的 flow map/seq 节点按节点身份不相等，不触发 `DUPLICATE_KEY`）；
   - `addPairToJSMap.stringifyKey`（`addPairToJSMap.js:39-63`）：`null` 键变 `''`（空字符串），布尔键 `String(true)` -> `'true'`，数值键按 JS `String(number)`（`-0` -> `'0'`）；集合键以 `strCtx.inFlow = true`（`addPairToJSMap.js:50`）调用 `key.toString`（`YAMLMap.js:278-294` / `YAMLSeq.js:377-387` -> `stringifyCollection.js:63-145`：花/方括号内侧各一个空格 `fcPadding`（`:64,142`）、项间 `', '`、空集合 `{}`/`[]`、串长超 `lineWidth: 80` 时按 `'\n' + indentStep + indent` 换行（`:131-139`），如 `[1, 2]` 键 -> `'[ 1, 2 ]'`、`{a:1}` 键 -> `'{ a:1 }'`）；
   - **集合内无值对的键串**：流集合项既无值 token 也无 `:` 值指示符时，npm 组合层产生 `Pair(keyNode, null)`（`resolve-flow-collection.js:144-148` 的 `valueNode = null` 与 `:159`；块映射对应 `resolveBlockMap.js:105`），`stringifyPair.js:195-200` 在流上下文对其提前返回键串本身（键串为空返回 `'?'`、显式键返回 `'? ' + 键串`），**不输出 `': '`**——故 `[{a:1}: 2]` 的键是 `'{ a:1 }'`（`a:1` 为单个 plain 标量、其所在映射的值为 null）、`[{a}: 2]` 的键是 `'{ a }'`、`[{a, b: 2}: 3]` 的键是 `'{ a, b: 2 }'`；而 `:` 后无值的 `{a:}` 属第二分支（`composeEmptyNode` 产出空标量节点，非 null）仍输出 `'a:'`。本实现以解析事件子类标记该形态（`_ValuelessScalarEvent`），键字符串化时提前返回；
   - **集合内标量的键串格式**：隐式标量命中 core schema `test` 时 `compose-scalar.js:250-251` 把 `tag.format` 写进 `scalar.format`，`stringify.js:50-68` `getTagObject` 按 `format` 优先选 tag——故 `intOct`/`intHex` 输出 `'0o'/'0x' + toString(radix)` 小写（`[0x1F]` 键 -> `'[ 0x1f ]'`）、`floatExp` 输出 `toExponential()`（`[1e3]` 键 -> `'[ 1e+3 ]'`）；`float.resolve`（`float.js:35-41`）的 `minFractionDigits` 使 `1.0`/`1.50`/`-0.0` 键保留小数位；`null`/`bool` 命中各自 `test` 时保留 `source` 原文（`'~'`、`'True'`）；显式 `!!str`/`!!int`/`!!float` 经 `stringifyProps`（`stringify.js:89-92`）输出标签前缀；
   - 映射后同字符串键后值覆盖前值（保持首次插入位置）；`__proto__` 等键在生成普通 `dict` 后由 `snapshot` `DISALLOWED` 拒绝为 `INVALID`（无原型污染风险）。
   - `<<` 在 core schema 不是 merge 标签，作为普通字符串键保留（如 `'<<': {...}`），符合「不做 `<<` 合并」要求。
7. **别名解析与 `maxAliasCount: 32`**：按文档先序最近的前置同名锚点解析（支持同名锚点重定义取最近前置者；别名出现在锚点之前判未定义别名 INVALID；环经 `toJS` 对象图引用与 `snapshot` `seen` 检测判 `INVALID`）。计数严格移植 `Alias.js`：`data` 初始 `{aliasCount: 0, count: 1}`，每次引用 `count += 1`，`aliasCount` 惰性取 `getAliasCount`（集合取子项最大值），判 `count * aliasCount > 32`。对简单锚点实际允许 **31** 个引用，第 **32** 个引用触发超限（见 §8 说明）。
8. **深 YAML 的栈保护**：解析与 AST 构建/校验均为迭代实现；`toJS` 递归局部临时提升 `sys.setrecursionlimit`（退出恢复），超深输入（如 20,000 层）触发 `RecursionError` 被归为 `INVALID`（对应 V8 栈溢出在 `document.errors` / `toJS` 阶段的非 `LimitExceeded` 错误）。
9. **行首 tab 的 `TAB_AS_INDENT` 口径（round 4 对齐 `resolve-props.js` 全规则）**：npm `yaml` 的行首 tab 判定在组合层 `compose/resolve-props.js`——`space` token 含 `\t` 时 `:33-41` 记录 `tab`，随后 `:26-31` 在 `atNewline` 且 tokens 内后随非注释/换行 token 时立即报错，循环结束后 `:129-133` 在 `atNewline && tab.indent <= parentIndent` 或 `next?.type` 为 `block-map`/`block-seq` 时报错；**唯一豁免**是 `:37-38` 的 `indicator === 'doc-start' && next?.type === 'flow-collection'`（唯一调用点 `compose-doc.js:18-25`，`parentIndent = 0`、`next` 为文档值 token）——文档根行首 tab 直接接流集合时 tab 根本不记录，任何 `TAB_AS_INDENT` 都不触发（流上下文内则因 `flow` 参数为真值同样永不记录，`:36-37` 注释 'only the parser handles indent'）。本实现对应两处：`_CoreScanner.scan_to_next_token` 在第 0 列、无打开的块集合（`indent == -1`，对应文档根）、行内无块映射冒号时，把「后随 `[`/`{`（round 5 起亦可为按 `lexer.js:635-663` token 顺序判定的 anchor/tag props + 流集合，含跨行形态）的行首空白串」按前导空白消费（与 `lexer.js:701-713` `pushSpaces(true)` 的合并语义一致）；`_validate_tab_indent` 对 `role == 'doc'` 且节点为 flow 集合的情形豁免 `tcol <= parentIndent` 分支，并按 `:26-31` 对块序列项 `-` 同行 tab 空白串紧邻 props 的形态补 in-loop 拒绝。其余 tab 规则（块映射/块序列/标量 next、换行后 `tab.indent <= parentIndent`、同行 props）**只拒绝、不放宽**。
10. **指令行的空白口径（round 7 对齐 `lexer.js:253-271` × `directives.js:63`，HYG3a-C）**：npm `yaml` 对指令行的处理是「整行切片」——JS lexer 以 `getLine()`（`lexer.js:200-211`，只按 `\n` 分行、紧邻 `\n` 的 `\r` 从行尾去掉）取行，指令 token 的 source 从 `%` 到 dirEnd：`# ` 须前邻 `' '/'\t'` 才截断（`:257-263`）、行尾 `' '/'\t'` 裁出 token（`:265-270` 的逐行移植；该剥离在公开表面被 `_ecma_trim` 覆盖、变异不可观察——Controller 裁定登记为冗余防御保留，RV-HYG3a-3），其余字符（U+FEFF、Zs 类、U+0085、U+2028/U+2029）原样留在 source；随后 `Directives.add`（`directives.js:63`）以 **ECMAScript** `line.trim().split(/[ \t]+/)` 拆名字与值——trim 集合为 White_Space ∪ LineTerminator（ES2024 §27.1.24，含 U+FEFF/U+2028/U+2029/Zs 类，**不含 U+0085**），split 只认 `' '/'\t'`。原 Python 实现 `raw.strip()`（PyYAML 集合：含 U+0085、不含 U+FEFF）叠加 PyYAML 原生 `scan_directive` 的名字/值子扫描边界（post-name 与 post-prefix 只认 `'\0 \r\n\x85\u2028\u2029'`，无 `\t`）在四类形态上与 TS 分歧（探针矩阵 111 例两端实测）：`%YAML\t1.2`、`%TAG !e! …:\u00A0`、`%YAML 1.2\uFEFF`（TS SUCCEEDED / 原 Python FAILED）与 `%YAML 1.2\u0085`（TS FAILED / 原 Python SUCCEEDED——Python 把 U+0085 当行断且 `strip()` 会裁掉）。注意原 `:586` 的 `strip()` 对 PyYAML token（起于 `%`、止于名字/数字字符）恒为 no-op，真实分歧在扫描器边界；修复为 `_CoreScanner.scan_directive` 按 JS lexer 整行切片产出 token（value 携带 source）+ `process_directives` 用模块私有 `_ECMA_TRIM_CHARS`/`_ecma_trim`（集合须显式给出，先例 `decision/_js.py`、`session/_composition.py`）。参照负例 round 7 的 14 条（tab 作分隔、FEFF/Zs/LS/PS 值末尾、U+0085 不裁、`#` 截断规则、指令后无 `---` 的 `MISSING_CHAR`（`composer.js:214-216`）、tag 引用对照）与边界测试 `test_yaml_directive_line_whitespace_matches_ecmascript_trim`；变异自证（全入口实测）：(a) `_ecma_trim` 改回 `str.strip()` → **5 failed / 2006 passed**（4 条参照两两反向：`r7-directive-feff-after-value-yaml-ok`、`r7-directive-nel-after-value-yaml-fail`、`r7-directive-feff-comment-yaml-ok`、`r7-directive-nel-comment-yaml-fail`，另捕获边界测试 `test_yaml_directive_line_whitespace_matches_ecmascript_trim`）；(b) 删除 `scan_directive` 覆盖回退 PyYAML 原生子扫描（保留位置门禁）→ **21 failed / 1990 passed**：19 条参照（`yaml11-directive`、`yaml12-directive`、`dup-yaml-directive`、`tag-handle-to-yaml-core`/`-int`、`tag-handle-dup`/`-used`、`r4-tab-doc-root-directive-docstart`、`r5-tabprops-directive-docstart`、round 7 全部 9 条、`r8-cons-stream-start-multidoc`——token.value 不再携带 JS 切片 source，`process_directives` 无法解析）另捕获 2 条值域边界测试（RV-HYG3a-1 全量计数修正）。
11. **指令行位置：只在流首与显式 `...` 之后（round 8，HYG3a 第二轮 #1）**：TS lexer 只在 'stream' 态把行首 `%` 切成 directive token（`lexer.js:245-278` parseStream；`parseLineStart :286-309` 无 `%` 分支，其 `...` 分支 `:292-307` 回到 'stream' 态；`---` 不重开）；隐式文档内或 `---` 之后的行首 `%` 走 parseDocument 的 plain scalar 路径，compose 期被 `resolve-flow-scalar.js:43-68` plainValue 拒绝（`:54` case '%'、`:68` onError `BAD_SCALAR_START` "Plain value cannot start with directive indicator character %"），经 `standard-files.ts:101` errors 非空收敛为 FAILED。Python 原缺陷：PyYAML `check_directive`（scanner.py:683-688）对任意列 0 `%` 返回 True，而 `_build_ast` 对第二个 DocumentStartEvent 直接 break（:1002-1003，只取首个文档）——内容后的 `%YAML/%TAG` 行被当作下一文档指令放行（15 例 directive-after-content 矩阵 5 例分歧；含 `%FOO`：TS 侧该行根本没进 Directives.add）。修复为 `_CoreScanner.check_directive` 位置门禁（类属性 `_directive_position_ok` 流首为 True，`fetch_more_tokens` 按 token 类型维护：DocumentEndToken 重开、DirectiveToken/StreamEndToken 保持、其余关闭）——门禁关闭时 `%` 落入 `check_plain` 的保留字符拒绝（"found character '%' that cannot start any token"），与 TS 同为失败；显式 `...` 之后的内容因单文档语义（`_build_ast` 于首个 explicit DocumentEndEvent break）两端都不再观察。参照负例 round 8 的 14 条（5 条修复侧、5 条防修过头对照、4 条失败侧对照）与边界测试 `test_yaml_directive_line_only_before_content_or_after_doc_end`；变异自证（全入口实测）：撤掉门禁 → **7 failed**（5 条 dac 参照 + `r8-edge-docstart-resets` + 边界测试）；把指令一律拒绝（含显式 `...` 后的合法指令）→ **21 failed**（19 条参照 + 2 条边界测试）；把块标量/注释里的 `%` 行当指令 → **3 failed**（`r8-cons-block-scalar`、`r8-cons-comment` + 边界测试）。

## 5. YAML 写出：自研发射器（不用 `PyYAML.dump`）

TS `standard-files.ts:115` 使用 `stringify(safe, { schema: 'core', version: '1.2', aliasDuplicateObjects: false, lineWidth: 0 })`。
`_yaml_emit.py` 按 `yaml@2.9.1` `dist/stringify/*` 源码逐行复现其在 `snapshot` 纯 JSON 树子集上的字节输出：

- 集合：非空一律块风格（缩进 2 空格，`indentSeq: true`），空列表 `[]`、空字典 `{}`（内联 `key: []`）；`Object.keys` 键序用 `js_object_keys`。
- 标量：`null` 写 `null`；布尔写 `true`/`false`；数字用 `stringifyNumber`（`-0` 写 `-0`，其余用 `js_number_to_string` 对应 `JSON.stringify` 数字格式）。
- 字符串（`plainString` / `quotedString` / `singleQuotedString` / `doubleQuotedString` / `blockString`）：
  - plain 禁用首字符集、`?`/`-` 单字符或后接空白、含 `: `/`\n ` 等正则，以及 `actualString` 对 null/bool/int/float 全部非 str test 正则的防碰撞检查（`'1'`、`'true'`、`'0x1F'`、`'1e3'`、`'0o17'`、`'.inf'`、`'~'` 等全部自动加引号；`'<<'` 不在测试集中可 plain）；
  - 引号选择：`singleQuote: null` 下，含双引号但不含单引号用单引号，含单引号但不含双引号用双引号，两者都含或都不含用双引号；控制字符（除 `\t`/`\n` 外 C0/C1 特定区间）与孤立代理项强制双引号；
  - 双引号基于 `json_quote`（同 `JSON.stringify`），并将 `\u0000`→`\0`、`\u0007`→`\a`、`\u000b`→`\v`、`\u001b`→`\e`、`\u00xx`→`\xXX` 等映射复刻，换行转义在 `< 40` 或非键等条件下保留 `\n` 否则展开为多行块内换行（含 `\ ` 保护空格）；内部按 UTF-16 码元数组索引运算并在输出时重组代理对；
  - 多行字符串在非键且允许处优先块字面量 `|`，精确复刻 chomp（`-`/空/`+`）、前导空白与缩进指示（`1`/`2`）规则；含 `%`/`---`/`...` 行首的文档标记规则（根 plain 转块加缩进、根 map 键转引号等）均移植；
  - `lineWidth: 0` 关闭 `foldFlowLines`，不折行；输出最后带库自带的单个换行 `"\n"`。
- 键 stringified 长度（UTF-16 码元）`> 1024` 时按 `stringifyPair` 改显式键形式（`? ...` 与外层 `indent` 的 `:`），`explicitKey` 分支的空白规则亦已按源码逐行对齐（经参照覆盖 1,023/1,024/1,025 键长与 emoji 键边界）。

## 6. TS 参照录制与验证依据

### 6.1 录制产物与双录一致性

- 场景定义：`python/tests/files/ts/scenarios.mjs`（12 个 scenario 族，共 **1,883** 条 case；round 3 在 `scenarios` 末尾追加 1 个 36 条的 `files-read-yaml` 块，round 4 再追加 1 个 79 条的 `files-read-yaml` 块（文档根 tab+流集合 34 条、集合作键字符串化 45 条），round 5 再追加 1 个 44 条的 `files-read-yaml` 块（文档根 tab+props+流集合豁免及负例对照），round 6 再追加 1 个 27 条的 `files-read-yaml` 块（块序列项 `-` 与显式键 `?` 指示符的同行 tab 空白串 + 嵌套指示符/props 形态），round 7 再追加 1 个 14 条的 `files-read-yaml` 块（core 1.2 指令行的空白口径：`lexer.js:253-271` 整行切片 × `directives.js:63` ECMAScript trim，HYG3a-C），round 8 再追加 1 个 14 条的 `files-read-yaml` 块（指令行位置：只在流首与显式 `...` 之后合法，HYG3a 第二轮），既有 1,855 条 case 的位置、内容与手工期望完全未动）。
- 录制 CLI：`python/tests/files/ts/record.mjs`（薄 CLI，支持 `--out`、`--label`、`--sdk`、`--ts-sha`）：
  - 内部 `import { observe, buildRecord, toLine } from '../../../validation/oracle/ts/record.mjs'`。注：A01 的 `oracle/ts/record.mjs` 中 `loadInventory` 是未导出的模块私有函数，因此未导入它；按任务书 §5「`inventory.json` 不必重复提交」，本目录 `reference/` 不重复提交 `inventory.json`（表面核对直接只读使用 A01 已提交的 `python/validation/oracle/reference/inventory.json`）。
  - `api` 由固定构建 `packages/domain-harness/dist/index.js` 与内部模块 `standard-files.js` 合并组成；`ts_sha` 固定为 `7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`；`--sdk` 必填（或取环境变量 `DH_TS_SDK`，两者都缺时打印 usage 并非零退出；Windows 下自动归一化为盘符路径）。
  - `record.mjs` 不改动 `python/validation/oracle/` 只读文件。
- 两次独立 Node `v22.23.3` 进程录制（`--label a` 与 `--label b`）到 `python/tests/files/reference/`：
  - `ts-record-a.jsonl` 与 `ts-record-b.jsonl` **逐字节相同**（`manifest.json` `equal: true`）；
  - 条数：各 **1,883** 条，全部 `expected.kind == "return"`（TS 文件 API 自身捕获错误并返回三态 outcome）；
  - SHA-256（两份相同，且与 git 提交内 blob sha256 核对一致，证明未被 `core.autocrlf` 改写）：
    `4d1296cb8b2a049ab7c1964d7013ce6b8d0d1657806a37c9c73d271f9e956e46`；
  - 追加不覆盖核验：round 8 新 `ts-record-a.jsonl` 的前 1,869 条记录（即 round 7 整文件）的 SHA-256 等于 round 7 整文件 SHA-256 `274eafa6428e1a8860fdda72c84db519a0fa8fcfdda6740ecc773e12a4b40c6e`（逐字节一致、顺序不变，前 1,869 行比对验证）。round 8 的 14 条手工期望先于录制单独提交（commit `e5b6400c`），`check_directive` 位置门禁的实现与边界测试单独提交（commit `c3da5942`），随后用两个独立 Node `v22.23.3` 进程录制 a、b（本提交）；round 7 的归属同样分两个提交：场景与手工期望在 A `5518ffad`，`scan_directive`/`_ecma_trim` 的实现与边界测试在 `34adb806`（RV-HYG3a-2），录制在其后；
  - 追加不覆盖核验：round 6 新 `ts-record-a.jsonl` 的前 1,828 条记录（即上一轮整文件 7,996,516 字节）的 SHA-256 等于 round 5 整文件 SHA-256 `16d86c59ceaf4d52f8fc9518e2b8d75b807c4461ccbd980d6f660cf4df92dc4e`（逐字节一致、顺序不变，a/b 两份前缀均以 `head -c 7996516 | sha256sum` 验证）；round 5 新文件的前 1,784 行（7,929,076 字节）的 SHA-256 等于 round 4 整文件 SHA-256 `f0cea97b1064b3c389bde89955668af41caec9810c560bdf50e288e4d29e26ea`（逐字节一致、顺序不变，a/b 两份前缀均验证）；round 4 亦有同样性质的追加核验（其新 79 条的前缀等于 round 3 整文件 `aee523b710448341ad4e185bffafd8d497386ca5364504a82570cc46930047d7`）；round 3 亦有同样性质的追加核验（其新 36 条的前缀等于 round 2 整文件 `f01ddde2e825cf7f6b160ffee4b94cc489bc48a1a79eb0aaabb82aebd89f1c0f`）。round 6 的 27 条手工期望先于录制单独提交（commit `c1b90014`），随后用两个独立 Node `v22.23.3` 进程录制 a、b（commit `daa742d9`），最后才修实现；round 5 亦同（`464ef321` -> `48dc0f12` -> `c804c500`）；round 4 亦同（`408512a1` -> `7f5eb74e` -> `fe2b3a69`）。
  - `python/tests/files/.gitattributes` 写入 `reference/*.jsonl -text` 与 `reference/*.json -text`，确保任何检出（含 Windows `autocrlf=true`）保持 LF 精确字节。

### 6.2 场景族与覆盖统计

| scenario 族名 | 候选驱动方式 | 条数 |
|---|---|---:|
| `files-read-json` | `read_json(decode(input[0]))` | 138 |
| `files-read-yaml` | `read_yaml(decode(input[0]))`（含 round 3 追加 36 条、round 4 追加 79 条、round 5 追加 44 条、round 6 追加 27 条、round 7 追加 14 条与 round 8 追加 14 条） | 574 |
| `files-write-json` | `write_json(decode(input[0]))`（含 `undef`/`NaN`/`±Infinity`/`-0`/稀疏空洞/`__proto__` 自有键/`bytes`/`bigint`/`date`/`err` 等线码值） | 72 |
| `files-write-yaml` | `write_yaml(decode(input[0]))`（其中 `str-` 字符串样式用例 **232** 条，远超 ≥60 要求；直接族合计 899 条） | 899 |
| `files-special-write-json` | 非线码 `SPECIALS[name]` 等价构造后 `write_json` | 20 |
| `files-special-write-yaml` | 非线码 `SPECIALS[name]` 等价构造后 `write_yaml` | 20 |
| `files-generated-read-json` / `files-generated-read-yaml` | `materialize` 描述符构造深度/字节/预算边界输入后读取 | 28 / 19 |
| `files-generated-write-json` / `files-generated-write-yaml` | `materialize` 描述符构造深度/宽度/输出字节展开边界值后写出 | 18 / 16 |
| `files-roundtrip` | `write_*` 后 `read_*` 及 `read -> write -> read` 文本往返 | 56 |
| `files-readers` | `JsonReader`/`YamlReader` 实例 `read`/`write` 与双资源复用 | 23 |
| **合计** | | **1,883** |

结果分布（TS `expected`）：`SUCCEEDED` 1,395、`FAILED` 390、`UNKNOWN` 39、roundtrip 复合对象 56、reader 多结果数组 3；`FAILED` 中 `DH_STD_FILE_INVALID`（343）与 `DH_STD_FILE_SIZE`（47）均非空覆盖，`UNKNOWN` 覆盖 `DH_STD_FILE_INPUT`。

- **手工期望**：260 条记录在录制时内嵌了依据 `standard-files.ts` 与 npm `yaml@2.9.1` 具体行号推导的 `manual` 期望（`note` 引用源码行号），被 `digest` 覆盖；测试用 `dh_oracle.diff_manual` 逐条验证与 TS 观察零不符（260/260 通过，`manifest.json` 记录 `manual_total: 260`、`manual_mismatch: []`）。其中 36 条为 round 3 新增、79 条为 round 4 新增、44 条为 round 5 新增、27 条为 round 6 新增、14 条为 round 7 新增（core 1.2 指令行的空白口径：tab 作 name/value 分隔、U+FEFF/Zs/LS/PS 被 ECMAScript trim 裁掉、U+0085 不裁故 version 非法、`#` 须前邻 ' '/'\t' 才截断注释、指令后无 `---` 即流尾 `MISSING_CHAR`——含成功侧与失败侧及 tag 引用对照）、14 条为 round 8 新增（指令行位置：只在流首与显式 `...` 之后合法——5 条修复侧（隐式文档内/空行隔开/tab 分隔/标量并入后的 %YAML 与 %TAG 行）、5 条防修过头对照（显式 `...` 后合法、块标量内、注释内、多文档无指令、流首指令+多文档）与 4 条失败侧对照（无 `---`、内容后未知指令、值位置 `%`、`---` 后不重开）），既有 232 条手工期望未改动；参照录制前已完成场景与手工期望编写并先行提交，绝不以 Python 输出反推修改期望。
- **A01 `json-stringify` 校准**：从 A01 `reference/ts-record-a.jsonl` 的 88 条 `value/js-probe/json-stringify/*` 中用纯线码结构条件筛选出 **50** 条属于 `StandardJsonValue` 值域的记录（排除的 38 条是 `NaN`/`Infinity`/`undefined`/空洞/`bytes`/`date`/`err`/`bigint` 等——`JSON.stringify` 对它们有特殊转换，而 B02 `snapshot` 按契约拒绝；这些情形已由 B02 自身参照覆盖）。测试对 `snapshot` 后的值用生产同源数字/字符串/键序原语紧凑序列化，与 A01 `JSON.stringify` 字符串结果逐字节相等，并断言 `write_json` 对这 50 条全部 `SUCCEEDED`。

### 6.3 非线码特殊输入构造与替身白名单

- **未新增任何 `doubles` 替身**：`python/tests/files/ts/doubles.json` 原样复制 A01 的 7 个内置替身白名单（`records.load_doubles_whitelist` 直接可读），所有场景的 `record.doubles` 均为 `{}`（测试断言检查）。
- 对不能放入 TV 线码的输入值（函数、Promise、Map/Set/Symbol/RegExp、环对象/环数组、非环共享 DAG、抛错 getter/Proxy、冻结对象、不可枚举键、Symbol 键、继承属性、boxed number、类实例、带额外属性的数组、null 原型对象），在 `scenarios.mjs` 的 `SPECIALS` 与测试侧 `helpers.py` 的 `FILE_SPECIALS` 建立一一对应的封闭构造表：
  - `class-instance`（JS `Widget` 实例，自有可枚举键 `a=1`）在 Python 侧以相同自有可枚举数据投影 `{'a': 1}` 构造（两端 `Object.entries` 等价输入），两端 `SUCCEEDED {a: 1}`；
  - `getter-throws` / `proxy-throws` 两端均返回固定 `FAILED INVALID`，且结果 JSON 中不含 `SECRET_GETTER_MARKER`/`SECRET_PROXY_MARKER`（另有 Python 直接单测检查）；
  - `promise` 在 Python 侧为新建协程，在 `finally` 中显式 `.close()`（不用任何项目级或测试级警告过滤器；已用 `-W error` 验证 import 与运行无警告）。

## 7. Python 值域边界与已解释差异（均配测试）

以下是 Python 宿主类型与 JS `StandardJsonValue` 值域边界之间的明确契约内映射/差异；每条都有测试锁定：

| # | 差异点 | Python 行为与依据 | 对应测试 |
|---|---|---|---|
| D1 | `dict` 非字符串键（`int`/`None`/`bytes`/元组键/对象键或混入非 str 键） | 判 `FAILED / DH_STD_FILE_INVALID`（不静默丢弃、不隐式 `str()` 强转）。依据：`StandardJsonValue` 的 Python 对象形态为 `dict[str, StandardJsonValue]`；JS 对象自有字符串键域外键无对应表达，失败关闭。 | `test_non_string_dict_keys_rejected_invalid` |
| D2 | `tuple` | 判 `INVALID`（不作为 `list` 数组接受）。数组公共边界为 `list`；TS 非数组普通对象/非 plain 对象亦判 `INVALID`。 | `test_non_json_types_rejected_invalid` |
| D3 | `dict` 子类与 `OrderedDict` | **接受**（视为普通映射），且用基类 `dict` 描述符读取，不触发子类覆写的 `keys`/`__getitem__`/`__iter__` 钩子；键序按 JS `Object.keys`（整数索引升序）。 | `test_dict_and_list_subclasses_hooks_not_triggered_and_accepted`、`test_ordered_dict_accepted_with_js_key_order_and_yaml_quoting` |
| D4 | `dataclass` 实例、`Decimal`、`bytes`/`bytearray`/`memoryview`、`set`/`frozenset`、生成器 | 一律判 `INVALID`（非 `dict`/`list` 普通 JSON 容器或标量）。生成器**不被迭代消费**，调用后原生成器仍可完整取出全部元素。 | `test_non_json_types_rejected_invalid`、`test_generator_not_consumed_and_rejected` |
| D5 | 普通 Python 类实例（非 `dict`）与 JS class 实例 | 直接传入普通 Python 类实例（非 `dict` 子类）判 `INVALID`（Python 实例属性字典存在私有/方法描述符差异，不把所有 Python 对象都当 JS 普通对象字面量展开）。注意：JS `new Widget()` 的 `Object.prototype.toString` 为 `[object Object]`，TS `snapshot` 接受其自有可枚举键；这是宿主对象模型差异。特殊参照场景用自有可枚举投影构造验证了两端结果一致。 | `test_non_json_types_rejected_invalid` + `files-special-write-json/class-instance` 参照 |
| D6 | `bool` vs 数值、`int` 子类、超大整数 | `bool` 单独按布尔处理（不是 `1`/`0`）；原生精确 `int`（`type(v) is int`）映射为 JS `number`（binary64），如 `2**53+1` 舍入为 `9007199254740992` 写出；超出 binary64 有限范围的 `10**400` 判非有限 `INVALID`；`JsBigInt`、`IntEnum` 等 `int` 子类判 `INVALID`（对应 JS `bigint` -> `Not a JsonValue`）。`read_json`/`read_yaml` 解析出的数值在 Python 中为 `float`（binary64），`write_json` 序列化整数值浮点不带 `.0`（TV `num` 编码保证 `1` 与 `1.0` 观察一致）。 | `test_bool_vs_int_and_large_int_and_float_domain`、`test_non_json_types_rejected_invalid` |
| D7 | 非有限数 `NaN`/`Infinity`/`-Infinity` | 顶层与嵌套在 `write_json`/`write_yaml` 中均判 `DH_STD_FILE_INVALID`（`snapshot` 有限性检查在序列化之前）；`read_json` 中 `NaN`/`Infinity` 字面量是语法错误，`1e400` 溢出为 `Infinity` 后同样 `INVALID`；YAML `.inf`/`.nan` 同判 `INVALID`。 | `test_non_finite_floats_top_level_and_nested`、`test_read_json_native_parse_semantics`、参照 |
| D8 | `undefined` 哨兵识别 | 复用 A02 `base._sentinel.is_undefined`（运行时库不 import `dh_oracle`，仅按模块名/类名只读识别 oracle `UNDEFINED` 单例），使直接传 `base.UNDEFINED` 与 `decode` 线码还原的 `dh_oracle.tagged.UNDEFINED` 行为一致。 | `test_undefined_vs_null_and_nested_undefined` + 全部参照 |
| D9 | 不可变/冻结对象与返回别名 | `standard-files.ts` 的 `snapshot` 本身新建 `values`/`result`（并未 `Object.freeze`），因此两端结果都是与输入解耦的新容器副本；输入对象不被修改；`dict` 子类只读映射（如 `FrozenDict`）可通过基类方法读取。Python 类型别名用 `list`/`dict` 表达（TS 源码用 `readonly` 修饰）。 | `test_input_not_mutated_and_result_not_aliased`、参照 |
| D10 | 字符串编码口径 | 字节数统一按 UTF-8（孤立代理项按 U+FFFD 计 3 字节）；键长 1024 限制、多行双引号阈值 40 及 `doubleQuotedString` 的索引均按 UTF-16 码元计算（`_u16_chars`/`utf16_length`），避免 Python `len` 与 JS `.length` 在非 BMP/代理项上偏差。 | 参照 `write_json`/`write_yaml` 代理项用例 + A01 50 条校准 |
| D11 | 极深 YAML 的栈溢出翻转点 | V8 在 YAML 深度约 875（flow）/968（块序列）处因原生 JS 栈大小溢出把 `SIZE` 变成 `INVALID`（阈值取决于 V8 栈参数而非冻结合同常量）。参照只录跨平台稳定区（64、65、100、500 与 20,000），避开宿主栈临界点（875 附近不写入参照，保证跨平台双录稳定）。 | 参照 `files-generated-read-yaml/depth-*` + `test_depth_budget_64_and_65_exact` |

### 原极窄语法边界差异的消除与剩余已知差异（如实披露）

round 3 已将下述原披露的前两项**先写手工期望（含 TS 源码行号依据）并先行提交，再在两个独立 Node `v22.23.3` 进程录制进 TS 参照（第 1,670–1,705 条，只追加不改既有记录），最后修实现至零差异**。round 4 又将本节原披露的第 3 项「文档根第 0 列 tab + 流集合」与「流映射/流序列作键的键字符串化」按同一纪律关闭（79 条手工期望先行提交于 commit `408512a1`，双录参照第 1,706–1,784 条提交于 commit `7f5eb74e`，实现修正在其后）。round 5 再将 round 4 如实保留的最后一处已知窄差异「文档根 tab + anchor/tag props + 流集合」按同一纪律关闭（44 条手工期望先行提交于 commit `464ef321`，双录参照第 1,785–1,828 条提交于 commit `48dc0f12`，实现修正在其后）。round 6 将 round 5 探针发现并如实报告的两处 indicator 交错残余「块序列项 `-` 同行 tab 空白串 + 嵌套 `-` 指示符」与「显式键 `?` 同行 tab 空白串 + props」按同一纪律关闭（27 条手工期望先行提交于 commit `c1b90014`，双录参照第 1,829–1,855 条提交于 commit `daa742d9`，实现修正在其后）。原 1,828 条参照与 205 条既有手工期望逐字节/逐条未变；全部 1,855 条正式参照与 232 条手工期望 100% 零差异通过：

1. **流序列空隐式键缩写 `[:]` / `[: 1]`（已消除，29 条空隐式键与守卫负例参照）**
   - **实测标准 PyYAML 行为**：直接调用 `yaml.safe_load`（PyYAML `SafeLoader`）实测 `'[:]'`、`'[: 1]'`、`'[ : 1 ]'`、`'[: 1, a]'`、`'[a, : 1]'` 均抛 `yaml.parser.ParserError`（`while parsing a flow node`）；它甚至对 `': 1'`、`'{: 1}'` 也抛 `ParserError`，而本实现自定义的 `_CoreScanner`/`_CoreParser` 已对块/流映射裸 `ValueToken` 做了空键兼容，所以 `': 1'`、`'{: 1}'` 原本就是 `SUCCEEDED`。因此差异**不在 AST 组合层**，而在 **Scanner 的 `check_value` token 判定** 与 **Parser 的流序列入口状态** 两层：
     - **Scanner 层（`[:]`、`{:}` 失败处）**：原 `_CoreScanner.check_value`（`_yaml_load.py`）只放行 `:` 后随空白、`,` 或已有待决简单键的情况，漏掉了 `] { } [`（npm `yaml` `lexer.js:649-659` `pushIndicators` 与 `flowIndicatorChars`（`lexer.js:82`）在 flow 中把 `:` 后随任何 `,[]{} ` 都词法为 `map-value-ind`；`[:]`/`{:}` 在 `:` 处 `check_value` 为假、`check_plain` 也为假，直接抛 `ScannerError`）。改为放行 `nxt in ",[]{}"` 后，与 `scan_plain` 的 flow `:` 截断条件（`lexer.js:580`）完全对齐。
     - **Parser 层（`[: 1]` 等失败处）**：`[: 1]` 的 token 流是 `[FlowSequenceStartToken, ValueToken, ScalarToken('1'), FlowSequenceEndToken]`（**没有前置 `KeyToken`**）；PyYAML 原生 `parse_flow_sequence_entry` 只在 `check_token(KeyToken)` 时进入单对映射分支，裸 `ValueToken` 落入 `parse_flow_node()` 报 `ParserError`。新增 `_CoreParser.parse_flow_sequence_entry`（与 PyYAML 相同的 `marks`/逗号/结束符维护）+ `elif self.check_token(ValueToken):` 分支进入新状态 `parse_flow_sequence_empty_key`，先 `process_empty_scalar` 补空键再交给既有 `parse_flow_sequence_entry_mapping_value`（对应 npm `resolve-flow-collection.js:90,101-108` 有 `sep` 无 `key` 走单对映射并补空节点、`addPairToJSMap.js:39-41` `stringifyKey` 将 `null` 键转为 `""`）。
   - **守卫未放宽**：`uniqueKeys`（如同一 flow map 内 `{: 1, : 2}`、`{ : , : }` 仍 `FAILED`）、未定义/超预算别名（`[: *missing]` 仍 `FAILED`，`[: &x 1, *x]` 合法成功）、标签拒绝（`[: !!js/function x]`、`[: !!timestamp 2023-01-01]` 仍 `FAILED`）均有新增 TS 参照负例锁定；1,669 条旧参照重跑零差异、零回归。

2. **原随机 token 字符汤（`random.Random(777)`、2,500 条）中的 2 条差异（已消除，2 条原样录入参照 + 5 条 `TAB_AS_INDENT` 邻近对照）**
   这 2 条改前**并非同为 FAILED**，而是两组**方向相反的 SUCCEEDED/FAILED 不一致**（现已全部消除，两端完全一致，该种子 2,500 条语料当前为 **0/2,500** 差异；结构化真实 YAML 5,007 条语料亦为 **0/5,007** 差异）：

   - **第 1 条（种子 777 索引 969，参照用例 `files/read-yaml/soup1-tab-space-after-plain-scalar`）**
     - 完整输入（`\n`/`\t` 为转义记号）：`'null}\n\n  {-\t '`（即 `null}`、换行、换行、两个空格、`{-`、一个制表符、一个空格）。
     - 改前 TS 结果：`kind = SUCCEEDED`，完整 `value = "null}\n{-"`（字符串 `null}` + 换行 + `{-`）。
     - 改前 Python 结果：`kind = FAILED`，`code = DH_STD_FILE_INVALID`（即 `{'kind': 'FAILED', 'failure': {'code': 'DH_STD_FILE_INVALID', 'message': 'Invalid or unsafe file value'}}`）。
     - 根因（Scanner 空白消费循环层，`_CoreScanner.scan_to_next_token`）：行 3 的 `{-` 在块上下文被并入前续 plain 标量（块上下文中 `{`/`}` 是合法 plain 字符，与 npm `parsePlainScalar` 一致），标量后的尾随空白是 `\t` 紧跟 `' '`；原 `scan_to_next_token` 在 `not at_line_indent` 分支消费完 `\t` 后直接 `break`，没有继续消费紧跟其后的 `' '`，导致残留的空格进入 `fetch_more_tokens` 抛 `ScannerError`（`found character ' ' that cannot start any token`）。npm 端由 `lexer.js:701-713` `pushSpaces(true)` 把 `[' \t']*` 一次性作为空白消费，普通标量折叠后正常返回。
     - 修法（局部、有界）：在该消费 tab 的分支末尾加 `continue` 回到空白循环顶部（随后继续消费空格、处理 `#` 注释分隔检查与换行），只影响空白跳过，不触碰任何 token 判定规则。

   - **第 2 条（种子 777 索引 1948，参照用例 `files/read-yaml/soup2-tab-indent-before-block-map`）**
     - 完整输入（`\n`/`\t` 为转义记号）：`':\n  \t\t-null[1, 2]"d"{*a\'s\'{k: v}%YAML 1.2'`（即第 1 行 `:`，第 2 行两个空格、两个 tab、随后 `-null[1, 2]"d"{*a's'{k: v}%YAML 1.2`）。
     - 改前 TS 结果：`kind = FAILED`，`code = DH_STD_FILE_INVALID`（`failure` 完整对象为 `{'code': 'DH_STD_FILE_INVALID', 'message': 'Invalid or unsafe file value'}`；底层 TS `document.errors` 为单条 `TAB_AS_INDENT`：`Tabs are not allowed as indentation at line 2, column 1` 起的行 2 列 3 处 tab 报错，`standard-files.ts:100` 因 `errors` 非空抛 `Unsafe YAML` 转为 `INVALID`）。
     - 改前 Python 结果：`kind = SUCCEEDED`，完整 `value = {"": {"-null[1, 2]\"d\"{*a's'{k": "v}%YAML 1.2"}}`（外层空键 `""` 映射到内层一个键为 `-null[1, 2]"d"{*a's'{k`、值为 `v}%YAML 1.2` 的对象）。
     - 根因（Scanner 行前 tab 跳过启发式与 npm `resolveProps` 组合检查的差异）：第 2 行以两个空格开头使 `at_line_indent` 为真，原 `_CoreScanner.scan_to_next_token` 在 `column > 0` 分支调用 `_line_has_block_mapping_colon` 的行文本启发式判断本行是否有 `: `；该启发式把行内 plain 标量中的 `{` 当成流集合开端而累加 `depth`（且 `{` 未闭合），导致 `'{k: v}'` 里的 `: ` 因 `depth != 0` 被忽略，误判「本行无块映射冒号」而放行并跳过 `\t\t` 缩进；随后 PyYAML 把冒号后内容解析为嵌套块映射并返回 `SUCCEEDED`。npm `yaml` 在 CST 组合阶段 `compose/resolve-props.js:33-41` 对含 tab 的行首 `space` token 记录 `tab`，并在 `resolve-props.js:129-133` 发现其后节点 `next?.type === 'block-map'` 时直接产生 `TAB_AS_INDENT` 错误（注意并非 V8 或不可复现的错误恢复细节，而是明确的缩进规则）。
     - 修法（局部、有界、只拒绝不放宽）：新增 `_validate_tab_indent(root, source)`（在 `parse_yaml_value` 中紧随 `_validate_ast` 之后对**首个文档 AST** 调用，因此不受 `logLevel: 'silent'` 下被忽略的后续文档影响），按 `resolve-props.js:26-31,33-41,129-133` 对齐块映射值/块序列项/文档根处行首 tab 的两类报错（`next` 为块映射/块序列，或换行后 `tab.indent <= parentIndent`）及同行 anchor/tag props 报错，并保留文档根流集合豁免；跳过 `process_empty_scalar` 产生的隐式空标量以免误伤。该守卫只会拒绝输入、绝不放宽任何既有校验。在 122,481 个去重对抗性随机输入对照中，未出现任何「基线==TS(SUCCEEDED) 而修复后变为非 TS 一致」的新误拒。

3. **文档根第 0 列 tab + 流集合（round 4 已消除，34 条参照）与流映射/流序列作键的键字符串化（round 4 已消除，45 条参照）与文档根 tab + anchor/tag props + 流集合（round 5 已消除，44 条参照）**
   - **A：文档根 tab + 流集合**。规则依据（npm `yaml@2.9.1`）：文档级 `resolveProps` 唯一调用点 `compose-doc.js:18-25`（`indicator: 'doc-start'`、`parentIndent: 0`、`next: value ?? end?.[0]`）；`resolve-props.js:33-41` 对含 `\t` 的 `space` token 记录 `tab`，但 `:37-38` 在 `indicator === 'doc-start' && next?.type === 'flow-collection'` 时**豁免**（tab 不记录），故 `:26-31`（`atNewline` 且 tokens 内后随非注释/换行 token）与 `:129-133`（`atNewline && tab.indent <= parentIndent`，或 `next?.type` 为 `block-map`/`block-seq`）的 `TAB_AS_INDENT` 全部不触发；词法层 `lexer.js:319-337` `parseDocument` 用 `pushSpaces(true)`（`:701-713`）把 `'\t'`/`' '` 合并为单个 `space` token。实现改动（`_yaml_load.py`，只放宽这一条、其余 tab 规则不动）：`_CoreScanner.scan_to_next_token` 在第 0 列、无打开块集合（`indent == -1`）、行内无块映射冒号（`_line_has_block_mapping_colon`，flow 深度感知）时把「后随 `[`/`{` 的行首空白串」按前导空白消费；`_validate_tab_indent` 对文档根且节点为流集合的情形豁免 `tcol <= parentIndent` 分支。覆盖：`'\t[x]'`、`'\t{a: 1}'`、`'\t{"a": 1}'`、`'\t[a, b]'`、`'\t[a,\n b]'`、`'\t[]'`、`'\t{}'`、`'\t[a,\n\tb]'`、`'\t#\n\t[x]'`、`'\t \t [a]'`、`'\t\t[x]'`、`'\t[x] # c'`、`'---\n\t[x]'`、`'%YAML 1.2\n---\n\t[x]'`、`' \t[x]'`、`'--- \t[x]'`、`'\t{x: 1}'`、`'- \t[x]'`、`'a:\n  \t[1]'`、`'[{\ta: 1}: 2]'`、`'{\t a: 1}'` 等成功例与 `'\t- a'`、`'\ta: 1'`、`'\ttrue'`、`'\t"x"'`、`'\t1'`、`'\t!x [1]'`、`'a: 1\n\t[x]'`、`'a:\n\t[x]'`、`'\t[x]: y'`、`'\t{a: 1}: x'`、`' \t[x]\n \t[y]'`、`'\t[a] x'` 等失败对照（两端逐条一致）。
   - **B：集合作键的键字符串化**。规则依据：`addPairToJSMap.js:39-63` `stringifyKey`（非标量 jsKey 时以 `strCtx.inFlow = true`、`strCtx.anchors` 调 `key.toString`，`:45-61`）；`YAMLMap.js:278-294`/`YAMLSeq.js:377-387` 的 `toString`（`itemIndent`、`flowChars`）；`stringifyCollection.js:63-145`（`fcPadding ' '` `:64,142`、`reqNewline` `:107,131-134`、换行缩进 `:135-139`）；`stringifyPair.js:163-305`（`explicitKey` `:175-181`、`implicitKey` `:184`、**流上下文 `value == null` 对提前返回键串 `:195-200`**、`': '` 与空白 `:219,253,290-292`）；null 值对来自 `resolve-flow-collection.js:144-148,159`（无值 token 且无 `:` 指示符 -> `valueNode = null`）与 `resolveBlockMap.js:105`。实现改动（`_yaml_load.py`）：新增 `_ValuelessScalarEvent` 事件子类 + 4 个 parser 值状态覆写，把「无值 token 也无 `:` 指示符」的空标量标记为 TS null 值对（仅影响键字符串化，解析/`toJS` 不变）；`_ast_pair_stringify` 在 `ctx.in_flow` 且值节点带该标记时提前返回键串（`'?'` / `'? ' + 键串` / 键串）；隐式标量的 `tag_fmt`（`OCT`/`HEX`/`EXP`）现按 `compose-scalar.js:250-251` + `stringify.js:50-68` `getTagObject` 的 format 优先规则生效（`resolve_scalar_value` 隐式分支返回 `fmt`），并补 `minFractionDigits`（`float.js:35-41` + `stringifyNumber.js:10-23`）。覆盖：`[{a:1}: 2]` -> 键 `'{ a:1 }'`、`[{a}: 2]` -> `'{ a }'`、`[{a, b: 2}: 3]` -> `'{ a, b: 2 }'`、`[{a,}]: 1` -> `'[ { a } ]'`、`[[? {a}]]: 1` -> `'[ [ { ? { a } } ] ]'`（显式键 null 值对）、`[[a: ]]: 1` -> `'[ [ { a: } ] ]'`（`:` 后无值但节点非 null，仍输出 `'a:'`）、`[0x1F]: 1` -> `'[ 0x1f ]'`、`[0o17]: 1`、`[1.0]: 1`/`[1.50]: 1`/`[{a: -0.0}: 2]`（`minFractionDigits`）、`[1e3]: 1` -> `'[ 1e+3 ]'`、`[{a: ~}: 2]`/`[{a: True}: 2]`（null/bool 保 `source`）、`[{a: !!str 1}: 2]`/`[{a: !!int 5}: 2]`/`[{a: !!float 1.0}: 2]`/`[{a: &anc 1}: 2]`（显式标签与锚点 props）、`[{aaaaaaaa...(92 个): 1}: 2]`（超 80 列换行键）、`uniqueKeys` 正反例 `[{a: 1}: 1, {a: 1}: 2]`/`[{a: 1}: 1, {a: 2}: 2]`/`[{a: 1}: 2, {a: 1}: 3]`（节点同一性比较，均 `SUCCEEDED`）与负例 `n: &n 1\n[{a: *n}: 2]`、`[{a: 1,\nb: 2}]: 3`（均 `FAILED`）等（两端逐条一致）。
   - **C：文档根 tab + anchor/tag props + 流集合（round 5 已消除，44 条参照）**。规则依据（npm `yaml@2.9.1`）：`lexer.js:319-345` `parseDocument` 先 `pushSpaces(true)`（`:701-713`，`' '`/`'\t'` 合并为单个 space token）收集行首空白，再 `pushIndicators`（`:635-663`）按 token 交错消费 props——`&` -> `pushUntil(isNotAnchorChar)`（`:87-88` invalidAnchorChars `' ,[]{}\n\r\t'`）+`pushSpaces(true)`、`!` -> `pushTag`（`:667-685`，tagChars `:85`，verbatim `!<...>` 读到 `>`）——随后 `:332-345` 命中 `[`/`{` 即文档值 token；anchor/tag 各至多一个（`resolve-props.js:71-73`/`:82-84`），prop 后必须 whitespace（`:19-25` reqSpace in-loop、`:121-128` 尾查，prop 直接接 `[` 时 TS 亦报 MISSING_CHAR）；文档级 `resolveProps`（`compose-doc.js:18-25`，`next`=文档值 token）的 `:37-39` 豁免只看 `indicator==='doc-start' && next?.type==='flow-collection'`，**与 props 无关**，故「tab + props + flow」整体不产生 `TAB_AS_INDENT`（`:26-31`/`:129-133` 均不触发）；prop 后换行仍豁免（newline token 满足 reqSpace，`:37-39` 只看 next）。TS 仍然失败的组合：块序列项 `- \t&x [1]` / 块映射值 `a:\n  \t&x [1]`（`:37-39` 豁免仅限 doc-start，tab 记录后 props 是 start tokens 内首个后随 token -> `:26-31` in-loop TAB_AS_INDENT）、未知/本地 tag（TAG_RESOLVE_FAILED warning -> `standard-files.ts:100` warnings 亦拒）、空锚名（compose-node.js:53-54 BAD_ALIAS）、多 anchor/多 tag（MULTIPLE_ANCHORS/`MULTIPLE_TAGS`）、`alias` 作为文档值（`next?.type!=='flow-collection'` -> tab 记录 -> `:129-133` 尾查）等。实现改动（`_yaml_load.py`，只放宽这一条、其余 tab 规则不动）：`_CoreScanner.scan_to_next_token` 的文档根第 0 列分支由「后随 `[`/`{`」扩展为「`[`/`{` 或经 `_doc_root_flow_after_ws`（含 `_doc_root_flow_next_line` 跨行判定）按 lexer token 顺序判定出 props+流集合形态」才按行首空白消费（块映射冒号守卫 `_line_has_block_mapping_colon` 保持不变）；`_validate_tab_indent` 新增块序列项 in-loop 形态（`-` 同行 tab 空白串紧邻 props -> TAB_AS_INDENT，`role == "seq-item"` 限定，map-value 同行 `atNewline` 为假与换行后行首 props 均由既有检查覆盖，文档根流集合豁免不变）；对文档根流集合的既有豁免（`role=='doc' and n.flow`）与本轮改动天然一致、未改语义。覆盖：`'\t&x [1]'`、`'\t&x {a: 1}'`、`'\t!!seq [1]'`、`'\t!!map {a: 1}'`、`'\t&x !!seq [1]'`、`'\t!!seq &x [1]'`、`'\t  &x  [1]'`、`'\t&x\t[1]'`、`'\t&x [a, b]'`、`'\t&x [a,\n b]'`、`'\t#\n\t&x [1]'`、`'---\n\t&x [1]'`、`'--- \t&x [1]'`、`'%YAML 1.2\n---\n\t&x [1]'`、`' \t&x [1]'`、`'\t&x\n[1]'`（props+换行+流集合仍豁免）等成功例与 `'- \t&x [1]'`、`'a:\n  \t&x [1]'`、`'\t!<tag:example.com,2020:x> [1]'`（TS 实际失败的三条任务书成功侧候选）、`'\t&x - a'`、`'\t&x a: 1'`、`'\t&x'`、`'\t&x "s"'`、`'\t&x 1'`、`'\t*x [1]'`、`'a: 1\n\t&x [1]'`、`'a:\n\t&x [1]'`、`'\t&x [1] x'`、`'\t&x [1]\n\t&y [2]'`、`'\t!x [1]'`、`'\t&x, y'`、`'\t&x\n\ty: 1'` 等对照例，另含 `'\t&x[1]'`（reqSpace 尾查）、`'\t& [1]'`（空锚名）、`'\t! [1]'`（非特定 tag 两端一致成功）、`'\t&a &b [1]'`/`'\t!!a !!b [1]'`（多 prop）、`'\t&x\n\n[1]'`/`'\t&x\n\t[1]'`/`'\t&x\n#c\n[1]'`/`'\t&x\r\n[1]'`（跨行变体）、`'\t&x\n- a'`、`'\t&x !!seq[1]'`、`'\t&x  '`（收录与实现精度守卫）（两端逐条一致，44/44）。

4. **块序列项/显式键指示符的同行 tab 空白串 + 嵌套指示符/props（round 6 已消除，27 条参照）**
   - **round 5 报告的两处残余**：`'- \t- &x a'`（块序列项的 tab 空白串后跟嵌套 `-` 指示符 token，不是 props）与 `'? \t&x [1]\n: v'`（显式键指示符同理），改前均为 TS `FAILED`（`TAB_AS_INDENT` -> `standard-files.ts:100` INVALID）/ 本实现 `SUCCEEDED`。规则依据（npm `yaml@2.9.1`）：
     - **块序列项形态**：`resolve-block-seq.js:17-23` 对每个 item 调 `resolveProps`（`indicator='seq-item-ind'`、`startOnNewline=true`、`parentIndent=bs.indent`）；`lexer.js:310-317` `parseBlockStart` 把 `-` 后 `[' \t']*` 经 `pushSpaces(true)`（`:701-713`）合并为单个 space token，含 `\t` 时 `resolve-props.js:33-41` 记录 tab（`:37-39` 豁免仅限 `indicator==='doc-start'`）；item 值为嵌套块集合时嵌套 `block-seq`/`block-map` token 成为该 item resolveProps 的 `next`（`parser.js` blockSequence `:748-758`——case `'seq-item-ind'` 的 `this.indent!==seq.indent` 判定在 `:748-750`、`:757-758` 分流进 `startBlockValue`，pop 时成为 item value），`resolve-props.js:129-133` 尾查的 `next?.type==='block-seq'/'block-map'` 条件**无条件**报 `TAB_AS_INDENT`（不依赖 atNewline 与 tab.indent）。改前本实现只对「tab 空白串紧邻 props」的 in-loop 形态做了拒绝，嵌套 `-` 指示符（非 props）形态走不到同一报错点。
     - **显式键形态**：`resolve-block-map.js:21-28` 对 `item.start` 调 `resolveProps`（`indicator='explicit-key-ind'`、`startOnNewline=true`）；`explicit-key-ind` 与 `seq-item-ind` 同使 `atNewline` 恒为真（`resolve-props.js:99-100`）；`parser.js` blockMap 把 `?` 后同行的 newline/space 与 anchor/tag 压入 `item.start`（`:494-528`、`:558-566`；标量/流集合/alias 经 `startBlockValue`/pop 成为 `it.key`，不入 start），tab 记录后 start 内首个后随 token 为 props 即触发 `:26-31` in-loop `TAB_AS_INDENT`。改前本实现的 in-loop 拒绝仅限 `role == "seq-item"`，`map-key` role 走不到；且 `'? \t&x'`（空键）的 key 为 `process_empty_scalar` 隐式空标量，会被守卫的隐式空标量跳过漏掉。
   - **实现改动（`_yaml_load.py` `_validate_tab_indent`，只拒绝不放宽）**：(a) 新增 `map-key` role 的 in-loop 形态拒绝——显式键节点带 anchor/tag 且节点起点（PyYAML 事件 start_mark 即首个 props token 位置）同行紧前空白串含 tab 即报，置于隐式空标量跳过之前执行；(b) 新增 `seq-item` role 的嵌套块集合形态拒绝——item 值为非流 `seq`/`map` 且其起点同行紧前空白串含 tab 即报（对应 `:129-133` 的 `next?.type` 分支，PyYAML 嵌套块集合事件 start_mark 取首个 `-`/键 token 位置，与 TS 单个含 tab space token 相邻性一致）。`_prev_ws_has_tab` 以 `\n` 截断保证不跨行，与 TS newline token 清空 tab（`:30`）的语义一致；流集合 next（`'- \t[b]'`）、标量 next（`'- \ta'`、`'? \ta\n: v'`）、tab 在 props 之后（`'? &x\t[1]\n: v'`）、tab 后换行（`'? \t\n: v'`、`'- \t\n  - a'`）与注释清 tab（`'- \t# c\n- a'`）等 TS 成功形态均不受影响（对照侧 12 条参照锁定）。
   - **覆盖（两端逐条一致，27/27）**：失败侧 15 条（`'- \t- a'`、`'- \t- &x a'`、`'- \t- [1]'`、`'- \tb: c'`、`'- a\n- \t- b'`、`'- \t  - a'`、`'- \t- a\n- b'`、`'- - \t- a'`；`'? \t&x [1]\n: v'`、`'? \t&x\n: v'`、`'? \t!!seq [1]\n: v'`、`'? \t&x !!str 1\n: v'`、`'? \t&x y\n: v'`、`'a:\n  ? \t&x [1]\n  : v'`、`'? \t&x [a,\n b]\n: v'`），成功对照侧 12 条（`'- \ta'`、`'- \t"a"'`、`'- \t[b]'`、`'- \t'`、`'- \t# c\n- a'`、`'- \t\n  - a'`；`'? \ta\n: v'`、`'? \t"x"\n: v'`、`'? \t[1]\n: v'`、`'? &x\t[1]\n: v'`、`'? \t\n: v'`、`'? \t'`）。

5. **仍然保留的已解释差异（未写入参照，如实披露）**
   - **性质与范围声明**：以下残余只出现在**对抗性随机拼接串**上（固定种子生成的 tab/空白/指示符字符汤），不是真实 YAML 文档形态；结构化真实 YAML 语料（5,007 条）与本轮全部 1,784 条正式参照均为零差异。
   - **残余量与主要类别**：额外 30,000 条固定种子随机 tab 拼接串（种子 271828）上，基线约有 1,690 条与 TS 不同，round 3/4 修复后净降至约 689 条且未引入新的误拒。残余差异的主要类别是：`(a)` npm CST `parser.js` 把空白/注释划入每个 collItem 的 `props`/`sep` token 分组、而 PyYAML 在扫描器层消费空白导致的**错误恢复路径不同**（同一输入两端都多为 `FAILED`，但个别一处 `SUCCEEDED`/`FAILED` 方向相反）；`(b)` 行首 tab 空白串与流集合/块指示符交错时，`resolve-props.js:26-31` 的「tokens 内立即报错」与 `_validate_tab_indent` 的「AST 后置守卫」在**多文档/注释截断**等边界的覆盖顺序差异；`(c)` 根级无指示符 token 序列（如孤立即逗号/闭合符与 plain 片段交错）的 `UNEXPECTED_TOKEN` 归并点不同。根因方向一致：npm 以 token 分组驱动组合层报错、PyYAML 以扫描器逐字符驱动，二者在病态串上的首个报错位置不同，但绝大多数输入两端结论同为 `INVALID`。
   - **未引入新误拒的证据**：round 3 的 `TAB_AS_INDENT` 后置守卫在 **122,481 个去重对抗性随机输入**（随机 token 语料与随机 tab 拼接语料的并集去重）上对照过基线与 TS：未出现任何「基线与 TS 一致（`SUCCEEDED`）而守卫后变为不一致」的新误拒（当时验证记录见 round 3 工位日志与提交 `4eb0c759`/`4e8c9c5f` 的参照负例）；round 4 的两处改动同样以「既有 1,705 条参照前缀逐字节不变 + 1,905 项 files 测试全绿 + 88 条扩探针输入两端一致」为证据（`_tmp` 探针记录 `probe/ts.txt`/`probe/py3.txt` 语义零差异），未新增任何 `FAILED` 方向的回归。
   - **round 4 披露的"已知但未修的窄差异"已由 round 5 消除**：文档根行首 tab 与 anchor/tag props 组合（如 `'\t&x [1]'`）已在第 3 条 C 项按「先写手工期望 -> 双录参照 -> 修实现」纪律关闭（44 条参照第 1,785–1,828 条，两端逐条一致），并连同新增的块序列项 in-loop 形态拒绝一起固化；本节不再保留未解释的合法输入差异。
   - **round 5 探针发现并如实报告的两处 indicator 交错残余已由 round 6 消除**：块序列项 `'- \t- &x a'` 与显式键 `'? \t&x [1]\n: v'`（TS `FAILED`/本实现 `SUCCEEDED` 方向）已在第 4 条按同一纪律关闭（27 条参照第 1,829–1,855 条，两端逐条一致），并连同显式键 in-loop 与块序列项嵌套块集合两处有界拒绝一起固化；本节仍只保留上述随机字符汤残余（round 4 口径与数字不变）。


## 8. TS 疑点 / 与任务书补充说明的矛盾（保留 TS 参照，未改参照迎合）

按任务书 §5、§9 与派发规则（以 `standard-files.ts` 为准，TS 行为自相矛盾或与冻结合同/补充说明不符时保留参照、记录疑点升级裁定），记录以下三项：

### TS-1（重要）：多文档 YAML 在 `logLevel: 'silent'` 下**不报错**，而是返回第一个文档的值

- **代码依据**：
  - `standard-files.ts:96-100` 传 `logLevel: 'silent'`，且只检查返回的第一个 `document` 的 `errors`/`warnings`；
  - `node_modules/yaml/dist/public-api.js:40-59` `parseDocument`（多文档分支在 `:46-52`，`silent` 时多文档不报错、只取首文档，`:58` 返回首个 `doc`）中：
    `else if (doc.options.logLevel !== 'silent') { doc.errors.push(new YAMLParseError(..., 'MULTIPLE_DOCS', ...)); break; }`
    因为 `logLevel === 'silent'`，多文档分支**既不 push `MULTIPLE_DOCS` 错误也不 `break`**，继续消费完流并只返回第一个 `doc`；后续文档的 errors/warnings 挂在后续各自的 `Document` 对象上，不影响第一个 `doc`；
  - `composer.js` 在 `doc-end`/`document` 切换与 `forceDoc` 下的行为还导致前导裸 `...` 产生首个空文档（`contents = null`）。
- **TS 实测（已录入 `reference/ts-record-a.jsonl` 固化）**：
  - `readYaml('---\na: 1\n---\nb: 2\n')` -> `SUCCEEDED {a: 1}`（多文档取首文档成功！）
  - `readYaml('a: 1\n...\nb: 2\n')` -> `SUCCEEDED {a: 1}`
  - `readYaml('---\na: 1\n---\n[unclosed\n')` -> `SUCCEEDED {a: 1}`（第二个文档语法损坏也被忽略！）
  - `readYaml('...\n---\na: 1\n')` -> `SUCCEEDED null`（首文档为前导 `...` 对应的空文档）
  - `readYaml('...\nfoo\n')` -> `SUCCEEDED null`
- **矛盾点**：任务书 §9 第 4 条括号内写「多文档、制表符缩进、`strict` 模式的警告都算不安全」，与 `standard-files.ts` 在 npm `yaml@2.9.1` + `logLevel: 'silent'` 下的实际行为不一致。
- **本任务处理**：按「结果分类以 `standard-files.ts` 为准，别凭直觉」与「保留 TS 参照与差异、写进 TS 疑点，不要改参照迎合」，B02 实现精确复现 TS 可观察行为（上述参照用例 Python 与 TS `diffs == []` 全通过），未修改参照。**请 Controller / 架构负责人裁定**：若冻结合同确实要求多文档一律 `FAILED`，属于 TS 上游或合同与实现的偏差，需退回上游裁定；本实现已保留全部证据，若合同修订为多文档拒绝，可在 `_build_ast` 的下一 `DocumentStartEvent` 分支由忽略改为返回 `INVALID`（但那将与当前冻结 TS 参照产生差异，故未擅自采用）。

### TS-2：core `knownTags` 中显式标签的实际结果分布（非凭直觉的「非 core tag 全 warning 拒绝」）

- 依据 `schema/tags.js` `coreKnownTags`（含 `binary`、`merge`、`omap`、`pairs`、`set`、`timestamp`）与 `Document.toJS` 默认 `keep: true`（`json` 未传 -> `keep = !json = true`，`Scalar.toJSON` 直接返回原 `Date`/`Buffer` 对象值而不调 `Date#toJSON`）：
  - `!!timestamp ...` / `!!binary ...`：解析为 `Date`/`Buffer`（或 resolve 报错），随后 `snapshot` 非 plain object 拒绝 -> 一律 `DH_STD_FILE_INVALID`；
  - `!!set {a, b}` / `!!omap [...]`：`toJS` 产出 JS `Set`/`Map`，`snapshot` 拒绝 -> 一律 `DH_STD_FILE_INVALID`；
  - **`!!pairs [a: 1, b: 2]` 反而 `SUCCEEDED`**，值为 `[{"a": 1}, {"b": 2}]`；`!!pairs [1, 2]` -> `SUCCEEDED [{"1": null}, {"2": null}]`（因 `Pair.toJSON` 调 `addPairToJSMap` 生成普通对象，且非映射项包装为 `value = null` 的 Pair）。
- 这些行为均已录入 `reference/` 并被 Python 精确复现（0 diff）；列出供 Reviewer/Controller 知悉冻结基线的真实边界。`%YAML 1.1` 下 `resolveKnownTags: false` 还使 `!!timestamp`/`!!pairs` 变为未解析 warning 仍判 `INVALID`，但 core 标量规则（如 `012` -> 12、`yes` -> `'yes'`）不变（`Document.setSchema` 中 `Object.assign(opt, options)` 使 `options.schema: 'core'` 覆盖 `'yaml-1.1'`），同样已由参照固化。

### TS-3：`maxAliasCount: 32` 对简单锚点最多允许 **31** 次别名引用（不是 32 次）

- 依据 `yaml/dist/nodes/Alias.js`：`toJS` 注册锚点时 `data = { aliasCount: 0, count: 1, res }`，每次解析到别名先 `data.count += 1`，再判 `if (data.count * data.aliasCount > maxAliasCount) throw ...`。对简单锚点 `aliasCount = 1`，第 1 次引用后 `count = 2`，第 31 次引用后 `count = 32`（`32 > 32` 为 false，通过），第 32 次引用后 `count = 33`（超限抛错 -> `readYaml` 返回 `DH_STD_FILE_INVALID`）。
- 这不是与任务书冲突的缺陷（任务书只给参数名 `maxAliasCount: 32`，未写允许引用次数），但边界数值「上限 32 实际允许 31 次引用」容易被按直觉写错，特单列说明；31/32 两条边界已录入参照并由 Python 精确复现。

## 9. 运行依赖、验证入口与测试结果

### 9.1 运行依赖登记说明（重要）

- 本包运行依赖第三方库 **`PyYAML==6.0.5`**（按 L2 §1 与 A02 `base/README.md` 已核对的版本，工位 `venv313` 实装即 `6.0.5`）。
- 运行依赖 `PyYAML==6.0.5` 已按 L2 §1 由 A02 补登记轮（PR #1994）登记进 `python/pyproject.toml`（`project.dependencies = ["PyYAML==6.0.5"]`）。未安装 PyYAML 的环境下 import `domain_harness.files` 会因 `import yaml` 失败（符合显式依赖预期，不静默降级）。
- 开发/验证仅另用 `pytest`（venv 已装）。未引入任何其他新依赖，未引入 `mypy`/`pyright` 依赖（类型样例见下）。

### 9.2 验证入口与实测结果

在工位根目录执行（`PY` 为带 pytest 的 Python 3.13 解释器；使用 `-B` 或 `PYTHONDONTWRITEBYTECODE=1` 避免生成 `__pycache__`，`python/tests/conftest.py` 亦已设置 `sys.dont_write_bytecode = True`）：

```bash
"$PY" -B -m pytest -q -p no:cacheprovider python
```

测试树已随 PR #1985 的测试布局包化改造收敛，`python/` **整树一次收集**（exit 0、0 警告）；`python/validation/oracle/` **238** 项、`python/tests/base/`（含 wheel 离线构建、全新 venv 安装导入审计、卸载后不可导入测试；构建的 wheel 包含 `files/` 子包且无警告过滤器）、B02 入口 `python/tests/files/` **2011** 项（参数化 TS 参照对照 1,883 条 + A01 `json-stringify` 校准 50 条 + 双录/manifest/manual/覆盖/负例自检、表面 8 项核对、合同/预算/安全测试、值域边界测试、类型样例与 AST 核对）均已包含在内，无需分开运行。整树项数随版本分支每次集成变化，以命令的实际输出为准，不在本 README 固定。

### 9.3 类型样例与检查器说明

- 类型样例位于 `python/tests/files/typing_assertions.py`（使用标准库 `typing.assert_type` 与 `StandardJsonValue`/`StandardFileOutcome` 泛型标注、`narrow_outcome_sample` 按 `kind` 判别分支窄化访问），`test_typing_assertions.py` 在运行时执行 `check_callable_types()`（全部合法输入）与三分支窄化，并用 AST 核对 `assert_type` 数量（>=12）与全部必需公开名覆盖，另用 `typing.get_type_hints` 核对 4 函数 + 4 方法解析后的参数与返回类型。
- 按 A02 约定未额外引入 mypy/pyright 依赖；PEP 695 `type` 语句为 Python 3.12+ 标准类型语法，mypy>=1.11 / 新版 pyright 可直接静态检查。

### 9.4 测试包组织与相对导入

按 Controller 规则已创建 `python/tests/files/__init__.py`（内容仅一行 docstring），测试目录是包；测试文件对辅助模块一律使用相对导入（`from . import helpers`、`from . import typing_assertions` 等），不使用裸名 `import helpers`。测试没有跳过或预期失败的用例，也未设置任何警告过滤器。
