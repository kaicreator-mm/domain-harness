import pathlib,sys,json,time,contextlib,fcntl,subprocess,math
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
from panel import rows,metric,lexical,text
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import save_file
def main():
    torch.manual_seed(56040);torch.set_num_threads(2);t=time.monotonic();out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    fit,cal,dev=[rows(s) for s in ('fit','cal','dev')]
    need((len(fit),len(cal),len(dev))==(112,112,168),'COUNT')
    ss=[{text(r) for r in rr} for rr in (fit,cal,dev)];gg=[{r['family'] for r in rr} for rr in (fit,cal,dev)]
    need(not(ss[0]&ss[1] or ss[0]&ss[2] or ss[1]&ss[2] or gg[0]&gg[1] or gg[0]&gg[2] or gg[1]&gg[2]),'SPLIT')
    for n,rr in [('fit',fit),('cal',cal),('dev',dev)]: (out/(n+'.json')).write_text(json.dumps(rr,ensure_ascii=False,indent=2))
    contract={'minExact':152,'rows':168,'maxFalseSpecific':0}
    (out/'contract.json').write_text(json.dumps(contract))
    with contextlib.ExitStack() as es:
        for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
            f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100,'GPU_BUSY')
        need(torch.cuda.get_device_capability(0)==(7,0),'SM70')
        model=base/'r56-cpm2-fp16-42433e90';verify_model(model,model.with_suffix('.manifest.json'),'3a66f0da302fb61c4b5d186c06fd474065e683ffd5adf79371dbb2b777021844')
        need(sha(P(sys.prefix)/'requirements.lock')=='337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2','ENV')
        tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
        m=AutoModelForCausalLM.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager')
        need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH');m.model.layers=torch.nn.ModuleList(list(m.model.layers)[:18]);m.config.num_hidden_layers=18;m.requires_grad_(False);m.to('cuda').eval()
        pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
        def pack(rr):
            items=[]
            for r in rr:
                msg=[{'role':'system','content':'Determine which offered tutoring assistance matches the current goal, or ask for clarification if none is suitable. Do not generate content.'},{'role':'user','content':r['text']}]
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
        def enc(p):
            q,mask,lens,span=p;z=m.model(input_ids=q,attention_mask=mask,use_cache=False).last_hidden_state.float()
            a=torch.nn.functional.normalize(z[torch.arange(len(q),device='cuda'),lens-1],dim=1)
            b=torch.nn.functional.normalize((z*span[:,:,None]).sum(1),dim=1);return torch.cat((a,b),1)/math.sqrt(2)
        def features(rr):
            with torch.no_grad():return torch.cat([enc(pack(rr[i:i+24])) for i in range(0,len(rr),24)])
        torch.cuda.reset_peak_memory_stats()
        y=torch.tensor([r['label'] for r in fit],device='cuda')
        def inputs(rr,rank):
            return [dict(text=text(r,i)) for r in rr for i in range(3)] if rank else [dict(text=text(r)) for r in rr]
        def feat(rr,rank):return features(inputs(rr,rank))
        def ridge(x,target):
            mu=x.mean(0);ym=target.mean(0);a=x-mu
            w=a.T@torch.linalg.solve(a@a.T+.01*torch.eye(len(a),device='cuda'),target-ym)
            return {'weight':w.T.cpu().contiguous(),'bias':(ym-mu@w).cpu().contiguous()}
        def lin(x,w):return torch.nn.functional.linear(x,w['weight'].cuda(),w['bias'].cuda())
        def state(h):return {k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()}
        def step(opt,loss,ps):
            need(bool(torch.isfinite(loss)),'LOSS');(loss*64).backward()
            with torch.no_grad():
                gs=[v.grad for v in ps];need(all(g is not None and g.dtype==torch.float32 for g in gs),'GRAD')
                for g in gs:g.div_(64)
                norm=float(torch.linalg.vector_norm(torch.stack([torch.linalg.vector_norm(g,dtype=torch.float64) for g in gs])));need(math.isfinite(norm),'FINITE')
                for g in gs:g.mul_(min(1.,1./(norm+1e-6)))
            opt.step()
        x=feat(fit,False);rx=feat(fit,True)
        one=torch.nn.functional.one_hot(y,3).float()
        direct=ridge(x,one);rank=ridge(rx,one.reshape(-1,1))
        save_file(direct,str(out/'direct-ridge.safetensors'));save_file(rank,str(out/'rank-ridge.safetensors'))
        gen=torch.Generator().manual_seed(56040)
        batches=[ix for _ in range(3) for ix in torch.randperm(len(fit),generator=gen).split(8)]
        h=torch.nn.Linear(rx.shape[-1],1,device='cuda');h.load_state_dict(rank)
        def loss(z,ix):return torch.nn.functional.cross_entropy(z.reshape(-1,3),y[ix])
        opt=torch.optim.AdamW(h.parameters(),lr=.003,weight_decay=.01)
        for ix in batches:
            ids=(ix[:,None]*3+torch.arange(3)[None,:]).reshape(-1)
            opt.zero_grad(set_to_none=True);step(opt,loss(h(rx[ids]),ix),list(h.parameters()))
        control=state(h);save_file(control,str(out/'rank-head.safetensors'))
        h.load_state_dict(rank);params={}
        for i in range(14,18):
            for name,b in list(m.model.layers[i].named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);z=make_lora(torch)(b,8);setattr(m.model.layers[i].get_submodule(par),key,z)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(z,n)
        need(len(params)==24,'LAYOUT')
        opt=torch.optim.AdamW([{'params':list(params.values()),'lr':5e-5},{'params':list(h.parameters()),'lr':.003}],weight_decay=.01)
        for ix in batches:
            opt.zero_grad(set_to_none=True)
            q=inputs([fit[i] for i in ix.tolist()],True)
            step(opt,loss(h(enc(pack(q))),ix),list(params.values())+list(h.parameters()))
            need(time.monotonic()-t<270 and torch.cuda.max_memory_reserved()/(1<<20)<14336,'BUDGET')
        ada={k:v.detach().cpu().contiguous() for k,v in params.items()};need(any(bool(v.abs().any()) for k,v in ada.items() if k.endswith('.b')),'UPDATE')
        ah=state(h);save_file(dict(ada,**{'head.'+k:v for k,v in ah.items()}),str(out/'rank-lora.safetensors'))
        def infer(rr):
            with torch.no_grad():
                for k,v in params.items():v.copy_(ada[k])
                a=lin(feat(rr,True),ah).reshape(-1,3).cpu()
                for k,v in params.items():
                    if k.endswith('.b'):v.zero_()
                b=feat(rr,True);c=feat(rr,False)
                return {'direct_ridge':lin(c,direct).cpu(),'rank_ridge':lin(b,rank).reshape(-1,3).cpu(),'rank_head':lin(b,control).reshape(-1,3).cpu(),'rank_lora':a}
        def pred(z,m):
            need(bool(torch.isfinite(z).all()),'LOGITS')
            p=z.argmax(1).tolist()
            return [2 if v!=2 and float(z[i,v]-z[i,2])<m else v for i,v in enumerate(p)]
        c=infer(cal);grid={};chosen={}
        for n,z in c.items():
            grid[n]=[(v,metric(cal,pred(z,v))) for v in (0.,.05,.1,.25,.5,1.,2.)]
            chosen[n]=min(grid[n],key=lambda q:(q[1]['falseSpecific'],-q[1]['exact'],q[0]))[0]
        (out/'calibration.json').write_text(json.dumps({'grid':grid,'chosen':chosen},indent=2))
        d=infer(dev);pp={'lexical':lexical(dev)}
        for n,z in d.items():
            pp[n+'_raw']=pred(z,0.);pp[n+'_cal']=pred(z,chosen[n])
        result={k:metric(dev,v) for k,v in pp.items()}
        passes={k:v['exact']>=152 and v['falseSpecific']==0 for k,v in result.items()}
        a=pp['rank_head_raw'];b=pp['rank_lora_raw'];g=[r['label'] for r in dev]
        paired={'gain':sum(x!=z and v==z for x,v,z in zip(a,b,g)),'loss':sum(x==z and v!=z for x,v,z in zip(a,b,g))}
        # Counterfactual candidate order replay on the already measured panel is a technical invariance check.
        swapped=[dict(r,candidates=[r['candidates'][1],r['candidates'][0],r['candidates'][2]]) for r in dev]
        sw=infer(swapped);order={}
        for n,z in sw.items():
            p=pred(z,chosen[n]);back=[1-v if v<2 else v for v in p]
            order[n]=sum(a==b for a,b in zip(back,pp[n+'_cal']))
        summary={'scope':'EDUCATION_CANDIDATE_RANKING_SIMULATED_DECISION','rows':[len(fit),len(cal),len(dev)],'families':[len(q) for q in gg],'ridgeFits':2,'updates':{'head':len(batches),'lora':len(batches)},'adapterTensors':len(params),'selected':chosen,'metrics':result,'passes':passes,'paired':paired,'orderParity':order,'contract':contract,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-t}
        (out/'predictions.json').write_text(json.dumps(pp));(out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
