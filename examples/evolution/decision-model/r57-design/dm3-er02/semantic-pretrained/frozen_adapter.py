"""Research-only local inference adapter; frozen candidates, no new fit."""
import hashlib,json,math,os,pathlib,resource,time
os.environ["CUDA_VISIBLE_DEVICES"]=""
os.environ["HF_HUB_OFFLINE"]="1"
os.environ["TOKENIZERS_PARALLELISM"]="false"
import torch
from torch import nn
from torch.nn import functional as F
from transformers import AutoTokenizer,AutoModel
from safetensors.torch import load_file
ROOT=pathlib.Path(__file__).resolve().parent
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def check(p,d): 
    if sha(p)!=d: raise ValueError("asset digest mismatch: "+p.name)
def ask(status="LOCAL_RESEARCH"):
    return dict(status=status,result=dict(action="ask",quantity=None),externalCalls=0,effects=0)
def valid(i):
    if not isinstance(i,dict) or set(i)!={"text","confirmedUpdatedQuantity","allowedActions"}:return False
    t=i["text"];q=i["confirmedUpdatedQuantity"];a=i["allowedActions"]
    return (type(t) is str and 0<len(t.encode("utf-16-le",errors="surrogatepass"))//2<=2048 and bool(t.strip())
        and type(q) in (int,float) and math.isfinite(q) and q==int(q) and 0<q<=9007199254740991
        and type(a) is list and len(a)==2 and "ask" in a and "preview" in a)
class Frozen:
    def __init__(self):
        torch.set_num_threads(min(4,os.cpu_count() or 1))
        m=json.loads((ROOT/"encoder.json").read_text())
        assert m["repo"]=="intfloat/multilingual-e5-small" and m["revision"]=="614241f622f53c4eeff9890bdc4f31cfecc418b3"
        p=pathlib.Path(m["path"])
        pins={"config.json":"69137736cab8b8903a07fe8afaafdda25aac55415a12a55d1bffa9f581abf959","model.safetensors":"1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477","sentencepiece.bpe.model":"cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865","special_tokens_map.json":"d05497f1da52c5e09554c0cd874037a083e1dc1b9cfd48034d1c717f1afc07a7","tokenizer.json":"0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39","tokenizer_config.json":"a1d6bc8734a6f635dc158508bef000f8e2e5a759c7d92f984b2c86e5ff53425b"}
        for k,v in pins.items():check(p/k,v)
        check(ROOT/"heads.json","b2e50b7e8ddaa1f5a7950080ee3224ebbd6460d99f17be57d928bf3b846b3b38")
        check(ROOT/"last_layer.safetensors","644b9a15d2aca794438f577d78933975903e8fb209e80668133e5de5eedd1b8c")
        check(ROOT/"last_layer_result.json","54726f8a4d7b9c367fde1f48f789d37b843d39b9c8a0039f8202ea8880dec01f")
        self.tok=AutoTokenizer.from_pretrained(p,local_files_only=True,trust_remote_code=False)
        self.enc=AutoModel.from_pretrained(p,local_files_only=True,trust_remote_code=False,use_safetensors=True).eval()
        self.head=nn.Linear(384,1).eval()
        self.original={k:v.detach().clone() for k,v in self.enc.encoder.layer[-1].state_dict().items()}
        a=json.loads((ROOT/"heads.json").read_text())["linear"]
        self.linear={k:torch.tensor(v) for k,v in a["state"].items()}
        self.delta=load_file(str(ROOT/"last_layer.safetensors"))
        self.thresholds={"linear":a["threshold"],"last_layer":json.loads((ROOT/"last_layer_result.json").read_text())["threshold"]}
        assert self.thresholds=={"linear":0.38763746619224554,"last_layer":0.10822889953851701}
        self.calls=0;self.method=None
    def score(self,text,method):
        if method!=self.method:
            self.enc.encoder.layer[-1].load_state_dict(self.original if method=="linear" else {k[6:]:v for k,v in self.delta.items() if k.startswith("layer.")})
            self.head.load_state_dict(self.linear if method=="linear" else {k[5:]:v for k,v in self.delta.items() if k.startswith("head.")})
            self.method=method
        self.calls+=1
        with torch.inference_mode():
            t=self.tok(["query: "+text],padding=True,truncation=True,max_length=128,return_tensors="pt")
            h=self.enc(**t).last_hidden_state;m=t["attention_mask"].unsqueeze(-1)
            return float(self.head(F.normalize((h*m).sum(1)/m.sum(1).clamp_min(1),p=2,dim=1)).item())
