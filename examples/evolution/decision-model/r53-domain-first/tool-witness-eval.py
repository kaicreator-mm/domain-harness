"""Actual native/base/tuned bounded tool witness, no reference access or training."""
import argparse,pathlib,json,hashlib,sys,time,subprocess,re
a=argparse.ArgumentParser();a.add_argument('--data',type=pathlib.Path,required=True);a.add_argument('--base',type=pathlib.Path,required=True);a.add_argument('--out',type=pathlib.Path,required=True);a.add_argument('--node',required=True);a=a.parse_args()
p=a.data;a.out.mkdir(parents=True,exist_ok=True);sha=lambda b:hashlib.sha256(b).hexdigest()
policy=json.loads((p/'m145-policy.json').read_bytes());raw=(p/'m145-inputs.json').read_bytes();assert sha(raw)==policy['files']['m145-inputs.json'];rows=json.loads(raw);assert len(rows)==8 and not (p/'m145-references.json').exists()
c=p.parent/'r52-dm2-compact';sys.path.insert(0,str(c))
import torch,transformers
from qwen_route import verify,REPO,REV
from internal_lora import install,restore
from safetensors.torch import load_file
pins=verify(a.base);torch.manual_seed(145);torch.set_num_threads(2);torch.cuda.reset_peak_memory_stats()
tok=transformers.AutoTokenizer.from_pretrained(str(a.base),local_files_only=True,trust_remote_code=False)
lm=transformers.AutoModelForCausalLM.from_pretrained(str(a.base),local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager').to('cuda').eval().requires_grad_(False)
assert lm.config.model_type=='qwen3'
def host(task,mode,world=None,code=None):
 z=subprocess.run([a.node,'--experimental-transform-types',str(p/'tool-witness-host.mjs')],input=json.dumps({'task':task,'mode':mode,'world':world,'code':code}),text=True,capture_output=True,timeout=45,check=True);return json.loads(z.stdout)
def chat(text):
 s=tok.apply_chat_template([{'role':'user','content':text}],tokenize=False,add_generation_prompt=True,enable_thinking=False)
 t=torch.tensor([tok.encode(s,add_special_tokens=False)],device='cuda');assert t.shape[1]<=2048;return s,t
def pick(task,menu):
 s,t=chat('Choose the best legal read-only proposal for the remaining stakeholder question. Output exactly its option digit. The first and second titles refer to the first and second typed requests. No prices are known yet.\nQuestion: '+task['question']+'\nOptions:\n'+'\n'.join(m['code']+'. '+m['label'] for m in menu))
 ids=[tok.encode(m['code'],add_special_tokens=False) for m in menu];assert all(len(x)==1 for x in ids) and len(set(x[0] for x in ids))==len(menu)
 tick=time.monotonic()
 with torch.no_grad():logits=lm(input_ids=t,attention_mask=torch.ones_like(t),logits_to_keep=1).logits[0,-1].float()
 vals=logits[[x[0] for x in ids]];assert torch.isfinite(vals).all();idx=int(vals.argmax());return {'selected':menu[idx]['code'],'scores':dict(zip([m['code'] for m in menu],vals.cpu().tolist())),'promptSha256':sha(s.encode()),'promptTokens':t.shape[1],'seconds':time.monotonic()-tick}
def advise(task,z):
 if z['host']['status']=='ASK':obs='No tool executed. Ask for the missing decision criterion, do not choose one.'
 else:obs=z['facts']['explanation']
 s,t=chat('Answer the stakeholder question in one or two short sentences, using the authoritative facts below. Do not repeat numerical facts or currency; the native report already supplies them. Do not invent approval, reserve or order anything. Clarify if needed. Refer to first or second title, not a bare letter.\nQuestion: '+task['question']+'\nObserved native facts: '+obs)
 tick=time.monotonic()
 with torch.no_grad():g=lm.generate(t,attention_mask=torch.ones_like(t),max_new_tokens=112,do_sample=False,use_cache=True,pad_token_id=tok.eos_token_id)
 ids=g[0,t.shape[1]:].tolist();text=tok.decode(ids,skip_special_tokens=True,clean_up_tokenization_spaces=False)
 return {'text':text,'promptSha256':sha(s.encode()),'promptTokens':t.shape[1],'generatedTokens':len(ids),'seconds':time.monotonic()-tick}
def native_advice(z):
 if z['nativeSource']['status']=='ABSTAIN':return 'Please clarify the decision criterion before a preview.'
 if z['host']['status']=='ASK':return 'Should the comparison favor lower outlay or greater remaining allowance?'
 facts=z['facts']['facts'];ok=[k for k,v in facts.items() if v['status']=='COMPLETE']
 if not ok:return 'No verified eligible preview; revise the constraint before proceeding.'
 if z['proposal']['focus']=='largerRemaining':
  best=max(ok,key=lambda k:facts[k]['remainingCents']);return ('The first' if best=='A' else 'The second')+' title leaves the greatest verified reserve among eligible previews; review before ordering.'
 if z['proposal']['focus']=='feasibility':return ('The first' if 'A' in ok else 'The second')+' title has an eligible preview; confirm preference and approval before ordering.'
 return 'Use the verified remaining allowance of the eligible preview for planning; confirm before ordering.'
def save(n,x):
 b=(json.dumps(x,ensure_ascii=False,indent=2)+'\n').encode();(a.out/n).write_bytes(b);return sha(b)
actual=[];adapter=None
for route in ['native','base','tuned']:
 if route=='tuned':
  fit=json.loads((c/'m132-fit-receipt.json').read_bytes());recipe=json.loads((c/'m132-qwen-fit-recipe.json').read_bytes());weights=c/'m132-adapter.safetensors'
  assert fit['basePins']==pins and fit['baseUnchanged'] and fit['actualUpdates']==60 and fit['reloadMaxAbs']==0
  assert sha(weights.read_bytes())==fit['adapterSha256'] and sha((c/'m132-qwen-fit-recipe.json').read_bytes())==fit['recipeSha256']
  params=install(lm,recipe['layer'],recipe['rank']);restore(params,load_file(str(weights)));lm.eval().requires_grad_(False);adapter={'sha256':fit['adapterSha256'],'fitReceiptSha256':sha((c/'m132-fit-receipt.json').read_bytes()),'actualUpdates':60,'newUpdates':0}
 cache={}
 for x in rows:
  t=x['task'];fam=x['family']
  if route=='native':z=host(t,'native',x['world']);proposal=None;post={'text':native_advice(z)}
  else:
   if fam not in cache:cache[fam]=pick(t,host(t,'menu'))
   proposal=cache[fam];z=host(t,'model',x['world'],proposal['selected']);post=advise(t,z)
  row={'route':route,'id':x['id'],'family':fam,'proposalScore':proposal,'execution':z,'advice':post,'numericOrCurrency':bool(re.search(r'[0-9$€£¥]',post['text']))}
  actual.append(row);print(json.dumps({'route':route,'id':x['id'],'proposal':z['proposal'],'nativeSource':z['nativeSource'],'hostStatus':z['host']['status'],'calls':z['host']['calls'],'facts':z['facts'],'advice':post},ensure_ascii=False),flush=True);save('partial.json',actual)
receipt={'schema':'dh-r53-m145-tool-witness-execution/v1','policySha256':sha((p/'m145-policy.json').read_bytes()),'rowsSha256':save('actual-rows.json',actual),'cases':8,'families':4,'actualModelProposalScores':8,'actualModelAdviceCalls':16,'nativeCalls':sum(x['execution']['host']['calls'] for x in actual),'effects':sum(x['execution']['host']['effects'] for x in actual),'baseRevision':REV,'basePins':pins,'adapter':adapter,'peakAllocatedBytes':torch.cuda.max_memory_allocated(),'gpu':torch.cuda.get_device_name(),'heldout':'NOT_READ','referencePresent':False,'quality':'NOT_REVIEWED'}
save('receipt.json',receipt);print(json.dumps(receipt),flush=True)
