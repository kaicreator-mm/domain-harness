"""Actual CPU mechanism test on sealed training rows and original Laya checkpoint."""
import argparse, collections, json, math, pathlib, time
import torch
import laya.train as t
from architecture_adapter import attach,save_adapter,load_adapter,sha

def main():
    a=argparse.ArgumentParser()
    a.add_argument("--base",type=pathlib.Path,required=True)
    a.add_argument("--plan",type=pathlib.Path,required=True)
    a.add_argument("--train",type=pathlib.Path,required=True)
    a.add_argument("--output",type=pathlib.Path,required=True)
    a.add_argument("--only",choices=["ngram-depth1","unigram-control-depth1","native-depth1","native-depth2"])
    args=a.parse_args();torch.set_num_threads(2);torch.set_num_interop_threads(1)
    plan=json.loads(args.plan.read_text());assert sha(args.train)==plan["trainSha256"]
    assert sha(args.base/"model.safetensors")==plan["backend"]["baseWeightsSha256"]
    assert sha(t.__file__)==plan["backend"]["trainerSha256"]
    rows=[json.loads(l) for l in args.train.read_text().splitlines()]
    selected={}
    for row in rows:
        c=json.loads(row["state"])["decisionId"]
        selected.setdefault((c,row["expected"]["choice"]),row)
    assert len(selected)==6
    model,tok,_=t.load_checkpoint(str(args.base))
    maxlen=plan["backend"]["config"]["max_len"];headlen=plan["backend"]["config"]["head_max_len"]
    items,skip=t.items_from_rows(tok,list(selected.values()),maxlen,headlen);assert not skip
    enc=[t.encode_item(tok,it,maxlen,headlen) for it in items]
    batch=t.collate_items([enc],tok.pad_token_id)
    args.output.mkdir(parents=False,exist_ok=False)
    def forward(m,b=batch):return m(b["input_ids"],b["attention_mask"],b["marker_pos"],b["marker_mask"],b["qtype"])
    def counts(m):return sum(p.numel() for p in m.parameters())
    def benchmark(m):
        m.eval()
        with torch.no_grad():
            forward(m)
            durations=[]
            for _ in range(3):
                start=time.perf_counter();out=forward(m);durations.append((time.perf_counter()-start)*1000)
        return {"batchRows":len(selected),"milliseconds":durations,"medianMs":sorted(durations)[1]},out
    model.eval();base_params=counts(model)
    base_bench,base=benchmark(model)
    assert all(torch.isfinite(x).all() for x in base)
    print(json.dumps({"baseParameters":base_params,"baseBenchmark":base_bench}),flush=True)
    del model
    result={"schema":"dh-architecture-mechanism-evidence/v1","scope":"actual six sealed train rows, no update to base, no dev/heldout qualification","baseWeightsSha256":sha(args.base/"model.safetensors"),"trainSha256":sha(args.train),"adapterSha256":sha(pathlib.Path(__file__).with_name("architecture_adapter.py")),"baseline":{"parameters":base_params,"benchmark":base_bench},"experiments":{}}
    for kind,depth in [("ngram",1),("unigram-control",1),("native",1),("native",2)]:
        name=kind+"-depth"+str(depth)
        if args.only and args.only!=name:continue
        model,tok,_=t.load_checkpoint(str(args.base));attach(model,kind,depth)
        model.eval();bench,out=benchmark(model)
        diffs=[float((x-y).abs().max()) for x,y in zip(base,out)]
        if depth==1:
            for x,y in zip(base,out):assert torch.allclose(x,y,atol=2e-5,rtol=2e-5),(name,diffs)
        record={"parameters":counts(model),"addedParameters":counts(model)-base_params,"initialMaxAbsDifference":diffs,"benchmark":bench,"loopDepth":depth}
        if kind!="native":
            assert float(model.dh_gram.gate.detach())==0
            if kind=="unigram-control":
                ids=torch.arange(4096,8192,dtype=torch.long).unsqueeze(0)
                # Prepend valid non-special tokens so both gram masks are active.
                ids=torch.cat((torch.tensor([[8192,8193]]),ids),dim=1)
                buckets=[int(index[0,2:].unique().numel()) for index,mask in model.dh_gram.indices(ids,torch.ones_like(ids))]
                assert buckets==[4096,4096],buckets
                record["fullHashBucketPeriod"]=buckets
            assert record["addedParameters"]==2*4096*64+128*model.encoder.config.hidden_size+1
            # Evaluate actual collision/coverage on all train inputs, not validation.
            allitems,skip=t.items_from_rows(tok,rows,maxlen,headlen);assert not skip
            uniq=[set(),set()];hashes=[set(),set()];hits=[0,0]
            for it in allitems:
                e=t.encode_item(tok,it,maxlen,headlen);ids=torch.tensor([e["ids"]]);valid=torch.ones_like(ids)
                for j,(index,mask) in enumerate(model.dh_gram.indices(ids,valid)):
                    for p in mask[0].nonzero().flatten().tolist():
                        n=j+2
                        uniq[j].add(tuple(ids[0,p-n+1:p+1].tolist()) if kind=="ngram" else (int(ids[0,p]),))
                        hashes[j].add(int(index[0,p]));hits[j]+=1
            record["hashCoverage"]=[{"n":j+2,"unique":len(uniq[j]),"usedBuckets":len(hashes[j]),"occurrences":hits[j],"collisions":len(uniq[j])-len(hashes[j])} for j in range(2)]
            for p in model.parameters():p.requires_grad_(False)
            for p in model.dh_gram.parameters():p.requires_grad_(True)
            model.train()
            model.zero_grad(set_to_none=True)
            torch.manual_seed(110)
            logits,_=forward(model)
            loss=t.soft_ce_loss(logits,batch["target"],batch["marker_mask"]);loss.backward()
            gate_grad=float(model.dh_gram.gate.grad)
            assert math.isfinite(gate_grad) and gate_grad!=0
            # Diagnostic gate opening only, no training/adoption. Verify underlying
            # table and projection receive signal once gate is open.
            with torch.no_grad():model.dh_gram.gate.fill_(.1)
            model.zero_grad(set_to_none=True);torch.manual_seed(110)
            logits,_=forward(model);t.soft_ce_loss(logits,batch["target"],batch["marker_mask"]).backward()
            norms={k:float(p.grad.norm()) for k,p in model.dh_gram.named_parameters()}
            assert all(math.isfinite(v) and v>0 for v in norms.values()),norms
            record.update(gateGradient=gate_grad,openedGateGradientNorms=norms)
        else:
            for p in model.parameters():p.requires_grad_(False)
            for p in model.head.layers[1].parameters():p.requires_grad_(True)
            # Track identical module/weight storage across repeated calls, including
            # actual forward (without checkpoint recomputation) and backward.
            calls=[];layer=model.head.layers[1]
            def hook(module,inputs,outputs):
                calls.append({"module":id(module),"weightStorage":module.self_attn.in_proj_weight.untyped_storage().data_ptr()})
            h=layer.register_forward_hook(hook)
            model.train();model.head_checkpointing=False;torch.manual_seed(110)
            logits,_=forward(model);loss=t.soft_ce_loss(logits,batch["target"],batch["marker_mask"]);loss.backward();h.remove()
            assert len(calls)==depth and len({(x["module"],x["weightStorage"]) for x in calls})==1
            grads=[p.grad for p in layer.parameters() if p.grad is not None]
            assert grads and all(torch.isfinite(g).all() for g in grads)
            norm=math.sqrt(sum(float(g.norm())**2 for g in grads));assert norm>0
            record.update(sharedModuleCalls=len(calls),sameParameterStorage=True,loopGradientNorm=norm)
        model.eval()
        with torch.no_grad():before=forward(model)
        manifest=save_adapter(model,args.base,args.output/name)
        del model
        reloaded,_,_=load_adapter(args.base,args.output/name);reloaded.eval()
        with torch.no_grad():after=forward(reloaded)
        for x,y in zip(before,after):assert torch.equal(x,y),(name,float((x-y).abs().max()))
        record.update(reload="BIT_EXACT",deltaBytes=(args.output/name/"delta.safetensors").stat().st_size,deltaSha256=manifest["deltaSha256"],changedKeys=len(manifest["changedKeys"]))
        result["experiments"][name]=record;print(json.dumps({"experiment":name,**record}),flush=True)
        del reloaded
    if not args.only:
        assert result["experiments"]["ngram-depth1"]["addedParameters"]==result["experiments"]["unigram-control-depth1"]["addedParameters"]
        assert result["experiments"]["native-depth1"]["parameters"]==result["experiments"]["native-depth2"]["parameters"]==base_params
    assert sha(args.base/"model.safetensors")==plan["backend"]["baseWeightsSha256"]
    result["status"]="ACTUAL_MECHANISM_PASS_NOT_QUALIFIED";result["quality"]="NOT_QUALIFIED"
    (args.output/"evidence.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
if __name__=="__main__":main()