def adapter(i,backend,method="linear",allow_external=False):
    try:
        if allow_external is not False or method not in ("linear","last_layer") or not valid(i):return ask("HOLD")
        v=backend.score(i["text"],method)
        if not math.isfinite(v):return ask("HOLD")
        if v<backend.thresholds[method]:return ask()
        return dict(status="LOCAL_RESEARCH",result=dict(action="preview",quantity=int(i["confirmedUpdatedQuantity"])),externalCalls=0,effects=0)
    except Exception:return ask("HOLD")
def main():
    t0=time.monotonic();b=Frozen();load=time.monotonic()-t0
    base=dict(text="A sample request for a cost estimate.",confirmedUpdatedQuantity=7,allowedActions=["preview","ask"])
    invalid=[None,{},dict(base,extra=True),dict(base,text=""),dict(base,text=" "*5),dict(base,text="x"*2049),dict(base,text="😀"*1025),dict(base,text=42),
        *[dict(base,confirmedUpdatedQuantity=q) for q in [None,0,-1,1.2,True,"3",2**53,float("nan"),float("inf")]],
        *[dict(base,allowedActions=a) for a in [None,[],["preview"],["preview","preview"],["preview","ask","buy"]]]]
    start=b.calls
    for method in ("linear","last_layer"):
        for i in invalid:assert adapter(i,b,method)==ask("HOLD")
        assert adapter(base,b,method,True)==ask("HOLD")
    assert adapter(base,b,"unknown")==ask("HOLD") and b.calls==start
    class Broken:
        thresholds={"linear":0}
        def score(self,*a):raise RuntimeError("synthetic inference failure")
    class Nonfinite:
        thresholds={"linear":0}
        def score(self,*a):return float("nan")
    assert adapter(base,Broken())==ask("HOLD") and adapter(base,Nonfinite())==ask("HOLD")
    # No labels or quality claims for these integration-only smoke inputs.
    inputs=[base,dict(base,text="请提供一个费用测算。",confirmedUpdatedQuantity=3),dict(base,text="Leave the estimate for another day.",confirmedUpdatedQuantity=2),dict(base,text="我现在只想了解流程。",confirmedUpdatedQuantity=5)]
    first={};times=[]
    for method in ("linear","last_layer","linear","last_layer"):
        outputs=[]
        for i in inputs:
            t=time.monotonic();o=adapter(i,b,method);times.append(time.monotonic()-t)
            assert o["status"]=="LOCAL_RESEARCH" and o["externalCalls"]==o["effects"]==0
            assert o["result"]["quantity"]==(i["confirmedUpdatedQuantity"] if o["result"]["action"]=="preview" else None)
            outputs.append(o)
        if method in first:assert outputs==first[method]
        else:first[method]=outputs
    assert b.calls==16
    # Force a genuinely fresh model object, not just state-dict reloading.
    del b
    fresh=Frozen()
    for method in first:assert [adapter(i,fresh,method) for i in inputs]==first[method]
    result=dict(schema="dh-r57-e5-frozen-adapter-smoke/v1",scope="unlabeled engineering smoke only; not independent quality or native SDK replay",
        scriptSha256=sha(pathlib.Path(__file__)),assetPinsVerified=True,invalidPerMethod=len(invalid),invalidOptions=3,
        simulatedInferenceFailures=2,invalidModelCalls=0,actualModelCalls=24,smokeTexts=4,methodSwitchParity=True,freshLoadParity=True,
        localOnly=True,externalCalls=0,effects=0,modelLoadSeconds=load,meanSmokeSeconds=sum(times)/len(times),
        peakRssKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,elapsedSeconds=time.monotonic()-t0,
        noFit=True,noDevOrReferenceRead=True,qualification=False,production=False)
    (ROOT/"adapter_result.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2),flush=True)
if __name__=="__main__":main()
