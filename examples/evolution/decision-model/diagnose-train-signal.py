"""Train-only native signal diagnosis, no model updates or heldout input."""
import argparse, collections, hashlib, itertools, json, pathlib, time
import torch
import laya.train as t
from transformers import AutoTokenizer
import importlib.util
_spec=importlib.util.spec_from_file_location('dh_native_inference',pathlib.Path(__file__).with_name('infer-laya-native.py'))
_native=importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_native)
identity=_native.identity

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    a=argparse.ArgumentParser()
    a.add_argument("--plan",type=pathlib.Path,required=True)
    a.add_argument("--train",type=pathlib.Path,required=True)
    a.add_argument("--base",type=pathlib.Path,required=True)
    a.add_argument("--mixed",type=pathlib.Path,required=True)
    a.add_argument("--specialists",type=pathlib.Path,required=True)
    a.add_argument("--output",type=pathlib.Path,required=True)
    args=a.parse_args()
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    plan=json.loads(args.plan.read_text())
    assert sha(args.train)==plan["trainSha256"] and sha(pathlib.Path(t.__file__))==plan["backend"]["trainerSha256"]
    assert sha(args.base/"model.safetensors")==plan["backend"]["baseWeightsSha256"]
    rows=[json.loads(l) for l in args.train.read_text().splitlines()]
    assert len(rows)==plan["trainRows"] and len({r["id"] for r in rows})==len(rows)
    tok=AutoTokenizer.from_pretrained(args.base/"tokenizer")
    max_len=plan["backend"]["config"]["max_len"]
    head_max=plan["backend"]["config"]["head_max_len"]
    items,skip=t.items_from_rows(tok,rows,max_len,head_max)
    assert not skip and len(items)==len(rows)
    # All six orderings, independently verify native target slot mapping against
    # external candidate IDs; find conflicting identical model-visible sequences.
    groups=collections.defaultdict(list)
    report={}
    for row,it in zip(rows,items):
        c=json.loads(row["state"])["decisionId"]
        ids=list(row["questions"]["choice"]["criteria"])
        target=row["expected"]["choice"]
        assert it["target"]==[float(x==target) for x in ids]
        for order in itertools.permutations(range(len(ids))):
            order=list(order)
            enc=t.encode_item(tok,it,max_len,head_max,order)
            actual,markers,stats,trunc=t.build_sequence(tok,row["state"],it["q"],max_len,head_max,option_order=order,return_stats=True,return_truncation_stats=True)
            assert actual==enc["ids"] and markers==enc["markers"] and len(markers)==len(ids)
            assert enc["target"]==[float(ids[i]==target) for i in order]
            g=groups[c]
            g.append((row,it,order,enc,stats,trunc))
    for c,g in groups.items():
        same=collections.defaultdict(set)
        for _,_,_,enc,_,_ in g:same[(tuple(enc["ids"]),tuple(enc["markers"]))].add(tuple(enc["target"]))
        report[c]={"trainRows":len(g)//6,"permutations":len(g),"targetCounts":dict(collections.Counter(row["expected"]["choice"] for row,_,order,_,_,_ in g if order==[0,1,2])),"truncated":sum(trunc["truncated"] for *_,trunc in g),"maxSequenceLength":max(len(x[3]["ids"]) for x in g),"maxStateTokens":max(x[5]["state_tokens"] for x in g),"collapsedOptions":sum(x[4]["options"]!=x[4]["options_distinct"] for x in g),"conflictingEncodedInputs":sum(len(x)>1 for x in same.values()),"uniqueEncodedInputs":len(same)}
    print(json.dumps({"encoding":report}),flush=True)
    # Evaluate two fixed orderings on *training* rows for base/mixed/specialist,
    # with the exact native loss and marker logits. No gradient/update.
    models=[("original",args.base,list(groups)),("r3-mixed",args.mixed,list(groups))]
    models += [(c,args.specialists/c/"actual/checkpoint",[c]) for c in groups]
    results={}
    for name,path,domains in models:
        before,digest=identity(path)
        model,mtok,cfg=t.load_checkpoint(str(path));model.eval()
        assert mtok.get_vocab()==tok.get_vocab()
        results[name]={"modelSha256":digest,"domains":{}}
        start=time.monotonic()
        for c in domains:
            chosen=[x for x in groups[c] if x[2] in ([0,1,2],[1,0,2])]
            class_stats=collections.defaultdict(lambda:{"count":0,"correct":0,"loss":0.0,"meanMaxProbability":0.0})
            predicted=collections.Counter();total_loss=0.0;correct=0
            with torch.no_grad():
                for k in range(0,len(chosen),8):
                    sub=chosen[k:k+8]
                    b=t.collate_items([[x[3] for x in sub]],tok.pad_token_id)
                    logits=t._forward(model,b,torch.device("cpu"),False,False)
                    lp=torch.log_softmax(logits.masked_fill(~b["marker_mask"],-1e9),-1)
                    prob=lp.exp()
                    assert torch.isfinite(prob).all()
                    losses=-(lp*b["target"]*b["marker_mask"]).sum(-1)
                    for j,(row,_,order,enc,_,_) in enumerate(sub):
                        ids=list(row["questions"]["choice"]["criteria"])
                        expected=row["expected"]["choice"];got=ids[order[int(prob[j].argmax())]]
                        z=class_stats[expected];z["count"]+=1;z["correct"]+=int(got==expected);z["loss"]+=float(losses[j]);z["meanMaxProbability"]+=float(prob[j].max())
                        predicted[got]+=1;correct+=int(got==expected);total_loss+=float(losses[j])
            for z in class_stats.values():
                z["loss"]/=z["count"];z["meanMaxProbability"]/=z["count"]
            results[name]["domains"][c]={"requests":len(chosen),"correct":correct,"meanLoss":total_loss/len(chosen),"predictedCounts":dict(predicted),"classes":dict(class_stats)}
        assert identity(path)==(before,digest)
        print(json.dumps({"model":name,"seconds":time.monotonic()-start,"domains":results[name]["domains"]}),flush=True)
        del model,mtok
    # Actual finite backward on one row of each available target class per domain,
    # base checkpoint, CPU, no optimizer. Record encoder/head norms separately.
    before,digest=identity(args.base)
    model,_,_=t.load_checkpoint(str(args.base));model.train()
    gradients={}
    for c,g in groups.items():
        representatives={}
        for row,it,order,enc,*_ in g:
            if order==[0,1,2]:representatives.setdefault(row["expected"]["choice"],enc)
        model.zero_grad(set_to_none=True)
        batch=t.collate_items([list(representatives.values())],tok.pad_token_id)
        logits=t._forward(model,batch,torch.device("cpu"),False,False)
        loss=t.soft_ce_loss(logits,batch["target"],batch["marker_mask"]);loss.backward()
        norms={k:{"tensors":0,"nonzero":0,"squaredNorm":0.0} for k in ("encoder","head")}
        for name,param in model.named_parameters():
            if param.grad is None:continue
            z=norms["encoder" if name.startswith("encoder.") else "head"];g2=param.grad.detach().float().norm().item()
            assert torch.isfinite(param.grad).all()
            z["tensors"]+=1;z["nonzero"]+=int(g2>0);z["squaredNorm"]+=g2*g2
        gradients[c]={"classes":sorted(representatives),"loss":float(loss.detach()),"norms":{k:{**v,"norm":v["squaredNorm"]**.5} for k,v in norms.items()}}
        print(json.dumps({"gradient":c,**gradients[c]}),flush=True)
    assert identity(args.base)==(before,digest)
    with args.output.open("x") as f:json.dump({"schema":"dh-train-signal-diagnosis/v1","scope":"train only; no update, no development or independent test inputs","planSha256":sha(args.plan),"trainSha256":sha(args.train),"trainerSha256":sha(pathlib.Path(t.__file__)),"encoding":report,"models":results,"baseGradients":gradients,"quality":"NOT_QUALIFIED"},f,indent=2,allow_nan=False);f.write("\n")

if __name__=="__main__":main()
