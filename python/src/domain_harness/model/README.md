# domain_harness.model — M01 模型协议（Issue #1969）

移植 `packages/domain-harness/src/model-contract.ts` / `model.ts` / `model-wire.ts`
（TS 基线 `7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`，与本工位 `packages/` 一致）。
受控单轮模型 Element：不自动执行工具、不持久化、不重试；凭据只进
`authorization`（`Bearer <凭据>`）或 `x-api-key` 头，不进日志、事件或错误文本。

## 根导出（API.tsv M01，`__all__` 恰为 7 项）

| Python 名 | TS 名 | 映射形态 |
|---|---|---|
| `ModelElement` | `ModelElement` | class（运行值）；实例方法 `generate(root, request)` → awaitable 六态 Outcome |
| `ModelProfile` | `ModelProfile` | `TypedDict`（调用方构造；`thinking`/`tokenField`/`anthropicVersion` 为 `NotRequired`） |
| `ModelRequest` | `ModelRequest` | `TypedDict` |
| `ModelToolDescription` | `ModelToolDescription` | `TypedDict` |
| `ModelToolCall` | `ModelToolCall` | `TypedDict` |
| `ModelToolResult` | `ModelToolResult` | `TypedDict` |
| `ModelTurn` | `ModelTurn` | 冻结映射（可弱引用），见已解释差异 1 |

内部非根导出（W03 消费模型提案来源校验、D04 读取编解码合同；语义逐条对应 TS 行号）：
`capture_profile`（model-wire.ts:40-56）、`prepare`（:61-124）、`usage`（:126-139）、
`decode`（:141-178）、`unavailable`（:6）、`count`（:39）、`JS_TRIM_CHARS`（ECMAScript
空白集合常量，`_text` 内 `s.strip` 用）、`begin_model_plan` / `end_model_plan` /
`model_plan`（:12-19）、`register_model_json` / `is_model_json` / `consume_model_json` /
`consumed_model_origin`（:20-36）、`turns` 登记表（:8）与
`set_prepared_request_reader(fn, *, context_check=None)`（D04 晚绑定注入点，等价
TS `let generatePrepared + static {}`；M01 不导入 `domain_harness.memory`）。

## 失败通道

- `generate` 返回六态 Outcome；模型侧失败一律
  `{"status": "FAILED", "reason": {"code": <MODEL_*>, "message": "Model request did not complete"}}`
  （model.ts:12）。执行函数裁决顺序：取消 → 上下文过期 → 凭据抛错/形状非法
  （`MODEL_CREDENTIAL_FAILED`，可重试标记）→ HTTP 状态码
  （3xx `MODEL_REDIRECT`、429 `MODEL_RATE_LIMIT`（可重试）、401/403 `MODEL_AUTH_FAILED`、
  ≥500 `MODEL_PROVIDER_FAILED`（可重试）、其余 `MODEL_HTTP_FAILED`）→ 响应字节超限
  `MODEL_BYTE_LIMIT` → 解码失败（`parse_json` 的 `MODEL_INVALID_JSON` 等 `MODEL_*` 原样透传）
  → 用量超 `MODEL_OUTPUT_OVERRUN`（并停掉托管时钟）→ 再查取消（`MODEL_CANCELLED`）
  与超时（`MODEL_TIMEOUT`，可重试）→ 其它异常 `MODEL_EXECUTION_FAILED`。
- 会话/托管层的拒绝（`MODEL_INVALID_REQUEST`、`MODEL_ATTEMPT_INVALID` 等由
  `managed_model_call` 前置校验产生）message 为 'Managed workflow did not complete'；
  动作层失败的 message 为 'Model request did not complete'——两层 message 归属不同，
  不得混用。
- 取消/超时/停止/未验证/会话验证拒绝绝不折叠成 COMPLETE；工具建议（`calls`）只是数据。

## 关键语义核对（TS 行号）

- **请求体字节**（`prepare`）：逐片段先 `debit`（`JSON.stringify` 的 UTF-8 字节数）再入列，
  anthropic 先扣 `system`；键序固定——openai `model,messages,[tools],[thinking],tokenField,
  [response_format]`，anthropic `model,messages,[tools],[thinking],max_tokens,[system],
  [output_config]`；`prefix = JSON.stringify({system, messages})` 在 assistant 检查点
  **不含**本条 wire。`str()` 长度/字节界先于 `debit`（超限 user 文本是
  `MODEL_INVALID_JSON` 而非 BYTE_LIMIT）；键名也计费（`JSON.stringify(k)+2`）。
