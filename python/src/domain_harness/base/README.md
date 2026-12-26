# `domain_harness.base`（A02 基础值协议，内部模块）

本包移植 `packages/domain-harness/src/model-json.ts` 及其依赖的 JS/UTF-8 标量语义，属内部接缝（与 TS 的 `model-json.ts` 相同，不进入根包 `domain_harness` 的公共导出；A02 在 `API.tsv` 中公共导出数为 0，公共导出由 G01 汇合）。

- 构建后端：**hatchling**（纯 Python，wheel 直接映射 `src/domain_harness`，不在源码树产生 `.egg-info`；`py.typed` 随包分发）。
- 运行依赖：按 L2 §1「A02 在锁定兼容版本及平台工件后登记依赖」登记唯一运行依赖 `PyYAML==6.0.5`（`python/pyproject.toml` 的 `dependencies`）。A02 base 值协议自身仅用标准库；PyYAML 供 B02 的受限 YAML 加载器（`domain_harness.files`）运行时使用。

## 验证环境依赖（`.[dev]`）

运行 `python/tests/base/` 验证前，**必须安装 `.[dev]` extra**（开发依赖声明在 `python/pyproject.toml`）：

- `dev = ["pytest>=8", "build>=1.2", "hatchling>=1.27"]`
- 原因：`test_wheel_import.py` 通过 `python -m build --wheel --no-isolation` 在本地离线构建 wheel（不走隔离构建环境、不隐式出网拉构建依赖），因此要求运行 pytest 的解释器本身可导入 `build` 与后端 `hatchling`。
- 安装方式（在工位根目录用目标 venv 的解释器执行）：
  - `uv pip install --python <venv_python> "./python[dev]"`，或已激活 venv 下 `python -m pip install "./python[dev]"`（源码布局由 `python/tests/conftest.py` 自动加入 `sys.path`，不依赖 editable 安装）。
  - 最小验证环境等价于 `.[dev]` 全部内容（`pytest`、`build`、`hatchling`）加 PATH 上的 `uv`；A02 自身的测试不导入 PyYAML，运行依赖以声明登记（见下节）。
- wheel 测试还需要 **`uv` 可执行文件在 PATH 上**（`test_wheel_import.py` 以 `shutil.which("uv")` 显式检查）：全新隔离 venv、离线安装与卸载都通过 `uv venv` / `uv pip` 完成。
- 带运行依赖的完整安装（解析并安装 `PyYAML==6.0.5`）**不在本测试内做**——它需要锁定的 wheelhouse，由 G01 / V01–V03 验证；`test_wheel_import.py` 只以 `--no-deps` 离线安装本包 wheel，并断言 wheel 元数据恰有一行运行依赖 `Requires-Dist: pyyaml==6.0.5`（hatchling 按 PEP 503 规范化为小写）、全新 venv 里 `import yaml` 抛 `ModuleNotFoundError`（PyYAML 未被 vendoring、未被静默带入）。
- 若在未装 `build`/`hatchling` 的环境中运行，`test_wheel_import` 会在调用构建前显式失败并提示安装 `.[dev]`，测试不会以任何方式跳过。
- `test_wheel_import.py` 临时产物默认放在系统临时目录（`tempfile.gettempdir()` 下的 `dh-py010-a02`），可用环境变量 `DH_A02_TMP_DIR` 覆盖；若指向仓库树内会直接失败，仓库内不留下任何构建产物。

## YAML 运行依赖登记（已按 L2 §1 完成）

L2 §1 约定 YAML 候选为 PyYAML 的受限加载器，A02 在锁定兼容版本及平台工件后登记依赖。A02 已完成锁定，并把 `PyYAML==6.0.5` 写入 `python/pyproject.toml` 的 `dependencies`（wheel 元数据随之携带 `Requires-Dist: pyyaml==6.0.5`，见上节）；受限加载器（禁用任意对象构造、重复键、别名、非有限数）由 B02 在 `domain_harness.files` 中配置。版本与平台工件核对结论如下：

