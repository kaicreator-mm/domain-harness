# domain_harness.codec — D01 持久合同与绑定（Issue #1975）

移植固定 TS 基线 `7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5` 的三个文件（对照行号见各 docstring）：

- `packages/domain-harness/src/durable-contract.ts` —— 限额与策略、定义 pin、`DurableReply`
  结果通道、`DurableErrorCode` 全集与合同类型
- `packages/domain-harness/src/durable-codec.ts` —— 规范化 JSON、编解码、确定性摘要、
  `DurableRebindManifest`、定义摘要与 `bindDurableDefinition`
- `packages/domain-harness/src/durable-artifact.ts` —— 工件引用身份、登记 runner 与引用核验

`durable-contract.ts` 文件尾部的 `durableConnectionOptions` / `registerDurableConnection` 等
SQLite 接线属 D03 机制，其 Python 等价物已由 B05 放在 `domain_harness.database`，本模块不重复实现。

## 公开接口与类型映射（API.tsv 49 项 = `__all__`）

运行值 3：`DurableRebindManifest`（类，静态 `definition_digest` / `declare`）、
`default_durable_store_limits`、`validate_artifact_reference`（async）。类型 46：TS `interface`
/ `type` 映射为 `TypedDict`（对象形状）、`Literal` 别名（封闭字符串联合）或 `Protocol`
（带方法/属性的合同，`DurableValueCodec`、`DurableDeclarationRegistry`、`WorkflowMemoryAccess`、
`TrustedHostPolicy`、`OperationAdapter`、`WaitSource`、`MemoryField`）。TS 判别联合
`DurableReply<T>` 收敛为 `AcceptedReply | RejectedReply` 两个 `TypedDict` 的并集。

模块内其余为非根导出的内部接缝，供 D02/D03/D04 按「依赖指向已完成前置」导入（包属性可导入、
不进 `__all__`）：`resolve_durable_limits`、`intersect_durable_limits`、`canonical_policy`、
`policy_digest`、`decode_policy`、`snapshot_definition_pin`、`definition_pin_digest`、
`accepted`、`rejected`、`canonical_durable_json`、`encode_durable_value`、
`decode_durable_value`、`durable_digest`、`inspect_rebind_manifest`、`memory_only_manifest`、
`registered_memory_domain`、`lookup_registered_memory_domain`、`lookup_operation_adapter`、
`registered_operation_adapter`、`registered_wait_source`、`lookup_wait_source`、
`lookup_persistent_slot`、`lookup_slot_by_token`、`lookup_occurrence_declaration`、
`definition_manifest_digest`、`describe_definition`、`bind_durable_definition`、
`artifact_identity`、`attach_durable_artifacts`，以及伴生类型 `WorkflowMemoryAccess`、
`PersistentChild`、`PersistentSlot`、`PersistentActor`、`PersistentRegion`、
`AcceptedReply`、`RejectedReply`、`OperationObservationCommitted`、`OperationObservationUnknown`、
`DURABLE_ERROR_CODES`、`LIMIT_KEYS`、`PIN_KEYS`。

## 失败通道

- 结果通道永远是普通对象 `{kind: "accepted", value}` / `{kind: "rejected"|"unknown", code}`
  ——不是异常、不是工作流六态。拒绝不抛异常（`test_semantics.py` 逐码钉住 25 个错误码都是
  `rejected` 运行值）。
- 受信声明非法抛普通 `Error('DH_DURABLE_INVALID_DEFINITION')`；重复登记 runner 抛
  `Error('DH_ARTIFACT_SCOPE')`。Python 侧是 `name='Error'`、无自有字段的异常类
  （`_contract._InvalidDefinitionError` / `_artifact._ArtifactScopeError`），TS 参照的
  `throw` 观察逐字段一致（name/message/fields）。
- `DurableErrorCode` 全集 25 个码是合同数据；D01 表面真正产生的是 `INVALID_DEFINITION` /
  `PIN_MISMATCH` / `CODEC_INVALID` / `BOUND_EXCEEDED` / `STORE_CORRUPT` / `ARTIFACT_STALE` /
  `CONTROL_STOPPED`，其余 18 个码只能作为 `rejected(code)` 的运行值钉住（产生路径属
  D02/D03/D04），本模块没有伪造它们的产生路径。