- **端点规范化**：`new URL(...).href` 口径（WHATWG 主机解析：special scheme 前置
  （`\` 等同 `/`、去 TAB/LF/CR）、禁止域名码点、UTS46 映射 + 有效性/ContextJ/Bidi、
  ACE 校验、IPv4/IPv6、fail-closed——详见已解释差异 8 与 `tests/model/host_diff/`）。
  含用户名/密码/fragment/query 拒绝；非 https 仅允许 `127.0.0.1`/`[::1]`/`localhost`。
- **用量**：openai 读 `prompt_tokens`/`completion_tokens`/`total_tokens`；anthropic 读
  `input_tokens`/`output_tokens` 且仅当 `cache_creation_input_tokens` /
  `cache_read_input_tokens` 三个字段都在场才相加 input（部分输入不冒充完整总量）；
  `total < input/output` 或 `total != input+output` → `MODEL_USAGE_INVALID`。
- **续接校验**：accepted turn 按对象身份 + `profile/runId/scopeId/stamp/prefix` 五字段全等
  （`t.profile !== p` 是引用相等）；不匹配即 `MODEL_FOREIGN_TURN`，在任何凭据/HTTP 之前。
- **能力门**：声明能力超出 `features` 在编码线协议之前拒绝（`MODEL_UNSUPPORTED_FEATURE`）；
  strict json 的 schema 有根类型/键白名单/required 覆盖检查（`MODEL_SCHEMA_UNSUPPORTED`）。

## 已解释差异

1. **`ModelTurn` 是冻结映射**。dataclass 保存属性访问及弱引用，dict 子类以身份比较和散列。
   映射的 `calls` 是只读 list，属性 `.calls` 保留 tuple 视图。未解析时映射省略 `json`，
   显式 null 具有 `json` 键，两种情况读取属性均为 None。真实协议回包的嵌套 JSON 在
   decode 时冻结；显式构造的测试轮保留注入提案身份。只有已登记的同域轮可续接。
2. **WeakMap 登记表以 `id()` 为键**：`turns`/`planning`/`proposals` 三表以 `id()` 为键，
   可弱引用对象经 `weakref.finalize` 自动弹出（与 TS WeakMap 键亡条目亡一致）；
   不可弱引用对象（如测试里的普通 dict）持强引用 + 进程级存活。
   **绝不以值相等为键**——两个相等但不同的 JSON 值是两个不同的提案，`is_model_json` /
   `consume_model_json` 按对象身份判定（tests/model/test_semantics.py 有相等副本反例）。
3. **`capture_profile` 返回 `MappingProxyType`** 对应 TS `Object.freeze`；
   features/limits 同样冻结。
4. **端点规范化**：TS 用 WHATWG `URL.href`；Python 以 `urllib.parse` + 显式规则复现
   本合同涉及的子集（小写 scheme/host、默认端口、点段、空路径、WHATWG 主机解析）；
   `http://127.0.0.1:99999/…` 这类端口越界按 TS `new URL` 抛错处理为 `MODEL_INVALID_ENDPOINT`。
5. **类型化边界的拒绝**：`ModelProfile.credential` 必须可调用（TS 对非函数在
   capture_profile 抛 `MODEL_INVALID_PROFILE`，Python 相同但由 TypedDict 注解先行约束）；
   `ModelRequest.action` 只接受四个字面量（TS 联合类型）；`ModelToolResult.error` 必须布尔
   （prepare 的 `MODEL_TOOL_CORRELATION`）。TS 因 JS 隐式转换而接受、Python 按注解拒绝的
   输入（如 `boundInputTokens` 为字符串）在 `capture_profile` 同样拒绝——行为一致。
6. **`json` 字段与 `"undefined"` 键怪癖**：TS `wire[p.tokenField!]` 在 tokenField 缺失时
   会写入键 `"undefined"`（`model-wire.ts:120`），仅经未经 capture 的 profile 可达
   （capture_profile 强制 tokenField），生产路径不可达；Python 不复现该怪癖。
7. **托管层与动作层的失败 message 归属不同**（见失败通道）；`MODEL_OUTPUT_OVERRUN`
   会停止托管时钟（native-workflow-composition.ts:383-385），会话信封随之变为
   `UNKNOWN WORKFLOW_STOPPED`（W02 语义，本模块只是如实继承）。