- **最新稳定版本**：`PyYAML 6.0.5`（PyPI JSON `https://pypi.org/pypi/PyYAML/json` 于 2026-12-26 实测 `info.version == "6.0.5"`，`requires_python >=3.10`，满足本包 `>=3.12`；本工位测试环境 `venv313` 实装同为 `6.0.5`）。
- **核对方法**：`uv pip download` 在当前 uv 版本（0.11.23）不存在（报 `unrecognized subcommand 'download'`），改用 PyPI JSON `releases["6.0.5"]` 文件清单逐项核对，并对关键 wheel 实际下载后重算 SHA-256，与 PyPI `digests.sha256` 完全一致。sdist `pyyaml-6.0.5.tar.gz` 亦存在。
- **cp312 / cp313 平台二进制 wheel 存在性**（均存在，无需源码编译）：

| Python ABI | 平台标签 | 文件名 | SHA-256 |
|---|---|---|---|
| cp312 | Windows x86_64 (`win_amd64`) | `pyyaml-6.0.5-cp312-cp312-win_amd64.whl` | `f570b8a68c24563f835c398a63114daabc93edac6d96500018bf944ebe6b3e17` |
| cp312 | Linux manylinux x86_64 | `pyyaml-6.0.5-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl` | `16aa9de7f6e3f71936a4bd131b00fe968a35c5964ae7a2af6395c69686860426` |
| cp313 | Windows x86_64 (`win_amd64`) | `pyyaml-6.0.5-cp313-cp313-win_amd64.whl` | `3070a496f8da53a60a49c809704bb9114f12ddada9eac7c5adabf7b41dd62230` |
| cp313 | Linux manylinux x86_64 | `pyyaml-6.0.5-cp313-cp313-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl` | `7ff4001d34d9ff63ad938638843db68848258d6c7f5d3590b2fd95ace847002e` |

此外 PyPI 同版本还提供 `win_arm64`、`manylinux2014_aarch64`（含 `manylinux_2_17`/`manylinux_2_28` 多标签）与 `s390x` 的 cp312/cp313 wheel。B02 应使用 `yaml.CSafeLoader`/`SafeLoader` 子类定制受限构造器（禁用任意对象构造、重复键、别名、非有限数），具体对照由 B02 完成。

## 与 TS 的已解释差异（契约内投影，非语义放宽）

