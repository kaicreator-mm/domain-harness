# DomainHarness Oracle（任务 A01：参考行为与比较器）

本目录是 TS 固定参照与 Python 候选之间的**唯一对照合同**的实现（规范见 [PROTOCOL.md](PROTOCOL.md)，上层合同见 `docs/implementation/python/0.1.0/L2.md` §4–§5 与 `L3.md` `## A01`）。预期结果只来自固定提交的 TS 参照或先于参照提交的人工期望，**禁止由 Python 候选输出反推**，禁止通过重录或改写期望把差异洗绿。

## 1. 环境要求

- **Node**：22（仓库 `engines.node >= 22.13.0`，本工位实测 `v22.23.3`，npm `10.9.9`）。
  - Windows Git Bash + fnm：`eval "$(fnm env)" && fnm use 22.23.3`。
- **Python**：3.12 或 3.13（本工位实测 `3.13.12`，`pytest 9.2.0`；无第三方运行时依赖，仅标准库 + 测试用 pytest）。下文 `PY` 指 Python 解释器。
- **npm 网络**：仅干净构建执行 `npm ci` 需要网络（若本机走代理）：`export HTTPS_PROXY=http://127.0.0.1:10808 HTTP_PROXY=http://127.0.0.1:10808 NO_PROXY=localhost,127.0.0.1`。
- **临时产物**：构建目录与临时录制目录放在仓库外（如 `/d/xDev/_tmp/dh-py010-a01/`），不要写进工作区。
- **固定 TS 基线**：`7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`。

## 2. 目录与角色

```
python/validation/oracle/
├── PROTOCOL.md                  协议与比较规则规范
├── README.md                    本文件
├── conftest.py                  把本目录加入 sys.path，使 import dh_oracle 可用
├── __init__.py                  使本目录成为包，pytest 以唯一点分模块名收集
├── dh_oracle/                   tagged / records / compare / inventory（内核）+ 下列扩展：
│   ├── doubles.py               Context：7 个白名单测试替身（镜像 ts/record.mjs makeContext）
│   ├── observe.py               observe / aobserve / compare_case（候选执行与捕获）
│   ├── specials.py              SPECIALS / build：15 个非线码特殊值构造白名单
│   ├── manifest.py              manifest 校验、manual_mismatch 重算与 CLI
│   └── __main__.py              python -m dh_oracle 入口（委托 manifest CLI）
├── scenarios/doubles.json       替身白名单（records.load_doubles_whitelist 格式）
├── ts/
│   ├── tagged.mjs / scenarios.mjs / record.mjs
│   └── build-ts-reference.sh    可复现干净构建脚本
├── manual/expectations.json     人工期望（必须先于 reference/ 提交）
├── reference/                   ts-record-a.jsonl、ts-record-b.jsonl、inventory.json、manifest.json
└── tests/                       pytest 测试入口
    ├── __init__.py              使 tests 目录成为包，pytest 以唯一点分模块名收集
    └── oracle_helpers.py        oracle 测试共用的常量与辅助函数，不放在 conftest 里以便整套一次收集
```

## 3. 可复现 TS 构建

用法：`bash ts/build-ts-reference.sh <repo> <40hex-sha> <outdir>`（`<outdir>` 必须不存在或为空目录，防止陈旧 `node_modules`/`dist` 混入）。

脚本依次执行：
1. `git archive <sha>` 导出到 `<outdir>`；
2. 在 `<outdir>` 执行 `npm ci --no-audit --no-fund`；
3. 在 `<outdir>/packages/domain-harness` 内执行 `node ../../scripts/prepare-sdk-bundled-xstate.mjs && node ../../scripts/sdk-capability-catalog.mjs --check && node ../../scripts/clean-sdk-dist.mjs && npx tsc -p tsconfig.build.json && node ../../scripts/sdk-capability-catalog.mjs --pack`；
4. `git -C <repo> show <sha>:package-lock.json | cmp - <outdir>/package-lock.json` 证明锁文件逐字节未变；
5. 打印 `TS_REFERENCE_READY sha=<sha> node=<version>` 并写入 `<outdir>/ts-reference-build.json`。

命令（在仓库根目录执行）：

```bash
eval "$(fnm env)" && fnm use 22.23.3 >/dev/null 2>&1
export HTTPS_PROXY=http://127.0.0.1:10808 HTTP_PROXY=http://127.0.0.1:10808 NO_PROXY=localhost,127.0.0.1
SHA=7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5
bash python/validation/oracle/ts/build-ts-reference.sh \
  /d/xDev/domain-harness/dh-i1957-builder $SHA /d/xDev/_tmp/dh-py010-a01/tsref-b1
```

### 两份独立构建的 inventory sha256

本节的构建目录均指 TS 基线 `7775242a` 的构建产物目录（`<干净构建目录>` 即 `ts/build-ts-reference.sh` 的产出目录，`$TS_SDK` 即预置固定 TS 构建，读者以本机路径代入）。