## 关键语义核对（与 TS 源码逐行对齐）

- **规范化 JSON**（`_codec.canonical_durable_json` ← `durable-codec.ts:18-79`）：显式工作栈；
  每处理一个值 `visited += 1`，`visited > maxJsonItems` 或 `depth > maxDepth` → BOUND_EXCEEDED；
  非有限数与 `-0` → CODEC_INVALID；稠密数组（自有键数 = 长度 + 1，含自有 `length`）否则
  CODEC_INVALID；`__proto__` / `prototype` / `constructor` 键 → CODEC_INVALID；对象键按默认
  `.sort()` 即 **UTF-16 码元序** 升序输出（astral 代理对排在 U+E000..U+FFFF 之前——
  `utf16_sort_key` 用码元元组排序，Python 码点排序会把 astral 放到最后）；输出无空白；
  `max_bytes` 预算按 UTF-8 字节记账（`append` 逐段记账，先查剩余额再入账）。
  **bounds 实参门**（A2 / RV-D01-8，对齐 TS `durable-codec.ts:19` 的属性读取）：
  先判 `maxBytes`，再读 bounds——null / undefined → 裸 `TypeError`（V8 文案按 Node
  22.23.3 实测：`Cannot read properties of null (reading 'maxDepth')` / undefined 版）；
  其它非对象（str / num / bool / 函数 / Map 等价物）或缺键 → 属性 undefined →
  BOUND_EXCEEDED；带三键的对象 / 数组（属性形态，TS `Object.assign([], {…})` 镜像）→
  accepted。encode / decode 路径：null bounds 的 TypeError 被捕获 → CODEC_INVALID；
  非 null 非对象的 BOUND_EXCEEDED 原样返回（两端实测一致）。
- **maxBytes 上界**：TS 读 `buffer.constants.MAX_LENGTH`（本 Node v22.23.3 构建为
  2^53-1）；Python 把 `MAX_LENGTH = 2**53 - 1` 作为冻结合同常量（`_js.py`），超过即
  BOUND_EXCEEDED。`buffer.constants.MAX_STRING_LENGTH`（Node v22.23.3 实测
  `require('buffer').constants` → **536870888 = 2^29 − 24**）钉为 `MAX_STRING_LENGTH`；
  `MAX_STRING_LENGTH`。
- **摘要**：`sha256(...).update(text)` 对 **UTF-8 字节** 求摘要、小写十六进制；孤立代理项按
  U+FFFD 替换（Node `Buffer` 语义，`base.utf8_bytes`）。前缀串与 `\0` 分隔：
  `dh-store-policy-v1\0`、`dh-definition-pin-v1\0`、`dh-rebind-manifest-v1\0`、
  `dh-definition-codec-manifest-v1\0`。
- **pin 摘要**按 pinKeys **插入序** stringify（`snapshot_definition_pin` 按
  `durable-contract.ts:224-227` 的 pinKeys 序构造冻结对象，`definition_pin_digest` 对其做
  `JSON.stringify`）——输入键序无关（参照 `codec-pin/digest-key-order-insensitive`）。
- **`unchanged()` 按 `Object.is` 语义**（`snapshotOwn`/`snapshotArray` 的「未变更」检查，
  `durable-codec.ts:155/:172`）：**原始值按值、对象按身份**——str 与 `JsBigInt` 按值比较
  （运行时拼出的等值新串、相等 BigInt 判等，`_js.same_value`），跨类型恒 false，其余对象
  按身份；manifest 级由 `test_snapshot_own_equal_value_reassignment_accepted` /
  `test_snapshot_array_equal_value_reassignment_accepted` 钉住。