1. **冻结对象 vs 新副本**：TS `parseJson` / `snapshotJson` 对返回的数组与对象调用 `Object.freeze(...)`（且 `Object.create(null)` 原型）；Python 返回新分配的 `dict` / `list` 可变副本（TS 返回的也正是与输入解耦的冻结副本）。A02 验收要求“同输入多次 `snapshot_json` 结果相等且互不别名”，Python 用“每次深拷贝新容器、不别名输入也不别名前次结果”保证。重复规范化值相等性由 TV/逐字段比较验证。
2. **字符串内部表示**：JS 字符串是 UTF-16 码元序列（孤立代理项合法）；Python `str` 是 Unicode 码点序列（也能持孤立代理项）。本包所有长度与字节口径显式按 UTF-16 码元与 UTF-8 计算（`utf16_length`、`utf8_byte_length`），不直接用 Python `len` 充当 JS `.length`；`parse_json` 返回的字符串含合法代理对时 Python 合并为单码点（字符等价），孤立代理项原样保留。`json_quote` 复刻 ES2019 well-formed `JSON.stringify`（孤立代理项转义为 ASCII `\udxxx`，字节记账按 6 字节计）。
3. **JS `undefined` / 数组空洞 / `bigint` 的识别**：运行时库不 import `dh_oracle`（wheel 独立）。本包定义 `Undefined`/`UNDEFINED` 哨兵与 `JsBigInt` 无关的 `is_js_number`（只认 `float` 与原生 `int`，`JsBigInt` 是 `int` 子类故被排除）；对 oracle 线码还原出的 `dh_oracle.tagged.UNDEFINED`/`HOLE` 单例仅按模块名、类名与内部只读槽识别（`_sentinel.py`），不触发任何实例属性钩子。`bytes`（Uint8Array）、`datetime`（Date）、`set`（Set）、`JsMap`、类实例、boxed 对象、`function`、协程 promise、`ProxyObject`、getter 实例均非 `dict`/`list`，在 `snapshot_json` 中统一以 `MODEL_INVALID_JSON` 拒绝（与 TS 对应分支错误码、消息、空 `fields` 完全一致）。
4. **错误编码对齐**：`ModelJsonError(ValueError)` 的 `name = "Error"`（类属性），`code` 存在 `__slots__` 中，因此 `vars(exc)` 为 `{}`，oracle `fields == []`、消息为 `MODEL_*` 码，与 TS `Error(code)` 相同。`decode_utf8(fatal=True)` 抛 `Utf8DecodeError(TypeError)`（`name="TypeError"`），`code="ERR_ENCODING_INVALID_ENCODED_DATA"` 存于实例属性使 `fields` 含 `code`（与 Node `ERR_ENCODING_INVALID_ENCODED_DATA` 对齐）。`parseJson` 内层原生 `JSON.parse` 的字符串文法错误在 TS 中直接抛 `SyntaxError`（`name="SyntaxError"`，非 `MODEL_*`），Python 用 `JsonSyntaxError(SyntaxError)` 复刻 V8 常见消息模板（`Bad control character...`、`Bad escaped character...`、`Bad Unicode escape...`，位置按 UTF-16 码元计）；对极罕见的 `\` 后接 `U+2028`/`U+2029`/代理半符，V8 走 `Unexpected token ...` 模板，本实现走 `Bad escaped character`（171 条参照无此输入，其余字符串 SyntaxError 均逐字段一致）。
5. **普通对象键序与 `schema` 的 Python 表达**：`parse_json` 与 `snapshot_json` 返回的 `dict` 按键的 JS 迭代序排列（规范数组索引键 `0..2^32-2` 数值升序在前，其余字符串键按插入序），与 `Object.keys` 一致（oracle TV 比较本身也按键集合比较）；`object`/`array`/`snapshot_json` 以 `issubclass(type(v), ...)`（`_pytypes.is_type_instance`）判定类型，不用 `isinstance`——因为 CPython 的 `isinstance` 在类型不匹配时会回退读取实例 `__class__`，可能触发恶意 `__getattribute__` 钩子。`schema` 返回 Python `Callable[[JsonValue], bool]`，`strict` 为非 strict 时允许非必需属性缺席，但 `additionalProperties` 必须为字面 `False` 且值中的未声明键仍拒绝（与 TS `checks.get(k)?.(o[k]) === true` 一致）。

## `value/js-probe` 覆盖与未覆盖探针归属

计数已用实际收集结果逐类核对（`python -m pytest --collect-only -q python/tests/base/test_js_probes_reference.py` 中 `test_js_probe_reference` 参数化用例为 **425** 条，与下表合计一致；`test_model_json_reference.py` 中 `model-json` 参数化用例为 **171** 条；`python/tests/base/` 全部测试共 **673** 项，其中 28 项属 `test_number_to_string_thresholds.py` 的 `base-number-to-string` 参照、敏感性自检与活文件手工期望交叉核对）：

| 探针短名 | 驱动方式 | 驱动条数 | 其中 throw 条数 |
|---|---|---:|---:|
| `utf16-length` | 全量 | 19 | 0 |
| `utf8-bytes` | 全量 | 19 | 0 |
| `to-well-formed` | 全量 | 19 | 0 |
| `bytes-length` | 全量 | 9 | 0 |
| `bytes-to-base64` | 全量 | 9 | 0 |
| `bytes-to-hex` | 全量 | 9 | 0 |
| `text-decode-utf8` | 全量 | 9 | 0 |
| `text-decode-utf8-fatal` | 全量（含 6 条 `ERR_ENCODING_INVALID_ENCODED_DATA` 抛错） | 9 | 6 |
| `number-is-finite` | 全量 | 20 | 0 |
| `number-is-integer` | 全量 | 20 | 0 |
| `number-is-safe-integer` | 全量 | 20 | 0 |
| `typeof` | 全量 | 88 | 0 |
| `object-keys` | 全量 | 10 | 0 |
| `array-holes` | 全量 | 9 | 0 |
| `bigint-as-int-n-64` | 全量 | 8 | 0 |
| `bigint-as-uint-n-64` | 全量 | 8 | 0 |
| **全量驱动小计（16 个探针类）** | — | **285** | **6** |
| `string` | 部分覆盖（排除 18 条非 JSON 值域） | 70 | 0 |
| `json-stringify` | 部分覆盖（排除 18 条非 JSON 值域） | 70 | 8 |
| **合计驱动（18 个探针类）** | — | **425 / 978** | **14** |
| 未驱动合计（25 个整类探针共 517 条 + `string`/`json-stringify` 各排除 18 条共 36 条） | — | **553 / 978** | — |

其中 `utf8-bytes` 探针（19 条）在驱动 TV `bytes` 结果的同时，另有独立测试直接断言 `utf8_byte_length` 等于 TS `TextEncoder` 产出的字节数。

此外有直接探针场景族 **`base-number-to-string`**（A02-fix，24 条，独立于 978 条 `value/js-probe`）：ECMA-262 `Number::toString` 定点记法阈值 `1e-6 <= |x| < 1e21` 的上下界两侧（`1e-6`/`1.5e-6`/`1e-5` 对 `9.999999e-7`/`1e-7`；`1e20`/`1.5e20`/`123456789012345680000` 对 `1e21`）、各自负值、`-0`、`0`、最小非正规数 `5e-324` 与 `MAX_VALUE`，由薄录制器 `python/tests/base/ts/record.mjs` 以 Node 22.23.3 独立双进程录制到 `python/tests/base/reference/`（a/b 逐字节相同），手工期望先于录制提交（PROTOCOL §7.3，`manual_total=24`、`manual_mismatch=[]`）；驱动测试为 `python/tests/base/test_number_to_string_thresholds.py`，并含参照敏感性自检（在内存中把定点范围收窄为 `1e-5..1e20` 的两支变异必须被参照抓住）与活文件交叉核对（pytest 时读取 `manual/expectations.json`，断言其与参照内嵌 `manual` 逐字段相等、键集合恰为带 `manual` 的 case 集合、条数等于 `manual_total`、`diff_manual` 重算不符清单等于 `manual_mismatch`）。活期望文件与 `reference/` 一样经 `python/tests/base/.gitattributes` 的 `-text` 规则固定为 LF 精确字节，任何检出下保持逐字节不变。

- **全量驱动（16 个探针类，285 条）**：`utf16-length`(19)、`utf8-bytes`(19)、`to-well-formed`(19)、`bytes-length`(9)、`bytes-to-base64`(9)、`bytes-to-hex`(9)、`text-decode-utf8`(9)、`text-decode-utf8-fatal`(9，含 **6** 条 `ERR_ENCODING_INVALID_ENCODED_DATA` 抛错记录)、`number-is-finite`(20)、`number-is-integer`(20)、`number-is-safe-integer`(20)、`typeof`(88)、`object-keys`(10)、`array-holes`(9)、`bigint-as-int-n-64`(8)、`bigint-as-uint-n-64`(8)。
- **`string` / `json-stringify` 部分覆盖**（各 70 条，共 140 条；合计驱动 285 + 140 = **425/978** 条）：
  - `string` 驱动 **70** 条 JSON 值域、bigint 及数组/普通对象记录；排除 18 条非本域值（`bytes-*` 9 条：`Uint8Array` 的逗号连接字符串化；`date-*` 3 条：`Date.prototype.toString` 依赖录制主机本地时区，如 `GMT+0630 (Myanmar Time)`；`err-*` 6 条：`Error.prototype.toString` 自定义 name/message 拼接），不属 A02 base 值协议。
  - `json-stringify` 驱动 **70** 条（含 **8** 条 bigint `Do not know how to serialize a BigInt` TypeError 抛错记录、`NaN`/`Infinity`→`null`、`-0`→`0`、孤立代理项转义、空洞/`undefined`→`null`、整数索引键序、`str-long` 等）；同样排除 18 条非本域值（`bytes-*` 9 条：`Uint8Array` 序列化为 `{"0":...}` 下标对象；`date-*` 3 条：`Date#toJSON` 归 D01 日期编码；`err-*` 6 条：Error 自有可枚举属性展开）。三者均非 `model-json.ts` 的 `StandardJsonValue` 输入域。

