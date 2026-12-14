"""Train-only multilingual NLI grouped candidate-ranking; retain R12 score function."""
import argparse, gc, json, math, pathlib, random, time, hashlib
import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification
from safetensors import safe_open
from infer_nli_alternative_import import canonical, digest, sha, verify_source

def request_pairs(row):
    s=json.loads(row["state"])
    assert set(s)=={"decisionId","goal","context"}
    q=row["questions"]["choice"];ids=list(q["criteria"])
    assert len(ids)==3 and "abstain" in ids
    premise="Decision task: "+s["goal"]+"\nVisible context: "+canonical(s["context"]).decode()
    return premise,ids,[q["criteria"][k] for k in ids]

def choice_scores(logits,idx):
    assert logits.ndim==2 and logits.shape[1]==3 and logits.shape[0]%3==0
    return torch.log_softmax(logits.float(),dim=-1)[:,idx].reshape(-1,3)

def files(root):
    return {p.relative_to(root).as_posix():sha(p) for p in sorted(root.rglob("*")) if p.is_file()}

def main():
    a=argparse.ArgumentParser()
    for p in ("base","train","plan","output"):a.add_argument("--"+p,type=pathlib.Path,required=True)
    a.add_argument("--plan-sha",required=True);args=a.parse_args()
    assert sha(args.plan)==args.plan_sha
    plan=json.loads(args.plan.read_bytes());b=plan["backend"];c=b["config"]
    assert plan["schema"]=="dh-domain-train-plan/v1" and plan["status"]=="PREPARED_NOT_TRAINED"
    assert b["kind"]=="mdeberta-nli-ranking" and b["runnerSha256"]==sha(pathlib.Path(__file__))
    assert b["projectionSha256"]==sha(pathlib.Path(__import__("infer_nli_alternative_import").__file__))
    source= b["source"];verify_source(args.base,source)
    assert sha(args.train)==plan["trainSha256"]
    rows=[json.loads(x) for x in args.train.read_text().splitlines()]
    assert len(rows)==plan["trainRows"]==126 and len({r["id"] for r in rows})==126
    assert len({r["family"] for r in rows})==plan["families"]
    assert all(set(r)=={"id","family","sourceGroup","state","questions","expected"} and set(r["expected"])=={"choice"} for r in rows)
    assert c=={"epochs":5,"micro_batch":1,"grad_accum":4,"max_len":512,"seed":110,"lr":0.00002,"weight_decay":0.01,"grad_clip":1.0,"amp":False,"gradient_checkpointing":True}
    assert torch.cuda.is_available()
    args.output.mkdir()
    torch.manual_seed(c["seed"]);rng=random.Random(c["seed"])
    tok=AutoTokenizer.from_pretrained(args.base,local_files_only=True,trust_remote_code=False)
    model=AutoModelForSequenceClassification.from_pretrained(args.base,local_files_only=True,trust_remote_code=False,use_safetensors=True).to(device="cuda",dtype=torch.float32)
    idx=[int(k) for k,v in model.config.id2label.items() if v.lower()=="entailment"];assert len(idx)==1;idx=idx[0]
    assert model.supports_gradient_checkpointing
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant":False})
    model.train()
    encoded=[];max_tokens=0
    for row in rows:
        premise,ids,hyps=request_pairs(row)
        assert row["expected"]["choice"] in ids
        inputs=tok([premise]*3,hyps,padding=True,truncation=False,return_tensors="pt")
        assert inputs["input_ids"].shape[1]<=c["max_len"]
        max_tokens=max(max_tokens,inputs["input_ids"].shape[1])
        encoded.append((inputs,ids.index(row["expected"]["choice"])))
    opt=torch.optim.AdamW(model.parameters(),lr=c["lr"],weight_decay=c["weight_decay"])
    planned=c["epochs"]*math.ceil(len(rows)/c["grad_accum"])
    scheduler=torch.optim.lr_scheduler.CosineAnnealingLR(opt,T_max=planned,eta_min=c["lr"]*.1)
    updates=[];losses=[];trace=[]
    start=time.monotonic();torch.cuda.reset_peak_memory_stats()
    for epoch in range(c["epochs"]):
        indices=list(range(len(rows)));rng.shuffle(indices)
        opt.zero_grad(set_to_none=True);total=0.
        for step,i in enumerate(indices):
            batch,target=encoded[i]
            logits=model(**{k:v.cuda() for k,v in batch.items()}).logits
            loss=torch.nn.functional.cross_entropy(choice_scores(logits,idx),torch.tensor([target],device="cuda"))
            assert torch.isfinite(loss)
            window=min(c["grad_accum"],len(rows)-(step//c["grad_accum"])*c["grad_accum"])
            (loss/window).backward();total+=float(loss.detach())
            if (step+1)%c["grad_accum"]==0 or step+1==len(rows):
                grad=torch.nn.utils.clip_grad_norm_(model.parameters(),c["grad_clip"],error_if_nonfinite=True)
                opt.step();scheduler.step();opt.zero_grad(set_to_none=True)
                updates.append({"actual":len(updates)+1,"gradientNorm":float(grad),"lr":scheduler.get_last_lr()[0]})
        losses.append(total/len(rows));trace.append(digest(canonical([rows[i]["id"] for i in indices])))
        print(json.dumps({"epoch":epoch+1,"loss":losses[-1],"updates":len(updates)}),file=__import__("sys").stderr,flush=True)
    assert len(updates)==planned==160
    model.eval();model.gradient_checkpointing_disable()
    checkpoint=args.output/"checkpoint"
    # Preserve FP32 train weights for research comparison; no implicit quantization.
    model.save_pretrained(checkpoint,safe_serialization=True);tok.save_pretrained(checkpoint)
    peak={"allocated":torch.cuda.max_memory_allocated(),"reserved":torch.cuda.max_memory_reserved()}
    with torch.inference_mode():
        batch,_=encoded[0];before=choice_scores(model(**{k:v.cuda() for k,v in batch.items()}).logits,idx).cpu()
    del model,opt,scheduler;gc.collect();torch.cuda.empty_cache()
    count=0;changed=[]
    with safe_open(str(args.base/"model.safetensors"),framework="pt",device="cpu") as old,safe_open(str(checkpoint/"model.safetensors"),framework="pt",device="cpu") as new:
        # HF checkpoints may omit nonpersistent buffers; verify every common parameter.
        for k in new.keys():
            w=new.get_tensor(k);assert torch.isfinite(w).all()
            if k in old.keys():
                v=old.get_tensor(k);assert v.shape==w.shape;count+=1
                if not torch.equal(v.float(),w.float()):changed.append(k)
    assert changed
    model=AutoModelForSequenceClassification.from_pretrained(checkpoint,local_files_only=True,trust_remote_code=False,use_safetensors=True).to(device="cuda",dtype=torch.float32).eval()
    with torch.inference_mode():after=choice_scores(model(**{k:v.cuda() for k,v in batch.items()}).logits,idx).cpu()
    assert torch.isfinite(after).all() and torch.allclose(before,after,atol=1e-6,rtol=1e-5)
    del model;gc.collect();torch.cuda.empty_cache();verify_source(args.base,source)
    receipt={"status":"DOMAIN_TRAIN_RELOAD_PASS_NOT_QUALIFIED","scope":"sealed train only, grouped candidate ranking; FP32 checkpoint","plan_sha256":args.plan_sha,"profile_sha256":plan["profileSha256"],"train_sha256":sha(args.train),"train_rows":len(rows),"families":plan["families"],"reference_seal":plan["referenceSeal"],"source":source,"runner_sha256":sha(pathlib.Path(__file__)),"projection_sha256":b["projectionSha256"],"config":c,"losses":losses,"epochRowTraceSha256":trace,"maxTrainPairTokens":max_tokens,"candidatePairs":len(rows)*3*c["epochs"],"planned_updates":planned,"actual_updates":len(updates),"skipped_updates":0,"updates":updates,"changed_tensors":len(changed),"common_tensors":count,"changed_tensor_names":changed,"finite":True,"reload_finite":True,"checkpoint_files":files(checkpoint),"memory":peak,"seconds":time.monotonic()-start,"torch":torch.__version__,"device":torch.cuda.get_device_name(),"quality":"NOT_QUALIFIED","adopted":False,"independent_test":"NOT_RUN"}
    (args.output/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n")
    print(json.dumps(receipt,allow_nan=False),flush=True)
if __name__=="__main__":main()
