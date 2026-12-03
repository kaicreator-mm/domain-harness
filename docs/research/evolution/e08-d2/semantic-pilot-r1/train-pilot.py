"""Exploratory author-controlled Laya domain semantic pilot. No product acceptance."""
import copy, hashlib, json, math, pathlib, time, torch, numpy as np
from laya.train import TrainConfig, load_checkpoint, items_from_rows, train_model, calibration_records, evaluate_records, save_checkpoint
from laya.calibrate import fit_temperature_map
p=pathlib.Path(".")
data=json.loads((p/"panel.json").read_text())
groups={k:{r["family"] for r in v} for k,v in data["splits"].items()}
assert all(not groups[a]&groups[b] for a,b in [("train","calibration"),("train","test"),("calibration","test")])
assert len({r["state"] for v in data["splits"].values() for r in v})==113
device=torch.device("cuda")
model,tok,cfg=load_checkpoint("pilot-input")
model.to(device)
config=TrainConfig(epochs=2,micro_batch=2,grad_accum=4,max_len=256,head_max_len=128,amp=True,gradient_checkpointing=True,freeze_encoder=False,loss="soft-ce",shuffle_options=("choice",),calib_frac=0,seed=118,log_every=8)
parts={}
for k,rows in data["splits"].items():
    items,skipped=items_from_rows(tok,rows,256,128)
    assert not skipped and len(items)==len(rows),(k,skipped,len(items))
    parts[k]=items
def rec(items):
    return calibration_records(model,tok,items,device,256,128,batch_size=4)
def rows_report(records,rows,temperature=1.0):
    result=[]
    for (_,logits,target,k),row in zip(records,rows):
        z=np.array(logits,dtype=float)/temperature
        pp=np.exp(z-z.max());pp/=pp.sum()
        # target-index comparison remains valid even if internal options are canonicalized.
        result.append(dict(family=row["family"],lang=row["lang"],expected=row["expected"]["route"],correct=bool(pp.argmax()==np.asarray(target).argmax()),confidence=float(pp.max()),brier=float(((pp-np.asarray(target))**2).sum())))
    return result
def summarize(rows):
    def agg(rr):
        return dict(n=len(rr),correct=sum(r["correct"] for r in rr),brier=sum(r["brier"] for r in rr)/len(rr),high_confidence=sum(r["confidence"]>=.9 for r in rr),high_confidence_errors=sum(r["confidence"]>=.9 and not r["correct"] for r in rr))
    return {"overall":agg(rows),"by_label":{k:agg([r for r in rows if r["expected"]==k]) for k in ["preview","clarify","reservation","other"]},"by_language":{k:agg([r for r in rows if r["lang"]==k]) for k in ["en","zh"]}}
test=data["splits"]["test"]
print("PILOT_COUNTS", {k:len(v) for k,v in parts.items()},flush=True)
before=rec(parts["test"])
before_rows=rows_report(before,test)
print("BASELINE",json.dumps(summarize(before_rows)),flush=True)
torch.cuda.reset_peak_memory_stats()
start=time.monotonic()
losses=train_model(model,tok,parts["train"],config,device,256,128)
assert losses and all(math.isfinite(float(x)) for x in losses)
allocated=torch.cuda.max_memory_allocated()
reserved=torch.cuda.max_memory_reserved()
cal=rec(parts["calibration"])
fitted=fit_temperature_map(cal)
qt=int(cal[0][0]); temp=float(fitted["temperature"][qt])
after=rec(parts["test"])
after_raw=rows_report(after,test)
after_rows=rows_report(after,test,temp)
# Same held-out inputs and choice schema, reversed insertion order, separately scored.
rev=copy.deepcopy(test)
for row in rev:
    c=row["questions"]["route"]["criteria"]
    row["questions"]["route"]["criteria"]=dict(reversed(list(c.items())))
ri,skip=items_from_rows(tok,rev,256,128)
assert not skip and len(ri)==len(test)
rev_rows=rows_report(rec(ri),rev,temp)
outcfg=dict(cfg,max_len=256,head_max_len=128,temperature=fitted["temperature"],temperature_by_options=fitted["temperature_by_options"])
save_checkpoint(model,tok,outcfg,"pilot-output")
result={"status":"AUTHOR_SEMANTIC_PILOT_COMPLETED_NOT_QUALIFIED","panel_sha256":hashlib.sha256((p/"panel.json").read_bytes()).hexdigest(),"counts":{k:len(v) for k,v in parts.items()},"families":{k:len(v) for k,v in groups.items()},"training":config.__dict__,"losses":losses,"temperature":temp,"before":summarize(before_rows),"after_raw":summarize(after_raw),"after_calibrated":summarize(after_rows),"reversed":summarize(rev_rows),"before_rows":before_rows,"after_rows":after_rows,"reverse_rows":rev_rows,"peak_allocated_bytes":allocated,"peak_reserved_bytes":reserved,"seconds":time.monotonic()-start,"scope":"same-author held-out families, small synthetic pilot plus one actual author-verified training source. No independent or real domain acceptance; no deployment or GGUF comparison."}
(p/"pilot-result.json").write_text(json.dumps(result,indent=2)+"\n")
print("PILOT_RESULT",json.dumps({k:v for k,v in result.items() if not k.endswith("_rows")}),flush=True)
