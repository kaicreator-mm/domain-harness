# Actual patched Laya full-model training positive control

job_01M8YG209P00X58KKY91PVSM3Z EXIT0. Original 12-row synthetic positive control only, not a new domain quality experiment. Patched isolated vendor; five actual optimizer updates of five planned, no skips; actual full encoder and head finite changed weights. GPU memory0MiB at terminal; utilization last-sampling 33% not an idle proof; follow-up check required. No shared environment edits.

```text
{"status": "GPU_SMOKE_START", "torch": "2.5.1+cu121", "cuda": "12.1", "device": "Tesla V100-SXM2-16GB", "capability": [7, 0], "config": {"epochs": 1, "micro_batch": 2, "grad_accum": 1, "encoder_lr": 2.5e-05, "head_lr": 0.0001, "min_lr": 1e-06, "weight_decay": 0.01, "grad_clip": 1.0, "loss": "soft-ce", "rl_samples": 4, "sigma_start": 0.4, "sigma_end": 0.1, "w_sph": 0.75, "w_rps": 1.0, "shuffle_options": ["choice"], "option_layout": null, "freeze_encoder": false, "calib_max": 2, "calib_frac": 0.2, "calib_seed": 20260922, "seed": 118, "max_len": 128, "head_max_len": 96, "amp": true, "gradient_checkpointing": true, "log_every": 1, "label_smoothing": 0.0, "text_column": "text", "label_column": "label", "question_id": "label", "instructions": null, "eval_data": null, "target_error": 0.1, "min_abstain_n": 10}, "synthetic_positive_control_only": true}
train items 10, calibration items 2, eval items 2 (calibration_slice), skipped {}, device cuda
optimizer budget: 10 train item(s), effective batch up to 2 (micro_batch 2 x grad_accum 1), 5 optimizer updates over 1 epoch(s)
{"event": "TRAIN_UPDATE", "planned": 1, "actual": 1, "applied": true, "scale_before": 65536.0, "scale_after": 65536.0, "lr": [2.270820393249937e-05, 9.05463412215599e-05]}
epoch 1/1 step 1 loss 0.0009
{"event": "TRAIN_UPDATE", "planned": 2, "actual": 2, "applied": true, "scale_before": 65536.0, "scale_after": 65536.0, "lr": [1.670820393249937e-05, 6.57963412215599e-05]}
epoch 1/1 step 2 loss -0.0000
{"event": "TRAIN_UPDATE", "planned": 3, "actual": 3, "applied": true, "scale_before": 65536.0, "scale_after": 65536.0, "lr": [9.291796067500632e-06, 3.52036587784401e-05]}
epoch 1/1 step 3 loss -0.0000
{"event": "TRAIN_UPDATE", "planned": 4, "actual": 4, "applied": true, "scale_before": 65536.0, "scale_after": 65536.0, "lr": [3.291796067500632e-06, 1.0453658778440105e-05]}
epoch 1/1 step 4 loss 0.0000
{"event": "TRAIN_UPDATE", "planned": 5, "actual": 5, "applied": true, "scale_before": 65536.0, "scale_after": 65536.0, "lr": [1e-06, 1e-06]}
epoch 1/1 step 5 loss -0.0000
epoch 1/1 mean loss 0.0002
/home/cc/.cache/domain-harness/e08-laya-smoke-d271d56/trainer-update-control/fixed-smoke/smoke.py:13: RuntimeWarning: laya.train: choice calibration: not fitted: 2 calibration items, fewer than 10, so the temperature stays 1.0
  report=finetune("smoke-train.jsonl","smoke-input","smoke-output",config,device="cuda")

=== Calibration Evidence (in-sample calibration slice, 2 items; not held-out) ===
Metric                 Before         After          Delta         
-----------------------------------------------------------------
Accuracy               1.0000         1.0000         +0.0000       
Loss                   0.0017         0.0000         -0.0017       
ECE                    0.0017         0.0000         -0.0017       
Brier (multi-class)    0.0000         0.0000         +0.0000       
Brier (top-1)          0.0000         0.0000         +0.0000       
Mean Confidence        0.9983         1.0000         +0.0017       
-----------------------------------------------------------------

{"status": "FINETUNE_RETURNED", "report": {"train_items": 10, "calibration_items": 2, "eval_items": 2, "skipped": {}, "epoch_loss": [0.0001844492973752665], "temperature": [1.0, 1.0, 1.0], "temperature_by_options": {}, "n_by_bucket": {"choice:3-5": 2}, "calibration": {"choice": {"items": 2, "temperature": 1.0, "issues": ["not fitted: 2 calibration items, fewer than 10, so the temperature stays 1.0"], "accuracy": 1.0, "mean_confidence": 0.9999999941052999}, "score": {"items": 0, "temperature": 1.0, "issues": []}, "noul": {"items": 0, "temperature": 1.0, "issues": []}}, "abstention_thresholds": {}, "train_report": {"eval_source": "calibration_slice", "eval_mode": "in_sample_calibration", "is_held_out": false, "eval_items": 2, "note": "Metrics reflect in-sample calibration fit, not independent held-out evaluation. Provide --eval for held-out validation.", "before": {"items": 2, "loss": 0.0017, "accuracy": 1.0, "mean_confidence": 0.9983, "ece": 0.0017, "brier": 0.0, "brier_top1": 0.0, "by_type": {"choice": {"items": 2, "loss": 0.0017, "accuracy": 1.0, "mean_confidence": 0.9983, "ece": 0.0017, "brier": 0.0, "brier_top1": 0.0}}}, "after": {"items": 2, "loss": 0.0, "accuracy": 1.0, "mean_confidence": 1.0, "ece": 0.0, "brier": 0.0, "brier_top1": 0.0, "by_type": {"choice": {"items": 2, "loss": 0.0, "accuracy": 1.0, "mean_confidence": 1.0, "ece": 0.0, "brier": 0.0, "brier_top1": 0.0}}}, "comparison": {"delta_accuracy": 0.0, "delta_loss": -0.0017, "delta_ece": -0.0017, "delta_brier": 0.0, "delta_brier_top1": 0.0, "delta_mean_confidence": 0.0017}, "calibration": {"choice": {"items": 2, "temperature": 1.0, "issues": ["not fitted: 2 calibration items, fewer than 10, so the temperature stays 1.0"], "accuracy": 1.0, "mean_confidence": 0.9999999941052999}, "score": {"items": 0, "temperature": 1.0, "issues": []}, "noul": {"items": 0, "temperature": 1.0, "issues": []}}, "abstention_thresholds": {}, "training": {"epochs": 1, "micro_batch": 2, "grad_accum": 1, "encoder_lr": 2.5e-05, "head_lr": 0.0001, "min_lr": 1e-06, "weight_decay": 0.01, "grad_clip": 1.0, "loss": "soft-ce", "rl_samples": 4, "sigma_start": 0.4, "sigma_end": 0.1, "w_sph": 0.75, "w_rps": 1.0, "shuffle_options": ["choice"], "option_layout": null, "freeze_encoder": false, "calib_max": 2, "calib_frac": 0.2, "calib_seed": 20260922, "seed": 118, "max_len": 128, "head_max_len": 96, "amp": true, "gradient_checkpointing": true, "log_every": 1, "label_smoothing": 0.0, "text_column": "text", "label_column": "label", "question_id": "label", "instructions": null, "eval_data": null, "target_error": 0.1, "min_abstain_n": 10}}, "output_dir": "smoke-output"}, "seconds": 8.141965766000794, "peak_allocated_bytes": 6493895680, "peak_reserved_bytes": 6549405696}
{"status": "LAYA_V100_FP16_POSITIVE_CONTROL_TRAIN_SMOKE_PASS", "losses": [0.0001844492973752665], "changed_tensors": {"encoder": 99, "head": 26}, "max_delta": {"encoder": 6.103515625e-05, "head": 0.000244140625}, "checkpoint_finite": true, "peak_allocated_bytes": 6493895680, "peak_reserved_bytes": 6549405696, "scope": "synthetic hardware/trainer feasibility only, not domain accuracy or calibrated deployment"}
{"status": "PATCHED_FULL_MODEL_UPDATE_ACCOUNTING_PASS", "planned": 5, "actual": 5, "skipped": 0}
0d7b2247c7664abbf6bd38d963a170d5934e6fee36796309dc8c07bbb7769216  smoke.log
fb45b6c51a27e3096b7105c16cc4436fdf6ae2217a15dbe5e142da4f8a03c312  smoke-result.json
408f64bc5a7778437adbfe5efcedc6989ec9d98028b8fd3fcc0986b0e4305b28  smoke-output/model.safetensors
name, memory.used [MiB], utilization.gpu [%]
Tesla V100-SXM2-16GB, 0 MiB, 33 %

```
