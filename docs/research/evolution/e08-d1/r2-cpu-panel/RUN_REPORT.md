# E08-D1-R2 — 实际 CPU 对照执行报告(Julia-1 144M / Laya Multilingual 322M,float vs Q8_0)

OUTPUT_LABEL=DH_V0118_E08_D1_LAYA_JULIA_CPU_Q8_SCOPED_FEASIBILITY
TASK_ISSUE=#1618(合同 comment 7381711494);RELATED=#1619,#1841
BRANCH_HARNESS=research/v0.11.8-e08-d1-cpu-panel
EXACT_HEAD=963edc4c1010a201b62b0d26b6524f25d28a321d
DATE=2026-12-03
STATUS=ACTUAL_MODEL_INFERENCE_COMPLETED_NOT_QUALIFIED
QUANT_PAIR_COMPARISON=COMPLETED
D1_FULL_CPU_QUALIFICATION=NOT_RUN(本初筛不构成完整 D1 资格)
V100_USED=NO;TRAINING=NONE;NEW_PR=NONE

## 1. 执行环境(真实容量如实报告)

- 主机:CC-LAN200(LAN Ubuntu 26.04 LTS,kernel 7.0.0-44-generic),workspace 执行优先级指定的执行机
- CPU:"Genuine Intel(R) 0000"(ES/QS 隐藏型号)8 核 / 16 线程,最高 4.5GHz
- CPU ISA(实测 /proc/cpuinfo + llama.cpp system_info 行):SSE3/SSSE3/AVX/AVX2/F16C/FMA/BMI2/AVX512(F/BW/CD/DQ/VL/VBMI/VNNI/IFMA/BITALG/VPOPCNTDQ)/SSE4_1/SSE4_2
- 内存:66,142,904,320 字节 ≈ 61.6 GiB(**大于 16GB,如实报告;不主张 16GB 实机资格**)
- 磁盘:可用 340G;本任务占用 <2G(/home/cc/e08-d1)
- 后端:CPU-only(-ngl 0;构建显式 GGML_CUDA/VULKAN/HIP/BLAS=OFF;机器无 GPU)
- 运行时日志:`serverlogs/isa-verbose.log`(system_info 行含 ISA 开关矩阵);`logs/cpu-flags.txt`
- 线程:llama.cpp 默认 `n_threads = 8 (n_threads_batch = 8) / 16`(物理核数)

## 2. 钉版与来源链

### 2.1 测试 harness(与合同逐字节一致)

- 文件:`docs/research/evolution/e08-d1/dh-e08-d1.mjs`(blob dcd37caacf71d1a6ab0648335e30e23bc510aed7)
- SHA256=b8ca2329362c9f2e5ebc365bb3f27d09de93bca9447257267776c735ae4db79a(与 issue 声明一致;本地与 CC-LAN200 副本一致)
- panelSha=29dcd87942c00f2a4ba5e4ca2b808ca447f5df683e46f519cf7dee568bfe3b4c(与 issue 声明一致;4 次 receipt 内同值)
- Node=v22.21.1(linux-x64,官方 tarball,npmmirror dist 镜像)

### 2.2 llama.cpp(固定版本,CPU-only 本机源码构建)

