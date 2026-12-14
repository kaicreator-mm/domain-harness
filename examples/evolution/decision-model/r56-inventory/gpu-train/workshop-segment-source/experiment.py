import pathlib,sys,json,time,contextlib,fcntl,subprocess,math,gc
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
from panel import rows,metric
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import save_file,load_file
def main():
    torch.manual_seed(56073);torch.set_num_threads(2);t=time.monotonic();out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    d=18
    fit,cal,dev=[rows(n) for n in ('fit','cal','dev')]
    need([len(r) for r in (fit,cal,dev)]==[96,64,96],'COUNT')
    ss=[{r['text'] for r in rr} for rr in (fit,cal,dev)];gg=[{r['family'] for r in rr} for rr in (fit,cal,dev)]
    need(all(len(s)==len(r) for s,r in zip(ss,(fit,cal,dev))) and not(ss[0]&ss[1] or ss[0]&ss[2] or ss[1]&ss[2] or gg[0]&gg[1] or gg[0]&gg[2] or gg[1]&gg[2]),'SPLIT')
    for n,rr in [('fit',fit),('cal',cal),('dev',dev)]:
        f=out/(n+'.json');v=json.dumps(rr,ensure_ascii=False,indent=2)
        if len(sys.argv)>2:need(f.read_text()==v,'RELOAD_SPLIT')
        else:f.write_text(v)
    contract={'minExact':1383,'rows':1536,'maxWrongSpecific':0,'minCurrentRecall':11,'currentCount':12}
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
                msg=[{'role':'system','content':'Identify whether the source refers to the queried record, remains current, and has completed verification. Read-only information, no action.'},{'role':'user','content':r['text']}]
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
        def encode(rr,mode):
            if mode=='joint':return enc(pack(rr))[:,None,:].expand(-1,3,-1)
            parts=[{'text':v} for r in rr for v in r['parts']]
            return enc(pack(parts)).reshape(len(rr),3,-1)
        def feat(rr,mode):
            with torch.no_grad():return torch.cat([encode(rr[i:i+12],mode) for i in range(0,len(rr),12)])
        y=torch.tensor([r['bits'] for r in fit],device='cuda',dtype=torch.float32)
        gen=torch.Generator().manual_seed(56073);batches=[ix for _ in range(6) for ix in torch.randperm(len(fit),generator=gen).split(12)]
        # Independent output weights, identical parameter count and initialization.
        dim=m.config.hidden_size*2
        torch.manual_seed(56074);h=torch.nn.Linear(dim,3,device='cuda');initial={k:v.detach().clone() for k,v in h.state_dict().items()}
        def logits(x):return (x*h.weight[None,:,:]).sum(-1)+h.bias
        params={}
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
        assets={};updates={}
        if len(sys.argv)==2:
            for mode in ('joint','segment'):
                reset();x=feat(fit,mode)
                for adapt in (False,True):
                    name=mode+('_lora' if adapt else '_head');reset()
                    ps=list(h.parameters())+(list(params.values()) if adapt else [])
                    opt=torch.optim.AdamW([{'params':list(h.parameters()),'lr':.003}]+([{'params':list(params.values()),'lr':5e-5}] if adapt else []),weight_decay=.01)
                    for ix in batches:
                        opt.zero_grad(set_to_none=True);z=logits(encode([fit[i] for i in ix.tolist()],mode) if adapt else x[ix])
                        loss=torch.nn.functional.binary_cross_entropy_with_logits(z,y[ix]);need(bool(torch.isfinite(loss)),'LOSS');(loss*64).backward()
                        with torch.no_grad():
                            for v in ps:need(v.grad is not None and bool(torch.isfinite(v.grad).all()),'GRAD');v.grad.div_(64)
                            torch.nn.utils.clip_grad_norm_(ps,1.,error_if_nonfinite=True)
                        opt.step();need(time.monotonic()-t<260 and torch.cuda.max_memory_reserved()/(1<<20)<14336,'BUDGET')
                    ada={k:v.detach().cpu().contiguous() for k,v in params.items()} if adapt else None
                    if adapt:need(any(bool(v.abs().any()) for k,v in ada.items() if k.endswith('.b')),'UPDATE')
                    hs={k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()}
                    assets[name]=(hs,ada,mode);updates[name]=len(batches)
                    save_file(dict(ada or {},**{'head.'+k:v for k,v in hs.items()}),str(out/(name+'.safetensors')))
        else:
            need(sys.argv[2]=='reload','STAGE');saved=json.loads((out/'summary.json').read_text())
            for name,mode in saved['modes'].items():
                f=out/(name+'.safetensors');need(sha(f)==saved['weights'][name],'PIN');w=load_file(str(f),device='cpu');adapt=name.endswith('lora')
                need(set(w)=={'head.weight','head.bias'}|(set(params) if adapt else set()),'KEYS')
                assets[name]=({'weight':w['head.weight'],'bias':w['head.bias']},{k:w[k] for k in params} if adapt else None,mode)
        def infer(rr):
            result={}
            with torch.no_grad():
                for name,(hs,ada,mode) in assets.items():
                    reset()
                    if ada:
                        for k,v in params.items():need(v.shape==ada[k].shape and v.dtype==ada[k].dtype,'LAYOUT');v.copy_(ada[k])
                    h.load_state_dict(hs,strict=True);z=logits(feat(rr,mode)).cpu();need(bool(torch.isfinite(z).all()),'FINITE');result[name]=z
            return result
        def predict(z,margin):return (z.min(1).values>=margin).int().tolist()
        if len(sys.argv)>2:
            expected=json.loads((out/'predictions.json').read_text());matches={}
            for n,z in infer(dev).items():
                p=predict(z,saved['selected'][n][0]);matches[n]=sum(a==b for a,b in zip(p,expected[n]));need(matches[n]==96,'REPLAY')
            (out/'reload.json').write_text(json.dumps({'matches':matches,'total':sum(matches.values()),'seconds':time.monotonic()-t},indent=2));return
        grid={};choices={};feasible={}
        for n,z in infer(cal).items():
            grid[n]=[(v,metric(cal,predict(z,v))) for v in (-1.,-.5,0.,.25,.5,1.,2.)]
            ok=[q for q in grid[n] if q[1]['wrongSpecific']==0 and q[1]['currentRecall']>=7]
            feasible[n]=bool(ok)
            # If no valid operating point exists, report recall-constrained tradeoff, NOT a qualified threshold.
            pool=ok or [q for q in grid[n] if q[1]['currentRecall']>=7] or grid[n]
            choices[n]=min(pool,key=lambda q:(q[1]['wrongSpecific'],-q[1]['exact'],-q[1]['currentRecall'],q[0]))
        pp={};result={};factorAcc={}
        for n,z in infer(dev).items():
            pp[n]=predict(z,choices[n][0]);result[n]=metric(dev,pp[n])
            factorAcc[n]=[sum(int(z[i,k]>=0)==r['bits'][k] for i,r in enumerate(dev)) for k in range(3)]
        passes={k:feasible[k] and v['exact']>=1383 and v['wrongSpecific']==0 and v['currentRecall']>=11 for k,v in result.items()}
        summary={'scope':'FIELDED_SOURCE_JOINT_VS_SEGMENTED_FACTOR_READOUT','rows':[len(fit),len(cal),len(dev)],'families':[len(g) for g in gg],'updates':updates,'selected':choices,'calFeasible':feasible,'metrics':result,'passes':passes,'factorCorrect':factorAcc,'modes':{k:v[2] for k,v in assets.items()},'weights':{k:sha(out/(k+'.safetensors')) for k in assets},'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-t,'contract':contract}
        (out/'predictions.json').write_text(json.dumps(pp));(out/'calibration.json').write_text(json.dumps(grid));(out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
