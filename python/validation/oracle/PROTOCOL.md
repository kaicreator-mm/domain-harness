# Oracle Protocol · v1

参考行为与比较器的规范（任务 A01）。后续所有任务（B/W/I/M/N/D/G/V）通过 `dh_oracle` 记录 TS 参照、驱动 Python 候选并比较，本文件是其唯一合同。与冻结 L2 §4/§5 冲突时以 L2 为准并退回上游。

## 1. 目的

用同一份线码（wire）在两端构造**完全相同**的输入，分别执行 TS 参照与 Python 候选，再把两端的观察逐字段比较。任何差异都定位到字段路径；任何无法表示的值都拒绝而不是近似。预期结果只来自固定 TS 参照或独立手工期望，**禁止由 Python 候选输出反推**。

## 2. 带标签值（Tagged Value, TV）

每个值都是恰好两个键的对象 `{"t": TAG, "v": PAYLOAD}`。标签集合封闭，未知标签、重复键、畸形 payload 一律 `ProtocolError`。

| tag | JS 值 | payload | Python 值 |
|---|---|---|---|
| `undef` | `undefined` | `null` | `UNDEFINED` |
| `null` | `null` | `null` | `None` |
| `bool` | boolean | `true`/`false` | `bool` |
| `num` | number | binary64 位串，16 位小写十六进制、大端 | `int`（须精确可表示为 binary64，否则 `NOT_A_JS_NUMBER`）或 `float` |
| `int` | bigint | 十进制串（负数带 `-`，无前导零，`-0` 非法） | `JsBigInt` |
| `str` | string | JSON 字符串（按 UTF-16 码元理解） | `str` |
| `bytes` | `Uint8Array` | 标准 Base64（带填充，解码再编码须逐字相同） | `bytes` |
| `arr` | Array | `{"n": 长度, "items": [[下标, TV], …]}`，下标升序且唯一，未列出的下标即空洞 | `list`（空洞为 `HOLE`） |
| `obj` | 普通对象（原型为 `Object.prototype` 或 `null`） | `[[键, TV], …]`，键为字符串，按 JS 属性迭代顺序；键重复非法；键存在且值为 `undef` ≠ 键缺失 | `dict`（键须为 `str`） |
| `date` | Date | 纪元毫秒整数的十进制串（`-0`、前导零、正号、空白均非法）；`\|ms\|` 超过 8,640,000,000,000,000（JS TimeClip 上限）两端都视为无效日期；无效日期为 `null` | 带时区 `datetime`（毫秒精度）/ `INVALID_DATE`；在 JS 范围内但超出 Python `datetime`（year > 9999）的值以 `DATE_OUT_OF_RANGE` 失败闭合，不做近似 |
| `err` | Error | `{"name": str, "message": str, "fields": [[键, TV], …]}`；`fields` 为自有可枚举字符串键属性 | `BaseException`（`name` 属性 → `name`，否则类名；实例 `__dict__` 去掉 `name` → `fields`）；解码为 `TsError` |

规则：

- **NaN 规范化**：两端编码时一律写成 `7ff8000000000000`。NaN 的符号与 payload 随 CPU 架构变化、不承载 API 语义。`+0`/`-0`、`±Infinity` 保持区分。
- **字符串**：线码文本中非 ASCII 与 ≥0x7F 的码元以 `\uXXXX` 转义（小写），孤立代理对原样保留。JS `String.length` = UTF-16 码元数，Python 用 `utf16_length()` 求得。
- **拒绝而非近似**：function、symbol、Map、Set、Promise、ArrayBuffer、其他 TypedArray、自定义原型类的实例、boxed primitive 均为 `UNSUPPORTED_VALUE`。公开 API 若返回此类对象，场景必须显式投影为普通对象并在场景说明中注明。
- **键序**：`obj` 的线码保留 JS 迭代顺序（整型键升序在前），但**比较时按键集合**，不看顺序。需要逐字节比较键序的能力（确定性摘要、规范化序列化）由具体 API 自己的输出承担，不由 TV 比较推断。
- **数组有序**：`arr` 按下标比较，空洞与 `undefined` 区分。
- Python `bool` 是 `int` 子类、`JsBigInt` 也是：编码顺序为 `bool` → `JsBigInt` → `int`。

## 3. 线码文本

