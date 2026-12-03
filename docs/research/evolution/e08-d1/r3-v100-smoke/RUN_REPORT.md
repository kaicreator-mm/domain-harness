# E08-D2 V100 native trainer feasibility (synthetic positive control only)
Date: 2026-12-04 (V100 local).
Actual Gateway jobs: model download job_01M8YAH13H000P60DZ82D1A4MR EXIT0; train job_01M8YATEGA00ZJ1T3DQZMYP59Z EXIT0; release/hash verification job_01M8YAWCMN00MGWEXH1BZZFCE7 EXIT0.
Device: Tesla V100-SXM2-16GB, CUDA sm70, torch 2.5.1+cu121, transformers 5.12.1, Python3.10.20. Existing MT-Pruning interpreter/deps reused read-only, Laya wheel extracted into isolated DH vendor dir, no changes to other environments. Model native checkpoint pinned convaiinnovations/laya-multilingual@d271d5625fc09acfb6e28398584275fdbec9134f (native revision not asserted identical to earlier community GGUF export), 647M disk size. PyPI laya 0.5.12 wheel sha256 546c1db9e43e208ee3813127e4d3644867e857fa85464c6d1840a8b628d02b04 verified. Upstream trainer used local checkpoint and offline flags, FP16 autocast, gradient checkpointing, encoder+head unfrozen. 12 synthetic explicit-label rows only; 10 train, 2 calibration, 5 planned optimizer updates, 1 epoch, soft CE and choice shuffling, 128/96 token budgets. Actual training return 8.7297s, max allocated 6493895680 bytes (6.048 GiB), reserved 6549405696 bytes (6.100 GiB), mean loss .0001844493, all output tensors finite, 99 encoder +26 head changed, max abs deltas 0.00006103515625 and 0.000244140625. Actual checkpoint saved. Neither calibration fitted nor independent test: only 2 calibration rows, base already 2/2, no claim of improvement or domain quality. Do not deploy this checkpoint or use smoke rows as domain train/test. D2 real data/quality training pending; D3 Q8 export and business validation pending. GPU release actual 0MiB,0%, no processes. New isolated workspace ~/.cache/domain-harness/e08-laya-smoke-d271d56 on V100; no model binary in git; model hashes below.

## Actual training terminal output

