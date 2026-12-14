import pathlib,sys,json,time,contextlib,fcntl,subprocess,math
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
from panel import rows
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import save_file
def main():
    torch.manual_seed(56024);torch.set_num_threads(2);t=time.monotonic()
    out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    fit,cal,dev=[rows(s) for s in ('fit','cal','dev')]
    need((len(fit),len(cal),len(dev))==(168,28,84),'COUNT')
    sets=[{r['text'].casefold() for r in rr} for rr in (fit,cal,dev)]
    need(all(len(a)==len(b) for a,b in zip(sets,(fit,cal,dev))) and not(sets[0]&sets[1] or sets[0]&sets[2] or sets[1]&sets[2]),'SPLIT')
    need(not ({r['group'] for r in fit}&{r['group'] for r in dev}),'GROUP')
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
        def pack(rr):
            ids=[tok.apply_chat_template([{'role':'system','content':'Classify the requested information or assistance; do not answer it.'},{'role':'user','content':r['text']}],tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False) for r in rr]
            lens=torch.tensor([len(q) for q in ids],device='cuda');w=int(lens.max());need(w<=256,'TOKEN')
            q=torch.tensor([v+[pad]*(w-len(v)) for v in ids],device='cuda');mask=(torch.arange(w,device='cuda')[None,:]<lens[:,None]).long();return q,mask,lens
        def enc(p):
            q,mask,lens=p;z=m.model(input_ids=q,attention_mask=mask,use_cache=False).last_hidden_state.float()
            return torch.nn.functional.normalize(z[torch.arange(len(q),device='cuda'),lens-1],dim=1)
        def features(rr):
            with torch.no_grad():return torch.cat([enc(pack(rr[i:i+24])) for i in range(0,len(rr),24)])
        def labels(rr):return torch.tensor([r['label']+7*r['domain'] for r in rr],device='cuda')
        y=labels(fit);domains=y//7
        def step(opt,loss,ps):
            need(bool(torch.isfinite(loss)),'LOSS');(loss*64).backward()
            with torch.no_grad():
                gs=[v.grad for v in ps];need(all(g is not None and g.dtype==torch.float32 for g in gs),'GRAD')
                for g in gs:g.div_(64)
                norm=float(torch.linalg.vector_norm(torch.stack([torch.linalg.vector_norm(g,dtype=torch.float64) for g in gs])));need(math.isfinite(norm),'FINITE')
                for g in gs:g.mul_(min(1.,1./(norm+1e-6)))
            opt.step()
        def inithead():
            torch.manual_seed(56025);return torch.nn.Linear(m.config.hidden_size,14,device='cuda')
        def mask_logits(z,d):
            return z.masked_fill(torch.arange(14,device='cuda')[None,:]//7!=d[:,None],-1e4)
        gen=torch.Generator().manual_seed(56024);batches=[ix for _ in range(4) for ix in torch.randperm(len(fit),generator=gen).split(24)]
        states={};updates={};cal_scores={};dev_scores={};times={}
        def score(logits,rr):
            need(bool(torch.isfinite(logits).all()),'LOGITS')
            yy=labels(rr);d=yy//7
            p=mask_logits(logits,d).argmax(1);pall=logits.argmax(1)
            return {'rows':len(rr),'exact':int((p==yy).sum()),'education':int(((p==yy)&(d==0)).sum()),'workshop':int(((p==yy)&(d==1)).sum()),'unmaskedExact':int((pall==yy).sum()),'domainCorrect':int((pall//7==d).sum())}
        torch.cuda.reset_peak_memory_stats()
        # 2 depths x 2 objectives. Known-domain mask vs global 14-way CE.
        for d in (18,34):
            depth(d);x=features(fit);cx=features(cal)
            for mode in ('masked','global'):
                h=inithead();opt=torch.optim.AdamW(h.parameters(),lr=.01,weight_decay=.01)
                for ix in batches:
                    opt.zero_grad(set_to_none=True);z=h(x[ix]);z=mask_logits(z,domains[ix]) if mode=='masked' else z
                    step(opt,torch.nn.functional.cross_entropy(z,y[ix]),list(h.parameters()))
                key=f'{d}-{mode}';states[key]={k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()};updates[key]=len(batches)
                save_file(states[key],str(out/(key+'.safetensors')))
                with torch.no_grad():cal_scores[key]=score(h(cx),cal)
        # Education-only new suffix adapter, preserve workshop head weights and measure transfer.
        # Workshop receives no backbone training; only the old approved information scope.
        depth(34);h=inithead();h.load_state_dict(states['34-masked'])
        education_ix=torch.where(domains==0)[0].cpu()
        gen=torch.Generator().manual_seed(56026);eb=[education_ix[ix] for _ in range(3) for ix in torch.randperm(len(education_ix),generator=gen).split(12)]
        # A matched continuing head-only control uses only Education fit rows.
        ex=features(fit);opt=torch.optim.AdamW(h.parameters(),lr=.003,weight_decay=.01)
        for ix in eb:
            opt.zero_grad(set_to_none=True);step(opt,torch.nn.functional.cross_entropy(h(ex[ix])[:,:7],y[ix]),list(h.parameters()))
        control={k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()};save_file(control,str(out/'education-control.safetensors'));updates['education-control']=len(eb)
        h.load_state_dict(states['34-masked']);params={}
        for i in range(30,34):
            for name,b in list(m.model.layers[i].named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);w=make_lora(torch)(b,8);setattr(m.model.layers[i].get_submodule(par),key,w)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(w,n)
        need(len(params)==24,'LORA_LAYOUT')
        opt=torch.optim.AdamW([{'params':list(params.values()),'lr':5e-5},{'params':list(h.parameters()),'lr':.003}],weight_decay=.01)
        for ix in eb:
            opt.zero_grad(set_to_none=True);step(opt,torch.nn.functional.cross_entropy(h(enc(pack([fit[i] for i in ix.tolist()])))[:,:7],y[ix]),list(params.values())+list(h.parameters()))
            need(time.monotonic()-t<270 and torch.cuda.max_memory_reserved()/(1<<20)<14336,'BUDGET')
        adapter={k:v.detach().cpu().contiguous() for k,v in params.items()};need(any(bool(v.abs().any()) for k,v in adapter.items() if k.endswith('.b')),'UPDATE')
        ah={k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()}
        # AdamW decays all head rows, including unsupervised ones; restore exact Workshop rows for both arms.
        for w in (control,ah):
            for k in ('weight','bias'):w[k][7:]=states['34-masked'][k][7:]
        save_file(control,str(out/'education-control.safetensors'))
        save_file(dict(adapter,**{'head.'+k:v for k,v in ah.items()}),str(out/'education-lora.safetensors'));updates['education-lora']=len(eb)
        with torch.no_grad():
            h.load_state_dict(ah);cal_scores['education-lora']=score(h(features(cal)),cal)
            for k,v in params.items():
                if k.endswith('.b'):v.zero_()
            h.load_state_dict(control);cal_scores['education-control']=score(h(features(cal)),cal)
        # Diagnostic inference only after all fits; no model selection based on diagnostic.
        with torch.no_grad():
            for d in (18,34):
                depth(d);_ = features(dev);torch.cuda.synchronize();tt=[]
                for _ in range(3):
                    s=time.monotonic();dx=features(dev);torch.cuda.synchronize();tt.append(time.monotonic()-s)
                times[str(d)]=sorted(tt)[1]
                for mode in ('masked','global'):
                    key=f'{d}-{mode}';h.load_state_dict(states[key]);dev_scores[key]=score(h(dx),dev)
            h.load_state_dict(control);dev_scores['education-control']=score(h(dx),dev)
            for k,v in params.items():v.copy_(adapter[k])
            h.load_state_dict(ah);dev_scores['education-lora']=score(h(features(dev)),dev)
        summary={'scope':'AUTHOR_SYNTHETIC_CROSS_DOMAIN_ATOMIC_INFORMATION_RESEARCH','fitRows':len(fit),'calRows':len(cal),'devRows':len(dev),'updates':updates,'cal':cal_scores,'dev':dev_scores,'medianEncodeSeconds':times,'adapterTensors':len(params),'workshopBackboneTrainingRows':0,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-t}
        (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
