import pathlib,sys,json,time,contextlib,fcntl,subprocess,math,re
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
from panel import rows
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import save_file,load_file
FIELDS=('concept_explanation','worked_example','practice_question','answer_feedback','learning_plan','knowledge_check')
def atom(s):return re.sub(r'^(please |请)','',re.split(r'[:：]',s,maxsplit=1)[-1].strip(),flags=re.I).rstrip('.。?!？')
def main():
    torch.manual_seed(56022);torch.set_num_threads(2);t=time.monotonic()
    out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    tr=root.parent/'education-pilot'/'train.jsonl';need(sha(tr)=='f6c57e319ce91de374557ef8d4025f11cdd4fd85332e5807f31dcd014fedfae7','TRAIN_PIN')
    a=[json.loads(s) for s in tr.read_text().splitlines()][:768];need(len(a)==768 and all('-fit-' in r['group'] for r in a),'FIT')
    old=sorted({(6 if r['target']['ask'] else FIELDS.index(r['target']['focus'][0]),atom(r['question'])) for r in a if r['slice'] in ('single','ask')})
    fit=old+rows('fit');cal=rows('cal');dev=rows('dev')
    need((len(old),len(fit),len(cal),len(dev))==(52,80,14,56),'COUNT')
    sets=[{s.casefold() for k,s in rr} for rr in (fit,cal,dev)];need(all(len(s)==n for s,n in zip(sets,(80,14,56))) and not(sets[0]&sets[1] or sets[0]&sets[2] or sets[1]&sets[2]),'SPLIT')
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
        need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH');all_layers=list(m.model.layers);m.requires_grad_(False);m.to('cuda').eval()
        pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
        def depth(n):m.model.layers=torch.nn.ModuleList(all_layers[:n]);m.config.num_hidden_layers=n
        def pack(ss):
            ids=[tok.apply_chat_template([{'role':'system','content':'Classify the requested tutoring assistance, not its answer.'},{'role':'user','content':s}],tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False) for s in ss]
            lens=torch.tensor([len(q) for q in ids],device='cuda');w=int(lens.max());need(w<=256,'TOKEN')
            q=torch.tensor([v+[pad]*(w-len(v)) for v in ids],device='cuda');mask=(torch.arange(w,device='cuda')[None,:]<lens[:,None]).long();return q,mask,lens
        def enc(p):
            q,mask,lens=p
            z=m.model(input_ids=q,attention_mask=mask,use_cache=False).last_hidden_state.float()
            return torch.nn.functional.normalize(z[torch.arange(len(q),device='cuda'),lens-1],dim=1)
        def features(rr):
            with torch.no_grad():return torch.cat([enc(pack([s for k,s in rr[i:i+16]])) for i in range(0,len(rr),16)])
        y=torch.tensor([k for k,s in fit],device='cuda')
        gen=torch.Generator().manual_seed(56022)
        batches=[ix for _ in range(4) for ix in torch.randperm(len(fit),generator=gen).split(16)]
        def step(opt,loss,params):
            need(bool(torch.isfinite(loss)),'LOSS');(loss*64).backward()
            with torch.no_grad():
                gs=[v.grad for v in params];need(all(g is not None and g.dtype==torch.float32 for g in gs),'GRAD')
                for g in gs:g.div_(64)
                norm=float(torch.linalg.vector_norm(torch.stack([torch.linalg.vector_norm(g,dtype=torch.float64) for g in gs])));need(math.isfinite(norm),'FINITE')
                for g in gs:g.mul_(min(1.,1./(norm+1e-6)))
            opt.step()
        heads={};cal_logits={};dev_logits={};times={};updates={}
        torch.cuda.reset_peak_memory_stats()
        # Batch 1: matched frozen head at every depth.
        for d in (18,26,34,42):
            depth(d);x=features(fit);h=torch.nn.Linear(x.shape[-1],7,device='cuda');torch.manual_seed(56023);h.reset_parameters()
            opt=torch.optim.AdamW(h.parameters(),lr=.01,weight_decay=.01)
            for ix in batches:
                opt.zero_grad(set_to_none=True);step(opt,torch.nn.functional.cross_entropy(h(x[ix]),y[ix]),list(h.parameters()))
            state={k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()};heads[d]=state
            save_file(state,str(out/f'head-{d}.safetensors'));updates[f'head-{d}']=len(batches)
            with torch.no_grad():cal_logits[f'head-{d}']=h(features(cal)).cpu()
        # Batch 2: shallow suffix LoRA, same initial head and batches.
        depth(18);torch.manual_seed(56023);h=torch.nn.Linear(m.config.hidden_size,7,device='cuda')
        params={}
        for i in range(14,18):
            for name,b in list(m.model.layers[i].named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);w=make_lora(torch)(b,8);setattr(m.model.layers[i].get_submodule(par),key,w)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(w,n)
        need(len(params)==24,'LORA_LAYOUT')
        opt=torch.optim.AdamW([{'params':list(params.values()),'lr':5e-5},{'params':list(h.parameters()),'lr':.01}],weight_decay=.01)
        for ix in batches:
            opt.zero_grad(set_to_none=True);step(opt,torch.nn.functional.cross_entropy(h(enc(pack([fit[i][1] for i in ix.tolist()]))),y[ix]),list(params.values())+list(h.parameters()))
            need(time.monotonic()-t<270 and torch.cuda.max_memory_reserved()/(1<<20)<14336,'BUDGET')
        ada={k:v.detach().cpu().contiguous() for k,v in params.items()};need(any(bool(v.abs().any()) for k,v in ada.items() if k.endswith('.b')),'UPDATE')
        ah={k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()};save_file(dict(ada,**{'head.'+k:v for k,v in ah.items()}),str(out/'adapter-18.safetensors'));updates['lora-18']=len(batches)
        with torch.no_grad():cal_logits['lora-18']=h(features(cal)).cpu()
        # Batch 3: choose depth cascade on cal only. No dev inference yet.
        def zero():
            with torch.no_grad():
                for k,v in params.items():
                    if k.endswith('.b'):v.zero_()
        zero()
        def route(logits,threshold):
            a,b=logits['head-18'],logits['head-42'];top=a.topk(2,dim=1);escalate=top.values[:,0]-top.values[:,1]<threshold
            return torch.where(escalate,b.argmax(1),a.argmax(1)),int(escalate.sum())
        def count(pred,rr):return sum(k==v for (k,s),v in zip(rr,pred.tolist()))
        grid=[]
        for v in (0.,.1,.25,.5,1.,2.,4.):
            pr,n=route(cal_logits,v);grid.append([v,count(pr,cal),n])
        best=max(grid,key=lambda z:(z[1],-z[2],-z[0]))[0]
        (out/'calibration.json').write_text(json.dumps({'grid':grid,'threshold':best},indent=2))
        # All candidate scoring after training and selection. Measurements are fixed-depth
        # actual encodes; cascade cost is estimated, not timed dynamic continuation.
        for d,state in heads.items():
            depth(d);h.load_state_dict(state)
            with torch.no_grad():
                _=features(dev);torch.cuda.synchronize();tt=[]
                for _ in range(3):
                    s=time.monotonic();x=features(dev);torch.cuda.synchronize();tt.append(time.monotonic()-s)
                dev_logits[f'head-{d}']=h(x).cpu();times[str(d)]=sorted(tt)[1]
        depth(18)
        with torch.no_grad():
            for k,v in params.items():v.copy_(ada[k])
            h.load_state_dict(ah);dev_logits['lora-18']=h(features(dev)).cpu()
        result={}
        for n,z in dev_logits.items():
            need(bool(torch.isfinite(z).all()),'LOGITS');pr=z.argmax(1);result[n]={'exact':count(pr,dev),'rows':len(dev),'pairBoth':sum(pr[i].item()==dev[i][0] and pr[i+1].item()==dev[i+1][0] for i in range(0,len(dev),2))}
        pr,n=route(dev_logits,best);result['cascade']={'exact':count(pr,dev),'rows':len(dev),'escalated':n,'estimatedFullRecomputeLayersPerRow':18+42*n/len(dev)}
        a=dev_logits['head-18'].argmax(1).tolist();b=dev_logits['lora-18'].argmax(1).tolist();gold=[k for k,s in dev]
        summary={'scope':'AUTHOR_SYNTHETIC_FRESH_ATOMIC_DEPTH_BATCH','fitRows':len(fit),'calRows':len(cal),'devRows':len(dev),'updates':updates,'adapterTensors':len(params),'results':result,'calibration':grid,'threshold':best,'medianEncodeSeconds':times,'pairedLora':{'gain':sum(x!=g and y==g for x,y,g in zip(a,b,gold)),'loss':sum(x==g and y!=g for x,y,g in zip(a,b,gold))},'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-t,'memoryNote':'all42 weights resident; no physical pruning claim'}
        (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