8. **端点解析（主机 + path）按 WHATWG/Node v22.23.3 实测对齐**（RV-M01-1，r2b/r2c）：
   `_wire.py` 的 `_percent_decode_host` / `_domain_to_ascii` / `_uts46_label_valid` /
   `_validate_ace_label` / `_host_to_ascii` / `_normalize_url` / `_serialize_path` +
   生成数据模块 `_uts46_table.py` 按 Node v22.23.3（ICU 78.3，内置 ada）
   `new URL(...)` 的**实测行为**实现——主机（`hostname`）与 href 的 path 序列化都对齐。
   **fail-closed**：任何一步失败（禁止域名码点、UTS46 disallowed、C*/Z* 类、组合标记
   开头、Bidi/ContextJ、ACE 校验、IPv4、空域）一律返回 `None` →
   `MODEL_INVALID_ENDPOINT`；**不存在「保留原样」的兜底**，规范化后的主机名只含
   ASCII。TS 依据是 `model-wire.ts:44-56`：`u = new URL(p.endpoint)`，拒绝
   `username / password / hash / search`，返回 `endpoint: u.href`（冻结 profile 的
   公开字段，也是后续请求使用的 URL）。
   - **path 口径（r2c）**：`(T)` basic URL parser 第一步——整串首尾的 C0 控制字符与
     空格剥离（CPython `urlsplit` 只 lstrip 不剥尾，显式实现）；`(D)` 点段按 URL
     Standard「path state」处理，`%2e` / `.%2e` / `%2e.` / `%2e%2e`（大小写不敏感）
     参与匹配，`%2e%2e%2e` / `%252e` 是普通段，`/..//v1/…` → `//v1/…`；`(P)` path
     序列化按 path percent-encode set（U+0000–0020、> U+007E 按 UTF-8、大写十六进制、
     `" < > ` { }`；`^ | ' [ ]` 与既有 `%` 序列原样保留；孤立代理码点编为 U+FFFD）。
     query / fragment 按 WHATWG 的 query（special 额外编码 `'`）/ fragment
     percent-encode set 序列化，**空 `?`/`#` 标记保留进 href**（`u.search === ''`
     在 captureProfile 门里为假值可通过，Node 实测一致）。`captureProfile` 的
     `pathname.endsWith(...)` 判断用规范化后的 pathname（剥离 + 点段折叠 + 编码后），
     不是原始串。
   - **path 的 Node 特有怪癖（按实测与 ada 源码保真）**：ada 的
     `parse_prepared_path` 有一个 **trivial-path 捷径**——路径含 `.` 但首个 `/.`
     之后既不是串尾也不是 `.`/`/` 时，整条路径**原样保留**、完全不做点段处理
     （`//.|/a/.` → `//.|/a/.`、`/0/.a2[/v1/..` → 原样）；fast 分支里 EOF 双点段且
     path 以 `/` 结尾时直接返回、EOF 双点段且 path 为空时返回 `/`；slow 分支在
     **编码后的段**上做点段判定。两端 file:line：TS
     `packages/domain-harness/src/model-wire.ts:44-56`；Python
     `_wire.py` 的 `_normalize_url` / `_serialize_path`（fast/slow/trivial 三分支 +
     `_path_signature`，行内注释标注对应 ada 源码）。
   - **不可达形态（无需对齐，captureProfile 两端都拒绝）**：带非空 query / 非空
     fragment / userinfo 的 `href`（`?x` / `#x` / `user:pw@` →
     `MODEL_INVALID_ENDPOINT`）；参照用例 `model-endpoint-path/path-*-rejected`
     系列钉住该拒绝。
   - **实现结构**（与 Node 自带 ada 的算法逐步对应）：纯 ASCII 整域走快路径——只
     小写化 + `xn--` 校验，不做 UTS46/Bidi/Joiners（`a+`、`ab--cd`、`a"b` 因此被
     接受，与 Node 一致）；非 ASCII 域先整域映射（逐码点 `NFC(NFKC(c).casefold())`
     + 四个非过渡覆盖 `ß`/`ς`/`。`/`｡` + 生成表删除 ignored、拒绝 disallowed 残余
     与 C*/Z*）→ 整域 NFC → 按点分标签（。．｡ 在映射阶段变成 `.`，引入新标签）；
     `xn--` 标签做 ACE 校验（严格 punycode 解码 → 映射稳定性 → NFC 稳定性 →
     非空 → 解码结果过同一套有效性检查；`xn--`、`xn--a` 拒绝，`xn--a-` 接受）；
     其余非 ASCII 标签过有效性检查（组合标记开头 = ada combining 表；ContextJ =
     Joining_Type/virama 表；Bidi = ada 版 RFC 5893）再 punycode 编码；**无 DNS
     长度限制**（63/64/100 个 `ü` 都给出 punycode）；「以数字结尾」判定在
     domain-to-ASCII **之后**（`²`→`2`→`0.0.0.2`；阿拉伯-印度数字不被映射 →
     punycode，不是 IPv4）；IPv4 number 解析按现行 WHATWG 文本（`0x`→`0.0.0.0`、
     `09` 拒绝、前导 `0` 八进制、末段短格式 `127.1`→`127.0.0.1`）；IPv6 保留
     RFC 5952 压缩与「IPv4 映射段以十六进制组输出」的实测口径。
   - **例外表出处与验收**：`_uts46_table.py`（含 `pins_data.py`、抽样钉
     `test_host_diff.py`）由 `tests/model/host_diff/generate_tables.py` 生成——
     生成器 fail-closed 校验 Node 探针输入的 SHA-256（探针可复跑：本轮重录的
     cp / cp2 / 语料输出与 Controller 提供的参考录制逐字节一致）；按两基探针
     （`a<cp>`、`ا<cp>`）对每个码点分类，并验证映射近似与 Node 在全部
     1,112,024 个可解码码点上**逐码点全等**（mapping-diffs=0）。Bidi / Joining /
     virama / 组合标记表逐字节取自 Node v22.23.3 自带 ada 的常量表
     （nodejs/node `deps/ada/ada.cpp`）；`_ADA_BIDI_NONE_RANGES`（141 段、11,139
     个码点）是 ada 的 Bidi 方向表（Unicode 13.0 快照）中缺席的已赋值码点——ada
     对它们返回 NONE，RTL/LTR 允许集都不含 NONE，含它的 RTL 标签在该处被拒；
     `_ADA_BIDI_CLASS_OVERRIDES` 钉住七个 ada 与 Python unicodedata 15.x 类别不同
     的码点（U+1171E / U+1734 = NSM、U+1D6C1/U+1D6FB/U+1D735/U+1D76F/U+1D7A9 = L）。
   - **验收数字**（穷举差分，Python 3.13.12 与 3.12.13 双跑，**分歧全为 0**）：
     单码点（`<cp>`）1,112,024；双基（`a<cp>`、`ا<cp>`）1,112,024；语料 119；
     Bidi 代表组合（24 个代表 = 22 个 Bidi 类 + L/EN 各一个第二代表，
     长度 2–3 全组合 14,400 条，长度 1 由单码点列覆盖）；随机多字符 25,000；
     ContextJ 上下文 890；**path 两位置**（`https://a.example/v1/<cp>/chat/completions`
     与 `https://api.example.com/v1/chat/completions<cp>`，含孤立代理）
     1,114,112；**path 结构固定集**（Controller 81 条剔除 captureProfile 不可达后）
     78；**path 随机池** 20,000。复跑命令见 `tests/model/host_diff/README.md`。
   - **残余清单：空**。穷举差分未发现任何行为分歧——不存在「已解释但未对齐」的
     条目。两点维护性说明（非分歧）：(a) ada 的 Bidi 表停在 Unicode 13.0，未来
     Python 的 unicodedata 再新增已赋值码点时需重跑 `generate_tables.py` 把新的
     「ada 缺席」码点补进 `_ADA_BIDI_NONE_RANGES`（生成器对参考哈希 fail-closed，
     换 Node 构建须有意识地更新出处常量）；(b) Node 的 URL 解析把 special scheme
     冒号后的连续 `//`/`\\` 折叠进 authority（`https:///x` → 主机 `x`）、
     `https:x` 同样把 `x` 当主机——`_normalize_url` 前置步骤已复现。
   - **Node 特有怪癖（按实测保真，非分歧）**：Bidi LTR 分支的循环**不含**最后一个
     非 NSM 字符，其行内「结尾必须 L/EN」检查是死代码 → R/AL/AN 只允许出现在
     标签末尾（`aا` 接受、`aاa` 拒绝）；首字符非 L 的含 R/AL/AN 标签一律按 RTL
     规则评估（`١`、`١ا` 因此被接受）；RTL 的 EN/AN 互斥按先后出现双向检查
     （`١2`、`ا١2` 拒绝，`a2١` 因首字符 L 走 LTR 分支而接受）；ContextJ 在首个
     joiner 处短路返回整标签结论（`virama+ZWJ` 之后哪怕还有非法 joiner 也接受，
     `क्‍ष` → `xn--11b2ezcw70k`）；ZWJ 仅在 virama 前缀下接受，ZWNJ 需要前接
     Joining_Type L/D 且后接 R/D（`beh+ZWNJ+teh` 接受、`alef+ZWNJ+*` 拒绝）。
     两端 file:line：TS `packages/domain-harness/src/model-wire.ts:44-46`；
     Python `python/src/domain_harness/model/_wire.py` 的 `_domain_to_ascii` /
     `_uts46_label_valid` / `_normalize_url`（行内注释逐条标注对应 ada 语义）。
   - **与 B07 `http/_url.py` 的实现关系（HYG3b C1 起合并为单一事实源）**：主机解析与
     special-scheme 路径序列化已整体迁入 `http/_host.py`，`_wire.py` 按名再导入（B07 的
     旧「IPv6 不压缩 / IPv4 不归一 / IDNA 2003」范围实现已随之消除）。R2 对两端再跑
     href 差分（`new URL(x).href` ↔ `_normalize_url(x)["href"]`，语料 = http 侧两张
     148,221 条矩阵）：`\` 路径形态 0 分歧（ada 的 path_signature 算在原始路径上，
     含 `\` 不走 trivial 捷径——`_normalize_url` 只在 slashes/authority/终结分隔符区
     做 `\`→`/`，path 内容的 `\` 原样交给 `_serialize_path`；query/fragment 区的 `\`
     不转换，Node 实测 `'https://h?\q'` 的 href 保留 `\q`）。已登记（非本轮缺陷、
     合同层不可达）的残余：**userinfo 形态的 href 两侧不同**——`_normalize_url` 产出的
     href 不含 `user@` 前缀（Node 保留，23 条：`https://user@example.com/` 类），且
     `https://[::1]@evil/x` 两侧一拒一收；这些输入全部被 `capture_profile` 的
     `urlsplit(endpoint_value).username or .password` 门拒绝（`MODEL_INVALID_ENDPOINT`，
     实测 23/23），href 值在合同上不可观测，登记不修。
   - **改正上版登记的两处错误**：「64 ASCII 字符」实测两端一致保留（原表写 ✗——
     Node 与本实现都原样保留 64 字符纯 ASCII 标签）；`ς` 一行的原因写反——
     `xn--3xa` 解码是 ς（Node **保留** ς），把 ς 折成 σ 的是上一版 Python 用的
     nameprep/casefold（本版以覆盖表保留 ς）。