- **定义摘要**不含自身的 codecManifestDigest 字段，也不含应用部署的可变配置
  （`durable-codec.ts:477` 注释）；`describe_definition` 校验顺序照源码：pin.schemaVersion==1
  → snapshotDefinitionPin → state codec id/version 对 pin → manifest inspect → memory 记录
  描述 → continuations → initialize/control 同步 → completion → native limits 3 键 →
  durableLimits 按 workflow 解析 → maxDepth 交叉 → terminalReads → operationRecovery →
  descriptor 规范化。
- **`registered_*` 按对象身份、`lookup_*` 按 id/key**：`original is domain` 等全部用 `is`；
  相同 id/pin 的新对象被拒绝（参照 `codec-rebind/registered-memory-identity`）。
- **清单身份**：清单以对象身份登记进模块私有弱引用表（TS `WeakMap`，Python
  `weakref.WeakKeyDictionary`）；非本进程签发的清单对象 → INVALID_DEFINITION。
- **六态与失败通道**：本模块不产生六态；`UNKNOWN` 只作为 `DurableReply` 的 kind 之一由
  上游使用，`rejected`/`unknown` 都不抛异常。

### `trim()` 与字符串口径（#1986 CTRL-OBS-7）

ECMAScript `trim()` 的空白集合 ≠ Python `str.strip()`：JS 去掉 U+0009–U+000D、U+0020、
U+00A0、U+1680、U+2000–U+200A、U+2028、U+2029、U+202F、U+205F、U+3000、U+FEFF，**不**去
U+0085 与 U+001C–U+001F；Python `strip()` 相反。本模块在 `_js.py` 定义私有 `JS_TRIM_CHARS`
与 `js_trim`，所有 TS `x.trim()` 校验（pin 字段非空、声明 key 非空、continuation 名、
operationRecovery slot、artifact key）一律 `x.strip(JS_TRIM_CHARS)`。
`test_semantics.py::test_js_trim_set_differs_from_python_strip` 与
`test_pin_string_fields_use_js_trim_and_utf8_bytes` 钉住 U+FEFF、U+0085、U+001C–U+001F、
非 BMP（emoji）四类边界：改回 `strip()` 后 U+FEFF 用例与 U+0085/U+001C 用例双向翻转即失败。
字符串长度口径：本模块的三份 TS 输入（durable-contract / durable-codec / durable-artifact）
**没有字符串 `.length` 调用点**——源码里全部 `.length` 都是数组长度或键计数，不涉字符串长度；
「字符串长度按 UTF-16 码元（`base.utf16_length`）、不使用 `len()`」是本仓库的通用口径，
供后续模块（含字符串 `.length` 调用点的）遵循，本模块先按此口径自守。键字节与预算按 UTF-8
字节（`base.utf8_byte_length`，孤立代理项计 3 字节）。TS `v.length <= 1024` 一类量的是原串
还是裁剪后串：本模块涉及的两处（pin 字段 `!v.trim()`、artifact key `!!v.trim()`）都只做
「裁剪后非空」判断，原串长度不做上限，字节上限单独用 `Buffer.byteLength` 判断，与源码一致。

### `undefined ≠ null`（#1986 RV2-W02-3 / RV-I02-1）

TS 的 `!== undefined`、`=== undefined` 与可选字段「键缺失」在 Python 里用
`base.is_undefined`（哨兵 `UNDEFINED`）判断，不写成 `is not None` / `is None`；JSON `null`
是显式提供的值，按 TS 源码走它自己的路径。三向对照的用例：

- `canonical_durable_json`：`{"a": null}` 接受（`{"a":null}`）；`{"a": UNDEFINED}` 拒绝
  （undefined 不是 JSON 值）；键缺失（`{}`）接受。
- `artifact_identity`：`digest` 键缺失 → 接受；`digest` 显式 null → ARTIFACT_STALE
  （TS `x.digest !== undefined` 对 null 为真，`key(null)` 失败）。
- `resolve_durable_limits`：override 显式 null → INVALID_DEFINITION；缺失（undefined）→
  纯 base 合并。
- 例外（Controller 裁定）：TS 声明为 `void` 的宿主回调，Python 返回 `None` 就是 void——
  `DurableRebindManifest.declare` 的 build 返回 `None`（或 `UNDEFINED`）即「未返回值」，
  不要求宿主返回哨兵；`None` 只在「数据」上表示 JSON null。

