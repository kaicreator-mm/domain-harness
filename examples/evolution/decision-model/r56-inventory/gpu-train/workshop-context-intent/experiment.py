import pathlib,sys,json,time,contextlib,fcntl,subprocess,math
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
from panel import rows,metric,lexical
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import save_file
def main():
    torch.manual_seed(56035);torch.set_num_threads(2);t=time.monotonic();out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    fit,cal,dev=[rows(s) for s in ('fit','cal','dev')]
    need((len(fit),len(cal),len(dev))==(168,56,210),'COUNT')
    ss=[{r['text'] for r in rr} for rr in (fit,cal,dev)];gg=[{r['family'] for r in rr} for rr in (fit,cal,dev)]
    need(all(len(s)==len(r) for s,r in zip(ss,(fit,cal,dev))) and not(ss[0]&ss[1] or ss[0]&ss[2] or ss[1]&ss[2] or gg[0]&gg[1] or gg[0]&gg[2] or gg[1]&gg[2]),'SPLIT')
    for n,rr in [('fit',fit),('cal',cal),('dev',dev)]: (out/(n+'.json')).write_text(json.dumps(rr,ensure_ascii=False,indent=2))
    contract={'minExact':189,'rows':210,'maxFalseSpecific':0}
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
        need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH');layers=list(m.model.layers);m.requires_grad_(False);m.to('cuda').eval()
        pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
        def pack(rr):
            items=[]
            for r in rr:
                msg=[{'role':'system','content':'Classify the actual workshop planning information requested, distinguishing already-known background facts. Do not answer or schedule anything.'},{'role':'user','content':r['text']}]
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
        y=torch.tensor([r['label'] for r in fit],device='cuda');yy=torch.nn.functional.one_hot(y,7).float()
        gen=torch.Generator().manual_seed(56035);batches=[ix for _ in range(3) for ix in torch.randperm(len(fit),generator=gen).split(24)]
        def step(opt,loss,ps):
            need(bool(torch.isfinite(loss)),'LOSS');(loss*64).backward()
            with torch.no_grad():
                gs=[v.grad for v in ps];need(all(g is not None and g.dtype==torch.float32 for g in gs),'GRAD')
                for g in gs:g.div_(64)
                norm=float(torch.linalg.vector_norm(torch.stack([torch.linalg.vector_norm(g,dtype=torch.float64) for g in gs])));need(math.isfinite(norm),'FINITE')
                for g in gs:g.mul_(min(1.,1./(norm+1e-6)))
            opt.step()
        def ridge(x,target):
            mu=x.mean(0);ym=target.mean(0);a=x-mu;w=a.T@torch.linalg.solve(a@a.T+.01*torch.eye(len(a),device='cuda'),target-ym)
            return {'weight':w.T.cpu().contiguous(),'bias':(ym-mu@w).cpu().contiguous()}
        def state(h):return {k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()}
        def linear(x,s):return torch.nn.functional.linear(x,s['weight'].cuda(),s['bias'].cuda())
        def pred(z):need(bool(torch.isfinite(z).all()),'LOGITS');return z.argmax(1).cpu().tolist()
        def depth(d):m.model.layers=torch.nn.ModuleList(layers[:d]);m.config.num_hidden_layers=d
        states={};scores={};updates={};eff={};fits=0
        # Family-balanced training data-efficiency sweep, on cal only.
        for d in (18,34):
            depth(d);x=features(fit);cx=features(cal)
            for count in (1,2,4):
                ix=torch.tensor([i for i,r in enumerate(fit) if int(r['family'].split('-')[-1])<count],device='cuda')
                w=ridge(x[ix],yy[ix]);fits+=1;key=f'{d}-ridge-{count}'
                eff[key]={'fitRows':len(ix),**metric(cal,pred(linear(cx,w)))}
                if count==4:states[f'{d}-ridge']=w;scores[f'{d}-ridge']=eff[key]
            torch.manual_seed(56036);h=torch.nn.Linear(x.shape[-1],7,device='cuda')
            opt=torch.optim.AdamW(h.parameters(),lr=.003,weight_decay=.01)
            for ix in batches:
                opt.zero_grad(set_to_none=True);step(opt,torch.nn.functional.cross_entropy(h(x[ix]),y[ix]),list(h.parameters()))
            key=f'{d}-head';states[key]=state(h);updates[key]=len(batches)
            scores[key]=metric(cal,pred(linear(cx,states[key])))
        for k,w in states.items():save_file(w,str(out/(k+'.safetensors')))
        # Conditional one fresh Workshop adapter only if fit-side calibration indicates a gap.
        lexcal=metric(cal,lexical(fit,cal));best=max(scores,key=lambda k:(scores[k]['exact'],-scores[k]['falseSpecific'],-int(k.split('-')[0])))
        gate={'best':best,'bestCal':scores[best],'lexicalCal':lexcal,'fitAdapter':max(scores[best]['exact'],lexcal['exact'])<51 or scores[best]['falseSpecific']>0}
        (out/'gate.json').write_text(json.dumps(gate,indent=2))
        params={};ada=None
        if gate['fitAdapter']:
            d=int(best.split('-')[0]);depth(d);torch.manual_seed(56036);h=torch.nn.Linear(m.config.hidden_size*2,7,device='cuda');h.load_state_dict(states[best])
            # Matched continuing frozen-head control from the same starting asset.
            x=features(fit);opt=torch.optim.AdamW(h.parameters(),lr=.003,weight_decay=.01)
            for ix in batches:
                opt.zero_grad(set_to_none=True);step(opt,torch.nn.functional.cross_entropy(h(x[ix]),y[ix]),list(h.parameters()))
            states['continuing-head']=state(h);updates['continuing-head']=len(batches);save_file(states['continuing-head'],str(out/'continuing-head.safetensors'))
            h.load_state_dict(states[best])
            for i in range(d-4,d):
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
            states['lora']=state(h);updates['lora']=len(batches);save_file(dict(ada,**{'head.'+k:v for k,v in states['lora'].items()}),str(out/'lora.safetensors'))
            scores['lora']=metric(cal,pred(linear(features(cal),states['lora'])))
            with torch.no_grad():
                for k,v in params.items():
                    if k.endswith('.b'):v.zero_()
            scores['continuing-head']=metric(cal,pred(linear(features(cal),states['continuing-head'])))
        # No diagnostic inference until all training and calibration gates complete.
        pp={'char_centroid':lexical(fit,dev)}
        for d in (18,34):
            depth(d);dx=features(dev)
            for k in ('ridge','head'):pp[f'{d}-{k}']=pred(linear(dx,states[f'{d}-{k}']))
        if ada is not None:
            depth(int(best.split('-')[0]));pp['continuing-head']=pred(linear(features(dev),states['continuing-head']))
            with torch.no_grad():
                for k,v in params.items():v.copy_(ada[k])
            pp['lora']=pred(linear(features(dev),states['lora']))
        result={k:metric(dev,v) for k,v in pp.items()}
        contract={'minExact':189,'maxFalseSpecific':0,'rows':210}
        passes={k:v['exact']>=189 and v['falseSpecific']==0 for k,v in result.items()}
        pair=None
        if ada is not None:
            gold=[r['label'] for r in dev];a=pp['continuing-head'];b=pp['lora'];pair={'gain':sum(x!=g and z==g for x,z,g in zip(a,b,gold)),'loss':sum(x==g and z!=g for x,z,g in zip(a,b,gold))}
        summary={'scope':'WORKSHOP_READ_ONLY_CONTEXTUAL_INFORMATION_INTENT','rows':[len(fit),len(cal),len(dev)],'families':[len(a) for a in gg],'ridgeFits':fits,'updates':updates,'gate':gate,'dataEfficiencyCal':eff,'cal':scores,'results':result,'passes':passes,'paired':pair,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-t,'contract':contract}
        (out/'predictions.json').write_text(json.dumps(pp));(out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