9. **提案寿命绑定 turn（RV-M01-5）**：TS 的提案表以 json 值对象为 WeakMap 键；
   Python 的 JSON 值是 dict/list（不可弱引用），提案寿命只能绑定在承载它的 turn 上
   （`_wire.py` `register_model_json` 的 `finalize(turn, …)`）。可观测条件：调用方保留
   `turn.json` 而丢弃 turn 时，TS 条目仍活、Python 已清。唯一消费者 W03 持有 turn 本身
   （`model-wire.ts:20-22` / `_wire.py register_model_json`）。

## 参照与手工期望交叉核对

- 参照录制：`python/tests/model/ts/record.mjs`（薄 CLI；`--sdk` 必填或环境变量
  `DH_TS_SDK`，无本机默认路径）+ `ts/scenarios.mjs`（**304 条，10 族**——profile 73 /
  wire-openai 72 / wire-anthropic 31 / capabilities 12 / limits 13 / usage 17 / plan 6 /
  run 33 / endpoint-host 27 / endpoint-path 20，与 `reference/manifest.json` 的
  `records`/`families` 实测一致；含 ECMAScript
  trim / UTF-16 计量边界 5 条、WHATWG 端点主机解析 24 条、eszett IDNA 4 条、
  model-endpoint-host 27 条）+
  `ts/doubles.json`（A01 内置 7 个 + 族级 `fake-uuid`）。
  `ts/uuid-source.mjs` 在进程内任何 `node:crypto` 的 ESM 导入之前打补丁（Node 对内置
  具名导出在首次 ESM 导入时快照），把 runId/scopeId/requestId 的 `randomUUID` 源替换为
  确定序列 `m-uuid-<n>`；消耗点：ManagedRuntime.runId（workflow-managed-runtime.ts:278）、
  scope.id（:591）、runManaged ScopeLifetime.id（native-workflow-composition.ts:887,114）、
  根上下文临时生命周期的 id+runId（:534,114,122）、模型 entry.id（:357）。
  Python 侧重放装置在 `python/tests/model/_driver.py` 做等价 monkeypatch（同一序列；
  经探针与栈追踪核对，两端消耗位置一一对应）。
