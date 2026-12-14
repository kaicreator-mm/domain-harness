"""M134 A3 logical vocabulary + M131 LoRA matched pilot. No dev or heldout access."""
import argparse,collections,json,pathlib,random,sys,time
import torch
from safetensors.torch import save_file,load_file
from tokenizers import Tokenizer
HERE=pathlib.Path(__file__).resolve().parent;C=HERE.parent/"r52-dm2-compact";sys.path.insert(0,str(C))
from integrated_technical import prior,prompt_for
from formal_dev_runner import load,sha,canon,MANIFEST_SHA,POLICY_SHA
from internal_lora import install,restore
from append_only_vocab import AppendOnlyVocabulary
from activation_checkpoint import install_activation_checkpoint
A3_SHA="03fba9f946aa16754ec7a93436dbd07570d6e978e2d60e21a166a5ce1e4f87de"
def a3recipe():
 return load(HERE/"m134-a3-bounded-recipe.json",A3_SHA)
def make_sidecar(lm,r):
 m=load(HERE/"m122-vocab-mapping.json",r["mappingSha256"]);assert len(m["newTokens"])==128
 assert lm.model.embed_tokens.weight.shape==(100352,1536) and [x["logicalId"] for x in m["newTokens"]]==list(range(100278,100406))
 return AppendOnlyVocabulary(lm,100278,[x["oldIds"] for x in m["newTokens"]])
RECIPE_SHA="6f59f17a573d500474431214340858913274712be3e5dc3d73211bd5b89f84a3"
REF=HERE.parent/"r52-dm2-reference"
def recipe():
 r=load(HERE/"m131-bounded-language-recipe.json",RECIPE_SHA)
 assert r["referenceSha256"]==MANIFEST_SHA and r["policySha256"]==POLICY_SHA
 return r
