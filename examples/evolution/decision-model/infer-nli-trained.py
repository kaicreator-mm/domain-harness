"""R12 bounded alternative backend: actual multilingual NLI cross-encoder.
Development only, no training, no labels, no external model API.
Each candidate definition is a hypothesis; normalized entailment likelihoods
are an experimental decision score, not calibrated intent probabilities.
"""
import argparse, hashlib, json, pathlib, time, os
import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification
def digest(b):return hashlib.sha256(b).hexdigest()
def canonical(x):return json.dumps(x,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
def sha(p):
 h=hashlib.sha256()
 with p.open("rb") as f:
  for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
 return h.hexdigest()
def verify_source(root,source):
 entries=source["files"]
 assert source["repo"]=="MoritzLaurer/mDeBERTa-v3-base-mnli-xnli" and source["revision"]=="8adb042d524ecd5c26d3e3ba0e3fbcf7e2d0864c" and root.name==source["revision"]
 assert digest(canonical(entries))==source["modelSha256"]
 for e in entries:
  p=root/e["path"];assert p.is_file() and p.stat().st_size==e["bytes"] and sha(p)==e["sha256"]
def main():
 a=argparse.ArgumentParser()
 for p in ("model","source","panels","output"):a.add_argument("--"+p,type=pathlib.Path,required=True)
 args=a.parse_args();assert not args.output.exists()
 torch.set_num_threads(2);torch.set_num_interop_threads(1)
 source=json.loads(args.source.read_bytes());assert source["schema"]=="dh-nli-trained-source/v1"
 def verify_trained():
  assert digest(canonical(source["files"]))==source["modelSha256"]
  for e in source["files"]:
   p=args.model/e["path"];assert p.is_file() and p.stat().st_size==e["bytes"] and sha(p)==e["sha256"]
 verify_trained()
 runner_sha=sha(pathlib.Path(__file__))
 projection={"schema":"dh-nli-entailment-score/v1","premise":"Decision task + exact visible context JSON","hypothesis":"unchanged candidate definition, including abstain","normalize":"softmax of per-candidate log entailment probability","maxLen":512}
 model_sha=digest(canonical({"source":source["modelSha256"],"runner":runner_sha,"projection":projection}))
 t0=time.monotonic()
 tok=AutoTokenizer.from_pretrained(args.model,local_files_only=True,trust_remote_code=False)
 model=AutoModelForSequenceClassification.from_pretrained(args.model,local_files_only=True,trust_remote_code=False,use_safetensors=True).to(dtype=torch.float32,device="cpu").eval()
 idx=[int(k) for k,v in model.config.id2label.items() if v.lower()=="entailment"];assert len(idx)==1
 load=time.monotonic()-t0;params=sum(p.numel() for p in model.parameters())
 args.output.mkdir()
 for split in ("calibration","validation"):
  for mode in ("conditioned","unconditioned"):
   name=split+"-"+mode+".json";raw=(args.panels/name).read_bytes();panel=json.loads(raw)
   assert panel["schema"]=="dh-decision-prediction-input/v1" and panel["split"]==split and panel["mode"]==mode
   requests=[(r["id"],o,r[o]) for r in panel["rows"] for o in ("normal","reversed")]
   assert len(set((i,o) for i,o,_ in requests))==len(requests)
   outputs={r["id"]:{"id":r["id"]} for r in panel["rows"]};trace=[];start=time.monotonic()
   for off in range(0,len(requests),4):
    chunk=requests[off:off+4];premises=[];hyps=[];keys=[]
    for rid,o,q in chunk:
     assert set(q)=={"state","questions"}
     s=json.loads(q["state"]);assert set(s)=={"decisionId","goal","context"}
     p="Decision task: "+s["goal"]+"\nVisible context: "+canonical(s["context"]).decode()
     ids=list(q["questions"]["choice"]["criteria"]);assert len(ids)==3 and "abstain" in ids
     keys.append(ids)
     for k in ids:premises.append(p);hyps.append(q["questions"]["choice"]["criteria"][k])
    lengths=[len(x) for x in tok(premises,hyps,add_special_tokens=True,truncation=False)["input_ids"]]
    batch=tok(premises,hyps,padding=True,truncation=True,max_length=512,return_tensors="pt")
    t=time.monotonic()
    with torch.inference_mode():
     logits=model(**batch).logits.float()
     assert logits.shape==(len(chunk)*3,3) and torch.isfinite(logits).all()
     likelihood=torch.log_softmax(logits,dim=-1)[:,idx[0]].reshape(-1,3)
     scores=torch.softmax(likelihood,dim=-1).tolist()
    elapsed=(time.monotonic()-t)*1000
    for j,(rid,o,q) in enumerate(chunk):
     probs=dict(zip(keys[j],scores[j]));assert abs(sum(probs.values())-1)<1e-6
     outputs[rid][o]=probs
     trace.append({"id":rid,"order":o,"requestSha256":digest(canonical(q)),"responseSha256":digest(canonical(probs)),"batchMilliseconds":elapsed,"batchRows":len(chunk),"usage":{"candidatePairs":3,"truncated":any(n>512 for n in lengths[j*3:j*3+3]),"maxPairTokens":max(lengths[j*3:j*3+3])}})
   result={"schema":"dh-decision-probability-panel/v1","status":"INFERENCE_COMPLETED_NOT_QUALIFIED","modelSha256":model_sha,"profileSha256":panel["profileSha256"],"inputSha256":panel["inputSha256"],"predictionInputSha256":digest(raw),"split":split,"mode":mode,"rows":list(outputs.values()),"trace":trace,"device":"cpu","threads":2,"batch":4,"maxLen":512,"loadSeconds":load,"seconds":time.monotonic()-start,"runtime":{"sourceSha256":source["modelSha256"],"runnerSha256":runner_sha,"projection":projection,"parameters":params,"torch":torch.__version__}}
   with (args.output/name).open("x") as f:json.dump(result,f,ensure_ascii=False,indent=2,allow_nan=False);f.write("\n")
   print(json.dumps({"split":split,"mode":mode,"requests":len(trace),"candidatePairs":3*len(trace),"modelSha256":model_sha,"parameters":params,"seconds":result["seconds"],"truncated":sum(x["usage"]["truncated"] for x in trace)}),flush=True)
 verify_trained()
if __name__=="__main__":main()
