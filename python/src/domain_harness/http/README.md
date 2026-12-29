# `domain_harness.http` · B07 HTTP 边界

对应 TS `packages/domain-harness/src/standard-http.ts`（固定基线 `7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`），任务 Issue #1965（L3 B07 卡，AC04 / QA-10 B）。

实现仅使用 Python 标准库（`asyncio.open_connection`、`ssl.create_default_context()`、流式 UTF-8 编解码），不引入任何第三方运行时依赖（不用 `aiohttp`/`httpx`/`requests`），也不通过子进程调用 Node/TS。每次请求使用独立连接，并在返回、异常、超时、取消的所有出口关闭连接（对应 TS `finally` 中 `reader.cancel()` + `releaseLock()` 的关闭语义）。

## 导出与类型

`from domain_harness.http import ...` 提供：

| 名称 | Python 形态 | 说明 |
|---|---|---|
| `HttpElement` | class（公开可构造） | `HttpElement(limits)`；实例公开方法 `request`（`async def`） |
| `HttpLimits` | `TypedDict` | 必填 `requestBytes: int`、`responseBytes: int`、`timeoutMs: int`；可选 `allowTrustedHttp: bool`（`NotRequired`） |
| `HttpRequest` | `TypedDict` | 必填 `url: str`、`method: Literal["GET", "POST"]`；可选 `headers: Mapping[str, str]`、`body: str`（`NotRequired`） |
| `HttpResponse` | `TypedDict` | 必填 `status: int`、`body: str`；返回值为含这两个键的普通 `dict` |
| `request_http` | 模块级 `async` 函数（非 API.tsv 根导出） | TS `requestHttp` 接缝，签名 `request_http(limits, input, signal, model=False)`，供 M01 复用 |

字段名保持 TS 原 camelCase 拼写（L2 §1）；`HttpLimits`/`HttpRequest`/`HttpResponse` 所在模块未使用推迟注解（postponed annotations），运行时 `__required_keys__`、`__optional_keys__` 和 `typing.get_type_hints(..., include_extras=True)` 中的 `NotRequired` 均真实有效。

### `HttpElement(limits)` 构造校验（`standard-http.ts:90-94`）

- `requestBytes`、`responseBytes`、`timeoutMs` 必须是正的安全整数（`1 <= v <= 2^53 - 1`，按 JS `Number.isSafeInteger` 语义：布尔值、`NaN`、`Infinity`、非整浮点、字符串、`None` 一律拒绝；整数值浮点如 `12.0` 视为同一 JS number 并接受）。
- `timeoutMs <= 2147483647`（`2^31 - 1`）。
- `allowTrustedHttp` 只能缺省或为布尔值（`0`/`1`/`"true"`/`None` 均拒绝）。
- 不满足任一条件抛 `HTTP_INVALID_LIMIT`。内部保存一份浅冻结副本（`MappingProxyType` 包装的新 `dict`），不修改调用方字典，后续修改原字典不影响已构造实例。

### 取消信号与优先级

`HttpElement.request(input, signal=base.UNDEFINED)` 的 `signal` 接受：

- 鸭子类型对象：具有布尔/真值 `.aborted` 属性或特性即可（若有协程方法 `async def wait_aborted()` 则事件驱动即时唤醒；无该方法时按 5ms 间隔轮询 `.aborted`，跨协程或跨线程修改均可感知）；
- `asyncio.Event`（`.is_set()` / `.wait()` 语义）；
- 省略、`base.UNDEFINED` 或 `None` 表示无外部信号。

`HttpElement.request` 在入口处先检查外部信号已取消（抛 `HTTP_CANCELLED`，优先于 URL/方法/请求体校验），再建立覆盖「连接 + 发送 + 响应头 + 响应体读取」全周期的总预算计时器（对应 TS `AbortSignal.timeout(timeoutMs)`）。取消与超时通过关闭底层 socket 和中断内部 I/O 任务实现，不会取消调用方自身的 task。若宿主代码直接用 `asyncio.Task.cancel()` 取消 `request` 协程，清理连接后按 asyncio 惯例重新抛出 `asyncio.CancelledError`。