### js-probe 未覆盖探针（显式列出，不硬凑）

以下探针不在 `test_js_probes_reference.py` 驱动，归属说明如下（括号内为探针短名，`value/js-probe/<短名>/...`）：

- **日期域 → D01（持久合同与绑定）**：`date-iso`（`Date#toISOString`）、`date-time`（`Date#getTime`）。
- **JS Error 对象内省 → 后续暴露 Error 结构的任务（B01/B05 等各自错误合同）**：`error-name`、`error-message`、`error-to-string`、`error-fields`。A02 `ModelJsonError` 只要求 TV `err` 对齐，`error-*` 是对任意捕获 Error 的属性反射探针。
- **通用 JS 运算符与算术强转 → B04（受限表达式）算子语义或非 A02 算子**：`not`（`!x` 真值性）、`eq-null`（`x == null` 宽松相等）、`object-is-neg-zero`（`Object.is(x, -0)`，其 `-0` 判定已由 `valid_number` 覆盖并用独立单测验证）、`reciprocal`（`1/x` 浮点除法）、`math-trunc`（`Math.trunc`）、`number-add-one`（`+` 加法/字符串拼接混合语义）、`compare-lt-one`（`<` 抽象关系比较）、`number-to-bigint`（`BigInt(x)` 强转）、`bigint-to-number`（`Number(x)` 强转）。`model-json.ts` 不使用这些运算作为公开能力。
- **非 A02 范围的字符串/数组/对象反射方法 → 通用 JS 运行时能力（由使用方任务按需间接覆盖，非独立 A02 导出）**：`utf16-code-units`（`charCodeAt` 序列，UTF-16 长度已由 `utf16-length` 与 `to-well-formed`/`utf8-bytes` 覆盖）、`to-upper-case`（`toUpperCase`）、`normalize-nfc`（NFC 规范化）、`array-is-array`（`Array.isArray`，`array()` 断言已由 `model-json` 与 `test_sentinels` 覆盖）、`array-length`、`array-join`、`array-spread`、`array-from`、`object-entries`、`object-has-own-a`。

## 类型样例与类型检查器说明

- 类型样例位于 `python/tests/base/typing_assertions.py`，使用 Python 3.12+ 标准库 `typing.assert_type` 与 `Protocol` 结构赋值（mypy / pyright 可直接静态检查的形式）覆盖 `base` 全部公开函数、`Clock`/`SystemClock`/`FakeClock`、`UNDEFINED` 与 `ModelJsonError`。
- **未引入 mypy / pyright 额外依赖**：开发依赖 `dev` 仅含验证所需的 `pytest>=8`、`build>=1.2`、`hatchling>=1.27`（后两者供 `test_wheel_import.py` 以 `--no-isolation` 离线构建 wheel 使用），不含静态类型检查器；运行依赖为登记的 `PyYAML==6.0.5`（A02 自身仅用标准库，见「YAML 运行依赖登记」）。`python/tests/base/test_typing_assertions.py` 在运行时执行 `check_callable_types()`（输入全部合法）并通过 AST 核对 `assert_type` 覆盖全部必需公开名，防止类型样例与公开签名脱节。