- 编码 UTF-8、行尾 LF、无 BOM、每条记录一行、键不得重复、不允许 `NaN`/`Infinity` 字面量、最大嵌套 256 层。
- 解析必须拒绝重复键：Python `loads_strict` / `parse_jsonl`，JS `parseStrictJson`。
- 规范化文本（摘要用）：对象键为可打印 ASCII 并排序、紧凑分隔符、非 ASCII 转义、只允许 null/布尔/字符串/安全整数/数组/对象，**不含浮点**（浮点以十六进制位串在 TV 内传递）。两端 `canonicalJson` 逐字节相同。

## 4. 记录（Record, `dh-oracle/record/v1`）

```json
{"protocol":"dh-oracle/record/v1","case":"expr/add-int","scenario":"api-expression",
 "doubles":{"clock":{"name":"fake-clock","ticks":[0,5]}},
 "input":[{"t":"str","v":"1 + 2"}],
 "env":{"node":"v22.23.3","platform":"linux","arch":"x64"},
 "ts_sha":"7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5",
 "expected":{"kind":"return","value":TV,"events":[[0,"enter",TV]],"effects":[["exit",1]],
             "cost":{"calls":1,"units":0},"clock":[0,5],"ids":["id-1"],"authz":[["scope:read",true]]},
 "manual":null,
 "digest":"<sha256>"}
```

- `case` 全局唯一、不含空白；`scenario` 为已登记场景名。
- `input`：单个 TV 或 TV 列表（按位置即实参）。两端都先从线码**还原**值再调用 API。
- `doubles`：角色 → `{name, …参数}`；`name` 必须在 `scenarios/doubles.json` 白名单内，参数键不得超出登记范围（`UNREGISTERED_DOUBLE` 失败闭合）。替身只按名字与参数在两端各自构造，线码不携带可执行代码。
- `env`：ASCII 键的 str/int/bool，仅作环境说明。
- `expected`：TS 参照的观察（Observation）。
- `manual`：`null` 或**部分**观察 + `note`。只检查出现的键；每条手工期望必须在 `note` 说明依据（TS 源码位置或语言规范规则），并在录制参照**之前**提交（见 §7）。
- `digest = sha256(canonicalJson({case, scenario, doubles, input, expected, manual}))`。加载时重算，不符即 `DIGEST_MISMATCH`，定位 `/line/N/digest`。

### Observation

| 键 | 含义 |
|---|---|
| `kind` | `return` 或 `throw` |
| `value` | 返回值，或抛出的错误（`err`） |
| `events` | `[[seq, name, payload], …]`，`seq` 必须等于其位置；因果日志 |
| `effects` | `[[name, count], …]` 外部副作用计数；同名重复即 `duplicate` 差异 |
| `cost` | 预算/计费计数器（非负安全整数） |
| `clock` | 假钟被消费的滴答序列 |
| `ids` | 假 ID 序列被发放的值 |
| `authz` | `[[scope, allowed], …]` 授权检查记录 |

## 5. 比较器

差异 `Diff(path, kind, expected, actual)`，`kind ∈ {tag, missing, extra, unequal, duplicate}`。路径为 JSON-pointer 风格，`~`→`~0`、`/`→`~1`：

- 值：`/value`、`/value/t`、`/value/v`、`/value/v/n`、`/value/v/items/<i>/v`、`/value/v/<key>/v`、`/value/v/name`、`/value/v/message`、`/value/v/fields/<key>/v`
- 观察：`/kind`、`/events/<i>`、`/events/<i>/name`、`/events/<i>/payload`、`/effects/<name>`、`/effects/{expected|actual}/<i>`（重复项）、`/cost/<key>`、`/clock/<i>`、`/ids/<i>`、`/authz/<scope>`
- 调用方可传路径前缀（如 `/actual`）。

`diff_observation` 比较全部字段；`diff_manual` 只比较手工期望出现的键。无差异即两端在全部记录字段上一致；没有任何字段被忽略或近似。

## 6. Inventory

`reference/inventory.json`（`dh-oracle/inventory/v1`）由仓库自身 `scripts/sdk-capability-catalog.mjs` 的 `inventory()` 在固定提交生成，含每个根导出的 `name / form / access / signatures / members[scope, kind, readonly, optional, signature, calls, location] / definition`。

- `verify_inventory`：与 API.tsv 逐项核对（名称集合、49 运行值、157 类型、`form`、声明成员、`file:line` 处确有该名字的声明）。
- `diff_inventory`：两份 inventory 逐成员比较（G01 从 wheel 反向读取、V01 复核时使用）。
- 少一个导出 → `/inventory/exports/<name>` `missing`；少一个成员 → `/inventory/exports/<name>/members/<member>`。

