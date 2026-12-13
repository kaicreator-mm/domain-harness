"""Exploratory pair-aware last-layer fine-tuning, matched consumed dev only."""
import hashlib,json,math,os,pathlib,resource,time,unicodedata
os.environ["CUDA_VISIBLE_DEVICES"]=""
os.environ["HF_HUB_OFFLINE"]="1"
os.environ["TOKENIZERS_PARALLELISM"]="false"
import torch
from torch import nn
from torch.nn import functional as F
from transformers import AutoTokenizer,AutoModel
from safetensors.torch import save_file,load_file

root=pathlib.Path(__file__).resolve().parent
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v): p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
def main():
    start=time.monotonic()
    torch.set_num_threads(min(4,os.cpu_count() or 1))
    torch.manual_seed(5704)
    torch.use_deterministic_algorithms(True)
    manifest=json.loads((root/"encoder.json").read_text())
    assert manifest["revision"]=="614241f622f53c4eeff9890bdc4f31cfecc418b3"
    assert manifest["license"]=="mit"
    modeldir=pathlib.Path(manifest["path"])
    assert sha(modeldir/"model.safetensors")=="1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477"
    p=root/"pairs.json"
    assert sha(p)=="659c38a3c86247d4b7a23fad3805b6bee55d372c6baa1ec9005029174e374a48"
    splits={};seen=set()
    for split,langs in json.loads(p.read_text()).items():
        rows=[]
        for lang,pairs in langs.items():
            for j,pair in enumerate(pairs):
                assert len(pair)==2
                for k,text in enumerate(pair):
                    n=" ".join(unicodedata.normalize("NFKC",text).lower().split())
                    assert n not in seen; seen.add(n)
                    rows.append((text,int(k==0),lang,f"{split}-{lang}-{j}",1+j%7))
        splits[split]=rows
    assert {k:len(v) for k,v in splits.items()}=={"train":80,"cal":24,"dev":40}
    tok=AutoTokenizer.from_pretrained(modeldir,local_files_only=True,trust_remote_code=False)
    enc=AutoModel.from_pretrained(modeldir,local_files_only=True,trust_remote_code=False,use_safetensors=True)
    assert hasattr(enc,"encoder") and len(enc.encoder.layer)==12
    enc.requires_grad_(False)
    layer=enc.encoder.layer[-1]
    layer.requires_grad_(True)
    enc.eval()
    head=nn.Linear(384,1)
    # Fixed recipe chosen before any new fit results; no dev-based early stop.
    opt=torch.optim.AdamW([{"params":layer.parameters(),"lr":2e-5},{"params":head.parameters(),"lr":3e-3}],weight_decay=.01)
    def logits(rows):
        t=tok(["query: "+r[0] for r in rows],padding=True,truncation=True,max_length=128,return_tensors="pt")
        h=enc(**t).last_hidden_state
        m=t["attention_mask"].unsqueeze(-1)
        return head(F.normalize((h*m).sum(1)/m.sum(1).clamp_min(1),p=2,dim=1)).flatten()
    def objective(s,rows):
        y=torch.tensor([r[1] for r in rows],dtype=torch.float32)
        assert len(rows)%2==0 and all(rows[i][1]==1 and rows[i+1][1]==0 and rows[i][3]==rows[i+1][3] for i in range(0,len(rows),2))
        return F.binary_cross_entropy_with_logits(s,y)+.5*F.softplus(1-(s[::2]-s[1::2])).mean()
    losses=[]; train=splits["train"]; rng=torch.Generator().manual_seed(5704)
    t0=time.monotonic()
    for epoch in range(6):
        order=torch.randperm(len(train)//2,generator=rng).tolist()
        for off in range(0,len(order),8):
            rows=[train[2*j+k] for j in order[off:off+8] for k in (0,1)]
            opt.zero_grad()
            loss=objective(logits(rows),rows); assert torch.isfinite(loss)
            losses.append(float(loss.detach()))
            loss.backward()
            torch.nn.utils.clip_grad_norm_(list(layer.parameters())+list(head.parameters()),1)
            opt.step()
    fit_seconds=time.monotonic()-t0
    def scores(rows):
        with torch.no_grad(): return torch.cat([logits(rows[i:i+16]) for i in range(0,len(rows),16)])
    def valid(q): return type(q) is int and 0<q<=9007199254740991
    def metrics(s,rows,threshold):
        fam={}; result=dict(total=len(rows),exact=0,correctPreview=0,wrongPreview=0,missedPreview=0,byLanguage={})
        for v,(_,y,lang,f,q) in zip(s,rows):
            pred=int(valid(q) and float(v)>=threshold); hit=int(pred==y)
            a=result["byLanguage"].setdefault(lang,dict(total=0,exact=0,correctPreview=0,wrongPreview=0)); a["total"]+=1
            for k,n in (("exact",hit),("correctPreview",int(pred==1 and y==1)),("wrongPreview",int(pred==1 and y==0))):
                a[k]+=n;result[k]+=n
            result["missedPreview"]+=int(pred==0 and y==1);fam[f]=fam.get(f,True) and bool(hit)
        result["matchedFamilies"]=sum(fam.values());result["totalFamilies"]=len(fam);return result
    cal=scores(splits["cal"])
    neg=[float(v) for v,r in zip(cal,splits["cal"]) if r[1]==0]
    threshold=max(0.,math.nextafter(max(neg),math.inf))
    cm=metrics(cal,splits["cal"],threshold);assert cm["wrongPreview"]==0
    dev=scores(splits["dev"])
    asset={**{"layer."+k:v.detach().contiguous() for k,v in layer.state_dict().items()},**{"head."+k:v.detach().contiguous() for k,v in head.state_dict().items()}}
    path=root/"last_layer.safetensors";save_file(asset,str(path))
    state=load_file(str(path));layer.load_state_dict({k[6:]:v for k,v in state.items() if k.startswith("layer.")});head.load_state_dict({k[5:]:v for k,v in state.items() if k.startswith("head.")})
    assert torch.equal(dev,scores(splits["dev"]))
    invalid=[None,0,-1,"3",1.2,True,[],{}]
    assert metrics([math.inf]*8,[("preview",0,"en",str(i),q) for i,q in enumerate(invalid)],threshold)["wrongPreview"]==0
    result={"schema":"dh-r57-e5-last-layer-pair-study/v1","scope":"exploratory on previously consumed matched dev; no independent evaluation",
        "datasetSha256":sha(p),"scriptSha256":sha(pathlib.Path(__file__)),"baseModelSha256":sha(modeldir/"model.safetensors"),
        "revision":manifest["revision"],"device":"cpu","epochs":6,"updates":len(losses),
        "trainableParameters":sum(p.numel() for p in layer.parameters())+sum(p.numel() for p in head.parameters()),
        "lossFirstBatch":losses[0],"lossLastBatch":losses[-1],"fitSeconds":fit_seconds,"elapsedSeconds":time.monotonic()-start,
        "peakRssKiB":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"threshold":threshold,
        "calibration":cm,"development":metrics(dev,splits["dev"],threshold),"invalidFactControls":8,
        "reloadPredictionParity":True,"assetSha256":sha(path),"qualification":False,"production":False,"teacherConsumption":False}
    dump(root/"last_layer_result.json",result);print(json.dumps(result,indent=2),flush=True)
if __name__=="__main__": main()
