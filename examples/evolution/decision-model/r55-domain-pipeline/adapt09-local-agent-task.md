# DH R5.5 ADAPT09 — local low-cost supervised training handoff

OUTPUT_LABEL=DH_V01110_R5_5_ADAPT09_LOCAL_SUPERVISED_TRISTATE_EXECUTION
REPO=kaicreator-mm/domain-harness
PARENT_ISSUE=#1847
TASK_ISSUE=#1857
ROLE=LOCAL_IMPLEMENTER_NOT_INDEPENDENT_REVIEWER
BASE_BRANCH=implementation/v0.11.10-decision-model

## Scope and division of work

Low-cost coding agent executes the pinned experiment, supervised CPU head training and evidence packaging. It must not independently change semantic references, select new model architectures, grant itself training/production qualification, or use a scored panel for fitting. The main research session defines the hypothesis, evaluation contract and next experiment; a separate reviewer handles any independent qualification. Use a low-cost model for routine operations and escalate substantive ambiguity with evidence. No paid API calls are required for this experiment. Do not train the base LLM or LoRA in this task. Future base-model fine-tuning requires separately defined budget and acceptance.

## Execute once, using the existing V100 host runtime

1. Fetch exact handoff commit from the #1857 task comment. Verify source tree and all hashes in adapt09-tristate-protocol.json. Never change the pinned source, model, references or limits; return a blocker instead of patching silently.
2. Run adapt09-referent-test.py on CPU. This is a constructed trusted-binding fixture test only, not an extraction accuracy test.
3. Check physical GPU usage. If another project has an active compute process, do CPU checks only and return RESOURCE_BLOCKED; do not kill or interfere. Keep existing runtime admission/cleanup. Do not hold GPU while performing CPU work.
4. Create a new persistent directory under ~/.cache/domain-harness/v01110/r55-adapt09-tristate-01 on V100. Stage only protocol and files listed in pins (no references or trusted fixtures before native execution). Use existing r54_native_2b.py from r54-cpm2-a04-a05/bundle-01. No downloads or package installs. Original MiniCPM5-2B GGUF is tm02-dense-acquisition/minicpm5-2b/MiniCPM5-2B-Q4_K_M.gguf.
5. Compile adapt09-tristate-native.cpp with g++ -std=c++17 -O2, include paths runtime source/include and ggml/include; link existing build-sm70/bin/libllama.so.1.1.0, libggml.so, libggml-base.so with rpath. Source is m154-minicpm5-runtime/llama.cpp-e18d1b21505423004e48b85403e3c699407e97c1. Render with existing numpy/Jinja2 environment ~/.cache/mt-pruning/r29-k64-qlora-feas-v1/venv/bin/python and PYTHONPATH=<runtime source>/gguf-py:
   python adapt09-tristate-render.py adapt09-tristate-visible.json render <absolute-model-path> tristate
   python3 -u adapt09-tristate-run.py base
6. Exactly 216 capture calls, one base load, no automatic retry; use existing 100s deadline and 120s receipt gate, GPU final usedMiB=0. Stop on first technical failure. Preserve failure receipt. Do not change device/quantization/model or run CPU as a replacement for GPU capture.
7. After capture and GPU release, create a separate CPU assessment directory with scorer, render-meta.json, manifest.txt, base/ unchanged. Use the pinned probe with existing NumPy Python and OPENBLAS_NUM_THREADS=1. At this stage only, make adapt09-tristate-reference.json available to the CPU assessor. Run:
   python adapt09-tristate-probe.py <assessment-directory> <new-output-directory>
   All six heads must be frozen, report both group-out and family-out for direct, relation-prompt and dual-view feature recipes. The dual-view arm requires two forward calls; not equal-cost. No tuning, no final head selection, no new evaluation reference, no training of base weights. If any assertion fails, stop and report.
8. Archive raw native.log and features.bin plus frozen heads/result/receipts to private Drive DomainHarness/0.11.10/R5.5/diagnostics/adapt09-local-supervised-01; byte readback verify. Do not upload original model. Commit bounded code-free evidence on a separate agent result branch, not main or implementation branch; use a PR, no self-merge. Include exact base/head/tree, files SHA256, actual counts, full confusion, macro recall or per-class recall, pairs/groups, resource usage, all negative findings, and limits. Log experience in a proposed delta (not an active registry); no claim of independent acceptance. Do not store credentials or raw secrets.

## Deliverable

Return OUTPUT_LABEL, status COMPLETE_TRAIN_ONLY / RESOURCE_BLOCKED / FAILED, exact base/head/tree, PR URL, protocol/model/head hashes, receipts and Drive manifest, 216/216 or actual partial count, 108 training coordinates, six heads, per-arm grouped metrics, GPU peak/final usage, blockers, and proposed experience. Report zero base-model parameter updates. A successful native run is not semantic or business qualification. No further tasks without a new task pack.