## 已解释差异（Python 侧与 TS 的可观察差异，含两端行号）

1. **普通对象判定**（TS 大量 `Reflect.ownKeys` + 属性描述符拒绝访问器/非枚举/Proxy/非普通
   原型，`durable-codec.ts:123-135`、`durable-contract.ts:153-155`）：Python 只接受**精确**
   `dict` 与**精确** `types.MappingProxyType`（按类型同一性判定），以及**自有类属性**
   （`cls.__dict__`，不沿 MRO 继承）标记 `__dh_frozen_mapping__ = True` 的 dict 子类
   （SDK 内部四个冻结记录类：本模块 `_Frozen`、`database._durable._FrozenOptions`、
   `region._common._Frozen`、`region._capabilities._HybridBinding`——TS `Object.freeze`
   后普通对象在仓库里的既有表达；HYG5 起为显式标记，不再是 `__module__` 前缀约定）。
   该标记是**开放显式 opt-in**：任何在自有类体里声明 `__dh_frozen_mapping__ = True` 的
   dict 子类都会被接纳（不限于 SDK 四类）；「相对基线只收紧不放宽」指的是**未声明该
   新标记的既有类型**——对它们，候选接受集是基线的真子集（伪造 `__module__` 前缀、
   四类的用户子类、opt-out 子类、冒名 `mappingproxy` 全部收紧）。
   这四类的任何用户子类（继承标记或 opt-out `= False`）、伪造 `__module__` 前缀的、
   按 `__name__` 冒名 `mappingproxy` 的调用方 dict 子类一律拒绝；调用方自定义 dict
   子类、`tuple`、`dataclass`、`Mapping`/`Sequence` 协议实例一律按对应的
   INVALID_DEFINITION / CODEC_INVALID 处理。TS 场景里的 Proxy、getter 对象、类实例、Symbol
   在 Python 用「非普通对象」等价物镜像（`codec_test_support._NotPlain`），同一失败码、同一
   观察投影。
2. **稀疏/带额外键的数组**（`durable-codec.ts:61` 稠密检查）：Python 精确 `list` 永远稠密，
   稠密检查仍按源码移植但对精确 list 不会触发；场景的稀疏数组、带额外键的数组用 list 子类
   镜像（在数组类型门被拒，同一 CODEC_INVALID），`new Array(1e8)` 用恰好越过条目额度的精确
   长 list 镜像（同一 BOUND_EXCEEDED 判定行）。
3. **`bool` 先于 `int`**：Python `bool` 是 `int` 子类，所有数字判定先排除 `bool`
   （`_js.safe_integer` / `is_js_number`），TS `typeof true === 'boolean'` → 非 number。
4. **JSON.parse 差异**（`durable-codec.ts:89`）：Python `json.loads` 接受 `NaN`/`Infinity`
   字面量而 TS `JSON.parse` 抛错——两者最终都归 CODEC_INVALID / STORE_CORRUPT（NaN 经
   规范化的非有限数拒绝），观察等价；重复键两端都是后者胜。
5. **`WeakMap` 与不可弱引用键**（`durable-artifact.ts:19`）：runner 登记表以 `id(root)` 为
   键、弱引用尽力而为（普通 `dict` 根不可弱引用时持强引用，detach/覆盖时清理）；TS
   `WeakMap` 由 GC 兜底。登记/重复登记/分离/查询的可观察行为一致。
6. **返回冻结对象**：TS 返回 `Object.freeze` 的对象；Python 用拒绝写入的 dict 子类
   （`_js._Frozen`）表达，`Object.isFrozen` 投影为真。冻结是浅冻结，与 TS 一致。
7. **TS 场景用例 `codec-canonical/reject-date`**：TS 传 `new Date(0)`；Python 镜像传 TV 还原
   的 `datetime`——两者都在「非普通对象」处 CODEC_INVALID。
