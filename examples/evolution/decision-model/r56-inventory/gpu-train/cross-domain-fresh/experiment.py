"""Serial depth/pooling validation and matched Education adapter."""
import pathlib,sys,json,time,contextlib,fcntl,subprocess,math
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
from panel import rows
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import save_file
def main():
    torch.manual_seed(56028);torch.set_num_threads(2);t=time.monotonic()
    out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    fit,cal,dev=[rows(s) for s in ('fit','cal','dev')]
    need((len(fit),len(cal),len(dev))==(280,28,168),'COUNT')
    ss=[{r['text'].casefold() for r in rr} for rr in (fit,cal,dev)]
    gg=[{r['group'] for r in rr} for rr in (fit,cal,dev)]
    need(all(len(s)==len(r) for s,r in zip(ss,(fit,cal,dev))) and not(ss[0]&ss[1] or ss[0]&ss[2] or ss[1]&ss[2]),'SPLIT')
    need(not(gg[0]&gg[1] or gg[0]&gg[2] or gg[1]&gg[2]),'FAMILIES')
    for n,rr in [('fit',fit),('cal',cal),('dev',dev)]: (out/(n+'.json')).write_text(json.dumps(rr,ensure_ascii=False,indent=2))
    with contextlib.ExitStack() as es:
        for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
            f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100,'GPU_BUSY')
        need(torch.cuda.get_device_capability(0)==(7,0),'SM70')
        model=base/'r56-cpm2-fp16-42433e90';verify_model(model,model.with_suffix('.manifest.json'),'3a66f0da302fb61c4b5d186c06fd474065e683ffd5adf79371dbb2b777021844')
        need(sha(P(sys.prefix)/'requirements.lock')=='337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2','ENV')
        tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
        m=AutoModelForCausalLM.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager')
        need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH');layers=list(m.model.layers);m.requires_grad_(False);m.to('cuda').eval()
        pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
        def depth(n):m.model.layers=torch.nn.ModuleList(layers[:n]);m.config.num_hidden_layers=n
        prompts=['Classify the requested tutoring assistance, not its answer.','Classify the requested workshop planning information, not its answer.']
        def pack(rr,specific):
            items=[]
            for r in rr:
                prompt=prompts[r['domain']] if specific else 'Classify the requested information or assistance; do not answer it.'
                msg=[{'role':'system','content':prompt},{'role':'user','content':r['text']}]
                rendered=tok.apply_chat_template(msg,tokenize=False,add_generation_prompt=True,enable_thinking=False)
                ids=tok.apply_chat_template(msg,tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
                e=tok(rendered,add_special_tokens=False,return_offsets_mapping=True);need(e['input_ids']==ids and len(ids)<=256,'TOKEN')
                a=rendered.find(r['text']);need(a>=0 and rendered.count(r['text'])==1,'SPAN')
                ix=[i for i,(s,z) in enumerate(e['offset_mapping']) if s<z and s<a+len(r['text']) and z>a];need(bool(ix),'SPAN');items.append((ids,ix))
            lens=torch.tensor([len(q) for q,_ in items],device='cuda');w=int(lens.max())
            q=torch.tensor([v+[pad]*(w-len(v)) for v,_ in items],device='cuda');mask=(torch.arange(w,device='cuda')[None,:]<lens[:,None]).long()
            span=torch.zeros((len(items),w),device='cuda')
            for j,(_,ix) in enumerate(items):span[j,ix]=1./len(ix)
            return q,mask,lens,span
        def enc(p,concat):
            q,mask,lens,span=p;z=m.model(input_ids=q,attention_mask=mask,use_cache=False).last_hidden_state.float()
            a=torch.nn.functional.normalize(z[torch.arange(len(q),device='cuda'),lens-1],dim=1)
            if not concat:return a
            b=torch.nn.functional.normalize((z*span[:,:,None]).sum(1),dim=1);return torch.cat((a,b),1)/math.sqrt(2)
        def features(rr,specific,concat):
            with torch.no_grad():return torch.cat([enc(pack(rr[i:i+24],specific),concat) for i in range(0,len(rr),24)])
        def labels(rr):return torch.tensor([r['label']+7*r['domain'] for r in rr],device='cuda')
        y=labels(fit);dom=y//7;targets=torch.nn.functional.one_hot(y,14).float()
        def masked(z,d):return z.masked_fill(torch.arange(14,device='cuda')[None,:]//7!=d[:,None],-1e4)
        def score(z,rr):
            yy=labels(rr);d=yy//7;pr=masked(z,d).argmax(1);hit=pr==yy
            return {'rows':len(rr),'exact':int(hit.sum()),'education':int((hit&(d==0)).sum()),'workshop':int((hit&(d==1)).sum())},pr.cpu().tolist()
        def ridge(x):
            mu=x.mean(0);ym=targets.mean(0);a=x-mu
            w=a.T@torch.linalg.solve(a@a.T+.01*torch.eye(len(a),device='cuda'),targets-ym)
            return {'weight':w.T.cpu().contiguous(),'bias':(ym-mu@w).cpu().contiguous()}
        def lin(x,state):return torch.nn.functional.linear(x,state['weight'].cuda(),state['bias'].cuda())
        def step(opt,loss,ps):
            need(bool(torch.isfinite(loss)),'LOSS');(loss*64).backward()
            with torch.no_grad():
                gs=[v.grad for v in ps];need(all(g is not None and g.dtype==torch.float32 for g in gs),'GRAD')
                for g in gs:g.div_(64)
                norm=float(torch.linalg.vector_norm(torch.stack([torch.linalg.vector_norm(g,dtype=torch.float64) for g in gs])));need(math.isfinite(norm),'FINITE')
                for g in gs:g.mul_(min(1.,1./(norm+1e-6)))
            opt.step()
        torch.cuda.reset_peak_memory_stats();states={};cs={};ds={};pred={};updates={};fits=0
        # Batch A: four matched ridge arms; all diagnostic scoring deferred.
        for d in (18,34):
            depth(d)
            for mode in ('generic-last','specific-concat'):
                sp=mode=='specific-concat';key=f'{d}-{mode}'
                x=features(fit,sp,sp);state=ridge(x);fits+=1;states[key]=state
                save_file(state,str(out/(key+'.safetensors')))
                cs[key]=score(lin(features(cal,sp,sp),state),cal)[0]
        # Batch B: fixed shallow representation, matched continuing head vs LoRA.
        depth(18);state=states['18-specific-concat'];h=torch.nn.Linear(m.config.hidden_size*2,14,device='cuda');h.load_state_dict(state)
        ex=features(fit,True,True);ixs=torch.where(dom==0)[0].cpu()
        gen=torch.Generator().manual_seed(56029);batches=[ixs[ix] for _ in range(3) for ix in torch.randperm(len(ixs),generator=gen).split(20)]
        opt=torch.optim.AdamW(h.parameters(),lr=.002,weight_decay=.01)
        for ix in batches:
            opt.zero_grad(set_to_none=True);step(opt,torch.nn.functional.cross_entropy(h(ex[ix])[:,:7],y[ix]),list(h.parameters()))
        control={k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()};updates['head']=len(batches)
        h.load_state_dict(state);params={}
        for i in range(14,18):
            for name,b in list(m.model.layers[i].named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);w=make_lora(torch)(b,8);setattr(m.model.layers[i].get_submodule(par),key,w)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(w,n)
        need(len(params)==24,'LAYOUT')
        opt=torch.optim.AdamW([{'params':list(params.values()),'lr':5e-5},{'params':list(h.parameters()),'lr':.002}],weight_decay=.01)
        for ix in batches:
            opt.zero_grad(set_to_none=True);step(opt,torch.nn.functional.cross_entropy(h(enc(pack([fit[i] for i in ix.tolist()],True),True))[:,:7],y[ix]),list(params.values())+list(h.parameters()))
            need(time.monotonic()-t<270 and torch.cuda.max_memory_reserved()/(1<<20)<14336,'BUDGET')
        ada={k:v.detach().cpu().contiguous() for k,v in params.items()};need(any(bool(v.abs().any()) for k,v in ada.items() if k.endswith('.b')),'UPDATE')
        ah={k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()}
        for w in (control,ah):
            for k in ('weight','bias'):w[k][7:]=state[k][7:]
        updates['lora']=len(batches);save_file(control,str(out/'education-control.safetensors'));save_file(dict(ada,**{'head.'+k:v for k,v in ah.items()}),str(out/'education-lora.safetensors'))
        with torch.no_grad():
            h.load_state_dict(ah);cs['education-lora']=score(h(features(cal,True,True)),cal)[0]
            for k,v in params.items():
                if k.endswith('.b'):v.zero_()
            h.load_state_dict(control);cs['education-control']=score(h(features(cal,True,True)),cal)[0]
        # Batch C: frozen and adapted diagnostic only after all parameter updates.
        for d in (18,34):
            depth(d)
            for mode in ('generic-last','specific-concat'):
                sp=mode=='specific-concat';key=f'{d}-{mode}'
                ds[key],pred[key]=score(lin(features(dev,sp,sp),states[key]),dev)
        depth(18)
        with torch.no_grad():
            h.load_state_dict(control);ds['education-control'],pred['education-control']=score(h(features(dev,True,True)),dev)
            for k,v in params.items():v.copy_(ada[k])
            h.load_state_dict(ah);ds['education-lora'],pred['education-lora']=score(h(features(dev,True,True)),dev)
        gold=[r['label']+7*r['domain'] for r in dev];a=pred['education-control'];b=pred['education-lora']
        pair={str(d):{'gain':sum(x!=g and z==g and g//7==d for x,z,g in zip(a,b,gold)),'loss':sum(x==g and z!=g and g//7==d for x,z,g in zip(a,b,gold))} for d in (0,1)}
        (out/'predictions.json').write_text(json.dumps(pred))
        summary={'scope':'AUTHOR_SYNTHETIC_NEW_FAMILIES_POOLING_ADAPTATION','fitRows':len(fit),'calRows':len(cal),'devRows':len(dev),'families':[len(g) for g in gg],'ridgeFits':fits,'updates':updates,'adapterTensors':len(params),'cal':cs,'dev':ds,'pairedLora':pair,'workshopBackboneTrainingRows':0,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-t}
        (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