## 7. TS 参照的录制

1. 从固定提交干净导出并构建：`bash ts/build-ts-reference.sh <仓库> <sha> <输出目录>`。脚本校验 `package-lock.json` 未变、`sdk-capability-catalog.mjs --check` 通过（49 / 157），并记录 Node 版本与平台。
2. `node ts/record.mjs --sdk <构建目录> --out <目录> --label a`，再以 `--label b` 独立进程重录。两份文件必须**逐字节相同**（双录一致）。
3. 手工期望先于参照提交；录制后若 TS 观察与手工期望不符，**保留两者**，在 `reference/manifest.json` 的 `manual_mismatch` 单列，并在测试中复核该清单与重算结果一致。禁止为"变绿"重录或改写期望。
4. 录制器只发出本协议的标签；遇到不可表示值直接失败并指出路径，不做投影——返回值与抛出值的编码都在 `try` 之外，不可表示的结果不会被记成候选 `throw`。
5. 参照文件是 LF 精确字节：所在目录用 `.gitattributes`（`*.jsonl -text`、`*.json -text`）禁止任何检出改写行尾（Windows `core.autocrlf=true` 会把 LF 变成 CRLF，严格加载器随即以 `BAD_JSONL` 拒绝）。
6. 记录内嵌的 `env {node, platform, arch}` 只作环境说明，不参与摘要。同一环境的双录必须逐字节相同；在另一平台或 Node 版本上重放时，用 `dh_oracle.manifest.compare_record_files(a, b)` 判定：`env_only=True` 表示除 `env` 外逐条一致（行为已复现），`diff_cases` 非空才是行为差异。
7. 手工期望与 TS 观察不符时，仅当偏差能被**独立复核为推导笔误**（依据源码规则重推出正确期望，而不是以「TS 的输出就是这样」反推）时才允许更正，并按以下程序执行：① 首录（含不符）先提交留痕，不符保留在第 3 条的 `manual_mismatch`；② 更正只改手工期望文件并**独立提交**，每条改动追加 `CORRECTION:` 注记写明原值与依据（源码文件:行）；③ 随后重录参照，并以逐条比对证明全部 TS `expected` 与输入零变化；④ 模块 README 引用首录与更正两个提交。无法证明是笔误的不符不更正，按第 3 条默认保留期望与观察两者，并继续列在 `manual_mismatch`。
8. 维护活手工期望文件（如 files 模块的 `manual/expectations.json`，由 `b9eaf044` 起作为内嵌 manual 的受检镜像并有完整性测试钉住）的模块，**活期望文件的同步属 B 提交**（录制提交）：B 提交允许——且仅允许——把 A 提交场景内嵌的手工期望**原样**同步进活期望文件，判据是「与 A 提交期望逐字节相等、仅新增、零更正」（HYG3a 先例：r7/r8 两轮 B 提交 `5131adc8` / `fd52b8a6` 各 +14 键、0 删改、与 A 提交场景期望逐键相等，RV-HYG3a-7 审核登记为 ACCEPTABLE）；CORRECTION（第 7 条的更正提交）只动活期望文件的 note / 值；重录（D）只动 `reference/`。无活期望文件的模块不经此条。

## 8. 失败处理

保留最小输入、事件与双端差异，按 L3 异常处理：参考自身矛盾时保留 TS 失败并升级架构负责人；不得删断言、自动重录或放宽字段。

## 9. 目录

```
python/validation/oracle/
├── PROTOCOL.md            本文件
├── README.md              构建 / 录制 / 比较 / 测试的命令说明
├── conftest.py            使 dh_oracle 可被导入
├── __init__.py            使本目录成为包，pytest 以唯一点分模块名收集
├── dh_oracle/             Python 库：tagged / records / compare / inventory / doubles / observe
├── scenarios/             doubles.json（替身白名单）与声明式用例清单
├── ts/                    tagged.mjs（JS 端编解码）、scenarios.mjs、record.mjs、build-ts-reference.sh
├── manual/                手工期望（先于参照提交）
├── reference/             ts-record-a.jsonl、ts-record-b.jsonl、inventory.json、manifest.json
└── tests/                 pytest 入口：python -m pytest -q python/validation/oracle/
    ├── __init__.py        使 tests 目录成为包，pytest 以唯一点分模块名收集
    └── oracle_helpers.py  oracle 测试共用的常量与辅助函数，不放在 conftest 里以便整套一次收集
```