- **首录与修正**（四步协议）：草稿区（`prep/M01`）的首录没有保留在 git 历史里、
  修正也没有 CORRECTION 注记；正式工位按协议顺序重新走了一遍四步提交——
  **首录使用初版手工期望与最终版录制器**
  （提交 B：`2de8310e`，a/b sha `a0bcce760afa8745bf911e1753883365736684b2e9caa9b7120a19c17b63ed5d`，
  222 条，`manual_mismatch` 45 条原样保留），
  随后独立提交修正（提交 C：`54f23cd9`，45 条逐一追加 `CORRECTION:`，写明原值与
  依据的 file:line），再用修正版期望重录
  （提交 D：`c1fc1c56`，a/b sha `319183dad0b6afe83f0bb48b54bce1b45442874e5e4e321e2ed772e52a9b10c7`，
  `manual_mismatch` 空）。提交 B 与提交 D 的 222 条 `expected` 经比对逐条完全相同
  （只有被修正条目的 `manual`/`digest` 不同）。
- **trim / UTF-16 边界扩展**（两步协议）：A″ `a85a1fe6`（场景 +5 条 + 初版手工期望，
  先于录制）→ B″ `c4fe08d4`（首录 227 条，`manual_mismatch` 空，a/b sha
  `ac5eba0858acea25559742eedd2c685b1190825c8e96dc06683c8f6c2a6d4614`）。
  原 222 条记录在所有字段上与提交 D 逐条相同。
