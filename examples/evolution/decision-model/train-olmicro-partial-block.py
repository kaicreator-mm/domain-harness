"""R15.2: matched last-block adaptation with exact frozen-prefix boundary replay.
Use the same R15 train rows, order exposures, head and optimizer update schedule.
Native mask construction; compare batched replay to actual complete forward before updates.
No gradient to frozen prefix, no independent test.
"""
import argparse, importlib, importlib.util, json, math, pathlib, random, sys, time, gc
import torch
from tokenizers import Tokenizer
from safetensors.torch import save_file, load_file
def import_file(name,p):
    s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
prev=import_file("r15",pathlib.Path(__file__).with_name("compare-olmicro-typed-heads.py"))
sha,canonical,digest,write=prev.sha,prev.canonical,prev.digest,prev.write
def load(base,device):
    t0=prev.load_t0();t0.verify(base);base=base.resolve();sys.path.insert(0,str(base.parent))
    mod=importlib.import_module(base.name+".modeling_olmicro");assert pathlib.Path(mod.__file__).resolve()==base/"modeling_olmicro.py"
    lm,info=mod.OlmicroForCausalLM.from_pretrained(base,local_files_only=True,use_safetensors=True,dtype=torch.float32,attn_implementation="eager",output_loading_info=True)
    assert not any(info.get(k) for k in ("missing_keys","unexpected_keys","mismatched_keys")),info
    model=lm.model.to(device).eval();model.config.use_cache=False;del lm
    assert len(model.layers)==10 and model.config.layer_types[-1]=="full_attention" and model.rotary_emb is None
    for p in model.parameters():p.requires_grad_(False)
    return model,mod,t0
def capture(model,tok,q,route,device):
    keys,seqs,positions=prev.encode(tok,q,route);pieces=[];refs=[]
    def hook(module,args,kw):
        assert len(args)==1 and kw["use_cache"] is False and kw["past_key_values"] is None and kw["position_embeddings"] is None
        pieces.append(args[0][0].detach().clone())
    handle=model.layers[-1].register_forward_pre_hook(hook,with_kwargs=True)
    try:
        with torch.no_grad():
            for seq in seqs:
                h=model(input_ids=torch.tensor([seq],device=device),use_cache=False).last_hidden_state[0]
                refs.append(h.detach().clone())
    finally:handle.remove()
    assert len(pieces)==len(seqs) and all(torch.isfinite(p).all() for p in pieces)
    reference=torch.stack([refs[i][pos] for i,pos in enumerate(positions)]) if route=="d1" else refs[0][positions]
    return {"keys":keys,"pieces":pieces,"positions":positions,"reference":reference,"tokens":sum(map(len,seqs))}
def replay(model,mod,entries,route):
    # Pad right only for the final full-attention block; frozen linear-attention
    # prefix was evaluated without padding or cache for each original sequence.
    pieces=[x for e in entries for x in e["pieces"]];lengths=[len(x) for x in pieces]
    n=max(lengths);dev=pieces[0].device;h=pieces[0].new_zeros((len(pieces),n,pieces[0].shape[-1]))
    valid=torch.zeros((len(pieces),n),device=dev,dtype=torch.long)
    for i,x in enumerate(pieces):h[i,:len(x)]=x;valid[i,:len(x)]=1
    pos=torch.arange(n,device=dev)[None,:].expand(len(pieces),-1)
    mask=mod.create_causal_mask(config=model.config,inputs_embeds=h,attention_mask=valid,position_ids=pos,past_key_values=None)
    z=model.layers[-1](h,position_embeddings=None,attention_mask=mask,position_ids=pos,past_key_values=None,use_cache=False)
    z=model.norm(z);out=[];off=0
    for e in entries:
        if route=="d1":out.append(torch.stack([z[off+i,p] for i,p in enumerate(e["positions"])]));off+=len(e["pieces"])
        else:out.append(z[off,e["positions"]]);off+=1
    assert off==len(pieces)
    return torch.stack(out)
def reverse(q):
    c=q["questions"]["choice"];return {**q,"questions":{"choice":{**c,"criteria":dict(reversed(list(c["criteria"].items())))}}}