错误优先级与 TS `publicHttpError`（`standard-http.ts:79-83`）一致：

1. 外部信号已取消 -> `HTTP_CANCELLED`；
2. 内部计时器已超时 -> `HTTP_TIMEOUT`；
3. 消息匹配 `^HTTP_[A-Z_]+$`（ASCII 字符、整串全匹配）的 `Exception` -> 保留该错误码；
4. 其它任何内部异常 -> `HTTP_TRANSPORT_FAILED`。

所有公开错误都是 `Exception` 子类实例：`name == "Error"`、`str(exc)` 恰为错误码、`vars(exc)` 为空（无自有可枚举字段）、转换异常处一律 `raise ... from None`（`__cause__ is None`），不会把底层 socket/TLS 错误文本、URL、端口或请求头里的凭据写进 `str`/`repr`/默认 traceback。

`request_http(limits, input, signal, model=False)` 与 TS `requestHttp` 一样**不读取 `limits.timeoutMs`**，其超时完全由传入 `signal` 决定；当传入信号在 `fetch` 阶段取消时直接抛 `HTTP_CANCELLED`（源码第 50 行），不会自行转换成 `HTTP_TIMEOUT`（`HTTP_TIMEOUT` 映射属于 `HttpElement.request` 的 `publicHttpError`）。`model=True` 分支按源码第 51–61 行实现完整（非 2xx 不读内容直接返回 `{status, body: ""}`；无 body 流时抛 `MODEL_INVALID_RESPONSE`），`model=True` 的验收由 M01 负责，B07 只录制与测试 `model=False` 通用路径。响应体中途断开时 `request_http` 抛私有 `_BodyStreamFailure`，而 TS `requestHttp` 在同一场景裸穿底层原始异常——差异仅存在于直接调用模块级函数时，公开面两端同为 `HTTP_TRANSPORT_FAILED`，详见下节第 5 条。

## 协议与边界行为要点

### 可选字段「键缺失 ≠ `null`」（HYG2，CTRL-OBS-10）

TS `...(input.headers === undefined ? {} : {headers: input.headers})`（standard-http.ts:48）与
`limits.allowTrustedHttp !== undefined && typeof … !== 'boolean'`（:93）都以「键缺失 → undefined」
为唯一豁免。Python 取值口径：`input.get("headers", UNDEFINED)` 只把缺失/undefined 当「无头」；
显式 `null`（`None`）是已提供的 HeadersInit → 序列化层非 Mapping → `_ProtocolFailure` →
fetch 相位 `HTTP_TRANSPORT_FAILED`（与 TS undici HeadersInit 转换抛错同码，Node v22.23.3
回环实测 H1/H7），请求不会发出；显式 `undefined` 与键缺失同为无头正常请求（对照用例）。
`allowTrustedHttp: null` 在构造期拒绝（`HTTP_INVALID_LIMIT`，基线已对齐）。
HYG2-A4：HeadersInit 的两种合法形态对齐 undici——record（Mapping）与
sequence<sequence<ByteString>>（内项长度恰 2，否则失败）；键与值经 ECMAScript `ToString`
等价转换（`_js_tostring`：1→`"1"`、null→`"null"`、`{}`→`"[object Object]"`、数组逗号连接
且 null/undefined 元素为空串、`1e21`→`"1e+21"`），非法名/非 latin-1/控制字符仍失败
（Node 回环实测 H1-H22）。
TS 声明为 void 的宿主回调不受此条影响（Controller 裁定）。参照：
`http/headers/null-headers-transport-failed`、`http/headers/undefined-headers-no-headers`、
`http/headers/num-value-tostring`、`http/headers/null-value-tostring`、
`http/headers/sequence-form-pairs` + 语义测试 `test_hyg2_null_shapes.py`。

