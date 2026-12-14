# R5 initial technical-option source register
STATUS=DESIGN_SEED_NOT_NODE_COMPLETION
Retrieved 2026-12-06 via primary publication abstract/index pages; no PDF full-text review, code reproduction, provider capability test, new dataset or model execution in this batch. Reuse original .9/E08, V6, R01–R15.2 and R4 actual receipts; do not repeat applicable evidence. BR01/LR01/ER01 must turn these initial references into exact implementation/version/license/resource and task-specific options, recording gaps; newer options only if necessary. This is not a completed literature review.

| Role | Option/reference | Priority | Applicability hypothesis |
|---|---|---|---|
| DM1 | [Tree/GBDT](https://proceedings.nips.cc/paper_files/paper/2022/hash/0378c7692da36807bdec87ab043cdadc-Abstract-Datasets_and_Benchmarks.html) | P0 | Typical tabular comparison motivates tree vs MLP; not universal superiority. |
| DM1 | [CatBoost](https://proceedings.neurips.cc/paper_files/paper/2018/hash/14491b756b3a51daac41c24863285549-Abstract.html) | P0 | Categorical tree implementation candidate; verify exact library/version/license during BR01. |
| DM1 | [Deep Sets](https://proceedings.neurips.cc/paper_files/paper/2017/hash/f22e4747da1aa27e363d86d40ff442fe-Abstract.html) | P0 | Permutation-invariant set representation; test variable candidate sets vs shared scores. |
| DM1 | [RelBench](https://papers.nips.cc/paper_files/paper/2024/hash/25cd345233c65fac1fec0ce61d0f7836-Abstract-Datasets_and_Benchmarks_Track.html) | P0 | Multi-table relational benchmark design; compare graph learning with relational features; do not import incompatible labels. |
| DM1 | [SPO](https://pubsonline.informs.org/doi/abs/10.1287/mnsc.2020.3922) | P0 | Optimize downstream decision loss rather than only prediction error. |
| DM1 | [DAgger](https://proceedings.mlr.press/v15/ross11a.html) | P0 conditional | Sequential actions change future observations; use simulator replay and independent reference. |
| DM2 | [RAG](https://papers.nips.cc/paper/2020/hash/6b493230205f780e1bc26945df7481e5-Abstract.html) | P0 | Knowledge/context baseline; preserve authority and factual grounding. |
| DM2 | [LoRA](https://arxiv.org/abs/2106.09685) | P0 conditional | Internal layer adapter candidate when compact semantic projection/cheap baseline insufficient. |
| DM2 | [QLoRA](https://proceedings.neurips.cc/paper_files/paper/2023/hash/1feb87871436031bdc0f2beaa62a049b-Abstract.html) | P1 conditional | Resource-driven quantized adaptation; actual V100 compatibility needed; no generic guarantee. |
| DM3 | [Self-Instruct](https://aclanthology.org/2023.acl-long.754/) | P0 reference | Teacher-generated candidates may aid training; independently verify data and actual student utility. |
| DM3 | [LLM-as-judge](https://papers.nips.cc/paper_files/paper/2023/hash/91f18a1287b398d378ef22505bf41832-Abstract-Datasets_and_Benchmarks.html) | P0 reference | Judge position/verbosity/self-preference bias motivates independent references; no model agreement as truth. |

## Internal assets checked
- R4 reuse register blob d05f7fa85819a84bf2551b2ec08026de3cfa3d3b; source plan 815c765865400153149657a70165986d751cf46d; 11 scoped completions and independent reference identity inherited verbatim.
- DM1 actual ordinary Workflow dev receipt blob cc1d582edf5258eb2a43dbcdbdc78462cb86f5de; 28/28 replay parity, 23 complete, 5 ASK, zero effects; 28-param artifact and 961-param control retained, no independent qualification.
- DM2 development diagnostics blob add0a757ff162925e4dc467e875fe562d0d55706; rank16 training fit 95.55% but necessary gate 0/16, focus collapse; no repeat of failed recipe without causal hypothesis. Original R4 reference stays immutable.
- DM3 existing E01–E07 are reference for evidence attribution and tool use; exact applicability to provider/use to be checked by ER01, not a blanket service qualification.
