"""Sealed temporal GRU/TCN training; CPU; portable data-only export."""
import json,hashlib,math,sys,time,platform,subprocess
from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F
SCOPE="r5.1.dm1.temporal-risk/v1"
MANIFEST="87bd12bd4846fde8b221e217e151009abb0083e4cbe37717667f33a9767a60ec"
THRESHOLD="d7c2af2643ea2042053f1fc3f38c7c25802d640c41ab9d35a348399b476b7770"
TRAIN="aa78ea6343662c2e0f9ebfe54f542b3d8dc10d8ec8ea0f349cc5c82975bede23"
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)
def digest(x):return hashlib.sha256(canon(x).encode()).hexdigest()
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_bytes())
def req(ok,msg):
    if not ok:raise ValueError(msg)
def load(root):
    m=read(root/"manifest.json");t=read(root/"threshold.json");d=read(root/"train-export.json")
    req(sha(root/"manifest.json")==MANIFEST and m["thresholdPolicyDigest"]==THRESHOLD and digest(t)==THRESHOLD,"seal")
    seal=next(s for s in m["scopes"] if s["scopeId"]==SCOPE);reg=next(s for s in read(root/"scope-registration.json")["scopes"] if s["scopeId"]==SCOPE)
    req(all(seal[k]==reg[k] for k in ("registrationDigest","contractDigest")),"registration")
    req(seal["trainExportSha256"]==sha(root/"train-export.json")==TRAIN,"train pin")
    req(d["schema"]=="D1-train-export/v1" and d["scopeId"]==SCOPE and d["nestedFamilies"]==[24,48] and len(d["familyOrder"])==len(set(d["familyOrder"]))==48 and len(d["binaryOutcome"])==224 and not d["candidateCosts"] and not d["costRegression"] and not d["pairwise"],"train identity")
    for row in reg["experimentDetails"]:
        sr=next(x for x in seal["recipes"] if x["id"]==row["experimentRowId"])
        req(all(row[k]==sr[k] for k in ("recipeDigest","coverageRowDigest")),"recipe pin")
    return seal,reg,d
def project(s):
    req(set(s)=={"history","length"} and type(s["length"]) is int and 1<=s["length"]<=len(s["history"])<=64,"length")
    h=s["history"][:s["length"]]
    req(all(set(x)=={"signal","load"} and all(type(x[k]) in (int,float) and math.isfinite(x[k]) and 0<=x[k]<=1 for k in ("signal","load")) for x in h),"features")
    return [[x["signal"],x["load"]] for x in h]
def batch(states):
    h=[project(s) for s in states];length=torch.tensor([len(x) for x in h]);X=torch.zeros((len(h),int(length.max()),2),dtype=torch.float64)
    for i,x in enumerate(h):X[i,:len(x)]=torch.tensor(x,dtype=torch.float64)
    return X,length
class Model(nn.Module):
    def __init__(self,route):
        super().__init__();self.route=route
        if route=="gru":self.gru=nn.GRU(2,8,batch_first=True)
        else:self.conv=nn.ModuleList([nn.Conv1d(i,8,3,dilation=d) for i,d in zip([2,8,8],[1,2,4])])
        self.head=nn.Linear(8,1)
    def forward(self,X,L):
        if self.route=="gru":h,_=self.gru(X)
        else:
            h=X.transpose(1,2)
            for c,d in zip(self.conv,[1,2,4]):h=F.relu(c(F.pad(h,(2*d,0))))
            h=h.transpose(1,2)
        return self.head(h[torch.arange(len(L)),L-1]).squeeze(-1)