- **WHATWG 端点主机解析扩展**（两步协议 + fix）：fix `2dfc64c9`（`_href_or_none` 重写）
  → fix `0666822c`（capture_profile 环回检查改用规范化 host）→
  A′ `0776acd1`（场景 +24 条端点主机解析参照用例 + 初版手工期望，先于录制）→
  B′ `9d4762cc`（重录 251 条，`manual_mismatch` 空，a/b sha
  `19bc0da08db8117bca3b5118d2bf076392d490a058866065bf81e2d6d52d1c93`）。
  原 227 条记录在所有字段上与提交 D 逐条相同。
- **eszett IDNA 扩展**（两步协议 + fix）：fix `099cd910`（`_idna_label_with_eszett`
  有界修正）→ A″ `29e84f2c`（场景 +4 条 eszett IDNA 用例 + 初版手工期望）→
  A″ 修正 `96bea57b`（2 条 straße/straße-1 punycode 编码与 Node 不同，移出参照、
  改为 Python 语义测试）→ B″ `c2b57b70`（重录 253 条，`manual_mismatch` 空，a/b sha
  `5f50124f384e76bad565864533efcc39bdf0098f3c118d2c3d085b97060e2846`）→
  A‴ `acc427f4`（恢复 straß/straß-1 手工期望 + 新增 straße/straße-1 参照用例）→
  B‴ `9a6726f2`（重录 257 条，`manual_mismatch` 空，a/b sha
  `a6c44582d2dbe76f387ce1be50a64e52a32256733ac0638a0145f07b44c4c130`）。
  族直方图：`model-profile` 73、`model-wire-openai` 72、`model-wire-anthropic` 31、
  `model-capabilities` 12、`model-limits` 13、`model-usage` 17、`model-plan` 6、
  `model-run` 33。
- **端点主机解析扩展（r2b）**（两步协议）：fix `38f0384d` + `bc50fabb`（差分工具
  `tests/model/host_diff/` 与按 Node 实测重做的 `_wire.py` + 生成表
  `_uts46_table.py`）→ A⁗ `623ef755`（场景 +27 条 `model-endpoint-host` 用例 +
  初版手工期望，先于录制，`reference/` 不动）→ B⁗ `3ead316c`（两个独立
  Node `v22.23.3` 进程各录一次，284 条，a/b 逐字节相同，sha256
  `a87a619e62e94e2a65cb6c1979abe38bdca356fa93ccb3fc3f3ab170f2672f93`，
  `manual_mismatch` 空——27 条初版期望与录制全部一致，无 CORRECTION）。
  原 257 条按 id 逐条逐字节相同、相对顺序不变。族直方图：`model-profile` 73、
  `model-wire-openai` 72、`model-wire-anthropic` 31、`model-capabilities` 12、
  `model-limits` 13、`model-usage` 17、`model-plan` 6、`model-run` 33、
  `model-endpoint-host` 27。