- **协议与端点**：`https:` 始终允许；`http:` 仅当 `limits.allowTrustedHttp is True` 时允许。按 WHATWG `new URL` 规则做输入预处理（剥离首尾 C0 控制字符与空格、去除所有制表/换行符、特殊 scheme 忽略 `/` 与 `\`、解析 `userinfo`/`port`/IPv6/IDNA/百分号编码路径与查询）。
  - **主机与请求目标的单一事实源（HYG3b C2，CTRL-OBS-9 (2)，RV-B07-4）**：主机解析与
    special-scheme 路径序列化改用与 M01 共享的 `http/_host.py`（Node v22.23.3 内置 ada
    的逐行移植；TS `endpoint()` 即 `new URL(input)`，undici 用 `url.host` 发 Host 头）。
    效果：IPv6 压缩显示（`[0:0:0:0:0:0:0:1]` → `[::1]`，zone id `%` 照 `new URL` 拒绝）、
    IPv4 radix 归一（`127.000.000.001` / `0x7f.1` / `2130706433` → `127.0.0.1`；`09` 拒绝）、
    IDNA 为 UTS46 非过渡 punycode（`ς.de` → `xn--3xa.de`、`straße.de` → `xn--strae-oqa.de`，
    取代旧 IDNA 2003 nameprep；`xn--kha` 等 ACE 映射不稳定标签拒绝）；字面 `%`（`a%25b`）
    与 WHATWG 禁止域名码点同 `new URL` 一致拒绝，而 `a"b`、`a_b`、`a..b` 照 WHATWG 接受
    （旧实现的禁止字符表把 `"` 一并拒绝，已修正）。差分语料第一轮 14,467 条（M01 host_diff
    全部主机用例 + range 边界码点 + 单码点抽样 + http 参照全部 url + userinfo/端口/空 query/
    点段/反斜杠/TAB LF CR/IPv4 radix/IPv6 形态结构矩阵）上主机 / 端口 / 拒绝判定 / 请求
    目标 0 分歧；**R2 又以 148,221 条独立语料复核**（结构矩阵 108,589 条 = 118 主机 × 16
    端口 × 2 scheme + IPv6 53 形态 × 6 端口 + 路径点段 3 段全排列 46³ + 查询 56 × 4 +
    M01 KEY/URL_CASES + http 参照 url + BMP 单码点嵌入；穷举矩阵 39,632 条 = 字母表
    {a,/,.,\\} 长 1–7、{a,/,.,\\,%} 与 {a,/,.,%,2,e} 长 1–5 + IPv6 24 头 × 26 尾），修复
    两类分歧后主机 / 端口 / 拒绝判定 / 请求目标 **0 分歧**（另含 69 行 IPv6 文法表与本仓
    428 形态穷举文法矩阵 k 组 × `::` 位置 × j 组 × IPv4 尾，均 0 分歧）：
    - **R2-1（IPv6 内嵌 IPv4）**：`_parse_ipv6` 按 URL Standard 指针算法重写——`::` 至多
      一次且占一个槽；读到内嵌 IPv4 要求 pieceIndex ≤ 6（`[1:2:3:4:5:6:1.2.3.4]` 接受、
      `[1:2:3:4:5:6::1.2.3.4]` 拒绝）；内嵌 IPv4 用严格 4 段十进制文法（每段 1–3 位、
      无前导零、≤ 255——`::ffff:0x7f.1` / `::ffff:022.1.2.3` / `::1.2.3` / 尾点 / `256` /
      `1234` 首段全拒绝），不再借用主机的 radix `_parse_ipv4`；尾部悬空 `:`（`1:` /
      `::1:` / `1::2:`）拒绝。
    - **R2-2（路径反斜杠）**：ada 的 `path_signature` 算在原始路径上——含 `\` 就不走
      trivial 捷径，慢速分段把 `\` 当 `/`。`parse_endpoint` 与 `_normalize_url` 不再预先
      把路径里的 `\` 换成 `/`（后者只在 slashes/authority/终结分隔符范围内替换，
      `https:\h\x` 形态行为不变）；query/fragment 区的 `\` 不转换（Node 实测
      `'https://h?\q'` 的 href 保留 `\q`）。
  - **请求目标（request line）**：`url.pathname + url.search` 口径——空 query 标记 `…?` 的
    WHATWG `.search` 为 `''`，undici 实发请求行不含 `?`（回环实测 `/p?` → 服务端收到
    `/p`），Python 同样丢弃；ada trivial-path 捷径路径（如 `//.|/a/.`）undici 按原样发送
    （回环实测），B07 现用共享 `_serialize_path` 同样原样保留（旧范围实现会改写尾点段，
    差分抓到后已随 C2 对齐）；含 `\` 的路径同一口径（`/a\b/.a/.` → 请求行 `/a/b/.a/`）。
  - `username` 或 `password` 非空字符串拒绝（因此 `http://user@`、`http://:pw@` 拒绝，而 WHATWG 下两者均为空串的 `http://:@host`、`http://@host` 通过）。
  - `hash` 非空拒绝（带非空 fragment 的 URL 拒绝；末尾裸 `#` 的 WHATWG `.hash` 为 `""`，通过且 fragment 从不发往服务端）。
  - 用户名/密码/fragment/协议/URL 解析任一失败均为 `HTTP_INVALID_REQUEST`，且在打开 socket 之前完成（不触网）。
