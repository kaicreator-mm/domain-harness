# 端点差分工具：主机 + path（M01 / RV-M01-1）

把 `python/src/domain_harness/model/_wire.py` 的端点解析（主机 + path 的 href
序列化）钉在 Node v22.23.3（ICU 78.3，内置 ada）`new URL(...)` 的实测行为上。
目录名保留 `host_diff`（工具从主机差分长出来，探针出处哈希与既有命令保持稳定），
但覆盖范围是整个端点。产品里的生成数据模块 `_uts46_table.py` 与本目录的
`pins_data.py` 都由这里的 `generate_tables.py` 产出。

## 探针（Node 侧，`node >= 22`）

| 脚本 | 输入 | 输出（格式冻结，SHA-256 入出处头） |
|---|---|---|
| `probe_cp.mjs <out.tsv>` | 每个标量码点作单字符标签 | `<cp hex>\t<hostname\|!>`，1,112,024 行 |
| `probe_cp2.mjs <out.tsv>` | `a<cp>` 与 `ا<cp>` 两个基 | `<cp hex>\t<a-cell>\t<alef-cell>` |
| `probe_corpus.mjs <labels.json>` | 119 条刁钻主机语料 | 每行 `{"i":n,"host":...}`（失败为 null） |
| `probe_bidi.mjs` | 24 个代表（22 个 Bidi 类 + L/EN 第二代表），长度 2–3 全组合（14,400 条；长度 1 由单码点探针覆盖） | `<classes>\t<JSON label>\t<hostname\|!>` |
| `probe_random.mjs` | 固定种子 xorshift32，有趣码点池 1–4 字符与多标签（25,000 条） | `<JSON label>\t<hostname\|!>` |
| `probe_joiners.mjs` | ZWNJ/ZWJ 上下文系统扫描（890 条） | `<pattern>\t<JSON label>\t<hostname\|!>` |
| `probe_path.mjs <out.tsv>` | 每个码点（含孤立代理）放在两个 path 位置：`https://a.example/v1/<cp>/chat/completions` 与 `https://api.example.com/v1/chat/completions<cp>` | `<cp hex>\t<middle href\|!>\t<end href\|!>`，1,114,112 行 |
| `probe_hrefset.mjs <inputs.json>` | Controller 录制的 81 条结构固定集（`href-inputs-all.json`），剔除 captureProfile 不可达条目（userinfo / 非空 query / 非空 fragment；裸 `?`/`#` 保留） | 每行 `{"i":n,"url":...,"href":...}`，78 行 |
| `probe_pathrandom.mjs` | 固定种子 xorshift32，有趣码点池 1–3 段 × 1–4 字符 + 固定后缀（20,000 条） | `<JSON url>\t<href\|!>` |

每个脚本把 Node / ICU 版本打到 stderr；语料表 `host-labels.json` 来自
Controller 的 `tools/probe_host_corpus_lib.py make`（内容冻结：119 条，
`probe_corpus.mjs` 输出与 Controller 录制逐字节一致，SHA-256
`36c3fb5bdb77337ecf93d1daab7e73ab2509a8839613e7bddc2c3f983bbf5c3a`）。

## Python 侧

```
python run_python.py cp <node-cp.tsv> <out.tsv>        # 同格式重算
python run_python.py cp2 <node-cp2.tsv> <out.tsv>
python run_python.py corpus <labels.json> <out.jsonl>
python run_python.py bidi|random|joiners <node.tsv> <out.tsv>
python run_python.py path <path-node.tsv> <out.tsv>
python run_python.py hrefset <inputs.json> <out.jsonl>
python run_python.py pathrandom <random-node.tsv> <out.tsv>
python compare.py cp|cp2|path <node.tsv> <py.tsv>      # 按分歧类别计数并列出
python compare.py corpus|hrefset <node.jsonl> <py.jsonl>
python compare.py corpus <node.jsonl> <py.jsonl>
python compare.py rows <node.tsv> <py.tsv>             # bidi / random / joiners
```

`run_python.py` 把 `sys.path` 指到本仓 `python/src`，对每个输入跑真实的
`_normalize_url(...)`：主机模式输出与 Node 探针相同的 hostname 单元格；path /
hrefset / pathrandom 模式输出完整 href（query / fragment 按 WHATWG 的
query / fragment percent-encode set 序列化，空 `?`/`#` 标记保留）。

## 生成产品表

```
python generate_tables.py <cp2-node.tsv> <cp-node.tsv> \
    --path-tsv <path-node.tsv> --path-random-tsv <pathrandom-node.tsv> \
    --hrefset-jsonl <hrefset-node.jsonl>
# 默认写出 ../../src/domain_harness/model/_uts46_table.py 与本目录 pins_data.py
```

生成器 fail-closed 校验两份主机探针输出的 SHA-256 必须等于参考录制
（`cp-node.tsv` `93161a70…`、`cp2-node.tsv` `85d505b2…`，Node v22.23.3 / ICU 78.3；
换 Node 构建时先重录并**有意识地**更新 `REF_SHA256` / 版本常量）。步骤：
按两基探针对每个码点分类（ignored / 残余 disallowed / 映射真值），验证
「逐码点 `NFC(NFKC(c).casefold())` + 覆盖表（ß、ς、。、｡）」与 Node 的映射
**逐码点全等**（1,112,024 个全部一致），验证单码点列的接受/拒绝判定，然后写表与
抽样钉。主机区间边界（每段首/末/首−1/末+1）与 path 边界码点（两位置各 28 个，
探针输出的 SHA-256 进出处头）以 Node 实测值进 `pins_data.py`，
由 `tests/model/test_host_diff.py` 复核。

## ada 数据表的出处

`generate_tables.py` 内嵌的 joining-class（L/R/D）、virama、leading-combining 与
Bidi 方向表，逐字节取自 Node v22.23.3 自带的 vendored ada
（nodejs/node `deps/ada/ada.cpp` 的 `combining` / `virama` / `R` / `L` / `D` /
`dir_table` 常量数组）。`_ADA_BIDI_NONE_RANGES` 是 ada 的 Bidi 表（Unicode 13.0
快照）中缺席的已赋值码点——ada 的 `find_direction` 对它们返回 NONE；
`_ADA_BIDI_CLASS_OVERRIDES` 钉住七个 ada 与 Python unicodedata 15.x 类别不同的
码点（U+1171E / U+1734 = NSM，五个数学全角变体 = L）。path 序列化算法
（trivial-path 捷径 / fast / slow 分支、shorten 语义）同样按该 vendored ada 的
`parse_prepared_path` 逐行移植（见 `_wire.py` 注释）。

## 实测数字（2026-12-27，Python 3.13.12 与 3.12.13 双跑，分歧均为 0）

| 差分 | 输入数 | 分歧 |
|---|---|---|
| 单码点（`<cp>`） | 1,112,024 | 0 |
| 双基（`a<cp>`、`ا<cp>`，两格） | 1,112,024 | 0 |
| 语料 | 119 | 0 |
| Bidi 代表组合 | 14,400 | 0 |
| 随机多字符 | 25,000 | 0 |
| ContextJ 上下文 | 890 | 0 |
| path 两位置（`v1/<cp>/…` 与 `…completions<cp>`，各含 href） | 1,114,112 | 0 |
| path 结构固定集（81 条剔除不可达后） | 78 | 0 |
| path 随机池 | 20,000 | 0 |

原始探针输出（几十 MB）不入库；本目录只提交脚本与生成器。
