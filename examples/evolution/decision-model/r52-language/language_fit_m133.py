"""M133 exact M131 A1/A2 original-tokenizer pilot. No dev or heldout access."""
import argparse,collections,json,pathlib,random,sys,time
import torch
from safetensors.torch import save_file,load_file
from tokenizers import Tokenizer
HERE=pathlib.Path(__file__).resolve().parent;C=HERE.parent/"r52-dm2-compact";sys.path.insert(0,str(C))
from integrated_technical import prior,prompt_for
from formal_dev_runner import load,sha,canon,MANIFEST_SHA,POLICY_SHA
from internal_lora import install,restore
RECIPE_SHA="6f59f17a573d500474431214340858913274712be3e5dc3d73211bd5b89f84a3"
REF=HERE.parent/"r52-dm2-reference"
def recipe():
 r=load(HERE/"m131-bounded-language-recipe.json",RECIPE_SHA)
 assert r["referenceSha256"]==MANIFEST_SHA and r["policySha256"]==POLICY_SHA
 return r
def main():
 p=argparse.ArgumentParser();p.add_argument("--route",choices=["A1","A2"],required=True)
 for n in ["base","source","out"]:p.add_argument("--"+n,type=pathlib.Path,required=True)
 a=p.parse_args();r=recipe();man=load(REF/"m125-reference-manifest.json",MANIFEST_SHA);load(REF/"m125-threshold-policy.json",POLICY_SHA);sp=r["sourcePins"]
 plan=load(HERE/"m130-paired-train-plan.json",r["sourcePlan"]["sha256"])
 assert plan["sourcePins"]==sp and plan["referenceSha256"]==MANIFEST_SHA and plan["policySha256"]==POLICY_SHA
 old=load(C/"m113-compact-train.json",sp["replay"]);my=load(REF/"my-train-reviewed.json",sp["myDomain"]);assert len(old)==120 and len(my)==60
 raw=a.source.read_bytes();assert sha(raw)==sp["wiki"];wiki=[json.loads(x) for x in raw.splitlines()];assert len(wiki)==186
 assert all(x["status"]=="SELF_REVIEWED_RESEARCH_TRAIN_ONLY_NOT_NATIVE_CERTIFIED" for x in my)
 base=a.base.resolve();assert all(prior.sha(base/k)==v for k,v in prior.PINS.items()) and prior.PINS["tokenizer.json"]==sp["originalTokenizer"]
 tok=Tokenizer.from_file(str(base/"tokenizer.json"));aud={(x["phase"],x["id"]):x for x in plan["audits"] if x["route"]=="original"}
 def encode(phase,id,pieces):
  z=aud[phase,id];assert [sha(s.encode()) for s in pieces]==z["pieceSha256"];ids=[tok.encode(s,add_special_tokens=False).ids for s in pieces]
  assert list(map(len,ids))==z["tokenCounts"] and all(tok.decode(t,skip_special_tokens=False)==s for t,s in zip(ids,pieces))
  return ids
 texts={x["id"]:x["text"] for x in wiki}
 texts.update({"replay:"+x["id"]:prompt_for(x["prompt"],[])+canon(x["completion"]) for x in old})
 cpt=[]
 for x in r["cpt"]["rows"]:
  t=texts[x["id"]];assert sha(t.encode())==x["pieceSha256"];ids=encode("cpt",x["id"],[t])[0];assert len(ids)>1
  windows=[ids[k:k+256] for k in range(0,len(ids)-1,255)]
  assert sum(len(w)-1 for w in windows)==len(ids)-1 and all(2<=len(w)<=256 for w in windows)
  cpt.append({"id":x["id"],"group":x["language"],"bytes":len(t.encode()),"windows":windows})
 sft=[]
 for x in old+my:
  p,t=encode("sft",x["id"],[prompt_for(x["prompt"],[]),canon(x["completion"])])
  assert p and t and len(p)+len(t)<=2048
  sft.append({"id":x["id"],"group":(x["prompt"]["language"],x["stage"],x["completion"]["focus"]),"ids":p+t,"start":len(p)-1,"targets":len(t)})
 assert len(cpt)==96 and sum(len(w) for x in cpt for w in x["windows"])-sum(len(x["windows"]) for x in cpt)+96==r["cpt"]["counts"]["original"]["tokens"]
 assert sum(len(x["windows"]) for x in cpt)==r["cpt"]["counts"]["original"]["windows"] and len(sft)==180
 a.out.mkdir(parents=True,exist_ok=False);sys.path.insert(0,str(base.parent));torch.manual_seed(131);torch.set_num_threads(2);torch.cuda.reset_peak_memory_stats();start=time.monotonic()
 lm=prior.load(base);assert sum(p.numel() for p in lm.parameters())==2688613632
 frozen=[(p,p._version) for p in lm.parameters()];params=install(lm,29,8);assert sum(p.numel() for p in params.values())==331776
 def state():return {k:v.detach().cpu().contiguous().clone() for k,v in params.items()}
 initial=state()
 def logits(ids,begin):
  h=lm.model(input_ids=torch.tensor([ids],device="cuda"),use_cache=False).last_hidden_state[0,begin:-1];return lm.lm_head(h).float()
 def terms(row,phase):
  if phase=="CPT":
   for ids in row["windows"]:
    yield ids,0,ids[1:],row["bytes"]
  else:yield row["ids"],row["start"],row["ids"][row["start"]+1:],row["targets"]
 def run(rows,phase,seed):
  freq=collections.Counter(x["group"] for x in rows);weights=[len(rows)/(len(freq)*freq[x["group"]]) for x in rows]
  opt=torch.optim.AdamW(list(params.values()),lr=.0003,weight_decay=0);order=list(range(len(rows)));random.Random(seed).shuffle(order)
  def one(i,back=False):
   total=0.
   for ids,b,t,den in terms(rows[i],phase):
    l=torch.nn.functional.cross_entropy(logits(ids,b),torch.tensor(t,device="cuda"),reduction="sum")/den
    assert torch.isfinite(l);total+=float(l.detach())
    if back:(l*weights[i]/4).backward()
   return total
  def measure():
   with torch.no_grad():return sum(weights[i]*one(i) for i in range(len(rows)))/len(rows)
  before=measure();print(json.dumps({"route":a.route,"phase":phase,"before":before}),flush=True)
  trace=[]
  for j in range(0,len(order),4):
   batch=order[j:j+4];opt.zero_grad(set_to_none=True);loss=sum(weights[i]*one(i,True)/4 for i in batch)
   assert all(v.grad is not None and torch.isfinite(v.grad).all() for v in params.values())
   gn=float(torch.nn.utils.clip_grad_norm_(list(params.values()),1.,error_if_nonfinite=True));assert gn>0;opt.step()
   assert all(torch.isfinite(v).all() for v in params.values())
   trace.append({"step":len(trace)+1,"ids":[rows[i]["id"] for i in batch],"loss":loss,"gradientNorm":gn})
   if len(trace)%10==0:print(json.dumps({"route":a.route,"phase":phase,**trace[-1]}),flush=True)
  after=measure()
  assert len(trace)==len(rows)//4 and all(p._version==v and p.grad is None for p,v in frozen)
  return {"rows":len(rows),"updates":len(trace),"lossBefore":before,"lossAfter":after,"lossUnit":"weighted per-row NLL/UTF8 bytes" if phase=="CPT" else "weighted per-row target token CE","trace":trace,"groups":len(freq),"targetTokens":sum(len(t) for x in rows for _,_,t,_ in terms(x,phase))}
 phases={}
 if a.route=="A2":phases["CPT"]=run(cpt,"CPT",131)
 phases["SFT"]=run(sft,"SFT",132)
 assert any(not torch.equal(initial[k],v.detach().cpu()) for k,v in params.items())
 path=a.out/"adapter.safetensors";save_file(state(),str(path))
 ids=sft[0]["ids"];begin=sft[0]["start"]
 def gen():
  x=ids[:begin+1]
  with torch.no_grad():
   for _ in range(8):
    h=lm.model(input_ids=torch.tensor([x],device="cuda"),use_cache=False).last_hidden_state[:,-1,:];x=x+[int(lm.lm_head(h).argmax(-1).item())]
  return x[-8:]
 with torch.no_grad():ref=logits(ids,begin).clone();g=gen()
 with torch.no_grad():
  for v in params.values():v.zero_()
 restore(params,load_file(str(path)))
 with torch.no_grad():delta=float((logits(ids,begin)-ref).abs().max());assert delta==0 and g==gen()
 report={"schema":"dh-r52-m133-language-fit/v1","route":a.route,"status":"ACTUAL_FIT_RELOAD_PASS_NOT_QUALIFIED","recipeSha256":RECIPE_SHA,"referenceSha256":MANIFEST_SHA,"policySha256":POLICY_SHA,"basePins":prior.PINS,"sourcePins":sp,"trainableParameters":331776,"actualUpdates":sum(x["updates"] for x in phases.values()),"phases":phases,"cptWindows":sum(len(x["windows"]) for x in cpt) if a.route=="A2" else 0,"adapterSha256":prior.sha(path),"runnerSha256":sha(pathlib.Path(__file__).read_bytes()),"loraSha256":sha((C/"internal_lora.py").read_bytes()),"baseUnchanged":True,"reloadMaxAbs":delta,"generationReloadParity":True,"peakAllocatedBytes":torch.cuda.max_memory_allocated(),"seconds":time.monotonic()-start,"heldout":"NOT_READ","calDevTraining":0}
 (a.out/"receipt.json").write_text(json.dumps(report,indent=2)+"\n");print(json.dumps({**report,"phases":{k:{a:b for a,b in v.items() if a!="trace"} for k,v in phases.items()}}),flush=True)
if __name__=="__main__":main()