分别对脚本干净构建目录（`<干净构建目录>`）与 Controller 预置构建目录（`$TS_SDK`）录制 `inventory.json`，`sha256sum` 结果完全相同：

| 来源构建目录 | `inventory.json` sha256 |
|---|---|
| `/d/xDev/_tmp/dh-py010-a01/tsref-b1`（`ts/build-ts-reference.sh` 干净构建） | `1b6e9ce96de1d89440961cc19b126bd4e06c931bb164222518b46d9b669369ff` |
| `$TS_SDK`（预置固定 TS 构建） | `1b6e9ce96de1d89440961cc19b126bd4e06c931bb164222518b46d9b669369ff` |

本仓库提交的 `reference/inventory.json` 的 sha256 同为 `1b6e9ce96de1d89440961cc19b126bd4e06c931bb164222518b46d9b669369ff`（同时等于 `reference/manifest.json` 的 `inventory_sha256`）。

复核方式（对两次录制各选独立 `--out` 临时目录）：

```bash
O=python/validation/oracle
node $O/ts/record.mjs --sdk /d/xDev/_tmp/dh-py010-a01/tsref-b1 --ts-sha $SHA --out /d/xDev/_tmp/dh-py010-a01/invcheck-b1 --label a
node $O/ts/record.mjs --sdk $TS_SDK --ts-sha $SHA --out <独立临时目录>/invcheck-tsref --label a
sha256sum /d/xDev/_tmp/dh-py010-a01/invcheck-b1/inventory.json /d/xDev/_tmp/dh-py010-a01/invcheck-tsref/inventory.json
cmp /d/xDev/_tmp/dh-py010-a01/invcheck-b1/inventory.json /d/xDev/_tmp/dh-py010-a01/invcheck-tsref/inventory.json
```

## 4. 录制参照与清单

### 4.1 人工期望必须先于参照提交（强制顺序）

1. **提交 1**：先仅凭阅读 TS 源码与语言规范（ECMAScript / WHATWG Encoding / Node 错误约定）推导 `manual/expectations.json`（格式 `{"<case>": {"note": "<TS 文件:行 或规范规则>", "kind": "return"|"throw", "value": <TV>}}`），git 提交。**写期望时不得运行录制器查看 TS 输出**。case 名必须与 `ts/scenarios.mjs` 中已有 case 完全一致（否则录制器以 `MANUAL_CASE_UNKNOWN` 失败闭合）。
2. 之后才执行 TS 参照录制并提交 `reference/`。`reference/` 中内嵌的 `manual` 必须等于 `manual/expectations.json`（`test_reference.py` 校验），record `digest` 覆盖 `manual` 字段，任何事后改动都会导致 `DIGEST_MISMATCH` 或 `manual` 比对暴露。

### 4.2 双录与清单重算

在仓库根目录执行（`PYTHONPATH` 指向 oracle 目录，使 `python -m` 能导入 `dh_oracle`；也可 `cd python/validation/oracle` 后用相对路径执行）：

```bash
eval "$(fnm env)" && fnm use 22.23.3 >/dev/null 2>&1
PY=/d/xDev/_tmp/dh-py010-a01/venv313/Scripts/python.exe   # 换成任意 Python 3.12/3.13（含 pytest 时亦可跑测试）
O=python/validation/oracle
SDK=$TS_SDK                                               # 指 TS 基线 7775242a 的构建产物目录；或上面脚本构建出的 tsref-b1
SHA=7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5

node $O/ts/record.mjs --sdk $SDK --ts-sha $SHA --out $O/reference --label a
node $O/ts/record.mjs --sdk $SDK --ts-sha $SHA --out $O/reference --label b
PYTHONPATH=$O $PY -m dh_oracle.manifest --reference $O/reference --whitelist $O/scenarios/doubles.json
```

说明：
- 记录内嵌 `env {node, platform, arch}`（仅作环境说明，不参与摘要）。同一环境的双录必须逐字节相同；在**另一平台/Node 版本**重放时用 `dh_oracle.manifest.compare_record_files(a, b)`：`env_only=True` 表示除 `env` 外全部输入、期望与手工期望逐条一致（行为已跨平台复现），`diff_cases` 非空才是行为差异。
- `--label a` 与 `--label b` 必须在两个独立 Node 进程中录制；`manifest.json` 的 `equal` 字段表示两份 JSONL 是否**逐字节相同**（双录一致性）。
- `dh_oracle.manifest`（也可 `PYTHONPATH=$O $PY -m dh_oracle ...`）核对 `manifest.json` 记录的 `records.<label>.sha256`、`inventory_sha256` 与实际文件一致（不一致抛 `ProtocolError`），重算并写入：
  - `equal: bool`：a/b 文件逐字节是否相同；
  - `manual_total: int`：带人工期望的记录条数（当前为 94；首录 87 条 + `doubles` 族 7 条）；
  - `manual_mismatch: [{"case": ..., "diffs": [...]}]`：用 `compare.diff_manual` 重算的不符项列表（当前为 0 条）。
  其余录制器写入字段（`protocol`、`ts_sha`、`inventory_sha256`、`records`、`families`、`env`）原样保留。
