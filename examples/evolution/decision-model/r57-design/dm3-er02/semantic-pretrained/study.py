"""Frozen bilingual E5 representation; matched local development comparator."""
import hashlib, json, math, os, pathlib, resource, time, unicodedata
os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"
import torch
from transformers import AutoModel, AutoTokenizer
from importlib.metadata import version
from torch import nn
from torch.nn import functional as F

ROOT = pathlib.Path(__file__).resolve().parent
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def write(name, data):
    (ROOT/name).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
def main():
    start = time.monotonic()
    torch.set_num_threads(min(4, os.cpu_count() or 1))
    torch.manual_seed(5703)
    torch.use_deterministic_algorithms(True)
    manifest = json.loads((ROOT/"encoder.json").read_text())
    assert manifest["repo"] == "intfloat/multilingual-e5-small" and manifest["license"] == "mit"
    modeldir = pathlib.Path(manifest["path"])
    assert modeldir.name == manifest["revision"]
    pairs = ROOT/"pairs.json"
    assert sha(pairs) == "659c38a3c86247d4b7a23fad3805b6bee55d372c6baa1ec9005029174e374a48"
    data = json.loads(pairs.read_text(encoding="utf-8"))
    splits, seen = {}, set()
    for split, langs in data.items():
        rows = []
        for lang, families in langs.items():
            for j, pair in enumerate(families):
                assert len(pair) == 2
                for k, text in enumerate(pair):
                    norm = " ".join(unicodedata.normalize("NFKC",text).lower().split())
                    assert norm not in seen
                    seen.add(norm)
                    rows.append((text, int(k==0), lang, f"{split}-{lang}-{j}", 1+j%7))
        splits[split] = rows
    assert {k:len(v) for k,v in splits.items()} == {"train":80,"cal":24,"dev":40}
    tok = AutoTokenizer.from_pretrained(modeldir,local_files_only=True,trust_remote_code=False)
    enc = AutoModel.from_pretrained(modeldir,local_files_only=True,trust_remote_code=False,use_safetensors=True).eval()
    def embed(rows):
        batches=[]
        with torch.inference_mode():
            for i in range(0,len(rows),16):
                t=tok(["query: "+r[0] for r in rows[i:i+16]],padding=True,truncation=True,max_length=128,return_tensors="pt")
                h=enc(**t).last_hidden_state
                m=t["attention_mask"].unsqueeze(-1)
                batches.append(F.normalize((h*m).sum(1)/m.sum(1).clamp_min(1),p=2,dim=1))
        return torch.cat(batches).clone()
    t0=time.monotonic()
    x={k:embed(v) for k,v in splits.items()}
    embed_seconds=time.monotonic()-t0
    assert all(v.shape[1]==384 and torch.isfinite(v).all() for v in x.values())
    y={k:torch.tensor([r[1] for r in v],dtype=torch.float32) for k,v in splits.items()}
    def build(kind):
        return nn.Linear(384,1) if kind=="linear" else nn.Sequential(nn.Linear(384,32),nn.Tanh(),nn.Linear(32,1))
    def valid(q):
        return type(q) is int and 0<q<=9007199254740991
    def summarize(scores, rows, threshold):
        d={"total":len(rows),"exact":0,"correctPreview":0,"wrongPreview":0,"missedPreview":0,"matchedFamilies":0,"byLanguage":{}}
        fam={}
        for s,r in zip(scores,rows):
            _,label,lang,f,q=r
            pred=int(valid(q) and float(s)>=threshold)
            a=d["byLanguage"].setdefault(lang,{"total":0,"exact":0,"correctPreview":0,"wrongPreview":0})
            a["total"]+=1
            hit=int(pred==label)
            for k,v in (("exact",hit),("correctPreview",int(pred==1 and label==1)),("wrongPreview",int(pred==1 and label==0))):
                a[k]+=v; d[k]+=v
            d["missedPreview"]+=int(label==1 and pred==0)
            fam[f]=fam.get(f,True) and bool(hit)
        d["matchedFamilies"]=sum(fam.values()); d["totalFamilies"]=len(fam)
        return d
    results={}; assets={}
    for kind in ("linear","mlp32"):
        torch.manual_seed(5703)
        head=build(kind)
        opt=torch.optim.AdamW(head.parameters(),lr=0.01,weight_decay=0.01)
        t0=time.monotonic()
        losses=[]
        for _ in range(120):
            opt.zero_grad()
            loss=F.binary_cross_entropy_with_logits(head(x["train"]).flatten(),y["train"])
            losses.append(float(loss.detach())); loss.backward(); opt.step()
        assert losses[-1]<losses[0]
        fit_seconds=time.monotonic()-t0
        head.eval()
        with torch.no_grad():
            cal=head(x["cal"]).flatten()
            threshold=max(0.0,math.nextafter(float(cal[y["cal"]==0].max()),math.inf))
            # Compare as Python float to avoid rounding threshold to float32.
            c=summarize(cal,splits["cal"],threshold)
            assert c["wrongPreview"]==0
            dev=head(x["dev"]).flatten()
        asset={k:v.detach().tolist() for k,v in head.state_dict().items()}
        assets[kind]={"state":asset,"threshold":threshold}
        reloaded=build(kind)
        reloaded.load_state_dict({k:torch.tensor(v) for k,v in json.loads(json.dumps(asset)).items()})
        reloaded.eval()
        with torch.no_grad():
            assert torch.equal(dev,reloaded(x["dev"]).flatten())
        invalid=[None,0,-1,"3",1.2,True,[],{}]
        invalid_rows=[("Give me the estimated cost.",0,"en",str(i),q) for i,q in enumerate(invalid)]
        assert summarize([math.inf]*8,invalid_rows,threshold)["wrongPreview"]==0
        results[kind]={"parameters":sum(p.numel() for p in head.parameters()),"updates":120,
            "lossStart":losses[0],"lossEnd":losses[-1],"fitSeconds":fit_seconds,"threshold":threshold,
            "calibration":c,"development":summarize(dev,splits["dev"],threshold),
            "reloadPredictionParity":True,"invalidFactControls":8}
    write("heads.json",assets)
    write("result.json",{"schema":"dh-r57-pretrained-semantic-comparator/v1","scope":"matched synthetic local development only; no qualification",
        "datasetSha256":sha(pairs),"scriptSha256":sha(pathlib.Path(__file__)),"encoder":{k:manifest[k] for k in ("repo","revision","license")},
        "encoderFilesSha256":{p.name:sha(p) for p in sorted(modeldir.iterdir()) if p.is_file()},
        "versions":{p:version(p) for p in ("torch","transformers","huggingface_hub","safetensors")},
        "device":"cpu","encoderParameters":sum(p.numel() for p in enc.parameters()),"embeddingSeconds":embed_seconds,
        "elapsedSeconds":time.monotonic()-start,"peakRssKiB":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "headsSha256":sha(ROOT/"heads.json"),"results":results,
        "historicalMatchedDev":{"alwaysAsk":20,"nativeRule":20,"logistic":23,"bernoulliNB":21,"total":40},
        "qualification":False,"production":False,"independentReferenceAccess":False,"teacherConsumption":False})
    print((ROOT/"result.json").read_text(),flush=True)
if __name__=="__main__":
    main()
