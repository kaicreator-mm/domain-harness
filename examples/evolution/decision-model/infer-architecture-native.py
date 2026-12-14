"""Native Laya Agent label-free inference with verified architecture delta asset."""
import argparse, hashlib, json, math, os, pathlib, time
from collections import defaultdict

def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()

def sha_file(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()

def identity(root):
    entries=[]
    for p in sorted(root.rglob("*"),key=lambda p:p.relative_to(root).as_posix()):
        assert not p.is_symlink(),"CHECKPOINT_SYMLINK"
        if p.is_file():
            entries.append(dict(path=p.relative_to(root).as_posix(),bytes=p.stat().st_size,sha256=sha_file(p)))
    assert any(e["path"]=="model.safetensors" for e in entries)
    digest=sha_bytes(json.dumps(entries,ensure_ascii=False,separators=(",",":")).encode())
    return entries,digest

def normalize(req,response):
    ids=list(req["questions"]["choice"]["criteria"])
    ans=response["answers"]["choice"]
    probs=ans["probabilities"]
    assert ans["type"]=="choice" and set(probs)==set(ids) and len(probs)==len(ids)
    assert all(isinstance(probs[k],(int,float)) and math.isfinite(probs[k]) and 0<=probs[k]<=1 for k in ids)
    assert ans["choice"] in ids and probs[ans["choice"]]>=max(probs.values())-1e-6
    total=sum(probs.values())
    assert abs(total-1)<=.001,"PROBABILITY_NORMALIZATION"
    return {k:probs[k]/total for k in ids}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--model",required=True,type=pathlib.Path,help="base native checkpoint")
    p.add_argument("--adapter",required=True,type=pathlib.Path)
    p.add_argument("--panel",required=True,type=pathlib.Path)
    p.add_argument("--output",required=True,type=pathlib.Path)
    p.add_argument("--device",choices=["cpu","cuda"],default="cpu")
    p.add_argument("--threads",type=int,default=2)
    p.add_argument("--batch",type=int,default=4)
    p.add_argument("--max-len",type=int,default=256)
    p.add_argument("--head-max-len",type=int,default=128)
    args=p.parse_args()
    assert args.threads>0 and args.batch>0 and not args.output.exists()
    if args.device=="cpu":os.environ["CUDA_VISIBLE_DEVICES"]=""
    import torch
    from laya.agent import Agent
    torch.set_num_threads(args.threads)
    torch.set_num_interop_threads(1)
    before,base_sha=identity(args.model)
    import architecture_adapter as arch
    def sidecar():
        files=[{"path":f.name,"bytes":f.stat().st_size,"sha256":sha_file(f)} for f in sorted(args.adapter.iterdir()) if f.is_file()]
        assert [f["path"] for f in files]==["delta.safetensors","manifest.json"]
        return files
    delta_before=sidecar()
    model_sha=sha_bytes(json.dumps({"base":base_sha,"adapterSha256":arch.sha(arch.__file__),"files":delta_before},separators=(",",":")).encode())
    raw=args.panel.read_bytes();panel=json.loads(raw)
    assert panel["schema"]=="dh-decision-prediction-input/v1"
    assert panel["split"] in ("calibration","validation","independent-test")
    assert panel["mode"] in ("conditioned","unconditioned")
    assert panel["rows"] and len({r["id"] for r in panel["rows"]})==len(panel["rows"])
    group=defaultdict(list)
    for r in panel["rows"]:
        assert set(r)=={"id","normal","reversed"}
        for order in ("normal","reversed"):
            q=r[order]
            assert set(q)=={"state","questions"} and set(q["questions"])=={"choice"}
            assert set(q["questions"]["choice"])=={"type","instructions","criteria"}
            group[json.dumps(q["questions"],ensure_ascii=False,separators=(",",":"))].append((r["id"],order,q))
    start=time.monotonic()
    agent=Agent(str(args.model),device=args.device,backend="eager",vegaml=False,
                expected_sha256={e["path"]:e["sha256"] for e in before})
    model,tok,cfg=arch.load_adapter(args.model,args.adapter)
    assert cfg==agent.cfg or all(cfg.get(k)==agent.cfg.get(k) for k in ("encoder","head_layers","temperature","temperature_by_options"))
    agent.model=model.to(args.device).eval()
    load_seconds=time.monotonic()-start
    outputs={r["id"]:{"id":r["id"]} for r in panel["rows"]}
    trace=[]
    for question,group_rows in group.items():
        for i in range(0,len(group_rows),args.batch):
            chunk=group_rows[i:i+args.batch]
            t=time.monotonic()
            responses=agent.predict_batch([q["state"] for _,_,q in chunk],json.loads(question),
                                          batch_size=args.batch,max_len=args.max_len,head_max_len=args.head_max_len)
            elapsed=(time.monotonic()-t)*1000
            assert len(responses)==len(chunk)
            for (rid,order,req),res in zip(chunk,responses):
                outputs[rid][order]=normalize(req,res)
                usage=res.get("usage",{})
                trace.append(dict(id=rid,order=order,requestSha256=sha_bytes(json.dumps(req,ensure_ascii=False,separators=(",",":")).encode()),responseSha256=sha_bytes(json.dumps(res,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()),batchMilliseconds=elapsed,batchRows=len(chunk),usage=usage))
    after,after_sha=identity(args.model)
    assert before==after and base_sha==after_sha and delta_before==sidecar(),"MODEL_BYTES_CHANGED_DURING_INFERENCE"
    result=dict(schema="dh-decision-probability-panel/v1",status="INFERENCE_COMPLETED_NOT_QUALIFIED",
                modelSha256=model_sha,profileSha256=panel["profileSha256"],inputSha256=panel["inputSha256"],
                predictionInputSha256=sha_bytes(raw),split=panel["split"],mode=panel["mode"],
                rows=list(outputs.values()),trace=trace,device=args.device,threads=args.threads,batch=args.batch,
                maxLen=args.max_len,headMaxLen=args.head_max_len,loadSeconds=load_seconds,seconds=time.monotonic()-start,
                runtime=dict(baseSha256=base_sha,architecture=model.dh_architecture,adapterSha256=arch.sha(arch.__file__),torch=torch.__version__,agentSha256=sha_file(pathlib.Path(__import__("laya.agent",fromlist=["Agent"]).__file__)),runnerSha256=sha_file(pathlib.Path(__file__))))
    with args.output.open("x") as f:json.dump(result,f,ensure_ascii=False,allow_nan=False,indent=2);f.write("\n")
    print(json.dumps(dict(status=result["status"],rows=len(outputs),requests=len(trace),modelSha256=model_sha,seconds=result["seconds"],device=args.device)))

if __name__=="__main__":main()