8. **`maxDepth` 为 Date 时的 `ToPrimitive`（Python 更严方向）**：TS 的 `Date` 经
   `Date.prototype.valueOf`（`ToPrimitive` hint number）转成数值——Node v22.23.3 实测
   `intersectDurableLimits({...base, maxDepth: new Date(50000)}, base)` → `Math.min(50000, 64)`
   → **accepted maxDepth=64**；Python 镜像的 `datetime` 没有数值转换（`valueOf` 缺失、
   `__str__` 不是数值字面量 → NaN）→ **rejected BOUND_EXCEEDED**。Python API 没有 Date
   类型，`datetime` 是 TV wire 的解码形态而非合同输入（限额合同只承载整数值），镜像
   「`datetime` → 毫秒时间戳」需要就 naive/aware 与时区语义另行立约，且限额表面从不合法
   地接收 Date——故按类型化边界记为已解释差异（方向：Python 更严），不镜像。
   `test_semantics.py::test_intersect_to_number_matrix_matches_node_probe` 的扩展矩阵行
   `date` 记录同一实测。
9. **无 Symbol 类型（RV-D01-3）**：JS `ToNumber(Symbol())` / `Symbol` 参与关系比较抛
   `TypeError: Cannot convert a Symbol value to a number`（Node 实测）；Python 无 Symbol
   类型，等价镜像（任意无 `valueOf`/`toString` 的对象）走 NaN → `BOUND_EXCEEDED`
   （拒绝方向一致、异常形态不同）；TV wire 没有 Symbol 载体（`UNSUPPORTED_VALUE`），
   参照无法表达该形态，故记为已解释差异（sv2 探针的 `sym` 行 Python 侧无对应）。

### `Math.min` / `ToNumber`（`intersect_durable_limits`，按 ECMAScript 文法移植）

`intersect_durable_limits` 逐键取较小值走 JS `Math.min` 语义，`_js.js_min` 恒返回**数字**
（第一轮曾返回原值导致字符串 `"50"` 被放回 result 而被误拒——已修）；任一侧转出 NaN 即
NaN，`+0`/`-0` 平局取 `-0`。`_js.to_number` 按 ECMAScript `ToNumber`：`undefined`/缺失 →
NaN、`null` → 0、布尔 → 0/1、数字原样、`JsBigInt` → 抛 `TypeError("Cannot convert a BigInt
value to a number")`（ToNumber 对 BigInt 的同步 TypeError，Node 22.23.3 实测
`Math.min(5n)` 原始输出 `TypeError: Cannot convert a BigInt value to a number`——
`Cannot mix BigInt and other types, use explicit conversions` 是 `5n + 1` 这类算术混用
的文案，不是 ToNumber 的；穿出 `intersect_durable_limits`，与 TS 一致）、字符串按 `StringNumericLiteral` 文法（首尾
`JS_TRIM_CHARS` 全集裁剪、十进制含符号/指数**只认 ASCII 数字**——`re` 的 `\d` 与
`float()` 会接受 Unicode 数字而 TS 不接受，r3 修正并钉住阿拉伯-印度数字 U+0663 与全角
U+FF11 U+FF10、`0x`/`0o`/`0b` 无符号整数字面量、`Infinity` 带符号、空串 → 0；
`1_0`/`inf`/`nan`/`1e` → NaN）、数组 → `Array.prototype.toString`（null/undefined →
空串、嵌套递归）→ 字符串文法、其它对象 → `ToPrimitive` hint number（`valueOf()` 原始值
优先、成员存在但不可调用则跳过，否则 toString 步——成员**存在但不可调用**或调用结果
为对象 → 抛 `TypeError("Cannot convert object to primitive value")`（V8 文案，Node
实测）；成员缺席 → `str(value)` 镜像继承的 `Object.prototype.toString`；用户回调抛出的
异常**原样穿出**——JS 语义、`intersectDurableLimits` 无 try/catch）。用 Controller 的
22 形态矩阵（`defaultDurableStoreLimits()` 副本换 `maxDepth`，Node v22.23.3 实测）逐项
钉住：`test_semantics.py::test_intersect_to_number_matrix_matches_node_probe`——第一轮
13 个分歧（13 个误拒 + `"inf"` 1 个误收）全部收敛；r3 扩展矩阵（54 字符串文法 + 20 容器/
对象/数字形态）74 项两端一致（除第 8 条 Date 已解释差异与镜像夹具的异常类型名）；
r4b toString 成员形态 5 项两端一致（见验证节）。不可表示的形态（不实现，登记）：
`Object.create(null)` 无 toString 继承 → TS 抛 TypeError，Python 侧该形态无从构造；
数组带自有 `valueOf` 成员 → Python 精确 `list` 不能挂属性。