- **请求方法与请求体**：`method` 严格区分大小写，只接受 `"GET"`、`"POST"`；`GET` 只要 `body` 不为 `undefined` 即拒绝（包括 `body=""`）；`body` 非 `undefined` 时必须是 `str`（`None`/数字/布尔/`bytes` 均 `HTTP_INVALID_REQUEST`）。请求体按 UTF-8 编码计字节（未配对代理项按 U+FFFD 3 字节处理，同 `Buffer.byteLength`），`> requestBytes` 抛 `HTTP_BYTE_LIMIT`（`==` 允许），在连接前拒绝。
- **请求头发送**：头部名大小写不敏感、在线上转小写；头部值按 undici `ByteString` 语义校验（码点 `> 255` 或含 CR/LF/NUL/DEL 等非法字符时在连接前拒绝并映射为 `HTTP_TRANSPORT_FAILED`），latin-1 编码发送并去除首尾 HTTP 空白。
- **重定向与状态**：等价于 `redirect: "manual"`，从不跟随 `301`/`302`/`303`/`307`/`308` 等重定向，原样返回 `status` 和响应体。非 2xx（如 `404`/`422`/`500`）不是传输失败，照常返回 `{status, body}`。
- **响应定界与 `content-length` 预检**（`standard-http.ts:55-62`）：
  - 响应头名大小写不敏感；`content-length` 预检发生在「无 body 判断」**之前**。
  - `204`/`205`/`304` 视为无响应体流（`response.body` 为 `null` 的对应物）：若 `content-length` 缺失、或存在且为纯 ASCII 数字且数值 `<= responseBytes`（允许前导零如 `"005"`、`"0000"`），返回 `{status, body: ""}`；若 `content-length` 超限则先抛 `HTTP_BYTE_LIMIT`（例如 204 带 `Content-Length: 1000` 且 `responseBytes=64`）。
  - `Content-Length` 流严格按声明字节数读取，未到齐长度就 EOF 视为流传输失败（`HttpElement` 映射为 `HTTP_TRANSPORT_FAILED`），不会把截断内容当成功返回。
  - 支持 `Transfer-Encoding: chunked`（含 chunk extension 与 trailer 消耗）、非 chunked `Transfer-Encoding` 及无 `Content-Length` 的关闭连接定界（读到干净 EOF 为正常结束）；`Transfer-Encoding` 与 `Content-Length` 同时出现属于非法分帧。
