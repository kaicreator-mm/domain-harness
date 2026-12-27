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
| `ModelTurn` | `ModelTurn` | 冻结 dataclass（`weakref_slot`），见已解释差异 1 |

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
- **端点规范化**：`new URL(...).href` 口径（WHATWG 主机解析：IPv6 RFC 5952 压缩、
  IPv4 前导零八进制/十六进制/短格式/n=1 整段、IDNA、主机百分号解码——详见已解释差异 8）。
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

1. **`ModelTurn` 用冻结 dataclass 而非 dict**：它是 `turns`/提案登记的 TS `WeakMap` 键，
   必须对象身份 + 可弱引用；dict 不可弱引用、按值相等会混淆两个不同轮次。`json`
   在 TS 是可选属性（无键），这里以 `None` 表示同一状态。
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
8. **端点主机解析的 WHATWG 对齐**（RV-M01-1）：`_wire.py _normalize_url` +
   `_host_to_ascii` + `_parse_ipv6` + `_parse_ipv4` + `_percent_decode_host` +
   `_idna_label_with_eszett` 实现了 WHATWG 主机解析的以下子集（以 Node v22.23.3
   `new URL(...).href` 实测为准）：
   - **IPv6**：RFC 5952 压缩（最长零段 >= 2 组压缩为 `::`）、小写十六进制、
     IPv4 映射段以十六进制组输出（`[::ffff:127.0.0.1]` → `[::ffff:7f00:1]`，
     **非点分**——Node 实测确认）、zone id（`%25eth0`）拒绝。
   - **IPv4**：前导 `0` 八进制（`027.0.0.1` → `23.0.0.1`）、`0x` 十六进制
     （`0x7f.1` → `127.0.0.1`）、十进制、末段可超 255（短格式 `127.1` → `127.0.0.1`）、
     n=1 时整段即 32 位地址、超范围（`0x7fffffffffffffff`、`999.999.999.999`）拒绝。
   - **IDNA（`ß` 有界修正）**：`_idna_label_with_eszett` 对 NFKC+小写后含 U+00DF 且
     其余非 ASCII 字符均为 nameprep 恒等的标签，跳过 IDNA2003 的 `ß→ss` 折叠，
     直接 punycode 编码（与 Node UTS46 非过渡模式一致）。已对齐：`straße` →
     `xn--strae-oqa`、`ßß` → `xn--zcaa`、`βß` → `xn--zca95l`、`straße-1` →
     `xn--strae-1-3va`。参照用例：`endpoint-idna-eszett-*` 系列。
   - **IDNA 2003 vs UTS46 实测矩阵**（✓ 一致 / ✗ 不一致；TS = Node v22.23.3
     `new URL().hostname`，Python = `_wire.py _host_to_ascii`，行号见上述函数名）：

     | 输入 | Node | Python | 一致 | 原因 |
     |---|---|---|---|---|
     | `straße` | `xn--strae-oqa` | `xn--strae-oqa` | ✓ | ß 有界修正 |
     | `ßß` | `xn--zcaa` | `xn--zcaa` | ✓ | ß 有界修正 |
     | `βß` | `xn--zca95l` | `xn--zca95l` | ✓ | ß 有界修正（nameprep(β)=β 恒等） |
     | `straße-1` | `xn--strae-1-3va` | `xn--strae-1-3va` | ✓ | ß 有界修正 |
     | `STRASSE`（全大写 ASCII） | `strasse` | `strasse` | ✓ | ASCII 小写化 |
     | U+1E9E（大写 ß） | `ss` | `xn--…`（经 NFKC→ß 走 punycode） | ✗ | UTS46 将 U+1E9E 映射为 ss 而非保留 ß；Python NFKC 先行产生 ß |
     | `ς`（final sigma U+03C2） | `xn--3xa` | `xn--4xa` | ✗ | UTS46 将 ς 映射为 σ（U+03C3）再 punycode；Python nameprep 不做此映射 |
     | `Σς`（Σ+ς） | `xn--3xab` | `xn--4xaa` | ✗ | 同上 |
     | `ab\u00ADcd`（软连字符 U+00AD） | `abcd` | `abcd` | ✓ | 两者均移除软连字符 |
     | `a\u200Dbc`（ZWJ） | 解析失败 | `abc` | ✗ | UTS46 对含 ZWJ 的域名报解析错误；Python 移除 ZWJ 继续处理 |
     | `a\u200Cbc`（ZWNJ） | 解析失败 | `abc` | ✗ | 同 ZWJ |
     | `\u0301abc`（组合尖音符在前） | 解析失败 | `xn--abc-jdc` | ✗ | UTS46 禁止组合字符开头；Python 允许 |
     | `\uFF41\uFF42`（全角 ab） | `ab` | `ab` | ✓ | NFKC 兼容分解 |
     | `\uFB00`（ff 连字） | `ff` | `ff` | ✓ | NFKC 兼容分解 |
     | 🚀 | `xn--158h` | `xn--158h` | ✓ | 非映射符号直接 punycode |
     | 64 ASCII 字符 | 保留 | UnicodeError→保留 | ✗ | Python idna 编码器限制 63 字符；ASCII 64 字符 Node 接受、Python nameprep 拒绝（有界修正不覆盖 ASCII-only 标签） |
     | 64 ü | `xn--tdaaa…` | UnicodeError→保留 | ✗ | 同上（Python idna 63 字节限制） |
     | `-abc` / `abc-` | 保留 | 保留 | ✓ | WHATWG 允许连字符首尾 |
     | `123`（纯数字） | 保留（IP 解析） | IP 解析 | ✓ | ends_in_number 触发 IPv4 解析 |

     以上 ✗ 行均为「IDNA 2003（`encodings.idna`）与 UTS46 非过渡模式」的规则差异，
     触发条件明确（各 ✗ 行的原因列），无静默拒绝——Python 在这些情况下保留原样标签
     或使用 IDNA2003 映射结果（均为可解析的有效域名，仅与 Node 的 href 不同）。
     两端 file:line：TS `packages/domain-harness/src/model-wire.ts:44-46`（`new URL` 调用）；
     Python `python/src/domain_harness/model/_wire.py` 的 `_host_to_ascii` 函数（IDNA 分支）。
   - **与 B07 `http/_url.py` 的并行实现**：`_wire.py` 的主机解析与 B07 的
     `_url.py` 是两处独立实现（B07 IPv6 不做 RFC 5952 压缩、IPv4 不做 WHATWG 归一、
     IDNA 用标准库 IDNA 2003）。差异已另行登记，后续卫生轮可评估合并。
