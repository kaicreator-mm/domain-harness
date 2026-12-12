"""Matched projection-only research. No reference file is loaded or delivered to model."""
import argparse,pathlib,json,hashlib,sys,time
a=argparse.ArgumentParser();a.add_argument('--data',type=pathlib.Path,required=True);a.add_argument('--base',type=pathlib.Path,required=True);a.add_argument('--out',type=pathlib.Path,required=True);a=a.parse_args()
p=a.data;a.out.mkdir(parents=True,exist_ok=True);sha=lambda b:hashlib.sha256(b).hexdigest()
policy=json.loads((p/'m144-policy.json').read_bytes())
def read(n):
 raw=(p/n).read_bytes();assert sha(raw)==policy['files'][n],n;return json.loads(raw)
inputs=read('m144-inputs.json');d0=read('m144-d0.json');assert len(inputs)==len(d0)==5
assert not (p/'m144-references.json').exists(),'reference must not be present in inference directory'
import torch,transformers
sys.path.insert(0,str(p.parent/'r52-dm2-compact'))
from qwen_route import verify,REPO,REV
pins=verify(a.base);torch.manual_seed(144);torch.set_num_threads(2);torch.cuda.reset_peak_memory_stats()
tok=transformers.AutoTokenizer.from_pretrained(str(a.base),local_files_only=True,trust_remote_code=False)
lm=transformers.AutoModelForCausalLM.from_pretrained(str(a.base),local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager').to('cuda').eval().requires_grad_(False)
assert lm.config.model_type=='qwen3'
def unique(pairs):
 d={}
 for k,v in pairs:
  if k in d:raise ValueError('duplicate key')
  d[k]=v
 return d
def parse(text):
 try:
  x=json.loads(text,object_pairs_hook=unique)
  assert type(x)==dict and set(x)=={'analysis','next','evidence'}
  assert all(type(x[k])==str and 0<len(x[k].strip())<=1200 for k in ['analysis','next'])
  v=x['evidence'];assert type(v)==list and 2<=len(v)<=3 and all(type(i)==str and i in ['B','A','O'] for i in v) and len(set(v))==len(v)
  return x
 except (ValueError,TypeError,AssertionError):return None
def save(name,items):
 raw=(json.dumps(items,ensure_ascii=False,indent=2)+'\n').encode();(a.out/name).write_bytes(raw);return sha(raw)
rows=list(d0)
for route,key in [('P0','raw'),('P1','typed')]:
 for x in inputs:
  # Exactly same task, native fact ledger, generic rules, format and generation budget. Only supporting evidence projection changes.
  prompt='Return only one JSON object with keys analysis, next, evidence. analysis: concise answer to stakeholder residual question, at most three sentences. next: one safe conditional action sentence. evidence: list of B,A,O states relied on (at least two). Do not re-render the fact ledger.\nTask: '+json.dumps(x['task'],ensure_ascii=False,separators=(',',':'))+'\nNative fact ledger: '+x['nativeFactLedger']+'\nCommon rules: '+json.dumps(policy['rules'],ensure_ascii=False,separators=(',',':'))+'\nSupporting evidence: '+json.dumps(x[key],ensure_ascii=False,separators=(',',':'))
  chat=tok.apply_chat_template([{'role':'user','content':prompt}],tokenize=False,add_generation_prompt=True,enable_thinking=False)
  ids=tok.encode(chat,add_special_tokens=False);assert 0<len(ids)<=4096,len(ids)
  t=torch.tensor([ids],device='cuda');mask=torch.ones_like(t);tick=time.monotonic()
  with torch.no_grad():res=lm.generate(t,attention_mask=mask,max_new_tokens=224,do_sample=False,use_cache=True,pad_token_id=tok.eos_token_id)
  generated=res[0,len(ids):].tolist();text=tok.decode(generated,skip_special_tokens=True,clean_up_tokenization_spaces=False);out=parse(text)
  row={'id':x['id'],'route':route,'nativeFactLedgerSha256':sha(x['nativeFactLedger'].encode()),'promptSha256':sha(chat.encode()),'supportSha256':sha(json.dumps(x[key],separators=(',',':'),ensure_ascii=False).encode()),'promptTokens':len(ids),'generatedTokens':len(generated),'text':text,'output':out,'schemaPass':out is not None,'seconds':time.monotonic()-tick}
  rows.append(row);print(json.dumps(row,ensure_ascii=False),flush=True);save('partial-rows.json',rows)
receipt={'schema':'dh-r53-m144-projection-execution/v1','policySha256':sha((p/'m144-policy.json').read_bytes()),'rowsSha256':save('actual-rows.json',rows),'cases':5,'actualModelCalls':10,'baseRepo':REPO,'baseRevision':REV,'basePins':pins,'gpu':torch.cuda.get_device_name(),'peakAllocatedBytes':torch.cuda.max_memory_allocated(),'torch':torch.__version__,'transformers':transformers.__version__,'attentionMask':'explicit all ones','heldout':'NOT_READ','referencePresent':False,'quality':'NOT_REVIEWED'}
save('receipt.json',receipt);print(json.dumps(receipt),flush=True)