## 参照与手工期望交叉核对

- 场景 321 条、9 族（codec-contract 27 / codec-canonical 63 / codec-digest 21 / codec-pin 27 /
  codec-limits 55 / codec-value 25 / codec-rebind 46 / codec-definition 34 / codec-artifact
  23）；双录 a/b 逐字节相同，现行 sha256（HYG5 F 组重录后）
  `c90c4f9e0459149efc14a5975634e413dc09b79f091bcaf003a8347f76997fb7`（Node v22.23.3 win32 x64）。
- 手工期望 321 条（每条 `note` 带源码行号依据），**先于首次录制提交**（提交
  `1ac134018635d4a8946285be7105cd777a2bf4f6`）。首录（提交
  `adcbaee5aa1eb740fbfec8b74cb2b4c778e74496`）原样保留 49 条与 TS 观察不符的期望，
  `manifest.manual_mismatch` 逐条列出；CORRECTION 提交（
  `c25c9152e76d163055299a8dd271859a4841e770`）只改 `manual/expectations.json`，每条修正的
  `note` 追加 `CORRECTION:`（写明原值与 durable-contract.ts / durable-codec.ts 行号依据）；
  重录（提交 `01cb950784e01a9cc250d15449cd2629b0da6e36`）后 `manual_mismatch: 0`。
  首录与重录的 321 条 `expected` 逐条完全相同，只有被修正条目的 `manual` / `digest` 不同
  （提交外比对脚本证明，输出存于任务临时区记录）。
- **HYG5 F 组（RV-D01-5）**：两条 digest 场景（`codec-digest/policy-digest-override` /
  `codec-digest/decode-value-full`）的输入 `maxReturnItems: 10 → 100`（10 在 store 级交叉
  约束 `durable-contract.ts:176` 先被判 BOUND_EXCEEDED，用例名与覆盖不符；100 使其真正
  走到摘要 / decode）。协议留痕：A′ `6abc8742`（场景 + 手工期望）→ B′（两个独立 Node
  进程重录 a/b sha `87be813c…`，含 1 条不符；**B′ 未单独提交**，此处如实补记，不改写
  历史）→ C′ `a2564c78`（只改 `manual/expectations.json`）→ CORRECTION 2 `477844a9`
  （TV num 载荷是 binary64 位串，`1000` 应为 `408f400000000000`）→ D′ `9377ecb5`（a/b
  逐字节相同，`manual_mismatch: []`）。旧 321 条中恰这 2 条变化，其余 319 条逐字节不变、
  顺序不变。**勘误（RV-HYG5-3）**：C′ 注里写 `durable-contract.ts:221 'return resolved'`
  的实际行号是 `:217`；且 `reply()`（`ts/scenarios.mjs:47`）是信封保持投影，不是「再包
  一层」——A′ 的真错误是把 29 键 limits 直接放在顶层 `value`、漏了 DurableReply 外层
  信封。参照记录与注记不为此重动（独立 Review 已用两个全新 Node 进程现录验证逐字节
  相同），在此勘误。
- **草稿区的修正提交混入了场景修复；正式工位按协议顺序重新走了一遍四步提交**（A 场景 +
  初版值手工期望 → B 首录（不符保留）→ C 只改手工期望 → D 重录），首录使用初版值的手工
  期望与最终版场景。与草稿克隆最终参照逐字节相同（`cmp` 等价：同一 sha256）。
