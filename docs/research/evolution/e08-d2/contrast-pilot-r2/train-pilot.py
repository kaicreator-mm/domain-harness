"""Author contrast pilot. Exact checkpoint reload, candidate IDs and actual update accounting."""
import copy, gc, hashlib, json, math, pathlib, time, torch, numpy as np
from laya.train import TrainConfig, load_checkpoint, items_from_rows, train_model, calibration_records, save_checkpoint
from laya.calibrate import fit_temperature_map
p=pathlib.Path(".")
data=json.loads((p/"panel.json").read_text())
for rows in data["splits"].values():
    for r in rows:r["questions"]=copy.deepcopy(data["questions"])
groups={k:{r["family"] for r in v} for k,v in data["splits"].items()}
assert all(not groups[a]&groups[b] for a,b in [("train","calibration"),("train","test"),("calibration","test")])
assert len({r["state"] for v in data["splits"].values() for r in v})==209
device=torch.device("cuda")
model,tok,cfg=load_checkpoint("pilot-input")
model.to(device)
config=TrainConfig(epochs=2,micro_batch=2,grad_accum=4,max_len=256,head_max_len=128,amp=True,gradient_checkpointing=True,freeze_encoder=False,loss="soft-ce",shuffle_options=("choice",),calib_frac=0,seed=118,log_every=16)
def build(rows):
    items,skipped=items_from_rows(tok,rows,256,128)
    assert not skipped and len(items)==len(rows),(skipped,len(items),len(rows))
    return items
parts={k:build(v) for k,v in data["splits"].items()}
def rec(items):return calibration_records(model,tok,items,device,256,128,batch_size=4)
def report(records,items,rows,temperature=1.0):
    result=[]
    assert len(records)==len(items)==len(rows)
    for (_,logits,target,k),item,row in zip(records,items,rows):
        keys=list(item["q"]["crit"].keys())
        expected=row["expected"]["route"]
        assert len(keys)==k==4 and keys[int(np.asarray(target).argmax())]==expected
        z=np.array(logits,dtype=float)/temperature
        pp=np.exp(z-z.max());pp/=pp.sum()
        assert np.isfinite(pp).all()
        choice=keys[int(pp.argmax())]
        result.append(dict(family=row["family"],lang=row["lang"],expected=expected,choice=choice,correct=choice==expected,probabilities=dict(zip(keys,map(float,pp))),confidence=float(pp.max()),brier=float(((pp-np.asarray(target))**2).sum())))
    return result
def summarize(rows):
    def agg(rr):
        return dict(n=len(rr),correct=sum(r["correct"] for r in rr),brier=sum(r["brier"] for r in rr)/len(rr),high_confidence=sum(r["confidence"]>=.9 for r in rr),high_confidence_errors=sum(r["confidence"]>=.9 and not r["correct"] for r in rr))
    return {"overall":agg(rows),"by_label":{k:agg([r for r in rows if r["expected"]==k]) for k in ["preview","clarify","reservation","other"]},"by_language":{k:agg([r for r in rows if r["lang"]==k]) for k in ["en","zh"]}}
test=data["splits"]["test"]
before=report(rec(parts["test"]),parts["test"],test)
print("BASELINE",json.dumps(summarize(before)),flush=True)
torch.cuda.reset_peak_memory_stats()
start=time.monotonic()
losses=train_model(model,tok,parts["train"],config,device,256,128)
assert losses and all(math.isfinite(float(x)) for x in losses)
allocated=torch.cuda.max_memory_allocated()
reserved=torch.cuda.max_memory_reserved()
save_checkpoint(model,tok,dict(cfg,max_len=256,head_max_len=128),"pilot-output")
del model
gc.collect();torch.cuda.empty_cache()
model,tok,outcfg=load_checkpoint("pilot-output")
model.to(device)
parts={k:build(v) for k,v in data["splits"].items()}
cal=rec(parts["calibration"])
fit=fit_temperature_map(cal)
temp=float(fit["temperature"][int(cal[0][0])])
testrec=rec(parts["test"])
raw=report(testrec,parts["test"],test)
after=report(testrec,parts["test"],test,temp)
rev=copy.deepcopy(test)
for row in rev:
    c=row["questions"]["route"]["criteria"]
    row["questions"]["route"]["criteria"]=dict(reversed(list(c.items())))
ri=build(rev)
revrows=report(rec(ri),ri,rev,temp)
flips=sum(a["choice"]!=b["choice"] for a,b in zip(after,revrows))
cfgpath=p/"pilot-output"/"rl_agent_config.json"
outcfg.update(temperature=fit["temperature"],temperature_by_options=fit["temperature_by_options"])
cfgpath.write_text(json.dumps(outcfg,indent=2)+"\n")
result={"status":"AUTHOR_CONTRAST_PILOT_COMPLETED_NOT_QUALIFIED","panel_sha256":hashlib.sha256((p/"panel.json").read_bytes()).hexdigest(),"counts":{k:len(v) for k,v in parts.items()},"families":{k:len(v) for k,v in groups.items()},"training":config.__dict__,"losses":losses,"temperature":temp,"before":summarize(before),"after_raw":summarize(raw),"after_calibrated":summarize(after),"reversed":summarize(revrows),"choice_flips":flips,"reloaded_saved_fp16":True,"before_rows":before,"after_rows":after,"reverse_rows":revrows,"peak_allocated_bytes":allocated,"peak_reserved_bytes":reserved,"seconds":time.monotonic()-start,"scope":"author-created contrast families; R1 train only plus new author scenarios, no independent business quality or quantization qualification"}
(p/"pilot-result.json").write_text(json.dumps(result,indent=2)+"\n")
print("PILOT_RESULT",json.dumps({k:v for k,v in result.items() if not k.endswith("_rows")}),flush=True)
