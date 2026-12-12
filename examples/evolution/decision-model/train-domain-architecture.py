"""Actual architecture training using the pinned native trainer and standard host Workflow."""
import argparse, contextlib, gc, hashlib, io, json, math, pathlib, time
import torch
from safetensors import safe_open
from laya.train import TrainConfig, load_checkpoint, items_from_rows, train_model, calibration_records, save_checkpoint
import laya.train as upstream
import architecture_adapter as arch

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
    spec=backend["architecture"]
    assert spec["adapterSha256"]==sha(pathlib.Path(arch.__file__)) and spec["schema"]==arch.REVISION
    assert (spec["kind"],spec["depth"]) in (("native",1),("native",2),("ngram",1),("unigram-control",1))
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
    device=torch.device("cuda");model,tok,cfg=load_checkpoint(str(args.base));arch.attach(model,spec["kind"],spec["depth"],spec["seed"]);model.to(device=device,dtype=torch.float32)
    parameters=sum(p.numel() for p in model.parameters())
    trainable=sum(p.numel() for p in model.parameters() if p.requires_grad)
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
    with contextlib.redirect_stdout(log):losses=train_model(model,tok,items,config,device,max_len,head_max_len)
    text=log.getvalue();(args.output/"train.log").write_text(text)
    updates=[json.loads(s) for s in text.splitlines() if s.startswith('{"event": "TRAIN_UPDATE"')]
    assert updates and all(u["planned"]==i+1 for i,u in enumerate(updates))
    actual=sum(u["applied"] for u in updates);assert actual==updates[-1]["actual"] and actual==len(updates) and actual>0
    assert losses and all(math.isfinite(float(v)) for v in losses)
    peak={"allocated":torch.cuda.max_memory_allocated(),"reserved":torch.cuda.max_memory_reserved()}
    checkpoint=args.output/"checkpoint"
    manifest=arch.save_adapter(model,args.base,checkpoint)
    assert manifest["architecture"]==model.dh_architecture
    if spec["kind"]!="native":
        gate=float(model.dh_gram.gate.detach().cpu());assert math.isfinite(gate) and gate!=0
    else:gate=None
    del model;gc.collect();torch.cuda.empty_cache()
    changed=[];count=0
    with safe_open(str(args.base/"model.safetensors"),framework="pt",device="cpu") as old,safe_open(str(checkpoint/"delta.safetensors"),framework="pt",device="cpu") as new:
        assert sorted(new.keys())==manifest["changedKeys"]
        count=len(old.keys())+sum(k not in old.keys() for k in new.keys())
        for k in new.keys():
            w=new.get_tensor(k);assert torch.isfinite(w).all().item()
            if k in old.keys():
                v=old.get_tensor(k);assert v.shape==w.shape and not torch.equal(v.float(),w)
            changed.append(k)
    assert changed
    model,tok,_=arch.load_adapter(args.base,checkpoint);model.to(device=device,dtype=torch.float32)
    test,skip=items_from_rows(tok,rows[:1],max_len,head_max_len);assert not skip and len(test)==1
    rec=calibration_records(model,tok,test,device,max_len,head_max_len,batch_size=1)
    assert len(rec)==1 and all(math.isfinite(float(x)) for x in rec[0][1])
    del model;gc.collect();torch.cuda.empty_cache()
    assert tree_identity(args.base)==before
    result={"status":"DOMAIN_TRAIN_RELOAD_PASS_NOT_QUALIFIED","scope":"sealed train partition; actual architecture training/reload only","representation":"dh-architecture-fp32-delta","architecture":manifest["architecture"],"adapter_sha256":manifest["adapterSha256"],"parameters":parameters,"trainable_parameters":trainable,"trained_gate":gate,"plan_sha256":args.plan_sha,"profile_sha256":plan["profileSha256"],"reference_seal":plan["referenceSeal"],"base_files":before,"trainer_sha256":sha(pathlib.Path(upstream.__file__)),"runner_sha256":sha(pathlib.Path(__file__)),"train_sha256":sha(args.train),"train_rows":len(rows),"families":plan["families"],"torch":torch.__version__,"device":torch.cuda.get_device_name(),"config":config.__dict__,"losses":losses,"updates":updates,"planned_updates":len(updates),"actual_updates":actual,"skipped_updates":len(updates)-actual,"tensors":count,"changed_tensors":len(changed),"changed_encoder":sum("encoder" in k for k in changed),"changed_other":sum("encoder" not in k for k in changed),"finite":True,"reload_finite":True,"checkpoint_files":tree_identity(checkpoint),"memory":peak,"seconds":time.monotonic()-start,"independent_test":"NOT_RUN","quality":"NOT_QUALIFIED","adopted":False}
    (args.output/"receipt.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result,allow_nan=False),flush=True)

if __name__=="__main__":main()