```text
name, memory.used [MiB], utilization.gpu [%]
Tesla V100-SXM2-16GB, 0 MiB, 0 %
{"status": "GPU_SMOKE_START", "torch": "2.5.1+cu121", "cuda": "12.1", "device": "Tesla V100-SXM2-16GB", "capability": [7, 0], "config": {"epochs": 1, "micro_batch": 2, "grad_accum": 1, "encoder_lr": 2.5e-05, "head_lr": 0.0001, "min_lr": 1e-06, "weight_decay": 0.01, "grad_clip": 1.0, "loss": "soft-ce", "rl_samples": 4, "sigma_start": 0.4, "sigma_end": 0.1, "w_sph": 0.75, "w_rps": 1.0, "shuffle_options": ["choice"], "option_layout": null, "freeze_encoder": false, "calib_max": 2, "calib_frac": 0.2, "calib_seed": 20260922, "seed": 118, "max_len": 128, "head_max_len": 96, "amp": true, "gradient_checkpointing": true, "log_every": 1, "label_smoothing": 0.0, "text_column": "text", "label_column": "label", "question_id": "label", "instructions": null, "eval_data": null, "target_error": 0.1, "min_abstain_n": 10}, "synthetic_positive_control_only": true}
train items 10, calibration items 2, eval items 2 (calibration_slice), skipped {}, device cuda
optimizer budget: 10 train item(s), effective batch up to 2 (micro_batch 2 x grad_accum 1), 5 optimizer updates over 1 epoch(s)
epoch 1/1 step 1 loss 0.0009
epoch 1/1 step 2 loss -0.0000
epoch 1/1 step 3 loss -0.0000
epoch 1/1 step 4 loss 0.0000
epoch 1/1 step 5 loss -0.0000
epoch 1/1 mean loss 0.0002
/home/cc/.cache/domain-harness/e08-laya-smoke-d271d56/smoke.py:13: RuntimeWarning: laya.train: choice calibration: not fitted: 2 calibration items, fewer than 10, so the temperature stays 1.0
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

{"status": "FINETUNE_RETURNED", "report": {"train_items": 10, "calibration_items": 2, "eval_items": 2, "skipped": {}, "epoch_loss": [0.0001844492973752665], "temperature": [1.0, 1.0, 1.0], "temperature_by_options": {}, "n_by_bucket": {"choice:3-5": 2}, "calibration": {"choice": {"items": 2, "temperature": 1.0, "issues": ["not fitted: 2 calibration items, fewer than 10, so the temperature stays 1.0"], "accuracy": 1.0, "mean_confidence": 0.9999999941052999}, "score": {"items": 0, "temperature": 1.0, "issues": []}, "noul": {"items": 0, "temperature": 1.0, "issues": []}}, "abstention_thresholds": {}, "train_report": {"eval_source": "calibration_slice", "eval_mode": "in_sample_calibration", "is_held_out": false, "eval_items": 2, "note": "Metrics reflect in-sample calibration fit, not independent held-out evaluation. Provide --eval for held-out validation.", "before": {"items": 2, "loss": 0.0017, "accuracy": 1.0, "mean_confidence": 0.9983, "ece": 0.0017, "brier": 0.0, "brier_top1": 0.0, "by_type": {"choice": {"items": 2, "loss": 0.0017, "accuracy": 1.0, "mean_confidence": 0.9983, "ece": 0.0017, "brier": 0.0, "brier_top1": 0.0}}}, "after": {"items": 2, "loss": 0.0, "accuracy": 1.0, "mean_confidence": 1.0, "ece": 0.0, "brier": 0.0, "brier_top1": 0.0, "by_type": {"choice": {"items": 2, "loss": 0.0, "accuracy": 1.0, "mean_confidence": 1.0, "ece": 0.0, "brier": 0.0, "brier_top1": 0.0}}}, "comparison": {"delta_accuracy": 0.0, "delta_loss": -0.0017, "delta_ece": -0.0017, "delta_brier": 0.0, "delta_brier_top1": 0.0, "delta_mean_confidence": 0.0017}, "calibration": {"choice": {"items": 2, "temperature": 1.0, "issues": ["not fitted: 2 calibration items, fewer than 10, so the temperature stays 1.0"], "accuracy": 1.0, "mean_confidence": 0.9999999941052999}, "score": {"items": 0, "temperature": 1.0, "issues": []}, "noul": {"items": 0, "temperature": 1.0, "issues": []}}, "abstention_thresholds": {}, "training": {"epochs": 1, "micro_batch": 2, "grad_accum": 1, "encoder_lr": 2.5e-05, "head_lr": 0.0001, "min_lr": 1e-06, "weight_decay": 0.01, "grad_clip": 1.0, "loss": "soft-ce", "rl_samples": 4, "sigma_start": 0.4, "sigma_end": 0.1, "w_sph": 0.75, "w_rps": 1.0, "shuffle_options": ["choice"], "option_layout": null, "freeze_encoder": false, "calib_max": 2, "calib_frac": 0.2, "calib_seed": 20260922, "seed": 118, "max_len": 128, "head_max_len": 96, "amp": true, "gradient_checkpointing": true, "log_every": 1, "label_smoothing": 0.0, "text_column": "text", "label_column": "label", "question_id": "label", "instructions": null, "eval_data": null, "target_error": 0.1, "min_abstain_n": 10}}, "output_dir": "smoke-output"}, "seconds": 8.729674169000646, "peak_allocated_bytes": 6493895680, "peak_reserved_bytes": 6549405696}
{"status": "LAYA_V100_FP16_POSITIVE_CONTROL_TRAIN_SMOKE_PASS", "losses": [0.0001844492973752665], "changed_tensors": {"encoder": 99, "head": 26}, "max_delta": {"encoder": 6.103515625e-05, "head": 0.000244140625}, "checkpoint_finite": true, "peak_allocated_bytes": 6493895680, "peak_reserved_bytes": 6549405696, "scope": "synthetic hardware/trainer feasibility only, not domain accuracy or calibrated deployment"}
80b87a0566622dafab2674c027ff737b30897f032b08f039680dd4709c533065  smoke.py
0bff9b75da50498d66ecbc978ca6886db6ef13031eb713e728fe21bf8861410d  smoke-train.jsonl
fb45b6c51a27e3096b7105c16cc4436fdf6ae2217a15dbe5e142da4f8a03c312  smoke-result.json
408f64bc5a7778437adbfe5efcedc6989ec9d98028b8fd3fcc0986b0e4305b28  smoke-output/model.safetensors
name, memory.used [MiB], utilization.gpu [%]
Tesla V100-SXM2-16GB, 0 MiB, 52 %

```

## Actual release, original hashes and reproducible source/data

