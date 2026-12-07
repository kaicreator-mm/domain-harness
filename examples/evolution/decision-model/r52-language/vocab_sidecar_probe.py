"""M122 actual Olmicro append-only vocabulary sidecar mechanism.
Logical tokenizer ids are not physical embedding ids: base has padded rows.
No corpus, domain labels, independent reference or formal fit.
"""
import argparse, pathlib, json, hashlib, importlib.util, sys, time, collections
import torch
from tokenizers import Tokenizer
from safetensors.torch import save_file,load_file
HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("prior",HERE.parent/"r4-few-b"/"probe-r4-few-b.py")
prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
OLD=100278;PHYSICAL=100352;ADDED=128;WIDTH=1536
TOKEN_SHA="820020880586d23d3984159db28922fe7f3ee18242ca952bd970face9d1d6598"
CAND_SHA="8bbc055f03eb1f15f156dc58a0c9e59ab32ea7449e660a70651ed6c583343b0a"
class VocabularySidecar(torch.nn.Module):
 def __init__(self,input_rows,output_rows):
  super().__init__()
  self.input_rows=torch.nn.Parameter(input_rows.detach().clone())
  self.output_rows=torch.nn.Parameter(output_rows.detach().clone())
 def embeddings(self,lm,ids):
  assert ids.dtype==torch.long and bool(((ids>=0)&(ids<OLD+ADDED)).all())
  new=ids>=OLD
  base=lm.model.embed_tokens(ids.masked_fill(new,0))
  extra=self.input_rows[(ids-OLD).clamp(0,ADDED-1)]
  return torch.where(new.unsqueeze(-1),extra,base)
 def logits(self,lm,hidden):
  # Preserve all physical original rows in the base; mask unused padded rows
  # from the logical output space, then append independent new output rows.
  base=lm.lm_head(hidden)[...,:OLD]
  extra=torch.nn.functional.linear(hidden,self.output_rows)
  return torch.cat((base,extra),dim=-1)
 def forward(self,lm,ids):
  h=lm.model(inputs_embeds=self.embeddings(lm,ids),use_cache=False).last_hidden_state
  return self.logits(lm,h)
