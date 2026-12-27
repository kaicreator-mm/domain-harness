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
`decode`（:141-178）、`unavailable`（:6）、`count`（:39）、`begin_model_plan` /
`end_model_plan` / `model_plan`（:12-19）、`register_model_json` / `is_model_json` /
`consume_model_json` / `consumed_model_origin`（:20-36）、`turns` 登记表（:8）与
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
- **端点规范化**：`new URL(...).href` 口径（小写 scheme/host、去 http 80/https 443 默认端口、
  去点段、空路径补 `/`）；含用户名/密码/fragment/query 拒绝；非 https 仅允许
  `127.0.0.1`/`[::1]`/`localhost`。
- **用量**：openai 读 `prompt_tokens`/`completion_tokens`/`total_tokens`；anthropic 读
  `input_tokens`/`output_tokens` 且仅当 `cache_creation_input_tokens` /
  `cache_read_input_tokens` 三个字段都在场才相加 input（部分输入不冒充完整总量）；
  `total < input/output` 或 `total != input+output` → `MODEL_USAGE_INVALID`。
- **续接校验**：accepted turn 按对象身份 + `profile/runId/scopeId/stamp/prefix` 五字段全等
  （`t.profile !== p` 是引用相等）；不匹配即 `MODEL_FOREIGN_TURN`，在任何凭据/HTTP 之前。
- **能力门**：声明能力超出 `features` 在编码线协议之前拒绝（`MODEL_UNSUPPORTED_FEATURE`）；
  strict json 的 schema 有根类型/键白名单/required 覆盖检查（`MODEL_SCHEMA_UNSUPPORTED`）。

## 已解释差异（Python 严格、TS 宽松；或语言机制差异）

1. **`ModelTurn` 用冻结 dataclass 而非 dict**：它是 `turns`/提案登记的 TS `WeakMap` 键，
   必须对象身份 + 可弱引用；dict 不可弱引用、按值相等会混淆两个不同轮次。`json`
   在 TS 是可选属性（无键），这里以 `None` 表示同一状态。
2. **WeakMap 登记表以 `id()` 为键并持强引用**：`turns`/`planning`/`proposals` 三表都持有
   被键对象的强引用（杜绝 id 复用）；清理经由可弱引用宿主的 `weakref.finalize`
   （`ModelTurn` 是 `weakref_slot` dataclass；宿主不可弱引用时条目随进程存活）。
   **绝不以值相等为键**——两个相等但不同的 JSON 值是两个不同的提案，`is_model_json` /
   `consume_model_json` 按对象身份判定（tests/model/test_semantics.py 有相等副本反例）。
3. **`capture_profile` 返回 `MappingProxyType`** 对应 TS `Object.freeze`；
   features/limits 同样冻结。
4. **端点规范化**：TS 用 WHATWG `URL.href`；Python 以 `urllib.parse` + 显式规则复现
   本合同涉及的子集（小写 scheme/host、默认端口、点段、空路径）；`http://127.0.0.1:99999/…`
   这类端口越界按 TS `new URL` 抛错处理为 `MODEL_INVALID_ENDPOINT`。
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

## 参照与手工期望交叉核对

- 参照录制：`python/tests/model/ts/record.mjs`（薄 CLI；`--sdk` 必填或环境变量
  `DH_TS_SDK`，无本机默认路径）+ `ts/scenarios.mjs`（227 条，8 族；含 ECMAScript trim / UTF-16 计量边界 5 条）+ `ts/doubles.json`
  （A01 内置 7 个 + 族级 `fake-uuid`）。`ts/uuid-source.mjs` 在进程内任何 `node:crypto`
  的 ESM 导入之前打补丁（Node 对内置具名导出在首次 ESM 导入时快照），把
  runId/scopeId/requestId 的 `randomUUID` 源替换为确定序列 `m-uuid-<n>`；消耗点：
  ManagedRuntime.runId（workflow-managed-runtime.ts:278）、scope.id（:591）、
  runManaged ScopeLifetime.id（native-workflow-composition.ts:887,114）、根上下文临时
  生命周期的 id+runId（:534,114,122）、模型 entry.id（:357）。Python 侧重放装置在
  `python/tests/model/_driver.py` 做等价 monkeypatch（同一序列；经探针与栈追踪核对，
  两端消耗位置一一对应）。
