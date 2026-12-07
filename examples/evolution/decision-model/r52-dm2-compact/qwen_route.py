"""M130 pinned Qwen3-1.7B instruct, native non-thinking chat protocol.
Same task prompt/host/JSON gate as M127; model-specific wrapper and dtype recorded.
"""
import hashlib,json,pathlib,time
REPO="Qwen/Qwen3-1.7B"
REV="70d244cc86ccca08cf5af4e1e306ecf908b1ad5e"
PINS={
 "config.json":("git","044a86ecf7cb32238f3fae4184e55d354787edec",726),
 "generation_config.json":("git","20a8a9156fc8c3f25295ca067f61fdf120d517c5",239),
 "merges.txt":("git","31349551d90c7606f325fe0f11bbb8bd5fa0d7c7",1671853),
 "model-00001-of-00002.safetensors":("sha256","169ad53ec313c3a34b06c0809216e4fc072cce444a5d4ff2b59690d064130ed5",3441185608),
 "model-00002-of-00002.safetensors":("sha256","912becff8d60672aa8628ef08c05898d9adf17c2ad4ae3caf99b065622fdeff9",622329984),
 "model.safetensors.index.json":("git","986d7db875b47d21f68530f6baac038f1b297b39",25605),
 "tokenizer.json":("sha256","aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4",11422654),
 "tokenizer_config.json":("git","417d038a63fa3de29cfde265caedae14d1a58d92",9732),
 "vocab.json":("git","4783fe10ac3adce15ac8f358ef5462739852c569",2776833)}
def digest(b):return hashlib.sha256(b).hexdigest()
def verify(base):
 actual={}
 for n,(kind,pin,size) in PINS.items():
  p=base/n;assert p.stat().st_size==size,n
  h=hashlib.sha1() if kind=="git" else hashlib.sha256()
  if kind=="git":h.update(f"blob {size}".encode()+bytes([0]))
  with p.open("rb") as f:
   for b in iter(lambda:f.read(4*1024*1024),b""):h.update(b)
  assert h.hexdigest()==pin,n;actual[n]={"kind":kind,"digest":pin,"bytes":size}
 return actual
def build(base,adapter=None):
 import torch,transformers
 from transformers import AutoTokenizer,AutoModelForCausalLM
 from integrated_technical import prompt_for,strict_json
 pins=verify(base)
 assert torch.cuda.is_available()
 torch.manual_seed(130);torch.set_num_threads(2);torch.cuda.reset_peak_memory_stats()
 tok=AutoTokenizer.from_pretrained(str(base),local_files_only=True,trust_remote_code=False)
 # V100 has no native BF16. Use explicit FP16, no quantization or remote custom code.
 lm=AutoModelForCausalLM.from_pretrained(str(base),local_files_only=True,trust_remote_code=False,torch_dtype=torch.float16,attn_implementation="eager").to("cuda").eval().requires_grad_(False)
 assert lm.config.model_type=="qwen3"
 assert all(p.dtype==torch.float16 and not p.requires_grad for p in lm.parameters())
 extra={}
 if adapter is not None:
  from internal_lora import install,restore
  from qwen_fit_m132 import recipe
  from safetensors.torch import load_file
  r,rs=recipe();fit=json.loads((adapter/"receipt.json").read_bytes())
  assert fit["recipeSha256"]==rs and fit["basePins"]==pins and fit["actualUpdates"]==r["updates"] and fit["baseUnchanged"] and fit["reloadMaxAbs"]==0
  assert digest((adapter/"adapter.safetensors").read_bytes())==fit["adapterSha256"]
  ps=install(lm,r["layer"],r["rank"]);restore(ps,load_file(str(adapter/"adapter.safetensors")));lm.eval()
  extra={"adapterSha256":fit["adapterSha256"],"fitReceiptSha256":digest((adapter/"receipt.json").read_bytes()),"recipeSha256":rs}
 eos=lm.generation_config.eos_token_id
 stopids=set(eos if isinstance(eos,list) else [eos]);stopids.add(tok.eos_token_id);stopids.discard(None)
 def generate(obj,ctx):
  text=prompt_for(obj,ctx["examples"] if ctx else [])
  chat=tok.apply_chat_template([{"role":"user","content":text}],tokenize=False,add_generation_prompt=True,enable_thinking=False)
  ids=tok.encode(chat,add_special_tokens=False)
  assert 0<len(ids)<=2048,"PROMPT_BUDGET"
  cap=64 if obj["stage"]=="PROPOSE" else 112
  result=[];parsed=None;tick=time.monotonic();stop="TOKEN_CAP"
  with torch.no_grad():
   res=lm(input_ids=torch.tensor([ids],device="cuda"),use_cache=True,logits_to_keep=1);cache=res.past_key_values
   for _ in range(cap):
    logits=res.logits[:,-1,:];assert torch.isfinite(logits).all()
    t=int(logits.argmax(-1).item())
    if t in stopids:stop="EOS";break
    result.append(t);s=tok.decode(result,skip_special_tokens=False,clean_up_tokenization_spaces=False)
    if s.rstrip().endswith("}"):
     parsed=strict_json(s)
     if parsed is not None:stop="JSON_OBJECT";break
    res=lm(input_ids=torch.tensor([[t]],device="cuda"),past_key_values=cache,use_cache=True,logits_to_keep=1);cache=res.past_key_values
  return {"input":obj,"contextAudit":ctx["audit"] if ctx else [],"promptSha256":digest(chat.encode()),"taskPromptSha256":digest(text.encode()),"promptTokens":len(ids),"generatedTokens":len(result),"text":tok.decode(result,skip_special_tokens=False,clean_up_tokenization_spaces=False),"parsed":parsed,"stop":stop,"seconds":time.monotonic()-tick}
 return generate,{"gpu":torch.cuda.get_device_name(0),"torch":torch.__version__,"transformers":transformers.__version__,"baseRepo":REPO,"baseRevision":REV,"basePins":pins,"parameters":sum(p.numel() for p in lm.parameters() if not p.requires_grad),"dtype":"float16","chatProtocol":"native apply_chat_template enable_thinking=False","attention":"eager","generation":"greedy; same 64/112 token caps; strict raw JSON; no repair","routeRunnerSha256":digest(pathlib.Path(__file__).read_bytes()),**extra}
