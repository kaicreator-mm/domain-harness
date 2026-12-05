# Decision model Evolution Business (.10)
Implementation branch from accepted .9. Keep base SDK/Ext unchanged. Use actual existing source-bound archives, independently referenced targets, train-only professional runner and ordinary SDK Workflow/CLI. No second runtime.
- prepare-evidence.mjs: verified archive → dedup decision-time projection and separate unlabeled observations; not a supervised dataset.
- prepare-training.mjs: split/family/source and explicit label-reference gate; technical and quality datasets must stay separate. References are accepted only from a trusted external adjudication/Oracle step, not generated from execution outcome.
- technical-v6-input.json / technical-v6-reference.json: train-only historical independently sealed fixture #1845/7410442065 (12 rows / 6 families). No heldout/calibration labels included. The technical runner does not assess model quality or authorize use.
- train-technical-v6.py: pinned native Laya source, previously fixed trainer, actual optimizer update count and saved checkpoint tensor/reload checks. The host must enforce GPU availability, shared resource coordination and exact input/source hashes. External dependencies/weights remain outside SDK.
- run-technical-workflow.mjs: ordinary StandardWorkflowSession + CliElement; output is a technical receipt, not automatic model adoption.
Further work: independently authored new task-family corpus for Catalog and Workshop, independent quality evaluation, deployment/quantization and authorized adoption. See version DAG. Model output does not authorize business effects.
