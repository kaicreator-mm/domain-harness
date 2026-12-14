import pathlib,sys,json,time,contextlib,fcntl,subprocess,math,gc
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
from panel import rows,score
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import save_file
def main():
    torch.manual_seed(56055);torch.set_num_threads(2);t=time.monotonic();out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    src=base/'r56-education-typed-route01'/'fit.json';need(sha(src)=='0c5f3b8425b150704153fc0b5300fbecd9ee0c4d85822a4313887a44a76358bb','FIT_PIN')
    fit=json.loads(src.read_text());cal,dev=rows('cal'),rows('dev')
    need((len(fit),len(cal),len(dev))==(70,28,56),'COUNT')
    ss=[{r["text"] for r in rr} for rr in (fit,cal,dev)];gg=[{r['family'] for r in rr} for rr in (fit,cal,dev)]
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
        need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH');m.model.layers=torch.nn.ModuleList(list(m.model.layers)[:10]);m.config.num_hidden_layers=10;m.requires_grad_(False);m.model.to('cuda').eval();gc.collect();torch.cuda.empty_cache();torch.cuda.synchronize();resident=torch.cuda.memory_allocated()/(1<<20);paramsBytes=sum(v.numel()*v.element_size() for v in m.model.parameters())
        pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
        def pack(rr,mode):
            items=[]
            for r in rr:
                if mode=='chat_concat':
                    msg=[{'role':'system','content':'Classify the requested tutoring assistance, not its answer.'},{'role':'user','content':r['text']}]
                    rendered=tok.apply_chat_template(msg,tokenize=False,add_generation_prompt=True,enable_thinking=False)
                    ids=tok.apply_chat_template(msg,tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
                    e=tok(rendered,add_special_tokens=False,return_offsets_mapping=True);need(e['input_ids']==ids and len(ids)<=256,'TOKEN')
                    a=rendered.find(r['text']);need(a>=0 and rendered.count(r['text'])==1,'SPAN')
                else:
                    rendered=r['text'];a=0;e=tok(rendered,add_special_tokens=True,return_offsets_mapping=True);ids=e['input_ids'];need(len(ids)<=256,'TOKEN')
                ix=[i for i,(s,z) in enumerate(e['offset_mapping']) if s<z and s<a+len(r['text']) and z>a];need(bool(ix),'SPAN');items.append((ids,ix))
            lens=torch.tensor([len(q) for q,_ in items],device='cuda');w=int(lens.max())
            q=torch.tensor([v+[pad]*(w-len(v)) for v,_ in items],device='cuda');mask=(torch.arange(w,device='cuda')[None,:]<lens[:,None]).long()
            span=torch.zeros((len(items),w),device='cuda')
            for j,(_,ix) in enumerate(items):span[j,ix]=1./len(ix)
            return q,mask,lens,span
        def enc(p,mode):
            q,mask,lens,span=p;z=m.model(input_ids=q,attention_mask=mask,use_cache=False).last_hidden_state.float()
            a=torch.nn.functional.normalize(z[torch.arange(len(q),device='cuda'),lens-1],dim=1)
            b=torch.nn.functional.normalize((z*span[:,:,None]).sum(1),dim=1);return torch.cat((a,b),1)/math.sqrt(2) if mode=="chat_concat" else b
        def features(rr,mode):
            with torch.no_grad():return torch.cat([enc(pack(rr[i:i+24],mode),mode) for i in range(0,len(rr),24)])
        torch.cuda.reset_peak_memory_stats()
        # Same token/pooling and batch geometry, actual physical ten layers.
        packs=[pack(dev[i:i+24],'chat_concat') for i in range(0,len(dev),24)]
        with torch.no_grad():
            _=[enc(q,'chat_concat') for q in packs];torch.cuda.synchronize()
            times=[]
            for _ in range(7):
                st=time.monotonic();z=[enc(q,'chat_concat') for q in packs];torch.cuda.synchronize();times.append(time.monotonic()-st)
            del z
        latency=sorted(times)[3]
        # No archived evaluation drives training or selection.

        y=torch.tensor([r['label'] for r in fit],device='cuda');one=torch.nn.functional.one_hot(y,7).float()
        gen=torch.Generator().manual_seed(56055);batches=[ix for _ in range(6) for ix in torch.randperm(len(fit),generator=gen).split(14)]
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
        torch.manual_seed(56056);params={}
        for i in range(6,10):
            for name,b in list(m.model.layers[i].named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);z=make_lora(torch)(b,8);setattr(m.model.layers[i].get_submodule(par),key,z)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(z,n)
        need(len(params)==24,'LAYOUT');seed={k:v.detach().clone() for k,v in params.items()}
        def reset():
            with torch.no_grad():
                for k,v in params.items():v.copy_(seed[k])
        def pred(z,m):
            need(bool(torch.isfinite(z).all()),'LOGITS');v,k=z.topk(2,dim=1);return [6 if a!=6 and float(v[i,0]-v[i,1])<m else a for i,a in enumerate(k[:,0].tolist())]
        assets={};calout={};grids={}
        for mode in ('chat_concat',):
            reset();x=features(fit,mode);mu=x.mean(0);ym=one.mean(0);a=x-mu
            w=a.T@torch.linalg.solve(a@a.T+.01*torch.eye(len(a),device='cuda'),one-ym)
            ridge={'weight':w.T.cpu().contiguous(),'bias':(ym-mu@w).cpu().contiguous()}
            h=torch.nn.Linear(x.shape[-1],7,device='cuda');h.load_state_dict(ridge)
            opt=torch.optim.AdamW(h.parameters(),lr=.003,weight_decay=.01)
            for ix in batches:
                opt.zero_grad(set_to_none=True);step(opt,torch.nn.functional.cross_entropy(h(x[ix]),y[ix]),list(h.parameters()))
            control=state(h);h.load_state_dict(ridge)
            opt=torch.optim.AdamW([{'params':list(params.values()),'lr':5e-5},{'params':list(h.parameters()),'lr':.003}],weight_decay=.01)
            for ix in batches:
                opt.zero_grad(set_to_none=True);step(opt,torch.nn.functional.cross_entropy(h(enc(pack([fit[i] for i in ix.tolist()],mode),mode)),y[ix]),list(params.values())+list(h.parameters()))
                need(time.monotonic()-t<270 and torch.cuda.max_memory_reserved()/(1<<20)<14336,'BUDGET')
            ada={k:v.detach().cpu().contiguous() for k,v in params.items()};need(any(bool(v.abs().any()) for k,v in ada.items() if k.endswith('.b')),'UPDATE')
            ah=state(h);assets[mode]=(ridge,control,ada,ah)
            for n,s in [('ridge',ridge),('head',control),('lora',dict(ada,**{'head.'+k:v for k,v in ah.items()}))]:save_file(s,str(out/(mode+'-'+n+'.safetensors')))
        def infer(rr,mode):
            ridge,control,ada,ah=assets[mode]
            with torch.no_grad():
                for k,v in params.items():v.copy_(ada[k])
                a=lin(features(rr,mode),ah).cpu();reset();b=features(rr,mode)
                return {'ridge':lin(b,ridge).cpu(),'head':lin(b,control).cpu(),'lora':a}
        # All training complete before cal and fresh evaluation.
        for mode in assets:
            for n,z in infer(cal,mode).items():
                key=mode+'-'+n;grid=[(v,score(cal,pred(z,v))) for v in (0.,.05,.1,.25,.5,1.,2.)];grids[key]=grid;calout[key]=min(grid,key=lambda q:(q[1]['falseSpecific'],-q[1]['routeExact'],q[0]))
        (out/'calibration.json').write_text(json.dumps({'grid':grids,'chosen':calout},indent=2))
        results={};pp={}
        for mode in assets:
            for n,z in infer(dev,mode).items():
                key=mode+'-'+n;pp[key]={'raw':pred(z,0.),'cal':pred(z,calout[key][0])};results[key]={k:score(dev,p) for k,p in pp[key].items()}
        passes={k:v['cal']['routeExact']>=152 and v['cal']['falseSpecific']==0 for k,v in results.items()}
        summary={'scope':'PHYSICAL_10_LAYER_ARCHIVED_TECHNICAL_COMPARISON','residentEncoderMiB':resident,'encoderParameterBytes':paramsBytes,'medianEncodeSeconds':latency,'physicalLayers':len(m.model.layers),'noNewQualityQualification':True,'rows':[len(fit),len(cal),len(dev)],'ridgeFits':1,'updates':{'head':len(batches),'lora':len(batches)},'adapterTensorsPerMode':len(params),'selected':calout,'results':results,'passes':passes,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-t,'contract':contract}
        (out/'predictions.json').write_text(json.dumps(pp));(out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