- `test_reference_integrity.py`：严格加载、双录字节一致、families 直方图三方交叉
  （manifest.families ↔ 逐条重算 ↔ 冻结期望）、活文件 `manual/expectations.json` ↔ 记录内嵌
  `manual` 的精确交叉核对（逐条结构完全相等含 `note`、键集合不多不少、条数 =
  `manual_total`、重算不符清单 = `manual_mismatch`），并带两条参照变异自证（#1986
  CTRL-OBS-15：改记录期望 → DIGEST_MISMATCH；改 manifest 汇总 → MANIFEST_SUMMARY_MISMATCH）
  与四种活文件负例自证（改 value、改 note、删顶层键、多顶层键都必须失败）。

## 验证入口与实测数字

- 任务入口：`python -m pytest -q python/tests/codec/` → **449 passed，0 警告**
  （test_reference 324 = 321 条参数化逐条 + 双录抽查/族计数/清单覆盖 3；
  test_reference_integrity 10；test_surface 56 = 49 项声明参数化 + 7；
  test_semantics 54；test_typing 5）。
- oracle 入口：`python -m pytest -q python/validation/oracle/` → **238 passed**。
- 整树：`python -m pytest -q python` → 全绿 0 警告（数字见提交记录里的合并后实测）。
- **F1 / F2 退回修复的两端实测（Node v22.23.3 ↔ 候选，Controller `sv2` 探针）**：
  - `Object.is`：运行时拼接等值串（长 1/7/100/4096、CJK、astral）→ 两端全 true；相等
    `JsBigInt`（正/负）→ 两端 true；`5n` vs `5` → 两端 false；manifest 级 `pin`/`id` 等值
    新串 + `tag` 相等 BigInt 重赋 → 两端 accepted 且摘要不变（a0==a1），真改值 → 两端
    `rejected PIN_MISMATCH`（a2）。
  - `v > base[key]`（左 32768，16 行）：null→true / undefined→false / `"50"` `" 50 "` `""`→
    true / `"abc"`→false / `true` `false`→true / `50n` `32767n`→true / `32769n`→false /
    `[]` `[50]` `{valueOf(){return 50}}`→true / `{}`→false——**两端逐项一致**（Symbol 行
    Node 抛 TypeError，Python 无载体，见已解释差异 9）。
  - `resolve` 级 11 行：run/workflow × null、键缺失(undefined)、`maxDepth` null、
    `maxSafeRetries` 0/1 配 null、`"50"`、`50n`、`true`、`{}`、store×null——**处置与值两端
    全部一致**（`50n` 行：`maxRecordBytes: 50n` 作 base，Node 22.23.3 实测
    `resolveDurableLimits(..., 'run')` → **rejected BOUND_EXCEEDED**，候选一致）。
  - r4b `toString` 步成员形态（Node 22.23.3 实测 / 候选一致）：`{toString: 5}`、
    `{valueOf: 5, toString: "x"}`、`{valueOf: () => ({}), toString: 5}` → 两端
    `TypeError("Cannot convert object to primitive value")`（resolve / `js_min` /
    `intersect_durable_limits` 同步抛出）；`{valueOf: 5}` → false；`{valueOf: () => ({}),
    toString(){return "50"}}` → true。
  - 变异自证 5 条（改 → 必须失败 → 还原 → 通过）：删 `same_value` str 分支 → 3 例失败；
    删 BigInt 按值分支 → 2 例失败；`_in_base_gt` 恢复 None→恒假 → 2 例失败；BigInt 改走
    `to_number`（抛 TypeError）→ 2 例失败；`toString` 步两处 TypeError 改回 `str(value)` →
    `test_tostring_member_not_callable_raises` 失败。
- Python 3.12 门禁：同套件在 3.12 真实环境重跑（写集无 3.13 专有标准库 API；
  `typing.is_protocol` / `annotationlib` 等未使用）。

### 参考注释勘误（RV-HYG5-8）

保留既有 321 条手工预期及冻结副本。manual/expectations.json 原第 2676 行的 resolveDurableLimits 对应 durable-contract.ts 146–186 行，第 2919 行末尾的 decodePolicy 对应 209–221 行。BigInt 的 ToNumber 抛 Cannot convert a BigInt value to a number，混合算术使用另一条错误消息。