- **流式字节上限与严格 UTF-8**（`standard-http.ts:63-76`）：
  - 累计响应字节 `bytes` 在每个分片解码**之前**检查，`bytes > responseBytes` 抛 `HTTP_BYTE_LIMIT`（因此超过字节上限且含非法 UTF-8 的分片优先报 `HTTP_BYTE_LIMIT`）。
  - 流式严格 UTF-8 解码（等价 `new TextDecoder("utf-8", { fatal: true })` 且 `ignoreBOM=false`）：多字节序列跨 TCP 分片/HTTP chunk 边界正确缓冲；孤立代理项编码、过长编码、超范围码点、EOF 截断序列抛 `HTTP_INVALID_RESPONSE`；流首恰好一个 UTF-8 BOM（即使拆在多个分片）剥除，非流首 `EF BB BF` 保留为 `U+FEFF`。
  - 流读完后再检查一次信号是否已取消（`standard-http.ts:74`），已取消则抛 `HTTP_CANCELLED`。

## 已核实的 Node `fetch`（undici/llhttp）边界事实（与任务书括号说明的对照）

B07 录制了 150 条 TS 参照（`python/tests/http/reference/ts-record-a.jsonl` / `b.jsonl`），全部按 `diff_observation` 逐字段零差异通过（HYG2 基线 145 + headers 轮 2 + A4 轮 3）。录制过程中确认以下平台层事实：

