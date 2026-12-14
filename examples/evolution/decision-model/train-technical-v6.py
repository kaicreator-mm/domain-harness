"""Actual V6 technical weight-update witness; train partition only, never reads heldout labels."""
import argparse, contextlib, gc, hashlib, io, json, math, pathlib, time
import torch
from safetensors import safe_open
from laya.train import TrainConfig, load_checkpoint, items_from_rows, train_model, calibration_records, save_checkpoint
import laya.train as upstream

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
    a.add_argument("--train-sha",required=True)
    a.add_argument("--output",required=True,type=pathlib.Path)
    args=a.parse_args()
    assert sha(args.train)==args.train_sha
    assert sha(args.base/"model.safetensors")=="9d628fd971b700382ac6f65920a86f149777b2e748e0c955fb3b19695aa8f204"
    assert sha(pathlib.Path(upstream.__file__))=="7fd4af5124817f4b7220c706a1386e2512a1e19b2ee374e037cd0ce4959832ac"
    rows=[json.loads(x) for x in args.train.read_text().splitlines()]
    assert len(rows)==12 and all(r["id"].startswith("F-T") for r in rows)
    assert len({r["id"] for r in rows})==12 and len({r["family"] for r in rows})==6
    assert all(set(r)=={"id","family","sourceGroup","state","questions","expected"} for r in rows)
    assert all(set(r["expected"])=={"choice"} for r in rows)
    assert torch.cuda.is_available() and "V100" in torch.cuda.get_device_name()
    args.output.mkdir(parents=False,exist_ok=False)
    before=tree_identity(args.base)
    device=torch.device("cuda");model,tok,cfg=load_checkpoint(str(args.base));model.to(device=device,dtype=torch.float32)
    config=TrainConfig(epochs=1,micro_batch=2,grad_accum=2,max_len=256,head_max_len=128,amp=False,gradient_checkpointing=True,freeze_encoder=False,loss="soft-ce",shuffle_options=("choice",),calib_frac=0,seed=110,log_every=2)
    items,skipped=items_from_rows(tok,rows,256,128)
    assert not skipped and len(items)==12,(len(items),skipped)
    start=time.monotonic();torch.cuda.reset_peak_memory_stats()
    log=io.StringIO()
    with contextlib.redirect_stdout(log):losses=train_model(model,tok,items,config,device,256,128)
    text=log.getvalue();(args.output/"train.log").write_text(text)
    updates=[json.loads(s) for s in text.splitlines() if s.startswith('{"event": "TRAIN_UPDATE"')]
    assert updates and all(u["planned"]==i+1 for i,u in enumerate(updates))
    assert len(updates)==3
    actual=sum(u["applied"] for u in updates);assert actual==updates[-1]["actual"] and actual>0
    assert losses and all(math.isfinite(float(v)) for v in losses)
    peak={"allocated":torch.cuda.max_memory_allocated(),"reserved":torch.cuda.max_memory_reserved()}
    checkpoint=args.output/"checkpoint"
    save_checkpoint(model,tok,dict(cfg,max_len=256,head_max_len=128),str(checkpoint))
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
    test,skip=items_from_rows(tok,rows[:1],256,128);assert not skip and len(test)==1
    rec=calibration_records(model,tok,test,device,256,128,batch_size=1)
    assert len(rec)==1 and all(math.isfinite(float(x)) for x in rec[0][1])
    del model;gc.collect();torch.cuda.empty_cache()
    assert tree_identity(args.base)==before
    result={"status":"V6_TECHNICAL_TRAIN_RELOAD_PASS_NOT_QUALIFIED","scope":"12 independently sealed synthetic train rows only; one train-row inference verifies reload, not heldout quality","base_files":before,"trainer_sha256":sha(pathlib.Path(upstream.__file__)),"runner_sha256":sha(pathlib.Path(__file__)),"train_sha256":sha(args.train),"train_rows":len(rows),"families":6,"torch":torch.__version__,"device":torch.cuda.get_device_name(),"config":config.__dict__,"losses":losses,"updates":updates,"planned_updates":len(updates),"actual_updates":actual,"skipped_updates":len(updates)-actual,"tensors":count,"changed_tensors":len(changed),"changed_encoder":sum("encoder" in k for k in changed),"changed_other":sum("encoder" not in k for k in changed),"finite":True,"reload_finite":True,"checkpoint_files":tree_identity(checkpoint),"memory":peak,"seconds":time.monotonic()-start,"independent_test":"NOT_RUN","quality":"NOT_QUALIFIED","adopted":False}
    (args.output/"receipt.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result,allow_nan=False),flush=True)

if __name__=="__main__":main()