def main():
    a=argparse.ArgumentParser()
    for p in ("base","train","panels","output"):a.add_argument("--"+p,type=pathlib.Path,required=True)
    a.add_argument("--route",choices=["d1","d2"],required=True);args=a.parse_args()
    assert torch.cuda.is_available() and sha(args.train)=="609d40c9bcaeade0d3ff0c65b04c5ee733438676d9f772759a96a62d89a31d0c"
    torch.set_num_threads(2);torch.manual_seed(110);dev="cuda";route=args.route
    assert not args.output.exists();args.output.mkdir(parents=True)
    model,mod,t0=load(args.base,dev);tok=Tokenizer.from_file(str(args.base/"tokenizer.json"))
    rows=[json.loads(x) for x in args.train.read_text().splitlines()];assert len(rows)==126 and len({r["id"] for r in rows})==126
    panels={f"{s}-{m}":json.loads((args.panels/f"{s}-{m}.json").read_bytes()) for s in ("calibration","validation") for m in ("conditioned","unconditioned")}
    start=time.monotonic();torch.cuda.reset_peak_memory_stats();tr=[]
    for i,r in enumerate(rows):
        q={"state":r["state"],"questions":r["questions"]};c=capture(model,tok,q,route,dev)
        rev=capture(model,tok,reverse(q),route,dev) if route=="d2" else None
        target=r["expected"]["choice"];assert target in c["keys"]
        tr.append({"id":r["id"],"entries":[c,rev] if rev is not None else [c],"targets":[c["keys"].index(target),(rev["keys"] if rev else c["keys"][::-1]).index(target)]})
        if (i+1)%32==0:print(json.dumps({"route":route,"cachedRows":i+1}),flush=True)
    # Verify every cached training representation against native full-forward
    # readouts with batched variable lengths and native final-layer mask.
    maxerr=0.
    with torch.no_grad():
        for off in range(0,len(tr),4):
            entries=[e for r in tr[off:off+4] for e in r["entries"]];actual=replay(model,mod,entries,route);expected=torch.stack([e["reference"] for e in entries])
            assert torch.isfinite(actual).all()
            maxerr=max(maxerr,float((actual-expected).abs().max()))
            assert torch.allclose(actual,expected,atol=2e-4,rtol=2e-4),(route,maxerr)
    cache_seconds=time.monotonic()-start
    print(json.dumps({"route":route,"stage":"boundary-parity","maxAbs":maxerr,"rows":126,"seconds":cache_seconds}),flush=True)
    for p in model.layers[-1].parameters():p.requires_grad_(True)
    for p in model.norm.parameters():p.requires_grad_(True)
    # Keep dropout off in both arms; source config has attention dropout 0.
    torch.manual_seed(110);head=prev.Head(model.config.hidden_size).to(dev)
    named={n:p for n,p in model.named_parameters() if p.requires_grad};assert all(n.startswith(("layers.9.","norm.")) for n in named)
    before={n:p.detach().cpu().clone() for n,p in named.items()}
    params=list(named.values())+list(head.parameters())
    opt=torch.optim.AdamW([{"params":list(named.values()),"lr":2e-5},{"params":head.parameters(),"lr":.001}],weight_decay=.01)
    rng=random.Random(110);steps=160;sched=torch.optim.lr_scheduler.CosineAnnealingLR(opt,T_max=steps,eta_min=0.)
    # identical head initial LR and exposures to R15, cosine end LR differs
    # (R15 eta_min=.0001); this comparison changes trainable scope AND schedule.
    losses=[];traces=[];grad_first={};updates=0;training_start=time.monotonic()
    def logits(rs):
        entries=[e for r in rs for e in r["entries"]];h=replay(model,mod,entries,route)
        if route=="d1":h=torch.stack([h,h.flip(1)],dim=1).reshape(-1,h.shape[-2],h.shape[-1])
        return head(h)
    for epoch in range(10):
        order=list(range(len(tr)));rng.shuffle(order);total=0.
        for off in range(0,len(order),8):
            batch=[tr[i] for i in order[off:off+8]];opt.zero_grad(set_to_none=True)
            for m in range(0,len(batch),2):
                rs=batch[m:m+2];y=torch.tensor([y for r in rs for y in r["targets"]],device=dev)
                scores=logits(rs);loss=torch.nn.functional.cross_entropy(scores,y)
                assert torch.isfinite(loss);(loss*len(rs)/len(batch)).backward();total+=float(loss.detach())*len(rs)
            if updates==0:
                for group,ps in [("lastBlock",[p for n,p in named.items() if n.startswith("layers.9.")]),("norm",list(model.norm.parameters())),("head",list(head.parameters()))]:
                    grad_first[group]={"tensors":len(ps),"finiteNonzero":sum(p.grad is not None and bool(torch.isfinite(p.grad).all()) and bool(p.grad.abs().sum()>0) for p in ps)}
                    assert grad_first[group]["finiteNonzero"]>0
            torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True);opt.step();sched.step();updates+=1
        losses.append(total/len(tr));traces.append(digest(canonical([tr[i]["id"] for i in order])))
        print(json.dumps({"route":route,"epoch":epoch+1,"loss":losses[-1],"updates":updates}),flush=True)
    assert updates==steps
    changed=[n for n,p in named.items() if not torch.equal(p.detach().cpu(),before[n])];assert changed
    assert all(torch.isfinite(p).all() for p in params)
    with torch.no_grad():
        head.eval();tc=0
        for off in range(0,len(tr),4):
            rs=tr[off:off+4];s=logits(rs);y=torch.tensor([y for r in rs for y in r["targets"]],device=dev);tc+=int((s.argmax(-1)==y).sum())
    training_seconds=time.monotonic()-training_start
    # Save only trained suffix + head; untouched base remains required.
    path=args.output/"adaptation.safetensors"
    save_file({**{"backbone."+n:p.detach().cpu().contiguous() for n,p in named.items()},**{"head."+n:p.detach().cpu().contiguous() for n,p in head.state_dict().items()}},str(path))
    with torch.no_grad():ref=logits(tr[:2]).detach().cpu()
    peak={"allocated":torch.cuda.max_memory_allocated(),"reserved":torch.cuda.max_memory_reserved()}
    del opt,sched,params,before,named,tr,model,head;gc.collect();torch.cuda.empty_cache()
    model,mod,t0=load(args.base,dev);head=prev.Head(model.config.hidden_size).to(dev).eval()
    weights=load_file(str(path));dest=dict(model.named_parameters());expected={n for n in dest if n.startswith(("layers.9.","norm."))}
    assert {n.removeprefix("backbone.") for n in weights if n.startswith("backbone.")}==expected
    with torch.no_grad():
        for n in expected:dest[n].copy_(weights["backbone."+n])
    head.load_state_dict({n.removeprefix("head."):v for n,v in weights.items() if n.startswith("head.")},strict=True)
    def predict(q):
        keys,h,n,c,m=prev.features(model,tok,q,route,dev)
        with torch.inference_mode():s=head(h.to(dev));p=torch.softmax(s,dim=-1).cpu().tolist()
        return keys,s.detach().cpu(),p,n,c,m
    check=[]
    for r in rows[:2]:
        q={"state":r["state"],"questions":r["questions"]};check.extend([predict(q)[1],predict(reverse(q))[1]])
    actual=torch.stack(check);reloaderr=float((ref-actual).abs().max())
    assert torch.allclose(ref,actual,atol=2e-4,rtol=2e-4),reloaderr
    identity=digest(canonical({"base":t0.PINS,"runner":sha(pathlib.Path(__file__)),"priorRunner":sha(pathlib.Path(prev.__file__)),"route":route,"adaptation":sha(path)}))
    panelstats={}
    for name,p in panels.items():
        recs=[];trace=[];t=time.monotonic()
        for r in p["rows"]:
            rec={"id":r["id"]}
            for order in ("normal","reversed"):
                q=r[order];tt=time.monotonic();k,s,pr,n,c,m=predict(q);rec[order]=dict(zip(k,pr))
                trace.append({"id":r["id"],"order":order,"requestSha256":digest(canonical(q)),"responseSha256":digest(canonical(rec[order])),"milliseconds":(time.monotonic()-tt)*1000,"usage":{"truncated":False,"backboneTokens":n,"backboneCalls":c,"maxSequence":m}})
            recs.append(rec)
        z={"schema":"dh-decision-probability-panel/v1","status":"INFERENCE_COMPLETED_NOT_QUALIFIED","modelSha256":identity,"profileSha256":p["profileSha256"],"inputSha256":p["inputSha256"],"predictionInputSha256":sha(args.panels/f"{name}.json"),"split":p["split"],"mode":p["mode"],"rows":recs,"trace":trace,"seconds":time.monotonic()-t}
        f=args.output/f"{name}.json";write(f,z);panelstats[name]={"sha256":sha(f),"requests":len(trace),"seconds":z["seconds"],"tokens":sum(t["usage"]["backboneTokens"] for t in trace),"calls":sum(t["usage"]["backboneCalls"] for t in trace)}
        print(json.dumps({"route":route,"panel":name,**panelstats[name]}),flush=True)
    t0.verify(args.base)
    receipt={"schema":"dh-r15-partial-block-actual/v1","status":"ACTUAL_PARTIAL_TRAIN_RELOAD_PASS_NOT_QUALIFIED","route":route,"baseRevision":"04437a6ce781aa9fbd3063f74d372cf7e1999c06","sourcePins":t0.PINS,"runnerSha256":sha(pathlib.Path(__file__)),"priorRunnerSha256":sha(pathlib.Path(prev.__file__)),"trainSha256":sha(args.train),"trainRows":126,"trainCorrect":tc,"trainRequests":252,"epochs":10,"batchRows":8,"microRows":2,"seed":110,"actualUpdates":updates,"losses":losses,"epochTraceSha256":traces,"trainableBackboneParameters":sum(dest[n].numel() for n in expected),"headParameters":sum(p.numel() for p in head.parameters()),"changedBackboneTensors":changed,"gradientFirst":grad_first,"cachedBoundaryMaxAbs":maxerr,"reloadFullForwardMaxAbs":reloaderr,"cacheSeconds":cache_seconds,"trainingSeconds":training_seconds,"memory":peak,"adaptationSha256":sha(path),"adaptationBytes":path.stat().st_size,"modelSha256":identity,"panels":panelstats,"quality":"NOT_QUALIFIED","independentTest":"NOT_RUN"}
    write(args.output/"receipt.json",receipt);print(json.dumps(receipt),flush=True)
if __name__=="__main__":main()
