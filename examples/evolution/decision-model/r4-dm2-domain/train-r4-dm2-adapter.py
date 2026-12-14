"""R4 DM2 first bounded domain adaptation: frozen causal representation + low-rank residual.
Train-only staged data, no quality/adoption claim. Uses exact prior Few-B loader.
"""
import argparse, pathlib, sys, json, time, gc, random, importlib.util
from collections import Counter
import torch
from tokenizers import Tokenizer
from safetensors.torch import save_file,load_file
p=pathlib.Path(__file__).with_name("probe-r4-few-b.py")
spec=importlib.util.spec_from_file_location("fewb",p); prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
class Adapter(torch.nn.Module):
 def __init__(self,h=1536,r=16):
  super().__init__();self.down=torch.nn.Linear(h,r,bias=False);self.up=torch.nn.Linear(r,h,bias=False);torch.nn.init.normal_(self.down.weight,std=.02);torch.nn.init.zeros_(self.up.weight)
 def forward(self,x):return x+self.up(self.down(x))
def main():
 a=argparse.ArgumentParser();a.add_argument("--base",type=pathlib.Path,required=True);a.add_argument("--train",type=pathlib.Path,required=True);a.add_argument("--output",type=pathlib.Path,required=True);args=a.parse_args()
 base=args.base.resolve();out=args.output;out.mkdir(parents=True,exist_ok=False)
 assert prior.sha(args.train)=="21b566234ecce89574bad3d10d1a0c3beb4173416ee0146ed31a4910287b881b"
 assert all(prior.sha(base/k)==v for k,v in prior.PINS.items());sys.path.insert(0,str(base.parent))
 rows=[json.loads(l) for l in args.train.read_text().splitlines()];assert len(rows)==120
 # One example per stage, language, target focus: deterministic first-wave coverage. No dev/test access.
 selected={}
 for r in rows:
  task=json.loads(r["prompt"])["task"];y=json.loads(r["completion"])
  key=(r["stage"],task["language"],y["focus"])
  selected.setdefault(key,r)
 rows=list(selected.values());assert 16<=len(rows)<=32
 tok=Tokenizer.from_file(str(base/"tokenizer.json"));torch.manual_seed(111);torch.set_num_threads(2);random.seed(111)
 eos=100257
 def encode(r):
  # Separate causal input and target; don't train on prompt tokens. Keep exact compiled JSON and delimiters.
  prompt=tok.encode("Catalog domain task. Return one JSON object.\nInput: "+r["prompt"]+"\nOutput:\n",add_special_tokens=False).ids
  target=tok.encode(r["completion"],add_special_tokens=False).ids+[eos]
  assert len(prompt)>0 and len(target)>0 and len(prompt)+len(target)<=1024
  return prompt,target
 enc=[encode(r) for r in rows]
 print(json.dumps({"stage":"start","rows":len(rows),"maxSequence":max(len(x)+len(y) for x,y in enc),"targetTokens":sum(len(y) for x,y in enc)}),flush=True)
 start=time.monotonic();torch.cuda.reset_peak_memory_stats();lm=prior.load(base)
 assert sum(p.numel() for p in lm.parameters())==2688613632
 cache=[]
 with torch.no_grad():
  for i,(x,y) in enumerate(enc):
   ids=torch.tensor([x+y[:-1]],device="cuda")
   h=lm.model(input_ids=ids,use_cache=False).last_hidden_state[0,len(x)-1:,:].detach().cpu().contiguous()
   assert h.shape==(len(y),1536) and torch.isfinite(h).all()
   cache.append((h,torch.tensor(y)))
   if (i+1)%4==0:print(json.dumps({"stage":"cache","rows":i+1,"elapsed":time.monotonic()-start}),flush=True)
 adapter=Adapter().cuda();opt=torch.optim.AdamW(adapter.parameters(),lr=.001,weight_decay=0)
 def metrics(module):
  n=correct=0;loss=0.
  with torch.no_grad():
   for h,y in cache:
    for h1,y1 in zip(h.split(32),y.split(32)):
     x=h1.cuda();t=y1.cuda();z=lm.lm_head(module(x) if module else x).float()
     loss+=float(torch.nn.functional.cross_entropy(z,t,reduction="sum"));correct+=int((z.argmax(-1)==t).sum());n+=len(t)
  return {"meanTargetLoss":loss/n,"tokenAccuracy":correct/n,"tokens":n}
 initial=metrics(None);zero=metrics(adapter);assert abs(initial["meanTargetLoss"]-zero["meanTargetLoss"])<1e-6
 history=[];updates=0
 for epoch in range(3):
  order=list(range(len(cache)));random.shuffle(order);total=0.;nt=0
  for i in order:
   h,y=cache[i]
   for h1,y1 in zip(h.split(32),y.split(32)):
    opt.zero_grad(set_to_none=True);x=h1.cuda();t=y1.cuda()
    logits=lm.lm_head(adapter(x)).float();loss=torch.nn.functional.cross_entropy(logits,t)
    assert torch.isfinite(loss);loss.backward();torch.nn.utils.clip_grad_norm_(adapter.parameters(),1.,error_if_nonfinite=True);opt.step();updates+=1
    total+=float(loss.detach())*len(t);nt+=len(t)
  history.append({"epoch":epoch+1,"meanUpdateLoss":total/nt,"updates":updates});print(json.dumps(history[-1]),flush=True)
 after=metrics(adapter);assert after["meanTargetLoss"]<initial["meanTargetLoss"]
 file=out/"adapter.safetensors";save_file({k:v.detach().cpu().contiguous() for k,v in adapter.state_dict().items()},str(file))
 re=Adapter().cuda();re.load_state_dict(load_file(str(file)),strict=True)
 with torch.no_grad():
  h=cache[0][0][:8].cuda();maxdiff=float((lm.lm_head(adapter(h))-lm.lm_head(re(h))).abs().max());assert maxdiff==0
 # Check cached full-forward representation against actual prefix-only autoregressive first token.
 # Actual short generation on same train prompts; no claim of valid complete JSON or tool use.
 def generate(x,mod,max_new=16):
  with torch.no_grad():
   res=lm.model(input_ids=torch.tensor([x],device="cuda"),use_cache=True)
   h=res.last_hidden_state[:,-1,:];cache_state=res.past_key_values;result=[]
   for i in range(max_new):
    z=lm.lm_head(mod(h) if mod else h).float();t=int(z.argmax(-1).item());result.append(t)
    if t==eos:break
    res=lm.model(input_ids=torch.tensor([[t]],device="cuda"),past_key_values=cache_state,use_cache=True)
    h=res.last_hidden_state[:,-1,:];cache_state=res.past_key_values
   return result
 probes=[]
 for stage in ("PROPOSE","ADVISE"):
  i=next(i for i,r in enumerate(rows) if r["stage"]==stage);x,y=enc[i]
  try:
   g0=generate(x,None);g1=generate(x,re)
   probes.append({"id":rows[i]["id"],"stage":stage,"baseTokens":g0,"tunedTokens":g1,"baseText":tok.decode(g0),"tunedText":tok.decode(g1),"targetPrefix":tok.decode(y[:16]),"scope":"16-token train-only generation"})
  except Exception as e:
   probes.append({"id":rows[i]["id"],"stage":stage,"status":"GENERATION_BLOCKED","error":str(e)[:400]})
 report={"schema":"dh-r4-dm2-bounded-domain-adaptation/v1","status":"ACTUAL_DOMAIN_TRAIN_SUBSET_NOT_QUALIFIED","base":"allenai/olmicro-2.7b-base","revision":"7a7826f1f95306b8e8f11da69a4ae6905dceab89","basePins":prior.PINS,"trainSha256":prior.sha(args.train),"runnerSha256":prior.sha(pathlib.Path(__file__)),"adapterSha256":prior.sha(file),"architecture":"frozen FP32 body and LM head, rank16 residual on final hidden state (not backbone LoRA)","parameters":sum(p.numel() for p in adapter.parameters()),"selectedRows":len(rows),"selectedIds":[r["id"] for r in rows],"stageCounts":dict(Counter(r["stage"] for r in rows)),"selection":"first row per stage/language/focus, train only","maxSequence":max(len(x)+len(y) for x,y in enc),"base":initial,"tuned":after,"updates":updates,"history":history,"reloadMaxAbs":maxdiff,"generation":probes,"peakAllocatedBytes":torch.cuda.max_memory_allocated(),"peakReservedBytes":torch.cuda.max_memory_reserved(),"seconds":time.monotonic()-start,"independentTest":"NOT_READ_NOT_RUN","quality":"NOT_QUALIFIED"}
 (out/"receipt.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n");print(json.dumps(report,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
