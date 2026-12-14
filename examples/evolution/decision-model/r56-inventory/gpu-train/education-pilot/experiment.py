"""One admitted workshop author-synthetic research fit, no real scheduling."""
import pathlib,sys,json,contextlib,fcntl,subprocess,time,math,itertools,os
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,save,verify_model,make_lora
sys.path.insert(0,str(root.parent/'reusable-prefix'))
from prefix_cache import FrozenPrefix
from metrics import FIELDS,score
from baseline import predict,lexical
SYSTEM='Classify only the requested tutoring assistance: concept explanation, worked example, practice question, answer feedback, learning plan, knowledge check. Select all requested categories and exclude expressly rejected categories. Ask if no assistance category is specified. Do not solve a problem or assess a real student.'
STATES=[(1,0,0,0,0,0,0)]+[(0,)+b for b in itertools.product((0,1),repeat=6) if any(b)]
def main():
 import torch
 from transformers import AutoModelForCausalLM,AutoTokenizer
 from safetensors.torch import save_file,load_file
 torch.set_num_threads(2);torch.manual_seed(56)
 out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110';tall=time.monotonic()
 pins=json.loads((root/'data-pins.json').read_bytes())
 tr=root/'train.jsonl';de=root/'dev.jsonl';need(sha(tr)==pins['train'],'TRAIN_PIN')
 rows=[json.loads(l) for l in tr.read_text().splitlines()];need(len(rows)==1024 and len({r['group'] for r in rows})==512,'TRAIN')
 need(all(rows[i]['group']==rows[i+1]['group'] and {rows[i]['lang'],rows[i+1]['lang']}=={'en','zh'} and rows[i]['target']==rows[i+1]['target'] for i in range(0,1024,2)),'PAIR')
 need(len({r['group'] for r in rows[:768]}&{r['group'] for r in rows[768:]})==0,'GATE_SPLIT')
 st=torch.tensor(STATES,dtype=torch.float32)
 def labels(rr):
    return torch.tensor([[int(r['target']['ask'])]+[int(k in r['target']['focus']) for k in FIELDS] for r in rr],dtype=torch.float32)*2-1
 def score_logits(rr,raw):
    need(raw.shape==(len(rr),7) and bool(torch.isfinite(raw).all()),'LOGITS')
    q=st[(raw.float()@st.T).argmax(1)].tolist()
    return score(rr,{r['id']:{'ask':bool(v[0]),'focus':[k for k,z in zip(FIELDS,v[1:]) if z]} for r,v in zip(rr,q)})
 def compact(m):return {'exact':m['counts']['exact'],'rows':m['counts']['rows'],'multi':m['slices'].get('multi'),'falseAsk':m['counts']['false_ask'],'missing':m['counts']['fn'],'extra':m['counts']['fp'],'F1':m['focus_micro_f1']}
 def ridge(x,y):
    x=x.double();y=y.double();xm=x.mean(0);ym=y.mean(0);c=x-xm;g=c@c.T;lam=.1*float(c.square().sum(1).mean());need(lam>0,'RIDGE');g.diagonal().add_(lam);w=c.T@torch.linalg.solve(g,y-ym)
    need(bool(torch.isfinite(w).all()),'RIDGE_FINITE');return {'weight':w.T.float().contiguous(),'bias':(ym-xm@w).float().contiguous()}
 def apply(x,h):return torch.nn.functional.linear(x,h['weight'],h['bias'])
 model=base/'r56-cpm2-fp16-42433e90';verify_model(model,model.with_suffix('.manifest.json'),'3a66f0da302fb61c4b5d186c06fd474065e683ffd5adf79371dbb2b777021844')
 need(sha(P(sys.prefix)/'requirements.lock')=='337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2','ENV')
 tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
 pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id;need(isinstance(pad,int),'PAD')
 def encode(rr):
    result=[]
    for r in rr:
      msgs=[{'role':'system','content':SYSTEM},{'role':'user','content':r['question']}]
      rendered=tok.apply_chat_template(msgs,tokenize=False,add_generation_prompt=True,enable_thinking=False)
      ids=tok.apply_chat_template(msgs,tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
      enc=tok(rendered,add_special_tokens=False,return_offsets_mapping=True);need(enc['input_ids']==ids and len(ids)<=512,'TOKEN')
      q=r['question'];a=rendered.find(q);need(a>=0 and rendered.count(q)==1,'QUESTION')
      ix=[i for i,(s,e) in enumerate(enc['offset_mapping']) if s<e and s<a+len(q) and e>a];need(bool(ix),'SPAN');result.append((ids,ix))
    return result
 def packs(rr):
    d=encode(rr);result=[]
    for i in range(0,len(d),32):
      a=d[i:i+32];lengths=[len(ids) for ids,ix in a];width=max(lengths)
      ids=torch.tensor([x+[pad]*(width-len(x)) for x,ix in a],dtype=torch.long,device='cuda');lens=torch.tensor(lengths,device='cuda');mask=(torch.arange(width,device='cuda')[None,:]<lens[:,None]).long();pos=torch.arange(width,device='cuda')[None,:].expand_as(ids).contiguous()
      span=torch.zeros((len(a),width),dtype=torch.float32)
      for j,(x,ix) in enumerate(a):span[j,ix]=1./len(ix)
      result.append((ids,mask,pos,lens-1,span.cuda()))
    return result
 def pool(z,p):
    z=z.float();return torch.cat((z[torch.arange(z.shape[0],device='cuda'),p[3]],(z*p[4][:,:,None]).sum(1)),1)/math.sqrt(2)
 def finite(z):need(bool(torch.isfinite(z).all()),'NONFINITE');return z
 with contextlib.ExitStack() as es:
    for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
      f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
    need(int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100,'GPU_BUSY')
    need(torch.cuda.is_available() and torch.cuda.get_device_capability(0)==(7,0),'SM70')
    m=AutoModelForCausalLM.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager')
    need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH');m.model.layers=torch.nn.ModuleList(list(m.model.layers)[:34]);m.config.num_hidden_layers=34;m.requires_grad_(False);m.to('cuda');m.eval()
    params={}
    for i in range(30,34):
      layer=m.model.layers[i]
      for name,b in list(layer.named_modules()):
        if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
        par,key=name.rsplit('.',1);w=make_lora(torch)(b,8);setattr(layer.get_submodule(par),key,w)
        for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(w,n)
    need(len(params)==24,'LORA_LAYOUT')
    train=packs(rows);cache=FrozenPrefix(m.model,30,2*1024**3);es.callback(cache.close)
    torch.cuda.reset_peak_memory_stats()
    t=time.monotonic();xs=[]
    for j,p in enumerate(train):
      with torch.autocast('cuda',dtype=torch.float16):z=cache.capture(j,*p[:3])
      xs.append(finite(pool(z,p)).detach().cpu())
    cache.seal();x=torch.cat(xs);y=labels(rows);need(x.shape==(1024,4096),'FEATURES')
    g=score_logits(rows[768:],apply(x[768:],ridge(x[:768],y[:768])))
    d=score(rows[768:],{r['id']:predict(r['question']) for r in rows[768:]})
    lx=lexical(rows);lg=score_logits(rows[768:],apply(lx[768:],ridge(lx[:768],y[:768])))
    lexical_head=ridge(lx,y);save_file(lexical_head,str(out/'lexical-head.safetensors'))
    gate={'scope':'FIT_SIDE_EXPRESSION_FAMILY_GATE','deterministic':compact(d),'frozenRidge':compact(g),'lexicalRidge':compact(lg),'cacheBytes':cache.bytes,'captureSeconds':time.monotonic()-t,'decisionRule':'max(D0,lexical ridge) exact<244/256 AND frozen ridge exact<251/256'}
    dofit=max(d['counts']['exact'],lg['counts']['exact'])<244 and g['counts']['exact']<251
    gate['conditionalFit']=dofit;save(out/'gate.json',gate);print(json.dumps(gate),flush=True)
    initial=ridge(x,y);save_file(initial,str(out/'frozen-head.safetensors'))
    h=torch.nn.Linear(4096,7,device='cuda',dtype=torch.float32);h.load_state_dict(initial)
    result={'updates':0,'epochs':0,'conditionalFit':dofit,'seconds':0}
    if dofit:
      params.update({'head.weight':h.weight,'head.bias':h.bias});opt=torch.optim.AdamW([{'params':[v for k,v in params.items() if not k.startswith('head.')],'lr':5e-5},{'params':list(h.parameters()),'lr':2e-4}],weight_decay=.01)
      t=time.monotonic()
      for epoch in range(3):
        for i in range(0,len(train),2):
          opt.zero_grad(set_to_none=True)
          for j in (i,i+1):
            p=train[j]
            with torch.autocast('cuda',dtype=torch.float16):z=cache.forward(j,*p[:3])
            loss=torch.nn.functional.mse_loss(h(pool(z,p)),y[j*32:(j+1)*32].cuda());need(bool(torch.isfinite(loss)),'LOSS')
            (loss*64.).backward()
          with torch.no_grad():
            grads=[v.grad for v in params.values()];need(all(g is not None and g.dtype==torch.float32 for g in grads),'GRAD')
            for grad in grads:grad.div_(128.)
            norm=float(torch.linalg.vector_norm(torch.stack([torch.linalg.vector_norm(grad,dtype=torch.float64) for grad in grads])));need(math.isfinite(norm),'NORM')
            for grad in grads:grad.mul_(min(1.,1./(norm+1e-6)))
          opt.step();torch.cuda.synchronize();result['updates']+=1
          need(torch.cuda.max_memory_reserved()/(1<<20)<14336 and time.monotonic()-tall<540,'BUDGET')
        result['epochs']+=1;print('FIT_EPOCH',epoch+1,'updates',result['updates'],flush=True)
      result['seconds']=time.monotonic()-t
      tensors={k:finite(v.detach()).cpu().contiguous() for k,v in params.items()}
      need(any(bool(v.abs().any()) for k,v in tensors.items() if k.endswith('.b')),'ACTUAL_UPDATE')
      fp=out/'adapter.safetensors';save_file(tensors,str(fp));result['adapterSHA256']=sha(fp)
      # Reload exact saved tensors into the existing native backbone, no re-fit on dev.
      z=load_file(str(fp));need(set(z)==set(params),'RELOAD')
      with torch.no_grad():
        for k,v in params.items():need(z[k].shape==v.shape and z[k].dtype==v.dtype,'RELOAD_LAYOUT');v.copy_(z[k])
      result['reload']='EXACT_IN_PROCESS'
      with torch.no_grad():
        adapted=[]
        for j,p in enumerate(train):
          with torch.autocast('cuda',dtype=torch.float16):z=cache.forward(j,*p[:3])
          adapted.append(finite(pool(z,p)).cpu())
      refit=ridge(torch.cat(adapted),y);save_file(refit,str(out/'refit-head.safetensors'))
    save(out/'fit.json',result);print(json.dumps(result),flush=True)
    cache.close()
    # Dev first read after all head/adapter fits and weights saved.
    need(sha(de)==pins['dev'],'DEV_PIN');dev=[json.loads(l) for l in de.read_text().splitlines()];need(len(dev)==256 and len({r['group'] for r in dev})==128 and not {r['group'] for r in dev}&{r['group'] for r in rows},'DEV')
    pdev=packs(dev)
    def features():
      result=[]
      with torch.no_grad():
        for p in pdev:
          with torch.autocast('cuda',dtype=torch.float16):z=m.model(input_ids=p[0],attention_mask=p[1],position_ids=p[2],use_cache=False).last_hidden_state
          result.append(finite(pool(z,p)).cpu())
      return torch.cat(result)
    metrics={'deterministic':score(dev,{r['id']:predict(r['question']) for r in dev}),'lexicalRidge':score_logits(dev,apply(lexical(dev),lexical_head))}
    if dofit:
      v=features();metrics['adaptedJoint']=score_logits(dev,apply(v,{'weight':tensors['head.weight'],'bias':tensors['head.bias']}));metrics['adaptedRefit']=score_logits(dev,apply(v,refit))
      with torch.no_grad():
        for k,v in params.items():
          if k.endswith('.b'):v.zero_()
    metrics['frozenRidge']=score_logits(dev,apply(features(),initial))
    for k,v in metrics.items():save(out/(k+'.json'),v)
    summary={'scope':'AUTHOR_SYNTHETIC_DIAGNOSTIC_NOT_INDEPENDENT','train':1024,'dev':256,'dataPins':pins,'gate':gate,'fit':result,'metrics':{k:compact(v) for k,v in metrics.items()},'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-tall}
    save(out/'summary.json',summary);print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