- 供测试/审计调用的 API：`dh_oracle.manifest.verify_manifest(dir) -> dict` 校验文件 sha256 且校验存储的 `equal`/`manual_total`/`manual_mismatch` 与重算完全一致（若有人手工把 `manual_mismatch` 改成 `[]` 而不改记录，`verify_manifest` 抛 `ProtocolError("MANIFEST_SUMMARY_MISMATCH", ...)`）；`update_manifest(dir)` / `recompute_manifest(dir)` 用于显式重算。

## 5. 测试

在仓库根目录执行（`conftest.py` 自动处理 `sys.path`）：

```bash
PY=/d/xDev/_tmp/dh-py010-a01/venv313/Scripts/python.exe
$PY -m pytest -q python/validation/oracle/
```

测试目录都是包（含 `__init__.py`），pytest 用唯一的点分模块名收集，因此整套 `python/` 可一次收集：`python -m pytest -q python`（在仓库根目录执行）；模块目录内的辅助模块用相对导入；共享辅助函数在 `python/tests/testkit.py`（oracle 侧在 `tests/oracle_helpers.py`），不要再从 `conftest` 按裸名导入。`python/tests/test_suite_collection.py` 与 `tests/test_collection.py` 是这些约定的静态守卫。

测试覆盖：TV 各标签往返与严格拒绝、记录加载器正负例、比较器路径与语义、inventory 对 API.tsv（含 `static:` 作用域）核对、真实参照双录一致性与 `encode(decode(tv))` 零不符还原、参数化篡改定位（错误码 `/value/v/message`、错误降级 `/value/t`、重复副作用 `/effects/actual/1`、数组状态值 `/value/v/items/<i>/v`、删导出/删成员路径），以及替身/观察/特殊值/清单防洗绿负例。所有测试在 `tmp_path` 副本上做篡改，绝不改动已提交的 `reference/` 文件。

## 6. 驱动 Python 候选（后续任务用法）

```python
from dh_oracle.doubles import Context
from dh_oracle.observe import observe, aobserve, compare_case
from dh_oracle import specials

ctx = Context(record.doubles)                 # 只构造 scenarios/doubles.json 白名单内的替身
obs = observe(lambda c: candidate_fn(c, ...), ctx)   # 返回 awaitable 时内部用 asyncio.run 等待
# 已在 async 上下文内：obs = await aobserve(run, ctx)
diffs = compare_case(record, obs)             # diff_observation(record.expected, obs, "/actual")
```

- `specials.build(name)` 按名字构造非线码输入（与 `ts/scenarios.mjs` 的 `SPECIALS` 15 个键一一对应），未知名字抛 `ProtocolError`。
- 候选返回/抛出无法编码为 TV 的值（function、set、循环超深等）时，`tagged.encode` 的 `ProtocolError` 会直接抛出，不会被记成候选的 `throw`。`KeyboardInterrupt`/`SystemExit` 不捕获。

## 7. TS 失败或手工期望不符时的处理（禁止洗绿）

依据 `PROTOCOL.md` §7–§8、`L2.md` §4 与 `L3.md` 异常处理规则：

1. **TS 参照自身失败 / 抛错**：`record.mjs` 原样记录 `kind: "throw"` 与错误 TV；保留最小输入、事件与双端差异。若参照自身存在矛盾，保留 TS 结果与业务后果，升级架构负责人裁定，不得删断言、自动重录或跳过平台。
2. **双录不一致（`manifest.equal` 非 `True`）**：说明参照不可复现或存在未控制非确定性。必须排查根因；禁止挑选其中一份当作“真值”覆盖另一份。
3. **`manifest.manual_mismatch` 非空**：
   - **保留两者**：不改写 TS 参照记录来迎合期望，也不为了清零而删期望。`test_reference.py` 与 `verify_manifest` 会复核 `manifest.json` 中的 `manual_mismatch` 与逐条重算结果完全一致。
   - **若是人工推理错误**：在**单独的后续 git 提交**中修正该条期望，并在其 `note` 末尾追加 `CORRECTION: <错误原因与正确依据>`（git 历史保留初稿原值，禁止 amend 掉首次提交）。由于记录内嵌了录制时的 `manual` 字段，同一修正提交内须同步更新记录内嵌的 `manual` 与 `digest`（重跑录制器嵌入新 `manual` 即可），但 **`expected`（TS 实际观察）绝不允许改变**；本任务首录 87 条全部命中；随后为 `doubles` 自检族追加 7 条（共 94 条），亦全部命中，`manual_mismatch` 为 0。
   - **若认为 TS 参照本身有矛盾**：**不要修改期望**，在汇报中单独列出（case、期望 TV、TS 实际 TV、依据文件:行），按 L2/L3 异常处理升级裁定。
