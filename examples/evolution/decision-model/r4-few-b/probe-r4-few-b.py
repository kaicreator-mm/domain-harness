"""Actual causal-LM continuation/backward/reload mechanism, technical control only.
R14/R15 typed-decision evidence is reused, not repeated. No task or heldout corpus.
Pinned Olmicro 2.7B local base; representative causal mechanism, not full adaptation or quality.
"""
import argparse, hashlib, importlib, json, pathlib, sys, time, gc
import torch
from tokenizers import Tokenizer
from safetensors.torch import save_file, load_file

PINS={
 "config.json":"5945b9c4e4ce239790f21ca05e4479ad1407caf9383274c501fa1a40ced47d67",
 "configuration_olmicro.py":"c02d1b5b3c9981464e3e35fe146f297cbf43be3c5406fa7858d645e648bac966",
 "modeling_olmicro.py":"52ca5783cbb2e2d0889dc0b09ab3629d83df81fb70b0f0da3d207f28112a06b1",
 "model.safetensors":"fea6c5fff8fa33771978cdc47eab87f0e2b8f28c284734dde29f5dbdb65ad64a",
 "tokenizer.json":"18e309ad7f9c60037eaf26aca401a96128187cad2bdfa01a508dca7526bf6300",
 "tokenizer_config.json":"61ee5d6512841da94f3a8efbea2865d9436d414efaabe900a389741ab2b2537a"}
def sha(path):
 h=hashlib.sha256()
 with path.open("rb") as f:
  for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
 return h.hexdigest()
def load(base):
 mod=importlib.import_module(base.name+".modeling_olmicro")
 assert pathlib.Path(mod.__file__).resolve()==base/"modeling_olmicro.py"
 lm,info=mod.OlmicroForCausalLM.from_pretrained(base,local_files_only=True,use_safetensors=True,dtype=torch.float32,attn_implementation="eager",output_loading_info=True)
 assert not any(info.get(k) for k in ("missing_keys","unexpected_keys","mismatched_keys")),info
 lm=lm.to("cuda").eval()
 lm.config.use_cache=False
 for p in lm.parameters():p.requires_grad_(False)
 return lm
def main():
 a=argparse.ArgumentParser();a.add_argument("--base",type=pathlib.Path,required=True);a.add_argument("--output",type=pathlib.Path,required=True);args=a.parse_args()
 base=args.base.resolve();out=args.output
 assert torch.cuda.is_available() and all(sha(base/k)==v for k,v in PINS.items())
 out.mkdir(parents=True,exist_ok=False);sys.path.insert(0,str(base.parent))
 tok=Tokenizer.from_file(str(base/"tokenizer.json"));torch.set_num_threads(2);torch.manual_seed(110)
 # Fixed non-domain mechanism witness, not instruction/data quality.
 prompt=tok.encode("Technical fixture. Return the literal value: ",add_special_tokens=False).ids
 target=tok.encode('{"value":42}',add_special_tokens=False).ids
 assert prompt and target
 ids=torch.tensor([prompt+target],device="cuda")
 start=time.monotonic();torch.cuda.reset_peak_memory_stats()
 lm=load(base);total=sum(p.numel() for p in lm.parameters())
 assert total==2688613632,total
 def continuation(model):
  seq=torch.tensor([prompt],device="cuda")
  with torch.no_grad():
   for _ in range(6):
    logits=model(input_ids=seq,use_cache=False).logits[:,-1,:];assert torch.isfinite(logits).all()
    seq=torch.cat((seq,logits.argmax(dim=-1,keepdim=True)),dim=1)
  return seq[0,len(prompt):].tolist()
 initial=continuation(lm)
 named={n:p for n,p in lm.named_parameters() if n.startswith("model.norm.")}
 assert named
 for p in named.values():p.requires_grad_(True)
 before={n:p.detach().cpu().clone() for n,p in named.items()}
 opt=torch.optim.AdamW(named.values(),lr=.001,weight_decay=0.)
 def loss_and_logits(model):
  logits=model(input_ids=ids,use_cache=False).logits
  # Score only target continuation tokens using the preceding causal position.
  active=logits[:,len(prompt)-1:-1,:].float()
  assert active.shape[1]==len(target)
  return torch.nn.functional.cross_entropy(active.reshape(-1,active.shape[-1]),ids[:,len(prompt):].reshape(-1)),active
 loss,_=loss_and_logits(lm);assert torch.isfinite(loss);loss0=float(loss.detach())
 loss.backward()
 assert all(p.grad is not None and torch.isfinite(p.grad).all() and bool(p.grad.abs().sum()>0) for p in named.values())
 torch.nn.utils.clip_grad_norm_(list(named.values()),1.,error_if_nonfinite=True);opt.step()
 assert all(not torch.equal(p.detach().cpu(),before[n]) for n,p in named.items())
 assert all(torch.isfinite(p).all() for p in named.values())
 path=out/"norm-adaptation.safetensors"
 save_file({n:p.detach().cpu().contiguous() for n,p in named.items()},str(path))
 params=sum(p.numel() for p in named.values())
 with torch.no_grad():loss1,ref=loss_and_logits(lm);ref=ref.detach().cpu()
 after=continuation(lm);loss1=float(loss1)
 peak={"allocated":torch.cuda.max_memory_allocated(),"reserved":torch.cuda.max_memory_reserved()}
 del loss,opt,named,before,lm;gc.collect();torch.cuda.empty_cache()
 lm=load(base);dest=dict(lm.named_parameters());weights=load_file(str(path))
 assert set(weights)=={n for n in dest if n.startswith("model.norm.")}
 with torch.no_grad():
  for n,v in weights.items():
   assert v.shape==dest[n].shape and v.dtype==dest[n].dtype
   dest[n].copy_(v.to("cuda"))
  l2,actual=loss_and_logits(lm);actual=actual.cpu()
 assert torch.allclose(actual,ref,atol=1e-5,rtol=1e-5)
 assert continuation(lm)==after
 report={"schema":"dh-r4-lp-causal-control/v1","status":"ACTUAL_MECHANISM_PASS_NOT_QUALIFIED","base":"allenai/olmicro-2.7b-base","revision":"7a7826f1f95306b8e8f11da69a4ae6905dceab89","basePins":PINS,"runnerSha256":sha(pathlib.Path(__file__)),"parameters":total,"trainableParameters":params,"actualUpdates":1,"promptTokens":len(prompt),"targetTokens":len(target),"lossBefore":loss0,"lossAfter":loss1,"reloadedLoss":float(l2),"generationTokensBefore":initial,"generationTokensAfter":after,"reloadMaxAbs":float((actual-ref).abs().max()),"generationReloadParity":True,"peakBytes":peak,"seconds":time.monotonic()-start,"torch":torch.__version__,"gpu":torch.cuda.get_device_name(0),"scope":"Few-B representative technical literal, actual load/generation/norm update/reload; not domain training, full/LoRA training feasibility or independent quality.","quality":"NOT_QUALIFIED"}
 (out/"receipt.json").write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report),flush=True)
if __name__=="__main__":main()