- **首录与修正**：草稿区（`prep/M01`）的首录没有保留在 git 历史里、修正也没有
  CORRECTION 注记；正式工位按协议顺序重新走了一遍四步提交——**首录使用初版手工期望与
  最终版录制器**（提交 B：`2de8310e`，a/b sha
  `a0bcce760afa8745bf911e1753883365736684b2e9caa9b7120a19c17b63ed5d`，222 条，
  `manual_mismatch` 45 条原样保留），随后独立提交修正（提交 C：`54f23cd9`，45 条
  逐一追加 `CORRECTION:`，写明原值与依据的 file:line），再用修正版期望重录
  （提交 D：`c1fc1c56`，a/b sha
  `319183dad0b6afe83f0bb48b54bce1b45442874e5e4e321e2ed772e52a9b10c7`，`manual_mismatch`
  空）。提交 B 与提交 D 的 222 条 `expected` 经比对逐条完全相同（只有被修正条目的
  `manual`/`digest` 不同）。
- **trim / UTF-16 边界扩展**（两步协议）：A″ `a85a1fe6`（场景 +5 条 + 初版手工期望，
  先于录制）→ B″ `c4fe08d4`（首录 227 条，`manual_mismatch` 空，a/b sha
  `ac5eba0858acea25559742eedd2c685b1190825c8e96dc06683c8f6c2a6d4614`）。原 222 条记录
  在所有字段上与提交 D 逐条相同；5 条新用例（`model-wire-openai/tool-name-bom-only` /
  `tool-name-nel-only` / `tool-name-fileseparator-only` /
  `tool-name-emoji-utf16-bytes-over-limit` / `call-id-bom-only`）插入在序列中段。
  族直方图：`model-profile` 43、`model-wire-openai` 72、`model-wire-anthropic` 31、
  `model-capabilities` 12、`model-limits` 13、`model-usage` 17、`model-plan` 6、
  `model-run` 33。
- 测试交叉核对：`tests/model/test_reference_integrity.py::test_live_manual_file_equals_embedded_manual_exactly`
  做「活文件 ↔ 记录内嵌 manual」逐条精确比对（含 note、键集合不多不少、条数 =
  `manual_total`、重算不符清单 = `manual_mismatch`），并以改 value、改 note、删顶层键、
  多顶层键四种负例自证。
- 回环替身：TS 端 Node `http.createServer`；Python 端 `tests/model/_harness.py`
  asyncio 流式服务。端口不进记录；`authorization`/`x-api-key` 值投影为 `<redacted>`，
  假凭据固定为 `test-credential` 标记。

## 验证入口与实测数字

- `python -B -m pytest -q -p no:cacheprovider python/tests/model/`：**283 passed，0 警告**
  （Python 3.13.12 与 3.12.13 同数。逐文件条数：test_reference 233、
  test_reference_integrity 10、test_semantics 29、test_surface 7、test_typing 4）。
- 整树一次收集：**5557 passed**（版本分支 `a9592cd8` 的 5274 + 本模块 283；
  Python 3.13.12 与 3.12.13 各一次，均 0 警告）。
- oracle：`python -B -m pytest -q -p no:cacheprovider python/validation/oracle/`
  **238 passed**。
- 参照重放：227 条逐条 `diff_observation == []`；双录 a/b 逐字节相同
  （sha256 `ac5eba0858acea25559742eedd2c685b1190825c8e96dc06683c8f6c2a6d4614`）；
  `python -m dh_oracle.manifest`：`equal: true`、`manual_total: 227`、
  `manual_mismatch: []`。
