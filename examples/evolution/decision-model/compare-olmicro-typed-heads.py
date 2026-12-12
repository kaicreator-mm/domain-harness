"""R15: matched frozen-backbone D1/D2 comparison, existing sealed EN/ZH data only.
D1 independent candidate suffixes; D2 one causal sequence, candidate-end readouts
and final set readout. Same symmetric learned head and supervision.
D2 order sensitivity is measured, not assumed away. No full-backbone update.
"""
import argparse, hashlib, importlib, importlib.util, json, math, pathlib, random, sys, time
import torch
from tokenizers import Tokenizer
from safetensors.torch import save_file, load_file
def canonical(x):return json.dumps(x,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
def digest(x):return hashlib.sha256(x).hexdigest()
def sha(p):return digest(p.read_bytes())
def write(p,x):
    with p.open("x") as f:json.dump(x,f,ensure_ascii=False,indent=2,allow_nan=False);f.write("\n")
def load_t0():
    s=importlib.util.spec_from_file_location("t0",pathlib.Path(__file__).with_name("test-olmicro-typed-conversion.py"))
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def encode(tok,q,route):
    state=json.loads(q["state"]);assert set(state)=={"decisionId","goal","context"}
    criteria=q["questions"]["choice"]["criteria"];keys=list(criteria);assert len(keys)>=3 and "abstain" in keys and len(set(keys))==len(keys)
    prefix="Decision goal: "+state["goal"]+"\nDecision-time context: "+canonical(state["context"]).decode()
    # Explicit token concatenation makes prefix/suffix boundaries identical.
    ids=lambda s:tok.encode(s,add_special_tokens=False).ids
    p=ids(prefix);parts=[ids("\nCandidate definition: "+criteria[k]+"\nDecision score:") for k in keys]
    assert p and all(parts)
    if route=="d1":seqs=[p+s for s in parts];pos=[len(x)-1 for x in seqs]
    elif route=="d2":
        seq=p.copy();pos=[]
        for s in parts:seq+=s;pos.append(len(seq)-1)
        seqs=[seq]
    else:raise ValueError(route)
    assert max(map(len,seqs))<=512
    return keys,seqs,pos
def features(model,tok,q,route,device):
    keys,seqs,pos=encode(tok,q,route)
    with torch.inference_mode():
        if route=="d1":
            h=torch.stack([model(input_ids=torch.tensor([x],device=device),use_cache=False).last_hidden_state[0,j] for x,j in zip(seqs,pos)])
        else:
            h=model(input_ids=torch.tensor(seqs,device=device),use_cache=False).last_hidden_state[0,pos]
        assert torch.isfinite(h).all()
        h=h.float().cpu().clone()
    # Each causal candidate-end can see prefix and prior candidates, NOT later
    # candidates; symmetric head explicitly receives all readouts.
    return keys,h.clone(),sum(map(len,seqs)),len(seqs),max(map(len,seqs))
class Head(torch.nn.Module):
    def __init__(self,h):
        super().__init__();self.net=torch.nn.Sequential(torch.nn.Linear(h*2,64),torch.nn.GELU(),torch.nn.Linear(64,1))
    def forward(self,x):
        pooled=x.mean(dim=-2,keepdim=True).expand_as(x)
        return self.net(torch.cat([x,pooled],dim=-1)).squeeze(-1)
def train_head(train,dim,seed,device):
    torch.manual_seed(seed);rng=random.Random(seed);head=Head(dim).to(device)
    opt=torch.optim.AdamW(head.parameters(),lr=.001,weight_decay=.01)
    epochs=10;batch=8;steps=epochs*math.ceil(len(train)/batch)
    sched=torch.optim.lr_scheduler.CosineAnnealingLR(opt,T_max=steps,eta_min=.0001)
    losses=[];traces=[];actual=0;start=time.monotonic()
    before={k:v.detach().clone() for k,v in head.state_dict().items()}
    for epoch in range(epochs):
        order=list(range(len(train)));rng.shuffle(order);total=0.;seen=0
        for off in range(0,len(order),batch):
            rows=[train[i] for i in order[off:off+batch]]
            # Two candidate orders per original row, trained together.
            x=torch.stack([a for r in rows for a in r["features"]]).to(device)
            y=torch.tensor([v for r in rows for v in r["targets"]],device=device)
            opt.zero_grad(set_to_none=True);loss=torch.nn.functional.cross_entropy(head(x),y);assert torch.isfinite(loss)
            loss.backward();torch.nn.utils.clip_grad_norm_(head.parameters(),1.,error_if_nonfinite=True)
            opt.step();sched.step();actual+=1;total+=float(loss.detach())*len(y);seen+=len(y)
        losses.append(total/seen);traces.append(digest(canonical([train[i]["id"] for i in order])))
    assert actual==steps==160 and any(not torch.equal(before[k],v) for k,v in head.state_dict().items())
    return head.eval(),{"epochs":epochs,"batchRows":batch,"candidateOrdersPerRow":2,"seed":seed,"actualUpdates":actual,"losses":losses,"epochTraceSha256":traces,"seconds":time.monotonic()-start,"trainableParameters":sum(p.numel() for p in head.parameters()),"backboneUpdates":0}
def main():
    a=argparse.ArgumentParser()
    for p in ("base","train","panels","output"):a.add_argument("--"+p,type=pathlib.Path,required=True)
    a.add_argument("--device",choices=["cuda","cpu"],required=True);args=a.parse_args()
    assert sha(args.train)=="609d40c9bcaeade0d3ff0c65b04c5ee733438676d9f772759a96a62d89a31d0c"
    t0=load_t0();base=args.base.resolve();t0.verify(base);assert not args.output.exists()
    torch.set_num_threads(2);torch.manual_seed(110)
    sys.path.insert(0,str(base.parent));mod=importlib.import_module(base.name+".modeling_olmicro")
    assert pathlib.Path(mod.__file__).resolve()==(base/"modeling_olmicro.py").resolve()
    lm,info=mod.OlmicroForCausalLM.from_pretrained(base,local_files_only=True,use_safetensors=True,dtype=torch.float32,attn_implementation="eager",output_loading_info=True)
    assert not info.get("missing_keys") and not info.get("unexpected_keys") and not info.get("mismatched_keys"),info
    model=lm.model.to(args.device).eval();model.config.use_cache=False
    del lm
    for p in model.parameters():p.requires_grad_(False)
    tok=Tokenizer.from_file(str(base/"tokenizer.json"))
    rows=[json.loads(x) for x in args.train.read_text().splitlines()]
    assert len(rows)==126 and len({r["id"] for r in rows})==126
    panels={f"{s}-{m}":json.loads((args.panels/f"{s}-{m}.json").read_bytes()) for s in ("calibration","validation") for m in ("conditioned","unconditioned")}
    assert all(p["split"] in ("calibration","validation") for p in panels.values())
    # Mechanism preflight: head permutation equivariance independent of causal representation.
    h=Head(model.config.hidden_size);x=torch.randn(3,model.config.hidden_size);assert torch.allclose(h(x),h(x.flip(0)).flip(0),atol=1e-6)
    args.output.mkdir()
    for route in ("d1","d2"):
        d=args.output/route;d.mkdir();start=time.monotonic()
        if args.device=="cuda":torch.cuda.reset_peak_memory_stats()
        stats={"requests":0,"backboneTokens":0,"backboneCalls":0,"maxSequence":0}
        def feat(q):
            k,h,n,c,m=features(model,tok,q,route,args.device)
            stats["requests"]+=1;stats["backboneTokens"]+=n;stats["backboneCalls"]+=c;stats["maxSequence"]=max(stats["maxSequence"],m)
            return k,h,n,c,m
        tr=[]
        for i,r in enumerate(rows):
            q={"state":r["state"],"questions":r["questions"]};criteria=q["questions"]["choice"]["criteria"];assert r["expected"]["choice"] in criteria
            # D1/D2 both see exact same candidate definition order.
            rev={**q,"questions":{"choice":{**q["questions"]["choice"],"criteria":dict(reversed(list(criteria.items())))}}}
            # Actual D1 feature extraction reuses identical candidate representations
            # for training reversal only; inference still measures both orders.
            k,h,*_=feat(q)
            if route=="d1":kr,hr=k[::-1],h.flip(0)
            else:kr,hr,*_=feat(rev)
            tr.append({"id":r["id"],"features":[h,hr],"targets":[k.index(r["expected"]["choice"]),kr.index(r["expected"]["choice"])]})
            if (i+1)%32==0:print(json.dumps({"route":route,"stage":"train-features","rows":i+1}),flush=True)
        extractSeconds=time.monotonic()-start
        head,training=train_head(tr,model.config.hidden_size,110,args.device)
        hp=d/"head.safetensors";save_file({k:v.detach().cpu().contiguous() for k,v in head.state_dict().items()},str(hp))
        reload=Head(model.config.hidden_size).to(args.device);reload.load_state_dict(load_file(str(hp)),strict=True);reload.eval()
        with torch.inference_mode():
            test=tr[0]["features"][0].to(args.device);assert torch.equal(head(test),reload(test))
        trainingStats=dict(stats);stats={"requests":0,"backboneTokens":0,"backboneCalls":0,"maxSequence":0}
        # Train-only diagnostic, no cal/val labels.
        with torch.inference_mode():
            tc=sum(int(reload(x.to(args.device)).argmax().item()==y) for r in tr for x,y in zip(r["features"],r["targets"]))
        identity=digest(canonical({"base":t0.PINS,"runner":sha(pathlib.Path(__file__)),"route":route,"head":sha(hp)}))
        outputs={}
        for name,p in panels.items():
            ps=args.panels/f"{name}.json";records=[];trace=[];t=time.monotonic()
            for r in p["rows"]:
                rec={"id":r["id"]}
                for order in ("normal","reversed"):
                    q=r[order];tt=time.monotonic();k,h,n,c,m=feat(q)
                    with torch.inference_mode():probs=torch.softmax(reload(h.to(args.device)),dim=-1).cpu().tolist()
                    rec[order]=dict(zip(k,probs));trace.append({"id":r["id"],"order":order,"requestSha256":digest(canonical(q)),"responseSha256":digest(canonical(rec[order])),"milliseconds":(time.monotonic()-tt)*1000,"usage":{"truncated":False,"backboneTokens":n,"backboneCalls":c,"maxSequence":m}})
                records.append(rec)
            z={"schema":"dh-decision-probability-panel/v1","status":"INFERENCE_COMPLETED_NOT_QUALIFIED","modelSha256":identity,"profileSha256":p["profileSha256"],"inputSha256":p["inputSha256"],"predictionInputSha256":sha(ps),"split":p["split"],"mode":p["mode"],"rows":records,"trace":trace,"seconds":time.monotonic()-t}
            f=d/f"{name}.json";write(f,z);outputs[name]={"sha256":sha(f),"requests":len(trace),"seconds":z["seconds"]}
            print(json.dumps({"route":route,"panel":name,**outputs[name]}),flush=True)
        receipt={"schema":"dh-frozen-typed-head-comparison/v1","status":"ACTUAL_TRAIN_AND_RELOAD_PASS_NOT_QUALIFIED","route":route,"baseRevision":"04437a6ce781aa9fbd3063f74d372cf7e1999c06","sourcePins":t0.PINS,"runnerSha256":sha(pathlib.Path(__file__)),"trainSha256":sha(args.train),"trainRows":126,"trainCorrect":tc,"trainRequests":252,"training":training,"trainingFeatureStats":trainingStats,"featureSeconds":extractSeconds,"evaluationStats":stats,"headSha256":sha(hp),"modelSha256":identity,"panels":outputs,"headStrictReload":True,"backboneParameters":sum(p.numel() for p in model.parameters()),"device":args.device,"memory":None if args.device=="cpu" else {"allocated":torch.cuda.max_memory_allocated(),"reserved":torch.cuda.max_memory_reserved()},"quality":"NOT_QUALIFIED","independentTest":"NOT_RUN"}
        write(d/"receipt.json",receipt);print(json.dumps(receipt),flush=True)
    t0.verify(base)
if __name__=="__main__":main()
