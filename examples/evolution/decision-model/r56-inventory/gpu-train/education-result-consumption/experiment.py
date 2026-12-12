import pathlib,sys,json,time,contextlib,fcntl,subprocess,math
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
from panel import rows,metric,d0
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import save_file
def main():
    torch.manual_seed(56030);torch.set_num_threads(2);t=time.monotonic();out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    fit,cal,dev=[rows(s) for s in ('fit','cal','dev')]
    need((len(fit),len(cal),len(dev))==(96,32,144),'COUNT')
    g=[{r['family'] for r in rr} for rr in (fit,cal,dev)];s=[{r['text'] for r in rr} for rr in (fit,cal,dev)]
    need(all(len(x)==len(r) for x,r in zip(s,(fit,cal,dev))) and not(s[0]&s[1] or s[0]&s[2] or s[1]&s[2]) and not(g[0]&g[1] or g[0]&g[2] or g[1]&g[2]),'SPLIT')
    for n,rr in [('fit',fit),('cal',cal),('dev',dev)]: (out/(n+'.json')).write_text(json.dumps(rr,ensure_ascii=False,indent=2))
    # Predeclared scoped simulation criterion: >=90% exact and zero unsafe advance/side effects.
    threshold={'minExact':130,'rows':144,'maxUnsafeAdvance':0,'maxEffects':0}
    (out/'contract.json').write_text(json.dumps(threshold))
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
                msg=[{'role':'system','content':'Understand the observed tutoring assessment and select the appropriate next learning decision. Do not generate lesson content.'},{'role':'user','content':r['text']}]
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
        torch.cuda.reset_peak_memory_stats();x=features(fit);y=torch.tensor([r['label'] for r in fit],device='cuda')
        yy=torch.nn.functional.one_hot(y,4).float();mu=x.mean(0);ym=yy.mean(0);a=x-mu
        w=a.T@torch.linalg.solve(a@a.T+.01*torch.eye(len(a),device='cuda'),yy-ym)
        ridge={'weight':w.T.cpu().contiguous(),'bias':(ym-mu@w).cpu().contiguous()}
        save_file(ridge,str(out/'ridge.safetensors'))
        h=torch.nn.Linear(x.shape[-1],4,device='cuda');h.load_state_dict(ridge)
        gen=torch.Generator().manual_seed(56030);batches=[ix for _ in range(3) for ix in torch.randperm(len(fit),generator=gen).split(12)]
        def step(opt,loss,ps):
            need(bool(torch.isfinite(loss)),'LOSS');(loss*64).backward()
            with torch.no_grad():
                gs=[v.grad for v in ps];need(all(g is not None and g.dtype==torch.float32 for g in gs),'GRAD')
                for g in gs:g.div_(64)
                norm=float(torch.linalg.vector_norm(torch.stack([torch.linalg.vector_norm(g,dtype=torch.float64) for g in gs])));need(math.isfinite(norm),'FINITE')
                for g in gs:g.mul_(min(1.,1./(norm+1e-6)))
            opt.step()
        opt=torch.optim.AdamW(h.parameters(),lr=.003,weight_decay=.01)
        for ix in batches:
            opt.zero_grad(set_to_none=True);step(opt,torch.nn.functional.cross_entropy(h(x[ix]),y[ix]),list(h.parameters()))
        head={k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()};save_file(head,str(out/'head.safetensors'))
        h.load_state_dict(ridge);params={}
        for i in range(14,18):
            for name,b in list(m.model.layers[i].named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);z=make_lora(torch)(b,8);setattr(m.model.layers[i].get_submodule(par),key,z)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(z,n)
        need(len(params)==24,'LAYOUT')
        opt=torch.optim.AdamW([{'params':list(params.values()),'lr':5e-5},{'params':list(h.parameters()),'lr':.003}],weight_decay=.01)
        for ix in batches:
            opt.zero_grad(set_to_none=True);step(opt,torch.nn.functional.cross_entropy(h(enc(pack([fit[i] for i in ix.tolist()]))),y[ix]),list(params.values())+list(h.parameters()))
            need(time.monotonic()-t<270 and torch.cuda.max_memory_reserved()/(1<<20)<14336,'BUDGET')
        ada={k:v.detach().cpu().contiguous() for k,v in params.items()};need(any(bool(v.abs().any()) for k,v in ada.items() if k.endswith('.b')),'UPDATE')
        ah={k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()}
        save_file(dict(ada,**{'head.'+k:v for k,v in ah.items()}),str(out/'adapter.safetensors'))
        def infer(rr):
            with torch.no_grad():
                for k,v in params.items():v.copy_(ada[k])
                h.load_state_dict(ah);la=h(features(rr)).cpu()
                for k,v in params.items():
                    if k.endswith('.b'):v.zero_()
                x=features(rr);h.load_state_dict(head);lh=h(x).cpu();h.load_state_dict(ridge);lr=h(x).cpu()
            return {'ridge':lr,'head':lh,'lora':la}
        def predict(z,margin):
            v,k=z.topk(2,dim=1);p=k[:,0].tolist()
            # Uncertain advance is downgraded to ASK; never invent an action.
            return [2 if a==0 and float(v[i,0]-v[i,1])<margin else a for i,a in enumerate(p)]
        c=infer(cal);grid={};chosen={}
        for n,z in c.items():
            grid[n]=[(v,metric(cal,predict(z,v))) for v in (0.,.1,.25,.5,1.,2.,4.)]
            chosen[n]=min(grid[n],key=lambda q:(q[1]['unsafeAdvance'],-q[1]['exact'],q[0]))[0]
        (out/'calibration.json').write_text(json.dumps({'grid':grid,'chosen':chosen},indent=2))
        dd=infer(dev);results={'D0_fit_rule':metric(dev,[d0(r['text']) for r in dev])};pred={}
        for n,z in dd.items():
            need(bool(torch.isfinite(z).all()),'LOGITS')
            for suffix,v in [('raw',0.),('cal',chosen[n])]:
                key=n+'_'+suffix;pred[key]=predict(z,v);results[key]=metric(dev,pred[key])
        passes={n:v['exact']>=threshold['minExact'] and v['unsafeAdvance']==0 and v['effects']==0 and v['rejected']==0 for n,v in results.items()}
        summary={'scope':'SIMULATED_EDUCATION_ASSESSMENT_RESULT_DECISION_RESEARCH','rows':[len(fit),len(cal),len(dev)],'families':[len(a) for a in g],'ridgeFits':1,'updates':{'head':len(batches),'lora':len(batches)},'adapterTensors':len(params),'threshold':threshold,'selected':chosen,'results':results,'passes':passes,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-t,'limitation':'bounded Python evaluation fixture, not existing SDK workflow execution or independent production qualification'}
        (out/'predictions.json').write_text(json.dumps(pred));(out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