```text
===RELEASE===
name, memory.used [MiB], utilization.gpu [%]
Tesla V100-SXM2-16GB, 0 MiB, 0 %
pid, used_gpu_memory [MiB]
===RESULT===
{
  "status": "LAYA_V100_FP16_POSITIVE_CONTROL_TRAIN_SMOKE_PASS",
  "losses": [
    0.0001844492973752665
  ],
  "changed_tensors": {
    "encoder": 99,
    "head": 26
  },
  "max_delta": {
    "encoder": 6.103515625e-05,
    "head": 0.000244140625
  },
  "checkpoint_finite": true,
  "peak_allocated_bytes": 6493895680,
  "peak_reserved_bytes": 6549405696,
  "scope": "synthetic hardware/trainer feasibility only, not domain accuracy or calibrated deployment"
}===HASHES===
80b87a0566622dafab2674c027ff737b30897f032b08f039680dd4709c533065  smoke.py
0bff9b75da50498d66ecbc978ca6886db6ef13031eb713e728fe21bf8861410d  smoke-train.jsonl
fb45b6c51a27e3096b7105c16cc4436fdf6ae2217a15dbe5e142da4f8a03c312  smoke-result.json
408f64bc5a7778437adbfe5efcedc6989ec9d98028b8fd3fcc0986b0e4305b28  smoke-output/model.safetensors
25061739243b617ad88d1219ba6f8a9c86c5881ca28df024fa2d9b3b2fcc30c6  model/rl_agent_config.json
424b69444bf7b5809dc2cd2e36d0bd71b8055124dd24274d6db3c655d38205e7  model/tokenizer/tokenizer_config.json
609d8f4c067cd3950f88594c5a802616cea245823836ef5848ee4fc40aab5b6f  model/tokenizer/tokenizer.json
7add7c041b53f7091e65908553af79ab3f077946e5f2312d510ae13b17c7c134  model/config.json
83f6916d13ef0f556ac461f28308dc2bffa7ebeadee8ec9e2db5812020ea5bb4  model/encoder/config.json
9d628fd971b700382ac6f65920a86f149777b2e748e0c955fb3b19695aa8f204  model/model.safetensors
===SOURCE===
import json, math, pathlib, time, torch
from laya.train import TrainConfig, finetune
from safetensors import safe_open
p=pathlib.Path(".")
questions={"category":{"type":"choice","instructions":"Choose the category explicitly marked in the record.","criteria":{"red":"marked red","blue":"marked blue","green":"marked green","yellow":"marked yellow"}}}
labels=["red","blue","green","yellow"]
rows=[{"state":f"Synthetic positive control row {i}: category is {labels[i%4]}.","questions":questions,"expected":{"category":labels[i%4]}} for i in range(12)]
(p/"smoke-train.jsonl").write_text("".join(json.dumps(x)+"\n" for x in rows))
config=TrainConfig(epochs=1,micro_batch=2,grad_accum=1,max_len=128,head_max_len=96,amp=True,gradient_checkpointing=True,freeze_encoder=False,loss="soft-ce",shuffle_options=("choice",),calib_max=2,calib_frac=.2,seed=118,log_every=1)
print(json.dumps({"status":"GPU_SMOKE_START","torch":torch.__version__,"cuda":torch.version.cuda,"device":torch.cuda.get_device_name(0),"capability":torch.cuda.get_device_capability(0),"config":config.__dict__,"synthetic_positive_control_only":True}),flush=True)
torch.cuda.reset_peak_memory_stats()
t=time.monotonic()
report=finetune("smoke-train.jsonl","smoke-input","smoke-output",config,device="cuda")
print(json.dumps({"status":"FINETUNE_RETURNED","report":report,"seconds":time.monotonic()-t,"peak_allocated_bytes":torch.cuda.max_memory_allocated(),"peak_reserved_bytes":torch.cuda.max_memory_reserved()},default=str),flush=True)
losses=report.get("epoch_loss",[])
assert losses and all(math.isfinite(float(x)) for x in losses),losses
changed={"encoder":0,"head":0}; finite=True; maximum={"encoder":0.,"head":0.}
with safe_open("model/model.safetensors",framework="pt",device="cpu") as a,safe_open("smoke-output/model.safetensors",framework="pt",device="cpu") as b:
    assert set(a.keys())==set(b.keys())
    for k in a.keys():
        v=a.get_tensor(k).float(); w=b.get_tensor(k).float()
        assert v.shape==w.shape
        finite=finite and bool(torch.isfinite(w).all())
        group="encoder" if k.startswith("encoder.") else "head"
        delta=float((v-w).abs().max())
        maximum[group]=max(maximum[group],delta)
        changed[group]+=int(delta>0)
assert finite and changed["encoder"] and changed["head"],(finite,changed)
result={"status":"LAYA_V100_FP16_POSITIVE_CONTROL_TRAIN_SMOKE_PASS","losses":losses,"changed_tensors":changed,"max_delta":maximum,"checkpoint_finite":finite,"peak_allocated_bytes":torch.cuda.max_memory_allocated(),"peak_reserved_bytes":torch.cuda.max_memory_reserved(),"scope":"synthetic hardware/trainer feasibility only, not domain accuracy or calibrated deployment"}
(p/"smoke-result.json").write_text(json.dumps(result,indent=2))
print(json.dumps(result),flush=True)
===DATA===
{"state": "Synthetic positive control row 0: category is red.", "questions": {"category": {"type": "choice", "instructions": "Choose the category explicitly marked in the record.", "criteria": {"red": "marked red", "blue": "marked blue", "green": "marked green", "yellow": "marked yellow"}}}, "expected": {"category": "red"}}
{"state": "Synthetic positive control row 1: category is blue.", "questions": {"category": {"type": "choice", "instructions": "Choose the category explicitly marked in the record.", "criteria": {"red": "marked red", "blue": "marked blue", "green": "marked green", "yellow": "marked yellow"}}}, "expected": {"category": "blue"}}
{"state": "Synthetic positive control row 2: category is green.", "questions": {"category": {"type": "choice", "instructions": "Choose the category explicitly marked in the record.", "criteria": {"red": "marked red", "blue": "marked blue", "green": "marked green", "yellow": "marked yellow"}}}, "expected": {"category": "green"}}
{"state": "Synthetic positive control row 3: category is yellow.", "questions": {"category": {"type": "choice", "instructions": "Choose the category explicitly marked in the record.", "criteria": {"red": "marked red", "blue": "marked blue", "green": "marked green", "yellow": "marked yellow"}}}, "expected": {"category": "yellow"}}
{"state": "Synthetic positive control row 4: category is red.", "questions": {"category": {"type": "choice", "instructions": "Choose the category explicitly marked in the record.", "criteria": {"red": "marked red", "blue": "marked blue", "green": "marked green", "yellow": "marked yellow"}}}, "expected": {"category": "red"}}
{"state": "Synthetic positive control row 5: category is blue.", "questions": {"category": {"type": "choice", "instructions": "Choose the category explicitly marked in the record.", "criteria": {"red": "marked red", "blue": "marked blue", "green": "marked green", "yellow": "marked yellow"}}}, "expected": {"category": "blue"}}
{"state": "Synthetic positive control row 6: category is green.", "questions": {"category": {"type": "choice", "instructions": "Choose the category explicitly marked in the record.", "criteria": {"red": "marked red", "blue": "marked blue", "green": "marked green", "yellow": "marked yellow"}}}, "expected": {"category": "green"}}
{"state": "Synthetic positive control row 7: category is yellow.", "questions": {"category": {"type": "choice", "instructions": "Choose the category explicitly marked in the record.", "criteria": {"red": "marked red", "blue": "marked blue", "green": "marked green", "yellow": "marked yellow"}}}, "expected": {"category": "yellow"}}
{"state": "Synthetic positive control row 8: category is red.", "questions": {"category": {"type": "choice", "instructions": "Choose the category explicitly marked in the record.", "criteria": {"red": "marked red", "blue": "marked blue", "green": "marked green", "yellow": "marked yellow"}}}, "expected": {"category": "red"}}
{"state": "Synthetic positive control row 9: category is blue.", "questions": {"category": {"type": "choice", "instructions": "Choose the category explicitly marked in the record.", "criteria": {"red": "marked red", "blue": "marked blue", "green": "marked green", "yellow": "marked yellow"}}}, "expected": {"category": "blue"}}
{"state": "Synthetic positive control row 10: category is green.", "questions": {"category": {"type": "choice", "instructions": "Choose the category explicitly marked in the record.", "criteria": {"red": "marked red", "blue": "marked blue", "green": "marked green", "yellow": "marked yellow"}}}, "expected": {"category": "green"}}
{"state": "Synthetic positive control row 11: category is yellow.", "questions": {"category": {"type": "choice", "instructions": "Choose the category explicitly marked in the record.", "criteria": {"red": "marked red", "blue": "marked blue", "green": "marked green", "yellow": "marked yellow"}}}, "expected": {"category": "yellow"}}

```