- **endpoint path 扩展（r2c）**（两步协议 + 红→绿）：工具 `f0eb68ac`（path 两位置
  穷举探针 + 固定集 + 随机池 + PATH_PINS）→ A-5 `1890db96`（场景 +20 条
  `model-endpoint-path` + 初版手工期望，先于录制，`reference/` 不动）→
  B-5 `b45bbcb9`（在**未修候选**上录制：两个独立 Node 进程，304 条，a/b 逐字节
  相同，sha256
  `ecc2d0d4352305ecc55827296267ef193f449c231bd54fd751761160c81fb341`，
  `manual_mismatch` 空——20 条初版期望与录制全部一致）→ **红**：B-5 提交态跑
  Python 重放，20 条新用例中 12 条失败（(T) 尾随剥离 3 条、(P) 编码 3 条、
  (D) %2e 点段 3 条 + 首部 `/..//` 1 条、空 `?`/`#` 标记 2 条）→ fix `ba72cbdf`
  （`_normalize_url`/`_serialize_path` 按 ada 逐行移植）→ **绿**：304 条全部重放
  通过。原 284 条按 id 逐条逐字节相同、相对顺序不变。族直方图：`model-profile` 73、
  `model-wire-openai` 72、`model-wire-anthropic` 31、`model-capabilities` 12、
  `model-limits` 13、`model-usage` 17、`model-plan` 6、`model-run` 33、
  `model-endpoint-host` 27、`model-endpoint-path` 20。
- 测试交叉核对：`tests/model/test_reference_integrity.py::test_live_manual_file_equals_embedded_manual_exactly`
  做「活文件 ↔ 记录内嵌 manual」逐条精确比对（含 note、键集合不多不少、条数 =
  `manual_total`、重算不符清单 = `manual_mismatch`），并以改 value、改 note、删顶层键、
  多顶层键四种负例自证。
- 回环替身：TS 端 Node `http.createServer`；Python 端 `tests/model/_harness.py`
  asyncio 流式服务。端口不进记录；`authorization`/`x-api-key` 值投影为 `<redacted>`，
  假凭据固定为 `test-credential` 标记。

## 变异自证

第一轮（5 个，全部 DETECTED）：

| 变异 | 被抓住的测试 |
|---|---|
| response_format 提到 tokenField 前 | `test_semantics.py::test_prepare_key_order_and_thinking_and_formats` |
| anthropic input 缺 cache 字段也相加 | `test_semantics.py::test_usage_settlement_openai_and_anthropic` |
| decode 跳过 finish_reason 检查 | `test_reference.py::test_ts_reference_replay[model-wire-openai/finish-length-truncated]` |
| nonlocal 缺失（接纳前缀不入登记表） | `test_reference.py::test_ts_reference_replay[model-run/openai-tool-continue]` |
| `text()` 改回 `str.strip()` | `test_semantics.py::test_wire_text_trim_follows_ecmascript_whitespace_set` |

第二轮（10 个，全部 DETECTED）：

| 变异 | 被抓住的测试 |
|---|---|
| pending tool-call 守卫移除 | `test_r2_fixes.py::test_prepare_pending_tool_calls_at_end_rejected` |
| manifest families ≠ 直方图 | `test_r2_fixes.py::test_manifest_families_is_record_scenario_histogram` |
| IPv6 压缩移除 | `test_reference.py::test_ts_reference_replay[model-profile/endpoint-ipv6-all-zero-compressed]` |
| IPv4 八进制→十进制 | `test_reference.py::test_ts_reference_replay[model-profile/endpoint-ipv4-octal-23-nonloopback]` |
| IDNA 编码移除 | `test_reference.py::test_ts_reference_replay[model-profile/endpoint-idna-uts46-oebb]` |
| turns finalize 移除 | `test_r2_fixes.py::test_turns_registry_releases_weakly_referenced_turns` |
| unavailable 改回 plain dict | `test_r2_fixes.py::test_unavailable_is_immutable_mapping` |
| tools 非 dict 守卫跳过 | `test_r2_fixes.py::test_prepare_tools_with_non_dict_rejected_as_model_invalid_json` |
| capture_profile 环回检查改回原始 host | `test_semantics.py::test_capture_profile_normalizes_endpoint_like_whatwg` |
| 非 BMP 长度改回码点数 | `test_semantics.py::test_wire_text_length_measured_in_utf16_units_and_bytes` |

第三轮（主机解析重做，10 个，全部 DETECTED；逐条「应用 → 跑整个 tests/model 套件
→ 还原 → 确认恢复全绿」，每行给代表测试与该次失败数）：

