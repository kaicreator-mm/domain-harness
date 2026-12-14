"""Sealed two-layer mean message passing, CPU train-only, JSON export."""
import json,hashlib,math,sys,time,platform,subprocess
from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F
SCOPE="r5.1.dm1.topology-dependency/v1"
MANIFEST="87bd12bd4846fde8b221e217e151009abb0083e4cbe37717667f33a9767a60ec"
THRESHOLD="d7c2af2643ea2042053f1fc3f38c7c25802d640c41ab9d35a348399b476b7770"
TRAIN="5ba7e641f0842c0c8c9089add612d40453932a8f0182f40df31bf6c3c32ef61d"
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)
def digest(x):return hashlib.sha256(canon(x).encode()).hexdigest()
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_bytes())
def req(ok,msg):
    if not ok:raise ValueError(msg)
def project(s):
    req(set(s)=={"nodes","edges"} and 1<=len(s["nodes"])<=128,"graph schema")
    nodes=s["nodes"];ids=[n["id"] for n in nodes]
    req(len(set(ids))==len(ids) and all(isinstance(i,str) and i and i!="ASK" for i in ids),"binding")
    for n in nodes:
        req(set(n)=={"id","candidate","eligible","signal"} and type(n["candidate"]) is bool and type(n["eligible"]) is bool and type(n["signal"]) in (float,int) and math.isfinite(n["signal"]) and 0<=n["signal"]<=1,"node")
    by={k:i for i,k in enumerate(ids)};edges=set()
    for e in s["edges"]:
        req(isinstance(e,list) and len(e)==2 and e[0] in by and e[1] in by and e[0]!=e[1],"edge")
        a,b=sorted((by[e[0]],by[e[1]]));req((a,b) not in edges,"duplicate edge");edges.add((a,b))
    x=torch.tensor([[n["signal"],int(n["candidate"])] for n in nodes],dtype=torch.float64)
    adj=torch.zeros((len(ids),len(ids)),dtype=torch.float64)
    for a,b in edges:adj[a,b]=adj[b,a]=1
    adj=adj/adj.sum(1,keepdim=True).clamp_min(1)
    return ids,x,adj,[n["candidate"] and n["eligible"] for n in nodes]
def load(root):
    m=read(root/"manifest.json");t=read(root/"threshold.json");d=read(root/"train-export.json")
    req(sha(root/"manifest.json")==MANIFEST and m["thresholdPolicyDigest"]==THRESHOLD and digest(t)==THRESHOLD,"seal")
    seal=next(s for s in m["scopes"] if s["scopeId"]==SCOPE);reg=next(s for s in read(root/"scope-registration.json")["scopes"] if s["scopeId"]==SCOPE)
    req(all(seal[k]==reg[k] for k in ("registrationDigest","contractDigest")),"registration")
    req(seal["trainExportSha256"]==sha(root/"train-export.json")==TRAIN,"train pin")
    req(d["schema"]=="D1-train-export/v1" and d["scopeId"]==SCOPE and d["nestedFamilies"]==[24,48] and len(d["familyOrder"])==len(set(d["familyOrder"]))==48 and len(d["candidateCosts"])==451 and not d["binaryOutcome"] and not d["costRegression"] and not d["pairwise"],"train identity")
    row=reg["experimentDetails"][0];sr=seal["recipes"][0]
    req(row["experimentRowId"]==sr["id"]=="topology-dependency-01" and all(row[k]==sr[k] for k in ("recipeDigest","coverageRowDigest")),"recipe pin")
    req(row["recipe"]["config"]=={"layers":2,"width":8,"aggregation":"mean","epochs":80,"optimizer":"Adam","lr":.01,"seed":123} and row["recipe"]["objective"]=="expected-candidate-cost" and row["recipe"]["concreteRoute"]=="gnn","recipe")
    return seal,reg,row,d
class Model(nn.Module):
    def __init__(self):
        super().__init__();self.layers=nn.ModuleList([nn.Linear(4,8),nn.Linear(16,8)]);self.head=nn.Linear(8,1)
    def forward(self,x,a):
        for layer in self.layers:x=F.relu(layer(torch.cat((x,a@x),dim=-1)))
        return self.head(x).squeeze(-1)