def main():
 p=argparse.ArgumentParser();p.add_argument("--route",choices=["A3"],required=True)
 for n in ["base","source","out","tokenizer"]:p.add_argument("--"+n,type=pathlib.Path,required=True)
 p.add_argument("--cpt-only",action="store_true");p.add_argument("--resume-cpt",type=pathlib.Path)
 a=p.parse_args();assert not(a.cpt_only and a.resume_cpt);r=recipe();v=a3recipe();assert v["originalRecipeSha256"]==RECIPE_SHA and v["sourcePins"]==r["sourcePins"];man=load(REF/"m125-reference-manifest.json",MANIFEST_SHA);load(REF/"m125-threshold-policy.json",POLICY_SHA);sp=r["sourcePins"]
 plan=load(HERE/"m130-paired-train-plan.json",r["sourcePlan"]["sha256"])
 assert plan["sourcePins"]==sp and plan["referenceSha256"]==MANIFEST_SHA and plan["policySha256"]==POLICY_SHA
 old=load(C/"m113-compact-train.json",sp["replay"]);my=load(REF/"my-train-reviewed.json",sp["myDomain"]);assert len(old)==120 and len(my)==60
 raw=a.source.read_bytes();assert sha(raw)==sp["wiki"];wiki=[json.loads(x) for x in raw.splitlines()];assert len(wiki)==186
 assert all(x["status"]=="SELF_REVIEWED_RESEARCH_TRAIN_ONLY_NOT_NATIVE_CERTIFIED" for x in my)
 base=a.base.resolve();assert all(prior.sha(base/k)==v for k,v in prior.PINS.items()) and prior.PINS["tokenizer.json"]==sp["originalTokenizer"]
 assert prior.sha(a.tokenizer)==sp["extendedTokenizer"];tok=Tokenizer.from_file(str(a.tokenizer));assert tok.get_vocab_size()==100406;aud={(x["phase"],x["id"]):x for x in plan["audits"] if x["route"]=="extended"}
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
 assert len(cpt)==96 and sum(len(w) for x in cpt for w in x["windows"])-sum(len(x["windows"]) for x in cpt)+96==r["cpt"]["counts"]["extended"]["tokens"]
 assert sum(len(x["windows"]) for x in cpt)==r["cpt"]["counts"]["extended"]["windows"] and len(sft)==180
 a.out.mkdir(parents=True,exist_ok=False);sys.path.insert(0,str(base.parent));torch.manual_seed(131);torch.set_num_threads(2);torch.cuda.reset_peak_memory_stats();start=time.monotonic()
 lm=prior.load(base);assert sum(p.numel() for p in lm.parameters())==2688613632
 frozen=[(p,p._version) for p in lm.parameters()];params=install(lm,29,8);assert sum(p.numel() for p in params.values())==331776
 side=make_sidecar(lm,v);vp=side.trainable();assert sum(p.numel() for p in vp.values())==393216;lp=dict(params);params.update(vp);assert sum(p.numel() for p in params.values())==724992
 def state():return {k:v.detach().cpu().contiguous().clone() for k,v in params.items()}
 initial=state();runner_sha=sha(pathlib.Path(__file__).read_bytes());checkpoint_sha=sha((HERE/"activation_checkpoint.py").read_bytes())
 def logits(ids,begin):
  h=lm.model(inputs_embeds=side.embeddings(lm,torch.tensor([ids],device="cuda")),use_cache=False).last_hidden_state[0,begin:-1];return side.logits(lm,h)
 # Train-only, zero optimizer updates: compare short-sequence logits/gradients
 # and prove the longest actual SFT row fits before repeating any lost training.
 probe_ids=[100278,100279,100280,100281,100282,100283,100284,100285]
 def probe(ids,begin,targets):
  for p in params.values():p.grad=None
  z=logits(ids,begin);loss=torch.nn.functional.cross_entropy(z,torch.tensor(targets,device="cuda"));assert torch.isfinite(loss);loss.backward()
  assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in params.values())
  result=(float(loss.detach()),z.detach().cpu(),{k:p.grad.detach().cpu().clone() for k,p in params.items()})
  for p in params.values():p.grad=None
  return result
 a0=probe(probe_ids,0,probe_ids[1:])
 remove_checkpoint=install_activation_checkpoint(lm.model.layers)
 a1=probe(probe_ids,0,probe_ids[1:])
 assert a0[0]==a1[0];torch.testing.assert_close(a0[1],a1[1],rtol=0,atol=0)
 for k in params:torch.testing.assert_close(a0[2][k],a1[2][k],rtol=1e-5,atol=1e-7)
 del a0,a1
 longest=max(sft,key=lambda x:len(x["ids"]));torch.cuda.reset_peak_memory_stats()
 zz=probe(longest["ids"],longest["start"],longest["ids"][longest["start"]+1:]);del zz
 probe_record={"shortLogitsExact":True,"shortGradientTolerance":{"rtol":1e-5,"atol":1e-7},"longestSftId":longest["id"],"longestSftTokens":len(longest["ids"]),"longestSftTargets":longest["targets"],"peakAllocatedBytes":torch.cuda.max_memory_allocated(),"optimizerUpdates":0,"baseUnchanged":all(p._version==v and p.grad is None for p,v in frozen)}
 assert probe_record["baseUnchanged"] and all(torch.equal(initial[k],p.detach().cpu()) for k,p in params.items())
 (a.out/"preflight.json").write_text(json.dumps(probe_record,indent=2)+"\n");print(json.dumps({"preflight":probe_record}),flush=True)
 def terms(row,phase):
  if phase=="CPT":
   for ids in row["windows"]:
    yield ids,0,ids[1:],row["bytes"]
  else:yield row["ids"],row["start"],row["ids"][row["start"]+1:],row["targets"]
 def run(rows,phase,seed):
  freq=collections.Counter(x["group"] for x in rows);weights=[len(rows)/(len(freq)*freq[x["group"]]) for x in rows]
  opt=torch.optim.AdamW([{"params":list(lp.values()),"lr":.0003},{"params":list(vp.values()),"lr":.0003}],lr=.0003,weight_decay=0);order=list(range(len(rows)));random.Random(seed).shuffle(order)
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
 if a.resume_cpt:
  raw=(a.resume_cpt/"cpt-receipt.json").read_bytes();stage=json.loads(raw)
  assert stage["a3RecipeSha256"]==A3_SHA and stage["runnerSha256"]==runner_sha and stage["checkpointSha256"]==checkpoint_sha and stage["basePins"]==prior.PINS and stage["sourcePins"]==sp
  assert stage["phase"]["updates"]==24 and stage["phase"]["targetTokens"]==20539 and prior.sha(a.resume_cpt/"cpt-adapter.safetensors")==stage["adapterSha256"]
  restore(params,load_file(str(a.resume_cpt/"cpt-adapter.safetensors")));phases["CPT"]=stage["phase"]
  cpt_receipt_sha=sha(raw);print(json.dumps({"resumedCptReceiptSha256":cpt_receipt_sha}),flush=True)
 else:
  phases["CPT"]=run(cpt,"CPT",131)
  stagepath=a.out/"cpt-adapter.safetensors";save_file(state(),str(stagepath)+".tmp");pathlib.Path(str(stagepath)+".tmp").replace(stagepath)
  stage={"schema":"dh-r52-m135-a3-cpt-stage/v1","a3RecipeSha256":A3_SHA,"runnerSha256":runner_sha,"checkpointSha256":checkpoint_sha,"basePins":prior.PINS,"sourcePins":sp,"phase":phases["CPT"],"adapterSha256":prior.sha(stagepath),"peakAllocatedBytes":torch.cuda.max_memory_allocated(),"preflight":probe_record,"heldout":"NOT_READ"}
  stage_receipt=a.out/"cpt-receipt.json";tmp=a.out/"cpt-receipt.tmp";tmp.write_text(json.dumps(stage,indent=2)+"\n");tmp.replace(stage_receipt);cpt_receipt_sha=prior.sha(stage_receipt)
  print(json.dumps({"cptStage":{k:v for k,v in stage.items() if k!="phase"},"phase":{k:v for k,v in phases["CPT"].items() if k!="trace"},"cptReceiptSha256":cpt_receipt_sha}),flush=True)
  if a.cpt_only:return
 phases["SFT"]=run(sft,"SFT",132)
 assert all(any(not torch.equal(initial[k],params[k].detach().cpu()) for k in group) for group in (lp,vp))
 assert phases["CPT"]["targetTokens"]==20539 and phases["SFT"]["targetTokens"]==7958
 path=a.out/"adapter.safetensors";save_file(state(),str(path))
 ids=sft[0]["ids"];begin=sft[0]["start"]
 def gen():
  x=ids[:begin+1]
  with torch.no_grad():
   for _ in range(8):
    h=lm.model(inputs_embeds=side.embeddings(lm,torch.tensor([x],device="cuda")),use_cache=False).last_hidden_state[:,-1,:];x=x+[int(side.logits(lm,h).argmax(-1).item())]
  return x[-8:]
 with torch.no_grad():ref=logits(ids,begin).clone();g=gen()
 with torch.no_grad():
  for v in params.values():v.zero_()
 restore(params,load_file(str(path)))
 with torch.no_grad():delta=float((logits(ids,begin)-ref).abs().max());assert delta==0 and g==gen()
 report={"schema":"dh-r52-m135-a3-language-fit/v1","cptReceiptSha256":cpt_receipt_sha,"resumedCpt":bool(a.resume_cpt),"thisInvocationUpdates":45 if a.resume_cpt else 69,"activationCheckpointSha256":checkpoint_sha,"preflight":probe_record,"a3RecipeSha256":A3_SHA,"sidecarRunnerSha256":sha((HERE/"append_only_vocab.py").read_bytes()),"route":a.route,"status":"ACTUAL_FIT_RELOAD_PASS_NOT_QUALIFIED","recipeSha256":RECIPE_SHA,"referenceSha256":MANIFEST_SHA,"policySha256":POLICY_SHA,"basePins":prior.PINS,"sourcePins":sp,"trainableParameters":724992,"actualUpdates":sum(x["updates"] for x in phases.values()),"phases":phases,"cptWindows":sum(len(x["windows"]) for x in cpt) if a.route=="A3" else 0,"adapterSha256":prior.sha(path),"runnerSha256":sha(pathlib.Path(__file__).read_bytes()),"loraSha256":sha((C/"internal_lora.py").read_bytes()),"baseUnchanged":True,"reloadMaxAbs":delta,"generationReloadParity":True,"peakAllocatedBytes":torch.cuda.max_memory_allocated(),"seconds":time.monotonic()-start,"heldout":"NOT_READ","calDevTraining":0}
 (a.out/"receipt.json").write_text(json.dumps(report,indent=2)+"\n");print(json.dumps({**report,"phases":{k:{a:b for a,b in v.items() if a!="trace"} for k,v in phases.items()}}),flush=True)
if __name__=="__main__":main()