| 变异 | 被抓住的测试（代表） | 失败数 |
|---|---|---|
| 去掉禁止码点检查 | `test_host_diff.py::test_node_measured_key_cases[a%25b]`（另有 range-edge pins 与参照 `host-percent-encoded-percent-rejected`） | 12 |
| 恢复「失败 → 保留原样」兜底 | `test_host_diff.py::test_node_measured_range_edge_pins[*]` + `test_ts_reference_replay[model-endpoint-host/host-georgian-capital-rejected]` 等 | 27 |
| 去掉 ACE 校验 | `test_host_diff.py::test_node_measured_key_cases[xn--a]` + `test_ts_reference_replay[model-endpoint-host/host-ace-bare-rejected]` | 5 |
| 去掉组合标记开头检查 | `test_host_diff.py::test_node_measured_key_cases[\u0301abc]`（另有 range-edge pins） | 9 |
| 把所有组合标记都拒绝（上一版 attempt1 的错误） | `test_host_diff.py::test_node_measured_key_cases[e\u0301]` + `test_ts_reference_replay[model-endpoint-host/host-nfd-eacute]` | 14 |
| 恢复 63 字节限制 | `test_ts_reference_replay[model-endpoint-host/host-u-63-label]`、`…host-u-64-label` | 5 |
| IPv4 数字解析把 `09` 当十进制 | `test_host_diff.py::test_node_measured_key_cases[09]` + 参照 `host-octal-invalid-digit-rejected` | 3 |
| 去掉 Bidi 规则 | `test_host_diff.py::test_node_measured_key_cases[a\u0627a]`（另有 range-edge pins 与多个 Bidi 关键用例） | 10 |
| 把 `ς` 折成 `σ` | `test_ts_reference_replay[model-endpoint-host/host-final-sigma]`、`…host-sigma-final-sigma` | 4 |
| 去掉映射后的二次 NFC | `test_ts_reference_replay[model-endpoint-host/host-nfd-eacute]`（NFD 分解不再组合 → punycode 不同） | 4 |


第四轮（endpoint path，6 个，全部 DETECTED；逐条「应用 → 跑整个 tests/model 套件
→ 还原 → 确认恢复全绿」，每行给代表测试与该次失败数）：

| 变异 | 被抓住的测试（代表） | 失败数 |
|---|---|---|
| 去掉尾部剥离（(T)） | `test_host_diff.py::test_node_measured_path_pins[…0x20…]` + 参照 `path-trailing-space-accepted` 等 | 11 |
| 编码集合去掉 `{` / `}` | `test_host_diff.py::test_node_measured_path_pins[…0x7B/0x7D…]` + 参照 `path-brace-encoded` | 4 |
| 不编码非 ASCII | `test_host_diff.py::test_node_measured_path_pins[…0x7F…、代理、非 BMP…]` + 参照 `path-nonascii-encoded` | 17 |
| 把 `^` 也编码（过度编码） | `test_host_diff.py::test_node_measured_url_structure[v1/%2e%2e/a^b/…]`（慢分支才能观测到） | 1 |
| 不把 `%2e%2e` 当点段 | `test_host_diff.py::test_node_measured_url_structure[v1/%2e%2e/…]` + 参照 `path-pct-encoded-dot-double` | 5 |
| endsWith 改回原串（href）判断 | `test_ts_reference_replay[model-endpoint-path/path-empty-query-kept]`、`…path-empty-fragment-kept` | 2 |

## 验证入口与实测数字

- `python -B -m pytest -q -p no:cacheprovider python/tests/model/`：**876 passed，0 警告**
  （Python 3.13.12 与 3.12.13 同数。逐文件条数：test_reference 310、
  test_reference_integrity 10、test_r2_fixes 12、test_semantics 29、
  test_surface 7、test_typing 4、test_host_diff 504）。
- 整树一次收集：**7004 passed**（版本分支 `version/python-v0.1.0@1f96e237dd97611e2fc8eb95d1a8e4765de00663`
  合并后的树 + 本模块；Python 3.13.12 与 3.12.13 各一次，均 0 警告）。
- oracle：`python -B -m pytest -q -p no:cacheprovider python/validation/oracle/`
  **238 passed**。
- 穷举差分（`tests/model/host_diff/`，最终 HEAD 复跑）：单码点 1,112,024、
  双基 1,112,024、语料 119、Bidi 代表组合 14,400、随机多字符 25,000、
  ContextJ 上下文 890、path 两位置 1,114,112、path 结构固定集 78、
  path 随机池 20,000——分歧全为 0（3.13 与 3.12 双跑）。
- 参照重放：304 条逐条 `diff_observation == []`（红→绿：其中 20 条
  `model-endpoint-path` 在 B-5 提交态对未修候选为红，fix 后全绿）；双录 a/b
  逐字节相同（r2c sha256
  `ecc2d0d4352305ecc55827296267ef193f449c231bd54fd751761160c81fb341`，r2b 为
  `a87a619e62e94e2a65cb6c1979abe38bdca356fa93ccb3fc3f3ab170f2672f93`）；
  `python -m dh_oracle.manifest --reference python/tests/model/reference --whitelist
  python/tests/model/ts/doubles.json`：`equal: true`、`manual_total: 304`、
  `manual_mismatch: []`。
