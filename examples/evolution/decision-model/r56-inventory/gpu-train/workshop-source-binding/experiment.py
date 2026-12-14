import pathlib,sys,json,time,contextlib,fcntl,subprocess,math,gc
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
from panel import rows,metric
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import save_file
def main():
    torch.manual_seed(56065);torch.set_num_threads(2);t=time.monotonic();out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    d=18
    fit,cal,dev=[rows(n) for n in ('fit','cal','dev')]
    need([len(r) for r in (fit,cal,dev)]==[128,96,160],'COUNT')
    ss=[{r['text'] for r in rr} for rr in (fit,cal,dev)];gg=[{r['family'] for r in rr} for rr in (fit,cal,dev)]
    need(all(len(s)==len(r) for s,r in zip(ss,(fit,cal,dev))) and not(ss[0]&ss[1] or ss[0]&ss[2] or ss[1]&ss[2] or gg[0]&gg[1] or gg[0]&gg[2] or gg[1]&gg[2]),'SPLIT')
    for n,rr in [('fit',fit),('cal',cal),('dev',dev)]: (out/(n+'.json')).write_text(json.dumps(rr,ensure_ascii=False,indent=2))
    contract={'minExact':288,'rows':320,'maxWrongSpecific':0,'minCurrentRecall':36,'currentCount':40}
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
        need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH');m.model.layers=torch.nn.ModuleList(list(m.model.layers)[:d]);m.config.num_hidden_layers=d;m.requires_grad_(False);m.model.to('cuda').eval();gc.collect();torch.cuda.empty_cache();torch.cuda.synchronize();resident=torch.cuda.memory_allocated()/(1<<20);encoderBytes=sum(v.numel()*v.element_size() for v in m.model.parameters())
        pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
        def pack(rr):
            items=[]
            for r in rr:
                msg=[{'role':'system','content':'Classify whether the source is current and verified for the requested workshop record, superseded, for another record, or unverified. Read-only information, no action.'},{'role':'user','content':r['text']}]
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
        x=features(fit);y=torch.tensor([r['label'] for r in fit],device='cuda')
        yy=torch.nn.functional.one_hot(y,4).float();mu=x.mean(0);ym=yy.mean(0);a=x-mu
        w=a.T@torch.linalg.solve(a@a.T+.01*torch.eye(len(a),device='cuda'),yy-ym)
        initial={'weight':w.T.detach().clone(),'bias':(ym-mu@w).detach().clone()}
        gen=torch.Generator().manual_seed(56065);batches=[ix for _ in range(6) for ix in torch.randperm(len(fit),generator=gen).split(16)]
        def loss(z,ix,aux):
            ce=torch.nn.functional.cross_entropy(z,y[ix])
            valid=z[:,0]-torch.logsumexp(z[:,1:],dim=1)
            return ce+aux*.5*torch.nn.functional.binary_cross_entropy_with_logits(valid,(y[ix]==0).float())
        def step(opt,loss,ps):
            need(bool(torch.isfinite(loss)),'LOSS');(loss*64).backward()
            with torch.no_grad():
                gs=[v.grad for v in ps];need(all(g is not None and g.dtype==torch.float32 for g in gs),'GRAD')
                for g in gs:g.div_(64)
                norm=float(torch.linalg.vector_norm(torch.stack([torch.linalg.vector_norm(g,dtype=torch.float64) for g in gs])));need(math.isfinite(norm),'FINITE')
                for g in gs:g.mul_(min(1.,1./(norm+1e-6)))
            opt.step()
        h=torch.nn.Linear(x.shape[-1],4,device='cuda')
        torch.manual_seed(56066);params={}
        for i in range(14,18):
            for name,b in list(m.model.layers[i].named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);z=make_lora(torch)(b,8);setattr(m.model.layers[i].get_submodule(par),key,z)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(z,n)
        need(len(params)==24,'LAYOUT');seed={k:v.detach().clone() for k,v in params.items()}
        def reset():
            with torch.no_grad():
                for k,v in params.items():v.copy_(seed[k])
            h.load_state_dict(initial)
        def state():return {k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()}
        reset();assets={'ridge':(state(),None)};updates={}
        for name,aux,adapt in [('head',0,False),('lora',0,True),('validity_lora',1,True)]:
            reset();ps=list(h.parameters())+(list(params.values()) if adapt else [])
            opt=torch.optim.AdamW([{'params':list(h.parameters()),'lr':.003}]+([{'params':list(params.values()),'lr':5e-5}] if adapt else []),weight_decay=.01)
            for ix in batches:
                opt.zero_grad(set_to_none=True);z=h(enc(pack([fit[i] for i in ix.tolist()]))) if adapt else h(x[ix]);step(opt,loss(z,ix,aux),ps)
                need(time.monotonic()-t<260 and torch.cuda.max_memory_reserved()/(1<<20)<14336,'BUDGET')
            ada={k:v.detach().cpu().contiguous() for k,v in params.items()} if adapt else None
            if adapt:need(any(bool(v.abs().any()) for k,v in ada.items() if k.endswith('.b')),'UPDATE')
            assets[name]=(state(),ada);updates[name]=len(batches)
        for name,(hs,ada) in assets.items():save_file(dict(ada or {},**{'head.'+k:v for k,v in hs.items()}),str(out/(name+'.safetensors')))
        def infer(rr):
            result={}
            with torch.no_grad():
                for name,(hs,ada) in assets.items():
                    reset()
                    if ada:
                        for k,v in params.items():v.copy_(ada[k])
                    h.load_state_dict(hs);z=h(features(rr)).cpu();need(bool(torch.isfinite(z).all()),'LOGITS');result[name]=z
            return result
        def predict(z,m):
            v,k=z.topk(2,dim=1);return [int(z[i,1:].argmax())+1 if a==0 and float(v[i,0]-v[i,1])<m else a for i,a in enumerate(k[:,0].tolist())]
        c=infer(cal);choices={};grid={}
        for n,z in c.items():
            grid[n]=[(v,metric(cal,predict(z,v))) for v in (0.,.05,.1,.25,.5,1.,2.,4.)]
            choices[n]=min(grid[n],key=lambda q:(q[1]['wrongSpecific'],-q[1]['exact'],q[0]))
        (out/'calibration.json').write_text(json.dumps({'grid':grid,'chosen':choices},indent=2))
        dd=infer(dev);pp={};result={}
        for n,z in dd.items():
            pp[n+'_raw']=predict(z,0.);pp[n+'_cal']=predict(z,choices[n][0])
        for k,v in pp.items():result[k]=metric(dev,v)
        passes={k:v['exact']>=288 and v['wrongSpecific']==0 and v['currentRecall']>=36 for k,v in result.items()}
        summary={'scope':'WORKSHOP_READ_ONLY_SOURCE_STATUS_AND_TYPED_BINDING','rows':[len(fit),len(cal),len(dev)],'families':[len(g) for g in gg],'ridgeFits':1,'updates':updates,'selected':choices,'metrics':result,'passes':passes,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-t,'contract':contract}
        (out/'predictions.json').write_text(json.dumps(pp));(out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
