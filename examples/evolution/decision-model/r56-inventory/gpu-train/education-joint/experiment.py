import pathlib,sys,json,contextlib,fcntl,time,subprocess,math
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
from panel import *
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import save_file,load_file
def main():
    torch.manual_seed(56017);torch.set_num_threads(2);t=time.monotonic();out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    fit=fitrows();cal=cases(CAL,'cal',8,56017);dev=cases(DEV,'dev',16,56018)
    need(len(fit)==84 and len(cal)==96 and len(dev)==192,'COUNT')
    fs={r['text'].rstrip('.。?？') for r in fit};cs={s for r in cal for s in segments(r['text'])};ds={s for r in dev for s in segments(r['text'])}
    need(not (fs&cs or fs&ds or cs&ds),'SPAN_OVERLAP')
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
        need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH');m.model.layers=torch.nn.ModuleList(list(m.model.layers)[:34]);m.config.num_hidden_layers=34;m.requires_grad_(False);m.to('cuda').eval()
        pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
        def pack(ss,system):
            ids=[tok.apply_chat_template([{'role':'system','content':system},{'role':'user','content':s}],tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False) for s in ss]
            lens=torch.tensor([len(q) for q in ids],device='cuda');w=int(lens.max());need(w<=256,'TOKEN')
            q=torch.tensor([v+[pad]*(w-len(v)) for v in ids],device='cuda');mask=(torch.arange(w,device='cuda')[None,:]<lens[:,None]).long();return q,mask,lens
        def enc(p):
            q,mask,lens=p
            z=m.model(input_ids=q,attention_mask=mask,use_cache=False).last_hidden_state.float()
            return torch.nn.functional.normalize(z[torch.arange(len(q),device='cuda'),lens-1],dim=1)
        system='Classify the utterance role and its requested tutoring assistance. Do not answer the utterance.'
        def features(ss,sysmsg=system):
            with torch.no_grad():return torch.cat([enc(pack(ss[i:i+24],sysmsg)) for i in range(0,len(ss),24)])
        ss=[r['text'].rstrip('.。?？') for r in fit];y=torch.tensor([r['role'] for r in fit],device='cuda');k=torch.tensor([r['intent'] for r in fit],device='cuda')
        torch.cuda.reset_peak_memory_stats();x=features(ss);d=x.shape[-1]
        # The factorized model has role(3) + content(7) heads; all roles
        # supervise content so an excluded intent still has a known meaning.
        def lossfn(h,z,ix):
            v=h(z);return torch.nn.functional.cross_entropy(v[:,:3],y[ix])+torch.nn.functional.cross_entropy(v[:,3:],k[ix])
        h=torch.nn.Linear(d,10,device='cuda');init={k:v.detach().clone() for k,v in h.state_dict().items()}
        gen=torch.Generator().manual_seed(56017);batches=[ix for _ in range(5) for ix in torch.randperm(len(fit),generator=gen).split(12)]
        def step(opt,loss,pars):
            need(bool(torch.isfinite(loss)),'LOSS');(loss*64).backward()
            with torch.no_grad():
                gg=[v.grad for v in pars];need(all(g is not None and g.dtype==torch.float32 for g in gg),'GRAD')
                for g in gg:g.div_(64)
                norm=float(torch.linalg.vector_norm(torch.stack([torch.linalg.vector_norm(g,dtype=torch.float64) for g in gg])));need(math.isfinite(norm),'FINITE_GRAD')
                for g in gg:g.mul_(min(1.,1./(norm+1e-6)))
            opt.step()
        opt=torch.optim.AdamW(h.parameters(),lr=.01,weight_decay=.01)
        for ix in batches:
            opt.zero_grad(set_to_none=True);step(opt,lossfn(h,x[ix],ix),list(h.parameters()))
        head={k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()};save_file(head,str(out/'head.safetensors'))
        h.load_state_dict(init);params={}
        for i in range(30,34):
            for name,b in list(m.model.layers[i].named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);w=make_lora(torch)(b,8);setattr(m.model.layers[i].get_submodule(par),key,w)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(w,n)
        need(len(params)==24,'LORA_LAYOUT')
        opt=torch.optim.AdamW([{'params':list(params.values()),'lr':5e-5},{'params':list(h.parameters()),'lr':.01}],weight_decay=.01)
        updates=0
        for ix in batches:
            opt.zero_grad(set_to_none=True);step(opt,lossfn(h,enc(pack([ss[i] for i in ix.tolist()],system)),ix),list(params.values())+list(h.parameters()))
            updates+=1;need(torch.cuda.max_memory_reserved()/(1<<20)<14336 and time.monotonic()-t<270,'BUDGET')
        adapter={k:v.detach().cpu().contiguous() for k,v in params.items()};need(any(bool(v.abs().any()) for k,v in adapter.items() if k.endswith('.b')),'ACTUAL_UPDATE')
        ah={k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()}
        save_file(dict(adapter,**{'head.'+k:v for k,v in ah.items()}),str(out/'adapter.safetensors'))
        old=base/'r56-education-atomic01'/'CE.safetensors';need(sha(old)=='067d815d8c811342f2c12ca05cd1eea9d92b23a9e76114873ba65d516521b560','HEAD_PIN')
        oldh=load_file(str(old))
        def linear(z,w):return torch.nn.functional.linear(z,w['weight'].cuda(),w['bias'].cuda())
        def infer(rows):
            pp=[segments(r['text']) for r in rows];tt=sorted({s for p in pp for s in p})
            with torch.no_grad():
                for k,v in params.items():v.copy_(adapter[k])
            a=linear(features(tt),ah).cpu()
            with torch.no_grad():
                for k,v in params.items():
                    if k.endswith('.b'):v.zero_()
            b=linear(features(tt),head).cpu()
            c=linear(features(tt,'Classify the requested tutoring assistance, not its answer.'),oldh).argmax(1).cpu()
            need(all(bool(torch.isfinite(z).all()) for z in (a,b)),'LOGITS')
            return pp,dict(zip(tt,a)),dict(zip(tt,b)),dict(zip(tt,c.tolist())),len(tt)
        def pred(pp,table,margin):
            out=[]
            for p in pp:
                z=set()
                for s in p:
                    v=table[s];role=float(v[0]-v[1:3].max());k=int(v[3:].argmax())
                    if role>=margin and k!=6:z.add(k)
                out.append(z)
            return out
        def oldpred(pp,c):
            return [{c[s] for s in p}-{6} for p in pp]
        def metric(rows,pr):
            ts=[set(r['truth']) for r in rows]
            return {'rows':len(rows),'exact':sum(a==b for a,b in zip(ts,pr)),'fp':sum(len(b-a) for a,b in zip(ts,pr)),'fn':sum(len(a-b) for a,b in zip(ts,pr)),'falseAsk':sum(bool(a) and not b for a,b in zip(ts,pr))}
        cp,ca,cb,cc,cn=infer(cal)
        grid={}
        margins=[-2.,-1.,-.5,0.,.5,1.,2.]
        for name,table in [('head',cb),('lora',ca)]:
            grid[name]=[(v,metric(cal,pred(cp,table,v))) for v in margins]
        chosen={k:max(v,key=lambda r:(r[1]['exact'],-r[1]['fp'],-abs(r[0])))[0] for k,v in grid.items()}
        (out/'calibration.json').write_text(json.dumps({'grid':grid,'chosen':chosen},indent=2))
        dp,da,db,dc,dn=infer(dev)
        pr={'old_no_role':oldpred(dp,dc),'head_hard':pred(dp,db,0.),'lora_hard':pred(dp,da,0.),'head_cal':pred(dp,db,chosen['head']),'lora_cal':pred(dp,da,chosen['lora'])}
        results={k:metric(dev,v) for k,v in pr.items()}
        slices={}
        for kind in ('single','multi','negation','context','mixed','ask'):
            ix=[i for i,r in enumerate(dev) if r['kind']==kind];slices[kind]={k:metric([dev[i] for i in ix],[v[i] for i in ix]) for k,v in pr.items()}
        a=[p==set(r['truth']) for p,r in zip(pr['head_cal'],dev)];b=[p==set(r['truth']) for p,r in zip(pr['lora_cal'],dev)]
        summary={'scope':'AUTHOR_SYNTHETIC_JOINT_ROLE_INTENT_DELIMITED_REQUESTS','fitRows':len(fit),'calRows':len(cal),'devRows':len(dev),'headUpdates':len(batches),'loraUpdates':updates,'adapterTensors':len(params),'calUniqueSpans':cn,'devUniqueSpans':dn,'selected':chosen,'metrics':results,'slices':slices,'paired':{'gain':sum(not x and y for x,y in zip(a,b)),'loss':sum(x and not y for x,y in zip(a,b))},'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-t}
        (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
