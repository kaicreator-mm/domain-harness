"""Reusable Laya domain training adapter. Consumes only a compiled train plan; never reads evaluation labels."""
import argparse, contextlib, gc, hashlib, io, json, math, pathlib, time
import torch
from safetensors import safe_open
from laya.train import TrainConfig, load_checkpoint, items_from_rows, train_model, calibration_records, save_checkpoint
import laya.train as upstream
import family_contrast as family

def sha(p):
    h=hashlib.sha256()
    with open(p,"rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()
def tree_identity(p):
    return {str(f.relative_to(p)):sha(f) for f in sorted(p.rglob("*")) if f.is_file() and ".cache" not in f.relative_to(p).parts}
def main():
    a=argparse.ArgumentParser()
    a.add_argument("--base",required=True,type=pathlib.Path)
    a.add_argument("--train",required=True,type=pathlib.Path)
    a.add_argument("--plan",required=True,type=pathlib.Path)
    a.add_argument("--plan-sha",required=True)
    a.add_argument("--output",required=True,type=pathlib.Path)
    args=a.parse_args()
    assert sha(args.plan)==args.plan_sha
    plan=json.loads(args.plan.read_text())
    assert plan["schema"]=="dh-domain-train-plan/v1" and plan["status"]=="PREPARED_NOT_TRAINED"
    backend=plan["backend"]
    assert backend["kind"]=="laya-native"
    method=backend["familyContrast"]
    assert method["schema"]=="dh-family-contrast/v1" and method["moduleSha256"]==sha(family.__file__)
    assert method["weight"] in (0,.25) and method["margin"]==1
    assert sha(args.train)==plan["trainSha256"]
    assert sha(args.base/"model.safetensors")==backend["baseWeightsSha256"]
    assert sha(pathlib.Path(upstream.__file__))==backend["trainerSha256"]
    rows=[json.loads(x) for x in args.train.read_text().splitlines()]
    assert len(rows)==plan["trainRows"]>0
    assert len({r["id"] for r in rows})==len(rows)
    assert len({r["family"] for r in rows})==plan["families"]
    assert all(set(r)=={"id","family","sourceGroup","state","questions","expected"} for r in rows)
    assert all(set(r["expected"])=={"choice"} for r in rows)
    assert all(json.loads(r["state"])["decisionId"] in plan["contracts"] for r in rows)
    assert torch.cuda.is_available()
    args.output.mkdir(parents=False,exist_ok=False)
    before=tree_identity(args.base)
    device=torch.device("cuda");model,tok,cfg=load_checkpoint(str(args.base));model.to(device=device,dtype=torch.float32)
    params=dict(backend["config"])
    assert params.get("calib_frac")==0 and not params.get("eval_data")
    assert params.get("amp")==False
    params["shuffle_options"]=tuple(params["shuffle_options"])
    config=TrainConfig(**params)
    max_len,head_max_len=config.max_len,config.head_max_len
    items,skipped=items_from_rows(tok,rows,max_len,head_max_len,label_smoothing=config.label_smoothing)
    assert not skipped and len(items)==len(rows),(len(items),skipped)
    start=time.monotonic();torch.cuda.reset_peak_memory_stats()
    log=io.StringIO()
    with contextlib.redirect_stdout(log):losses, family_records=family.train_family(model,tok,items,rows,config,device,max_len,head_max_len,method["weight"])
    text=log.getvalue();(args.output/"train.log").write_text(text)
    updates=[json.loads(s) for s in text.splitlines() if s.startswith('{"event": "TRAIN_UPDATE"')]
    assert updates and all(u["planned"]==i+1 for i,u in enumerate(updates))
    actual=sum(u["applied"] for u in updates);assert actual==updates[-1]["actual"] and actual==len(updates) and actual>0
    assert losses and all(math.isfinite(float(v)) for v in losses)
    peak={"allocated":torch.cuda.max_memory_allocated(),"reserved":torch.cuda.max_memory_reserved()}
    checkpoint=args.output/"checkpoint"
    save_checkpoint(model,tok,dict(cfg,max_len=max_len,head_max_len=head_max_len),str(checkpoint))
    del model;gc.collect();torch.cuda.empty_cache()
    changed=[];count=0
    with safe_open(str(args.base/"model.safetensors"),framework="pt",device="cpu") as old,safe_open(str(checkpoint/"model.safetensors"),framework="pt",device="cpu") as new:
        assert set(old.keys())==set(new.keys())
        for k in old.keys():
            v,w=old.get_tensor(k),new.get_tensor(k)
            assert v.shape==w.shape and torch.isfinite(w).all().item()
            count+=1
            if not torch.equal(v.to(w.dtype),w):changed.append(k)
    assert changed
    model,tok,_=load_checkpoint(str(checkpoint));model.to(device=device,dtype=torch.float32)
    test,skip=items_from_rows(tok,rows[:1],max_len,head_max_len);assert not skip and len(test)==1
    rec=calibration_records(model,tok,test,device,max_len,head_max_len,batch_size=1)
    assert len(rec)==1 and all(math.isfinite(float(x)) for x in rec[0][1])
    del model;gc.collect();torch.cuda.empty_cache()
    assert tree_identity(args.base)==before
    result={"status":"DOMAIN_TRAIN_RELOAD_PASS_NOT_QUALIFIED","scope":"sealed train partition; train-row reload check only","plan_sha256":args.plan_sha,"profile_sha256":plan["profileSha256"],"reference_seal":plan["referenceSeal"],"base_files":before,"trainer_sha256":sha(pathlib.Path(upstream.__file__)),"runner_sha256":sha(pathlib.Path(__file__)),"train_sha256":sha(args.train),"train_rows":len(rows),"families":plan["families"],"torch":torch.__version__,"device":torch.cuda.get_device_name(),"config":config.__dict__,"losses":losses,"family_contrast":method,"family_epochs":family_records,"updates":updates,"planned_updates":len(updates),"actual_updates":actual,"skipped_updates":len(updates)-actual,"tensors":count,"changed_tensors":len(changed),"changed_encoder":sum("encoder" in k for k in changed),"changed_other":sum("encoder" not in k for k in changed),"finite":True,"reload_finite":True,"checkpoint_files":tree_identity(checkpoint),"memory":peak,"seconds":time.monotonic()-start,"independent_test":"NOT_RUN","quality":"NOT_QUALIFIED","adopted":False}
    (args.output/"receipt.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result,allow_nan=False),flush=True)

if __name__=="__main__":main()