def main():
 a=argparse.ArgumentParser()
 for n in ["base","tokenizer","candidates","out"]:a.add_argument("--"+n,type=pathlib.Path,required=True)
 a.add_argument("--formal",action="store_true");args=a.parse_args()
 if args.formal:raise RuntimeError("FORMAL_LANGUAGE_ADAPTATION_BLOCKED_PENDING_M02_LA")
 base=args.base.resolve();out=args.out;out.mkdir(parents=True,exist_ok=False)
 assert torch.cuda.is_available() and all(prior.sha(base/k)==v for k,v in prior.PINS.items())
 assert prior.sha(args.tokenizer)==TOKEN_SHA and prior.sha(args.candidates)==CAND_SHA
 old=Tokenizer.from_file(str(base/"tokenizer.json"));new=Tokenizer.from_file(str(args.tokenizer))
 c=sorted(json.loads(args.candidates.read_bytes()),key=lambda x:x["newId"])
 assert len(c)==ADDED and old.get_vocab_size()==OLD and new.get_vocab_size()==OLD+ADDED
 assert all(new.token_to_id(k)==v for k,v in old.get_vocab().items())
 assert [x["newId"] for x in c]==list(range(OLD,OLD+ADDED))
 for r in c:
  assert new.token_to_id(r["text"])==r["newId"] and old.encode(r["text"],add_special_tokens=False).ids==r["oldIds"]
  assert len(r["oldIds"])>1 and all(0<=i<OLD for i in r["oldIds"])
 torch.manual_seed(122);torch.set_num_threads(2);sys.path.insert(0,str(base.parent));torch.cuda.reset_peak_memory_stats();start=time.monotonic()
 lm=prior.load(base);assert sum(p.numel() for p in lm.parameters())==2688613632
 e=lm.model.embed_tokens.weight;w=lm.lm_head.weight
 assert e.shape==w.shape==(PHYSICAL,WIDTH) and e.data_ptr()!=w.data_ptr() and not lm.config.tie_word_embeddings
 assert not any(p.requires_grad for p in lm.parameters())
 # Mean of each old subtoken's input/output row, separately. Never use padded rows.
 with torch.no_grad():
  ei=torch.stack([e[x["oldIds"]].mean(0) for x in c]);wi=torch.stack([w[x["oldIds"]].mean(0) for x in c])
 ad=VocabularySidecar(ei,wi).cuda();assert torch.equal(ad.input_rows,ei) and torch.equal(ad.output_rows,wi)
 # Original weight checks include every padded row and every original parameter version.
 versions={n:p._version for n,p in lm.named_parameters()}
 def digest_tensor(x):return hashlib.sha256(x.detach().cpu().contiguous().numpy().tobytes()).hexdigest()
 before={"input":digest_tensor(e),"output":digest_tensor(w)}
 oldChecks=[]
 for text in ["Technical check.","原有编码保持。","Return JSON:"]:
  ids=old.encode(text,add_special_tokens=False).ids;assert new.encode(text,add_special_tokens=False).ids==ids
  x=torch.tensor([ids],device="cuda")
  with torch.no_grad():
   b=lm(input_ids=x,use_cache=False).logits[...,:OLD];z=ad(lm,x)[...,:OLD]
  delta=float((b-z).abs().max());assert delta==0
  oldChecks.append({"text":text,"tokens":len(ids),"rawOldLogitMaxAbs":delta})
 # Technical token-ID sequences only, not meaningful Burmese sentences or domain training.
 # All 128 new rows have explicit initialized representation, exercise four distinct new IDs.
 ids=torch.tensor([[OLD,OLD+1,OLD+2,OLD+3]],device="cuda")
 opt=torch.optim.AdamW(ad.parameters(),lr=.001,weight_decay=0)
 def objective(adapter):
  z=adapter(lm,ids)[:,:-1,:].contiguous().float()
  return torch.nn.functional.cross_entropy(z.reshape(-1,z.shape[-1]),ids[:,1:].reshape(-1)),z
 loss,z=objective(ad);assert torch.isfinite(loss);l0=float(loss.detach());loss.backward()
 assert all(p.grad is not None and torch.isfinite(p.grad).all() and p.grad.abs().sum()>0 for p in ad.parameters())
 inputGradRows=int((ad.input_rows.grad.abs().sum(1)>0).sum());outputGradRows=int((ad.output_rows.grad.abs().sum(1)>0).sum())
 grad=float(torch.nn.utils.clip_grad_norm_(ad.parameters(),1.,error_if_nonfinite=True));assert grad>0
 opt.step();opt.zero_grad(set_to_none=True);del loss,z
 assert not torch.equal(ad.input_rows,ei) and not torch.equal(ad.output_rows,wi)
 assert all(p.grad is None and p._version==versions[n] for n,p in lm.named_parameters())
 assert before=={"input":digest_tensor(e),"output":digest_tensor(w)}
 with torch.no_grad():after,ref=objective(ad);ref=ref.cpu()
 path=out/"vocab-sidecar.safetensors";save_file({k:v.detach().cpu().contiguous() for k,v in ad.state_dict().items()},str(path))
 restored=VocabularySidecar(ei,wi).cuda();restored.load_state_dict(load_file(str(path)),strict=True)
 with torch.no_grad():reload,actual=objective(restored)
 delta=float((ref-actual.cpu()).abs().max());assert delta==0 and float(after)==float(reload)
 # Actual greedy sequence with logical IDs, no padded outputs. Same runtime after reload.
 def generate(adapter):
  x=torch.tensor([[OLD,OLD+1]],device="cuda")
  with torch.no_grad():
   for _ in range(3):
    logits=adapter(lm,x)[:,-1,:];assert logits.shape[-1]==OLD+ADDED and torch.isfinite(logits).all()
    x=torch.cat((x,logits.argmax(-1,keepdim=True)),dim=1)
  return x[0].tolist()
 sequence=generate(ad);assert sequence==generate(restored)
 mapping={"schema":"dh-olmicro-vocab-sidecar/v1","baseVocabularyRows":PHYSICAL,"oldLogicalTokens":OLD,"basePaddingRowsPreserved":PHYSICAL-OLD,"newLogicalStart":OLD,"newPhysicalAppendStart":PHYSICAL,"newRows":ADDED,"logicalVocabSize":OLD+ADDED,"physicalEquivalentRows":PHYSICAL+ADDED,"tieWordEmbeddings":False,"runtime":"logical base ids 0..100277 + sidecar ids 100278..100405; base padding rows 100278..100351 are never emitted; no in-place resize","newTokens":[{"logicalId":x["newId"],"physicalEquivalentId":PHYSICAL+i,"text":x["text"],"oldIds":x["oldIds"]} for i,x in enumerate(c)]}
 (out/"mapping.json").write_text(json.dumps(mapping,ensure_ascii=False,indent=2)+"\n")
 report={"schema":"dh-r52-m122-vocab-sidecar-mechanism/v1","status":"ACTUAL_APPEND_ONLY_INPUT_OUTPUT_UPDATE_RELOAD_PASS_NOT_LANGUAGE_QUALIFIED","basePins":prior.PINS,"runnerSha256":prior.sha(pathlib.Path(__file__)),"tokenizerSha256":TOKEN_SHA,"candidatesSha256":CAND_SHA,"mappingSha256":prior.sha(out/"mapping.json"),"sidecarSha256":prior.sha(path),"baseRows":PHYSICAL,"logicalOldTokens":OLD,"paddedRows":PHYSICAL-OLD,"added":ADDED,"trainableParameters":sum(p.numel() for p in ad.parameters()),"baseParameters":2688613632,"baseFrozenWeightHashes":before,"allBaseParameterVersionsUnchanged":True,"oldLogitControls":oldChecks,"actualTechnicalUpdates":1,"inputGradientRows":inputGradRows,"outputGradientRows":outputGradRows,"gradientNorm":grad,"lossBefore":l0,"lossAfter":float(after),"reloadLoss":float(reload),"reloadMaxAbs":delta,"generationReloadParity":True,"generatedLogicalIds":sequence,"peakAllocatedBytes":torch.cuda.max_memory_allocated(),"gpu":torch.cuda.get_device_name(0),"torch":torch.__version__,"seconds":time.monotonic()-start,"formalFit":0,"referenceAccess":"NONE","limits":["Logical sidecar, not merged Hugging Face checkpoint or standard generate/export support. Old raw logits exact only on three old-token controls; softmax probability and language retention not established.","Synthetic token-ID sequence, no domain or Burmese language training. Gradient update is mechanism only; not a candidate for adoption.","Formal M03-LA remains blocked until M02-LA reference seal. No model quality claim."]}
 (out/"receipt.json").write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report),flush=True)
if __name__=="__main__":main()