- tag=**v1.1.0**(annotated tag bdda03620c7355b4779afa8f78cb86129e9bf408 → commit **171527522610996f5f0acf12334e185156ca8f44**,经 GitHub API 解析;≥ Laya README 要求的 b11404,含 System One `/v1/systemone` 支持 PR #29818)
- 来源:codeload.github.com tarball,SHA256=370603b8d973f4c02cd68ff2b815859c0f71878a57075cf2758015ceb7fc7990(tarball 无 .git,故 `llama-server --version` 显示 `version: 1.1.0-dev (build 0, commit unknown)`;钉版凭 tarball SHA256 + API commit,构建日志 `logs/cmake-build.log`)
- 二进制 SHA256:llama-server=ba8780b9a4130b438e40a9e4c434c520aaf7d0e9e70b33a4edba8b5a4d861173、libggml-cpu.so.1.1.1=1fe2ce32dec80c06acb5f278ae0d8d2a9dae2f852c85b5e9cda4ed764745a8fd(`logs/binary-sha256.txt`)
- server 命令(逐组固定):`llama-server -m <gguf> -ngl 0 -c 1024 -b 1024 -ub 1024 --host 127.0.0.1 --port 8080`
- loader 实证:`output_modalities: ["decisions"]`(System One decision model 识别),`decision model: prompt cache disabled by default`

### 2.3 模型(同一 checkpoint 的 float + Q8_0 配对;HF commit + LFS sha256 双记录)

| 文件 | HF 仓库 @ commit | 声明大小 | HF LFS sha256(= 本地实测) |
|---|---|---|---|
| Julia-1-BF16.gguf | ggml-org/Julia-1-GGUF @ 28ada03933a77bd332c197dc86fc2cb24e43b8f9 | 303,319,040 B | 5f0be93538a82e1f71fa77f1a5d903d4fc8c364110a2debc8356958654eb6bbc |
| Julia-1-Q8_0.gguf | 同上 | 168,166,400 B | ff6cbbe856f1810a8b171528ea908d3b43b5742e73f0698689467559078f347d |
| Laya-Multilingual-F16.gguf | andreilungeanu/laya-multilingual-GGUF @ d481f236dfe356b8f9049653c45f9cfd1bc6c96a | 658,414,048 B | 479e95bb908415bce09520fe0c58b97faa7978f731e26cbb682ef039a3b95921 |
| Laya-Multilingual-Q8_0.gguf | 同上 | 356,866,496 B | bf1b31125292b8b159efd749271e8a797352d1ba629be1b77d58440942436f5a |

- 四个文件**本地下载后 sha256 全部与 HF LFS 声明一致**(`logs/model-sha256.txt`);下载 URL 固定到上述 commit(resolve/<commit>/<file>)
- float 参考:**Julia→BF16**(该仓库唯一 float 变体;上游源 commit `.src_sha` PRIMARY=9c4e0c5870f7841fb74a23033eab723b3fea7bd7);**Laya→F16**(仓库另有 BF16 与 F16-embdQ8;F16-embdQ8 因 embeddings 混合量化被排除,BF16 存在但按合同取 F16 为未量化参照——同 repo 同转换链,不替换 checkpoint)
- GGUF metadata(独立 KV 解析器 `serverlogs/*.gguf-meta.json`):两模型均 `general.architecture=modern-bert`、GGUF v3、quantization_version=2、vocab=256000、165 tensors;Julia size_label=144M(n_params=144,192,769,n_embd=384,n_ctx_train=8192);Laya size_label=322M;ftype: F16=1 / BF16=32 / Q8_0=7
- 说明:v1.1.0 已无独立 `llama-gguf` 工具,metadata 用自带零依赖解析器只读文件头 KV 段(标量/字符串全量,大数组记 count+前 8 元素并标 truncated)

## 3. 离线执行纪律(逐组合见证)

- 每组合在**全新 `unshare -n` 网络命名空间**内执行:`ip link set lo up` 后仅 loopback;llama-server 与 node harness **均在命名空间内**,栈级零外网路由
- 离线见证:每组合内 `curl https://huggingface.co` → rc=6(域名不可解析,外网不可达),4/4 记录于 `serverlogs/*.runreport.txt`
- loopback-only 校验由 harness 强制(endpoint 必须为 127.0.0.1/localhost/[::1] 的 http 根路径)
- 一次只运行一个模型;单并发(harness 串行 await;server 默认单 slot);先 1 条 warmup smoke(P01-en 原序),再 48 条测量;失败单列计入分母(本轮 errors=0)

## 4. 主结果(48 measured / 组,states 与 criteria 见 harness;delay 仅计成功请求)

| 组合 | status | 准确率(correct/valid) | accuracyAll | P50 ms | P95 ms | 顺序敏感 flips | mean Brier | VmHWM 峰值 | cold load |
|---|---|---|---|---|---|---|---|---|---|
| Julia-1-Q8_0 | MODEL_REQUESTS_COMPLETED_NOT_QUALIFIED | 16/48 | 0.333 | 32.4 | 34.1 | 2/24 | 1.2329 | 327,872 kB | 1,046 ms |
| Julia-1-BF16 | MODEL_REQUESTS_COMPLETED_NOT_QUALIFIED | 15/48 | 0.313 | 36.9 | 39.5 | 2/24 | 1.2662 | 459,608 kB | 1,045 ms |
| Laya-Q8_0 | MODEL_REQUESTS_COMPLETED_NOT_QUALIFIED | 19/48 | 0.396 | 70.0 | 77.0 | 6/24 | 0.7180 | 512,188 kB | 1,046 ms |
| Laya-F16 | MODEL_REQUESTS_COMPLETED_NOT_QUALIFIED | 19/48 | 0.396 | 83.3 | 86.5 | 5/24 | 0.7222 | 806,548 kB | 1,047 ms |

- 参考基线:4 候选均匀猜测 Brier=0.8125。Julia(1.23–1.27)**差于均匀猜测**;Laya(0.718–0.722)仅略优于均匀猜测
- 输入 token 长度(server 实际返回 usage.input_tokens):Julia 81–105,Laya 89–113(短文本面板,无截断风险;`usage` 字段实际可用)
- 每条测量记录含 choice、四候选 probabilities(归一化且 argmax 一致性由 harness assert 强制)、ms、requestSha/responseSha、raw payload

## 5. Q8_0 vs float 对照(同一 panel 逐行配对)

| 对照 | choice flips /48 | mean L1 概率漂移 | 最大单候选漂移 | mean confidence 漂移 |
|---|---|---|---|---|
| Julia Q8_0 ↔ BF16 | 1 | 0.0883 | 0.4496 | 0.0395 |
| Laya Q8_0 ↔ F16 | 1 | 0.0460 | 0.0740 | 0.0181 |

- Julia 唯一 flip:P01-zh(逆序 criteria)Q8=preview(conf 0.742,**正确**)vs BF16=other(conf 0.551,错误)——量化版此处反而正确;准确率 Q8 16 vs float 15
- Laya 唯一 flip:R03-en(原序)Q8=preview(0.429)vs F16=other(0.477)——两者皆错(期望 reservation),错误之间翻转;准确率 19 vs 19 不变
- 结论:Q8_0 未引入面板级退化(准确率持平或 +1);Julia 的单候选最大漂移 0.45 提示个别行概率对量化敏感,但 argmax 结构影响为 1/48
- **量化对照判定:QUANT_PAIR_COMPARISON=COMPLETED**(两组 float+Q8 配对均实际取得并运行;无 NOT_RUN 项)

## 6. 失败结构(两模型互补的能力缺口;非量化问题)

- Julia-1(两档量化一致):`clarify` 0/12、`other` 0/12 —— **从不澄清、从不域外转出**;`preview` 6–7/12、`reservation` 9/12。对边界守护类行为(clarify/defer)系统性失效
- Laya(两档量化一致):`preview` 3/12、`reservation` 2/12 —— 目录动作弱;`clarify` 5/12、`other` 9/12 相对好;en 12/24 vs zh 7/24(**中文显著更弱**)
- 顺序敏感性:同一场景反转 criteria 顺序后 Laya 5–6/24(20–25%)argmax 翻转(P02-en conf 0.82→0.36 类;详见 analysis.json 明细),Julia 2/24。**两模型对 criteria 顺序都不稳健,Laya 尤甚**
- 常见混淆:跨 preview/reservation/other 的相互误路由;两模型 on-policy 概率非退化(parse 断言全部通过,49 请求/组 0 结构性错误)

## 7. 判定(与合同语义对齐)

- **运行时可行性(PASS 级事实)**:<500M decision model 在 16 线程 CPU 上 P50 32–83ms、峰值内存 0.33–0.81GB、cold load ≈1s、离线可运行 —— CPU-only 客户端侧部署的**性能与资源**可行性成立
- **模型质量可行性(FAIL,如实报告)**:两模型在本 panel 上准确率 31–40%、Brier 差于/近均匀猜测、最高 25% 顺序敏感、互补性能力缺口 —— **任一模型都未达到该语义 smoke 面板的可用路由水平**;这是 float checkpoint 本身的缺口,Q8_0 量化不是瓶颈
- 边界:本初筛为 12 场景族 × 中英短文本的功能/性能 smoke;**不构成**完整 D1 资格(256/512/1024 token 实测、更大真实领域面板、语言覆盖、校准阈值、业务 Guard/fallback 均未做);host 内存 61.6GiB,不主张 16GB 实机资格;不用于训练;未占 V100;未建新 PR
- 下一步建议(非本报告范围):换用更强 <500M 决策模型或对两模型做针对性微调后再入 panel;D1 资格判定的完整要素仍按 R1 合同所列

## 8. 证据清单(本目录)

- `receipts/{julia-q8,julia-bf16,laya-q8,laya-f16}.json` — harness 原始 receipt(48 行/组,含 probabilities/ms/哈希/raw)
- `analysis.json` + 本报告 — 跨量化与顺序敏感性配对分析
- `serverlogs/<TAG>.{log,harness.txt,selftest.txt,runreport.txt,outer.log,gguf-meta.json}` + `serverlogs/isa-verbose.log`
- `logs/`:model-sha256.txt、llamacpp-tarball-sha256.txt、llamacpp-commit.txt、binary-sha256.txt、node-version.txt、llama-server-version.txt、cpu-flags.txt、receipt-sha256.txt、download.log、cmake-build.log
- 脚本(执行侧,非仓库源):setup2.sh、download-models.sh、run-all.sh、run-inner.sh、parse-gguf.mjs、analyze.mjs(`scripts-src/`,与 200 上 /home/cc/e08-d1/{scripts,harness} 一致)
