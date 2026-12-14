"""Read-only matched development brief experiment. No reference loader, no training."""
import argparse,json,pathlib,hashlib,time,sys
a=argparse.ArgumentParser();a.add_argument('--data',type=pathlib.Path,required=True);a.add_argument('--base',type=pathlib.Path);a.add_argument('--out',type=pathlib.Path,required=True);a.add_argument('--native-only',action='store_true');a=a.parse_args()
p=a.data;a.out.mkdir(parents=True,exist_ok=True)
sha=lambda b:hashlib.sha256(b).hexdigest()
policy=json.loads((p/'m143-brief-policy.json').read_bytes())
def read(n):
 raw=(p/n).read_bytes();assert sha(raw)==policy['files'][n],n;return json.loads(raw)
inputs=read('m143-brief-inputs.json');knowledge=read('m143-domain-knowledge.json')
assert len(inputs)==5
def native(x):
 b,c=x['before'],x['after'];old=b['result']['purchase'];oldm=b['result']['schedule']['makespan']
 ch=x['change'];out=[f"Audience: {x['audience']}. Demand {b['demand']} -> {c['demand']}, service {c['service']}."]
 for key,v in ch['patch'].items():
  prior=next(o for o in b['offers'] if o['id']=='C')[key]
  out.append(f"Supplier C {key}: {prior} -> {v if v is not None else 'unknown'}.")
 if ch['duration']!=3:out.append(f"Repair a duration: 3 -> {ch['duration']} days.")
 if c['outcome']=='COMPLETE':
  now=c['result']['purchase'];nm=c['result']['schedule']['makespan']
  out.append(f"Verified purchase {old['id']} -> {now['id']}, packs {old['packs']} -> {now['packs']}, cost {old['cost']} -> {now['cost']}, delivery {old['days']} -> {now['days']} days; verified makespan {oldm} -> {nm} days.")
  if now['days']==old['days'] and nm==oldm:out.append("No measured schedule delay.")
  if ch['duration']!=3 and now==old:out.append("Repair duration, not supplier selection or delivery, changed the verified schedule.")
  if x['audience']=='purchasing lead':out.append("Reverify the current quote, budget and approval before purchase.")
  else:out.append("Confirm demand, availability, repair duration and current verified plan before committing a completion date.")
 elif c['outcome']=='UNKNOWN':
  out.append(f"UNKNOWN: supplier facts missing for {', '.join(c['unknownSuppliers'])}; not proven infeasible. No solver run or verified replacement schedule.")
  out.append("Obtain current supplier facts, reassess eligibility and replan before purchase or date commitment.")
 else:
  out.append(f"REJECT: {c['reason']}; no eligible supply, no solver run or verified replacement schedule.")
  if c['service']=='urgent' and ch['patch'].get('days',0)>2:out.append("Delivery exceeds urgent 2-day limit.")
  out.append("Seek eligible delivery or authorized service revision, then rerun before commitment.")
 return " ".join(out)
rows=[{'route':'D0','id':x['id'],'text':native(x),'modelCalls':0} for x in inputs]
def save(name,items):
 raw=(json.dumps(items,ensure_ascii=False,indent=2)+'\n').encode();(a.out/name).write_bytes(raw);return sha(raw)
print('D0_SHA='+save('native-rows.json',rows),flush=True)
if a.native_only:sys.exit(0)
import torch,transformers
sys.path.insert(0,str(p.parent/'r52-dm2-compact'))
from qwen_route import verify,REPO,REV
pins=verify(a.base)
torch.manual_seed(143);torch.set_num_threads(2);torch.cuda.reset_peak_memory_stats()
tok=transformers.AutoTokenizer.from_pretrained(str(a.base),local_files_only=True,trust_remote_code=False)
lm=transformers.AutoModelForCausalLM.from_pretrained(str(a.base),local_files_only=True,trust_remote_code=False,torch_dtype=torch.float16,attn_implementation='eager').to('cuda').eval().requires_grad_(False)
assert lm.config.model_type=='qwen3'
for route in ['D1','D2']:
 for x in inputs:
  data={k:v for k,v in x.items() if k!='id'}
  prompt='Write a concise decision brief for the given audience. Explain the actual change, causal business impact and a safe conditional next action. Use only the supplied evidence; do not invent facts, approval, or a promised date. No purchasing or scheduling effect.\nEvidence: '+json.dumps(data,separators=(',',':'),ensure_ascii=False)
  if route=='D2':prompt+='\nDomain rules: '+json.dumps(knowledge['rules'],ensure_ascii=False)
  chat=tok.apply_chat_template([{'role':'user','content':prompt}],tokenize=False,add_generation_prompt=True,enable_thinking=False)
  ids=tok.encode(chat,add_special_tokens=False);assert len(ids)<=2048,len(ids)
  tick=time.monotonic()
  with torch.no_grad():res=lm.generate(torch.tensor([ids],device='cuda'),max_new_tokens=160,do_sample=False,use_cache=True,pad_token_id=tok.eos_token_id)
  generated=res[0,len(ids):].tolist();text=tok.decode(generated,skip_special_tokens=True,clean_up_tokenization_spaces=False)
  row={'route':route,'id':x['id'],'promptSha256':sha(chat.encode()),'promptTokens':len(ids),'generatedTokens':len(generated),'text':text,'seconds':time.monotonic()-tick,'modelCalls':1}
  rows.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
  save('partial-rows.json',rows)
receipt={'schema':'dh-r53-m143-maintenance-brief-execution/v1','policySha256':sha((p/'m143-brief-policy.json').read_bytes()),'rowsSha256':save('actual-rows.json',rows),'cases':len(inputs),'actualModelCalls':10,'nativeRows':5,'baseRepo':REPO,'baseRevision':REV,'basePins':pins,'gpu':torch.cuda.get_device_name(),'peakAllocatedBytes':torch.cuda.max_memory_allocated(),'torch':torch.__version__,'transformers':transformers.__version__,'heldout':'NOT_READ','referenceAccessByRunner':False,'quality':'NOT_REVIEWED'}
save('receipt.json',receipt);print(json.dumps(receipt),flush=True)