1. **畸形或重复 `Content-Length` 在线上不会走到 `standard-http.ts:56`**：Node 22 `fetch` 底层的 llhttp/undici 在 HTTP 解析/内容长度核对阶段就拒绝非纯数字（如 `abc`、`+5`）、逗号拼接（`5, 5`）、内部空格/制表符、重复 `Content-Length` 头、超出 uint64 的值、`Transfer-Encoding` 与 `Content-Length` 并存等情形，`fetch()` 直接拒绝 -> TS `HttpElement` 实际返回 **`HTTP_TRANSPORT_FAILED`**。因此任务书 §9 中「`content-length` 不是纯数字或重复头经 `, ` 拼接 -> `HTTP_BYTE_LIMIT`」的括号说明，在这些 HTTP/1.1 线码样例上与 TS 实际端到端行为不同。Python 与 TS 线上可观察行为完全一致（同时源码第 56 行的 `/^\d+$/` 检查也保留在 `request_http` 中，并可由**通过了传输分帧但含尾随空格**的值如 `'5  '` 触发 `HTTP_BYTE_LIMIT`——Node `Headers.get('content-length')` 对 `'Content-Length: 5  '` 返回 `'5  '`）。此外前导零 `'005'` 是纯数字可通过 `/^\d+$/` 并正常返回 body。
2. **WHATWG 空值用户信息与空 fragment 语义**：`url.username`、`url.password`、`url.hash` 为空串时是 JS 假值，源码第 35 行用 `||` 真值判断，因此空用户信息和空 `#` 不会被拒绝——Python 按同样真值规则实现。
3. **2xx 内特殊无 body 状态**：`204`、`205`、`304` 在 undici 中 `response.body` 为 `null`，但 `content-length` 响应头仍可见并参与第 56 行预检；`200` 带 `Content-Length: 0` 的 `response.body` 非 `null`（走空流读取并检查第 74 行取消信号）。两者 Python 均一致复现。
4. **Windows 回环「连接已关闭端口」的时序与超时优先级**：连接失败在本机何时浮出（毫秒级到秒级）取决于宿主 TCP 栈与当时的系统负载，**不承诺任何具体延迟**；唯一确定的事实是：`timeoutMs` 先于连接失败到期时按优先级返回 `HTTP_TIMEOUT`（这是预期行为而非错误映射），超时上限足够大时正常返回 `HTTP_TRANSPORT_FAILED`。
5. **响应体中途断开的异常接缝**（HYG4 C1，RV-B07-3；Node v22.23.3 / Python 3.13 回环实测，服务端声明 `Content-Length: 100`、实发 10 字节后硬断开）：`requestHttp` 的读流循环（standard-http.ts:63-76，`try`/`finally` **无 catch**）让底层原始异常裸穿——直接调 dist `standard-http.js` 的模块级导出 `requestHttp`（不经 index 根包再导出，与 Python `request_http` 同为 M01 接缝）抛裸 undici 异常 `TypeError: terminated`；Python 对应读流循环（`http/_client.py:599-625`）把非 `HTTP_*` 的流失败收敛为私有 `_BodyStreamFailure`（`_client.py:55-59` 静态文案，`:625` 抛出），直接调 `request_http` 抛 `_BodyStreamFailure`（message `"http body stream failure"`）。方向：TS 直接接缝漏原始底层异常，Python 抛稳定私有异常。**公开面两端同为 `HTTP_TRANSPORT_FAILED`**（同场景实测：TS `publicHttpError` standard-http.ts:79-83,96-104 把非 `HTTP_*` 文案映射为 `Error('HTTP_TRANSPORT_FAILED')`；Python `HttpElement.request` 同映射 `HTTP_TRANSPORT_FAILED`）。
  **时序限定（HYG5 E / RV-HYG4-3，两种断开时序两端实测）**：上述「直接接缝抛裸
  undici `TypeError: terminated`」只适用于**响应头已收到后**的断开（声明
  `Content-Length: 100`、实发 10 字节后硬断开）。**响应头未到达即断开**（accept 后
  立即 `destroy`，无任何响应字节）时行为不同：TS 直接接缝的 `fetch` 不抛错、请求保持
  pending（8s 探针守卫内无任何 rejection），公开面由 `requestHttp` 的 fetch catch +
  `publicHttpError` 的非 `HTTP_*` 映射收敛为 `HTTP_TRANSPORT_FAILED`（实测 9ms 返回，
  并非 `timeoutMs` 计时器路径——计时器路径会返回 `HTTP_TIMEOUT`）；Python 直接接缝立即收敛为
  `_HttpError("HTTP_TRANSPORT_FAILED")`（与公开面同码），公开面同为
  `HTTP_TRANSPORT_FAILED`。即：头阶段断开公开面两端一致（fail-closed），体阶段断开
  才有第 5 条的直接接缝差异。另：**请求已收但响应头未写即断**（`head_destroy`）时 TS
  直接接缝抛 `Error('HTTP_TRANSPORT_FAILED')` 而非 pending，公开面同样两端一致。为什么不修：该差异只在**直接调用模块级函数**时可观察——`request_http` 不进根包、不在 API.tsv（M01 内部接缝），公开面 `HttpElement.request` 已完全收敛；改成裸穿反而让接缝调用者暴露在实现耦合的底层 socket 文本之下。

以上均为已解释的 TS/平台行为对齐项，未发现 TS `standard-http.ts` 源码自相矛盾之处；上述第 1 点属于任务书 §9 文字描述与 TS 实际 `fetch` 栈行为的差异，证据保留在参照记录 `http/response/cl-*-raw`、`te-and-cl-raw`、`cl-trailing-space`、`cl-big-uint64-digits` 等条目中。

## 参照录制与验证