def main(root,node):
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    torch.set_default_dtype(torch.float64)
    seal,reg,d=load(root);out=root/"models";assets=[]
    for row in reg["experimentDetails"]:
        rec=row["recipe"];route=rec["concreteRoute"]
        cfg={"input":2,"epochs":80,"optimizer":"Adam","lr":.01,"seed":123}
        cfg.update({"hidden":8,"layers":1} if route=="gru" else {"channels":[8,8,8],"kernel":3,"dilations":[1,2,4],"padding":"left only","receptiveField":15})
        req(rec["config"]==cfg and rec["objective"]=="binary-outcome" and route in ("gru","tcn"),"recipe")
        for n in (24,48):
            fam=set(d["familyOrder"][:n]);used=[r for r in d["binaryOutcome"] if r["family"] in fam]
            req(len(used)=={24:112,48:224}[n] and all(set(r)=={"family","id","features","label"} and type(r["label"]) is int and r["label"] in (0,1) for r in used),"rows")
            states=[r["features"] for r in used];X,L=batch(states);Y=torch.tensor([r["label"] for r in used],dtype=torch.float64)
            torch.manual_seed(123);model=Model(route).cpu().double();opt=torch.optim.Adam(model.parameters(),lr=.01);losses=[];start=time.perf_counter()
            for _ in range(80):
                opt.zero_grad();loss=F.binary_cross_entropy_with_logits(model(X,L),Y);req(torch.isfinite(loss).item(),"loss");loss.backward();req(all(torch.isfinite(p.grad).all().item() for p in model.parameters()),"gradients");opt.step();losses.append(loss.item())
            elapsed=time.perf_counter()-start
            a={"schema":"dm1-temporal-risk/v1","config":{"route":route,"objective":"binary-outcome","seed":123,"recipeDigest":row["recipeDigest"]},"params":{k:v.detach().tolist() for k,v in model.state_dict().items()}}
            path=out/(row["experimentRowId"]+"-"+str(n)+".json");path.write_text(canon(a)+"\n");h=sha(path)
            # Test padding/causality on train-only states with synthetic ignored suffix.
            augmented=[{"history":s["history"]+[{"signal":1,"load":1}]*3,"length":s["length"]} for s in states]
            q=root/"reload-input.json";q.write_text(canon(states+augmented))
            cmd=[node,str(root/"temporal_runtime.mjs"),str(path),h,str(q)]
            got=json.loads(subprocess.check_output(cmd,text=True))
            with torch.no_grad():ref=model(X,L).sigmoid().tolist()
            req(len(got)==2*len(ref),"parity count");delta=max(abs(x-y) for x,y in zip(got,ref+ref));padding=max(abs(x-y) for x,y in zip(got[:len(ref)],got[len(ref):]))
            req(delta<1e-9 and padding<1e-12,"parity")
            req(subprocess.run([node,cmd[1],str(path),"0"*64,str(q)],capture_output=True).returncode!=0,"digest rejection");q.unlink()
            # Explicit causal receptive field test using artificial length 22, not research data.
            synthetic={"history":[{"signal":.2,"load":.4} for _ in range(22)],"length":22}
            altered={"history":[{"signal":.9,"load":.8} for _ in range(7)]+synthetic["history"][7:],"length":22}
            with torch.no_grad():
                xx,ll=batch([synthetic,altered]); pp=model(xx,ll).sigmoid().tolist()
            q.write_text(canon([synthetic,altered]));gg=json.loads(subprocess.check_output(cmd,text=True));q.unlink()
            req(max(abs(x-y) for x,y in zip(pp,gg))<1e-9,"long parity")
            if route=="tcn":req(abs(gg[0]-gg[1])<1e-12,"receptive field")
            assets.append({"scopeId":SCOPE,"contractDigest":reg["contractDigest"],"registrationDigest":reg["registrationDigest"],"experimentRowId":row["experimentRowId"],"recipeDigest":row["recipeDigest"],"coverageRowDigest":row["coverageRowDigest"],"families":n,"rows":len(used),"actualConsumedRowsDigest":digest(used),"trainExportSha256":TRAIN,"trainSplitDigest":seal["splits"]["train"]["sha256"],"referenceSealDigest":MANIFEST,"thresholdPolicyDigest":THRESHOLD,"candidateDigest":h,"file":path.name,"bytes":path.stat().st_size,"fitSeconds":elapsed,"lossCurve":losses,"reloadRows":len(got)+2,"maxDelta":max(delta,max(abs(x-y) for x,y in zip(pp,gg))),"paddingMaxDelta":padding,"syntheticLongPrefixDifference":abs(gg[0]-gg[1]),"wrongDigestRejected":True})
    r={"status":"ACTUAL_TRAIN_ONLY","sourceHead":"61cf5ee8f8d918908bfca3170b3385a2f984f871","referenceHead":"67ad5ffb3c2f1fc647b44db0f51f9bb5fee54f51","environment":{"python":platform.python_version(),"torch":torch.__version__,"node":subprocess.check_output([node,"--version"],text=True).strip(),"device":"CPU"},"implementationChoices":{"gru":"PyTorch GRU reset-after convention, zero initial state, last valid hidden, sigmoid linear head","tcn":"three causal Conv1d ReLU layers, left zero padding, no residual blocks, last valid output, receptive field 15","training":"float64 full batch BCEWithLogits, default torch initializers, Adam default beta/eps, seed123, 80 epochs, no dropout"},"sources":{f:sha(root/f) for f in ("temporal_train.py","temporal_runtime.mjs","temporal_workflow.mjs","temporal_fixture.mjs")},"assets":assets,"calDev":"NOT_ACCESSED","independentTest":"NOT_ACCESSED","productQ":"NOT_ACCESSED","modelQuality":"NOT_QUALIFIED"}
    (out/"receipt.json").write_text(json.dumps(r,indent=2)+"\n")
    print(json.dumps({"fits":len(assets),"reloadRows":sum(a["reloadRows"] for a in assets),"maxDelta":max(a["maxDelta"] for a in assets),"paddingMaxDelta":max(a["paddingMaxDelta"] for a in assets),"lossEndpoints":[[a["experimentRowId"],a["families"],a["lossCurve"][0],a["lossCurve"][-1],a["syntheticLongPrefixDifference"]] for a in assets]}))
if __name__=="__main__":main(Path(sys.argv[1]),sys.argv[2])