def batch(rows):
    graphs=[project(r["state"]) for r in rows];N=len(rows);W=max(len(g[0]) for g in graphs)
    X=torch.zeros(N,W,2);A=torch.zeros(N,W,W);I=[];Y=[]
    for i,(r,(ids,x,a,mask)) in enumerate(zip(rows,graphs)):
        req(set(r)=={"family","id","state","binding","label"} and r["binding"] in ids and mask[ids.index(r["binding"])] and type(r["label"]) in (float,int) and math.isfinite(r["label"]) and 0<=r["label"]<=6,"row")
        n=len(ids);X[i,:n]=x;A[i,:n,:n]=a;I.append(ids.index(r["binding"]));Y.append(r["label"])
    return X,A,torch.tensor(I),torch.tensor(Y)
def ref(model,s):
    ids,x,a,mask=project(s)
    with torch.no_grad():y=model(x,a).tolist()
    return {k:v for k,v,m in zip(ids,y,mask) if m}
def main(root,node):
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True);torch.set_default_dtype(torch.float64)
    seal,reg,row,d=load(root);out=root/"models";assets=[]
    for n in (24,48):
        fam=set(d["familyOrder"][:n]);used=[r for r in d["candidateCosts"] if r["family"] in fam]
        req(len(used)=={24:226,48:451}[n],"count")
        X,A,I,Y=batch(used);torch.manual_seed(123);model=Model().cpu().double();opt=torch.optim.Adam(model.parameters(),lr=.01);curve=[];start=time.perf_counter()
        for _ in range(80):
            opt.zero_grad();pred=model(X,A)[torch.arange(len(Y)),I];loss=F.mse_loss(pred,Y);req(torch.isfinite(loss).item(),"loss");loss.backward();req(all(torch.isfinite(p.grad).all().item() for p in model.parameters()),"gradients");opt.step();curve.append(loss.item())
        elapsed=time.perf_counter()-start
        a={"schema":"dm1-topology-dependency/v1","config":{"route":"gnn","objective":"expected-candidate-cost","seed":123,"recipeDigest":row["recipeDigest"]},"params":{k:v.detach().tolist() for k,v in model.state_dict().items()}}
        path=out/(row["experimentRowId"]+"-"+str(n)+".json");path.write_text(canon(a)+"\n");h=sha(path)
        states=list({r["id"]:r["state"] for r in used}.values())
        rev=[{"nodes":list(reversed(s["nodes"])),"edges":[list(reversed(e)) for e in reversed(s["edges"])]} for s in states]
        relabeled=[];maps=[]
        for s in states:
            m={x["id"]:"opaque-"+str(i) for i,x in enumerate(reversed(s["nodes"]))};maps.append(m)
            relabeled.append({"nodes":[{**x,"id":m[x["id"]]} for x in reversed(s["nodes"])],"edges":[[m[x],m[y]] for x,y in s["edges"]]})
        inputs=states+rev+relabeled;q=root/"reload-input.json";q.write_text(canon(inputs));cmd=[node,str(root/"graph_runtime.mjs"),str(path),h,str(q)]
        got=json.loads(subprocess.check_output(cmd,text=True));expected=[ref(model,s) for s in inputs];N=len(states)
        req(len(got)==len(expected) and all(set(x)==set(y) for x,y in zip(got,expected)),"parity shape")
        delta=max(abs(x[k]-y[k]) for x,y in zip(got,expected) for k in x)
        perm=max(abs(x[k]-y[k]) for x,y in zip(got[:N],got[N:2*N]) for k in x)
        rel=max(abs(x[k]-y[m[k]]) for x,y,m in zip(got[:N],got[2*N:],maps) for k in x)
        req(max(delta,perm,rel)<1e-9,"runtime invariance")
        req(subprocess.run([node,cmd[1],str(path),"0"*64,str(q)],capture_output=True).returncode!=0,"digest rejection")
        # Artificial path graph: 3-hop signal changes cannot reach candidate after two layers.
        base={"nodes":[{"id":str(i),"candidate":i==0,"eligible":i==0,"signal":.2} for i in range(4)],"edges":[["0","1"],["1","2"],["2","3"]]}
        import copy
        far=copy.deepcopy(base);far["nodes"][3]["signal"]=.9
        near=copy.deepcopy(base);near["nodes"][2]["signal"]=.9
        q.write_text(canon([base,far,near]));gg=json.loads(subprocess.check_output(cmd,text=True));rr=[ref(model,s) for s in (base,far,near)];q.unlink()
        req(max(abs(x["0"]-y["0"]) for x,y in zip(gg,rr))<1e-9 and abs(gg[0]["0"]-gg[1]["0"])<1e-12,"two-hop limit")
        assets.append({"scopeId":SCOPE,"contractDigest":reg["contractDigest"],"registrationDigest":reg["registrationDigest"],"experimentRowId":row["experimentRowId"],"recipeDigest":row["recipeDigest"],"coverageRowDigest":row["coverageRowDigest"],"families":n,"rows":len(used),"actualConsumedRowsDigest":digest(used),"trainExportSha256":TRAIN,"trainSplitDigest":seal["splits"]["train"]["sha256"],"referenceSealDigest":MANIFEST,"thresholdPolicyDigest":THRESHOLD,"candidateDigest":h,"file":path.name,"bytes":path.stat().st_size,"fitSeconds":elapsed,"lossCurve":curve,"reloadStates":len(inputs)+3,"reloadScores":sum(len(x) for x in got)+3,"maxDelta":max(delta,max(abs(x["0"]-y["0"]) for x,y in zip(gg,rr))),"permutationMaxDelta":perm,"relabelMaxDelta":rel,"syntheticThreeHopDelta":abs(gg[0]["0"]-gg[1]["0"]),"syntheticTwoHopDelta":abs(gg[0]["0"]-gg[2]["0"]),"wrongDigestRejected":True})
    r={"status":"ACTUAL_TRAIN_ONLY","sourceBase":"5dd344eb0df0686555b1c9233f669077251aabfe","referenceHead":"67ad5ffb3c2f1fc647b44db0f51f9bb5fee54f51","environment":{"python":platform.python_version(),"torch":torch.__version__,"node":subprocess.check_output([node,"--version"],text=True).strip(),"device":"CPU"},"implementationChoices":{"architecture":"two GraphSAGE-style self+mean-neighbor concatenation linear ReLU layers 4->8,16->8; isolated mean zero; undirected simple adjacency; linear head 8->1; candidate flag and signal only; eligibility for native mask only","training":"float64 full batch MSE on eligible candidate labels, seed123, PyTorch default initializers and Adam default beta/eps, 80 epochs","bounds":"128 nodes, no self-loops or duplicate undirected edges; ASK native cost 2.6 plus frozen cal offset"},"sources":{f:sha(root/f) for f in ("graph_train.py","graph_runtime.mjs","graph_workflow.mjs","graph_fixture.mjs")},"assets":assets,"calDev":"NOT_ACCESSED","independentTest":"NOT_ACCESSED","productQ":"NOT_ACCESSED","modelQuality":"NOT_QUALIFIED"}
    (out/"receipt.json").write_text(json.dumps(r,indent=2)+"\n")
    print(json.dumps({"fits":len(assets),"reloadStates":sum(a["reloadStates"] for a in assets),"reloadScores":sum(a["reloadScores"] for a in assets),"maxDelta":max(a["maxDelta"] for a in assets),"permutationMaxDelta":max(a["permutationMaxDelta"] for a in assets),"relabelMaxDelta":max(a["relabelMaxDelta"] for a in assets),"lossEndpoints":[[a["families"],a["lossCurve"][0],a["lossCurve"][-1],a["syntheticTwoHopDelta"],a["syntheticThreeHopDelta"]] for a in assets]}))
if __name__=="__main__":main(Path(sys.argv[1]),sys.argv[2])