- 参照录制脚本：`python/tests/http/ts/record.mjs`（薄 CLI：`--out <dir> --label a|b --sdk <dir> [--ts-sha <40hex>]`；`--sdk` 必填或取环境变量 `DH_TS_SDK`，两者都缺时打印 usage 并非零退出），场景在 `ts/scenarios.mjs`，白名单在 `ts/doubles.json`（只用内置 `recording-log` 替身，角色 `log`），手工期望在 `manual/expectations.json`。
- 双录一致性：在 Node `v22.23.3` 下用独立进程分别录制 `--label a`、`--label b`，`ts-record-a.jsonl` 与 `ts-record-b.jsonl` 逐字节相同（`sha256` 一致，另做了第三次独立录制也逐字节一致），`manifest.json` 经 `dh_oracle.manifest` 复核 `equal: true`、`manual_total: 150`、`manual_mismatch: []`。手工期望先于录制提交（commit `b1df062e`），首录 2 条手工推理漏看 `Content-Length: 100 > responseBytes: 64` 预检，按 PROTOCOL §7 在独立后续提交（`925042aa`）以 `CORRECTION:` 注记修正手工期望并重录嵌入，原 143 条 TS `expected` 逐条比对零变化。
HYG2 headers 轮按「A → B（首录）→ CORRECTION → D（重录）」四步协议重建：**A** `38286ec3`（2 条场景 + 初版期望）→ **B** `68b7b7df`（首录 147 条，a/b SHA-256 `062056649ecf27e785cc1d06b4f3dbc071e907c01ce9625de2e4972a97e92a42`，`manual_mismatch` 如实保留 **1 条**）→ **CORRECTION** `534a91d6`（只改 `manual/expectations.json`：`undefined-headers` 的 echo body 原值误钉为收到的请求头清单——取自直连 requestHttp 对临时服务器探针；harness `/echo` 回显的是请求体，无头 GET 回显空串——note 追加 `CORRECTION:` 写明原值与依据）→ **D** `7087bce9`（重录，a/b SHA-256 `af4704edd8a90c5da06bd0ec7503a70d7c3f41af1d8ffb4ac3dc8088343bc6a8`，`manual_mismatch` 清空；脚本证明 B→D 全部 147 条 `expected` 逐条相同，仅该条嵌入 manual/digest 变化）。原 145 条按 id 逐条逐字节相同、相对顺序不变。
HYG2-A4 轮按两步协议补 3 条：**A** `f61c69bf`（num/null/sequence 三条场景 + 初版期望与 loopback watched-keys 镜像，先于录制）→ **B** `bc559c6e`（重录 150 条，a/b SHA-256 `fa005bacec8f5dc4dee46d022a197b2e1814cd7aa864ac9274296d91ab1e259a`，`manual_mismatch` 为空；前 147 条按 id 逐条逐字节相同、相对顺序不变）。
- 测试只打 `127.0.0.1` 回环临时端口，结束即关闭全部 socket 与连接任务；不访问任何外网地址，不使用真实凭据（泄漏负例仅用明显占位串 `test-token`）。`reference/.gitattributes` 规则位于 `python/tests/http/.gitattributes`（`reference/*.jsonl -text` 与 `reference/*.json -text`）。
- 测试包 `python/tests/http/__init__.py` 已建立；模块内辅助模块一律相对导入（`from .loopback import ...`），不导入 `conftest`，路径常量定义在 `helpers.py`。

验证命令（在工位根目录执行，`PY` 为带 pytest 的 Python 3.13 解释器）：

```bash
"$PY" -B -m pytest -q -p no:cacheprovider python
```

测试树已随 PR #1985 的测试布局包化改造收敛，`python/` **整树一次收集**（exit 0、0 警告）：本模块入口 **278** 项（含 families 直方图交叉核对与 HYG3b C2/R2 的 WHATWG 主机/请求目标钉住）、`python/validation/oracle/` **238** 项均已包含在内，无需分开运行（wheel 回归测试需要 `uv` 在 PATH 上且解释器装有 `build`、`hatchling`）。整树项数随版本分支每次集成变化，以命令的实际输出为准，不在本 README 固定。HTTP 边界直接返回 `{status, body}` 或抛带稳定错误码的异常，从不包装成 Workflow 六态结果。