9. **提案寿命绑定 turn（RV-M01-5）**：TS 的提案表以 json 值对象为 WeakMap 键；
   Python 的 JSON 值是 dict/list（不可弱引用），提案寿命只能绑定在承载它的 turn 上
   （`_wire.py` `register_model_json` 的 `finalize(turn, …)`）。可观测条件：调用方保留
   `turn.json` 而丢弃 turn 时，TS 条目仍活、Python 已清。唯一消费者 W03 持有 turn 本身
   （`model-wire.ts:20-22` / `_wire.py register_model_json`）。

## 参照与手工期望交叉核对

- 参照录制：`python/tests/model/ts/record.mjs`（薄 CLI；`--sdk` 必填或环境变量
  `DH_TS_SDK`，无本机默认路径）+ `ts/scenarios.mjs`（**257 条，8 族**；含 ECMAScript
  trim / UTF-16 计量边界 5 条、WHATWG 端点主机解析 24 条、eszett IDNA 4 条）+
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

## 验证入口与实测数字

- `python -B -m pytest -q -p no:cacheprovider python/tests/model/`：**325 passed，0 警告**
  （Python 3.13.12 与 3.12.13 同数。逐文件条数：test_reference 263、
  test_reference_integrity 10、test_r2_fixes 12、test_semantics 29、
  test_surface 7、test_typing 4）。
- 整树一次收集：**6145 passed**（合并版本分支 `828aed975a1d4adb1d8b38dbe133279252aaaf9f`
  后的基线 + 本模块；Python 3.13.12 与 3.12.13 各一次，均 0 警告）。
- oracle：`python -B -m pytest -q -p no:cacheprovider python/validation/oracle/`
  **238 passed**。
- 参照重放：257 条逐条 `diff_observation == []`；双录 a/b 逐字节相同
  （sha256 `a6c44582d2dbe76f387ce1be50a64e52a32256733ac0638a0145f07b44c4c130`）；
  `python -m dh_oracle.manifest`：`equal: true`、`manual_total: 257`、
  `manual_mismatch: []`。
