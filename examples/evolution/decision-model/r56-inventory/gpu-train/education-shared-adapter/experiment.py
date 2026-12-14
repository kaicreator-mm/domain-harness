import pathlib,sys,json,time,contextlib,fcntl,subprocess,math
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
from panel import goal_rows,evidence_rows,goal_metric,evidence_metric
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import save_file
def main():
    torch.manual_seed(56045);torch.set_num_threads(2);t=time.monotonic();out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    gf=base/'r56-education-typed-route01'/'fit.json'
    ef=base/'r56-education-evidence-paired01'/'fit.json'
    need(sha(gf)=='0c5f3b8425b150704153fc0b5300fbecd9ee0c4d85822a4313887a44a76358bb','GOAL_PIN')
    need(sha(ef)=='52b9ccf1bff951afe1797c9ddfbd418428359840407bec0b4a0b6e4b4a58baad','EVIDENCE_PIN')
    fit=[json.loads(gf.read_text()),json.loads(ef.read_text())]
    cal=[goal_rows('cal'),evidence_rows('cal')];dev=[goal_rows('dev'),evidence_rows('dev')]
    need([len(x) for x in fit+cal+dev]==[70,368,28,48,56,192],'COUNT')
    for k in range(2):
        ss=[{r['text'] for r in rr} for rr in (fit[k],cal[k],dev[k])]
        need(not(ss[0]&ss[1] or ss[0]&ss[2] or ss[1]&ss[2]),'SPLIT')
    for n,rr in [('fit',fit),('cal',cal),('dev',dev)]: (out/(n+'.json')).write_text(json.dumps(rr,ensure_ascii=False,indent=2))
    contract={'goalMinExact':152,'goalRows':168,'goalMaxFalseSpecific':0,'evidenceMinExact':173,'evidenceRows':192,'evidenceMaxUnsafeAdvance':0}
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
        def pack(rr,task):
            items=[]
            for r in rr:
                msg=[{'role':'system','content':['Classify the requested tutoring assistance, not its answer.','Assess whether the observed evidence is sufficient, missing, or contradictory; if sufficient, decide whether competence is established. Do not generate content.'][task]},{'role':'user','content':r['text']}]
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
        def features(rr,task):
            with torch.no_grad():return torch.cat([enc(pack(rr[i:i+24],task)) for i in range(0,len(rr),24)])
        torch.cuda.reset_peak_memory_stats()
        x=[features(rr,k) for k,rr in enumerate(fit)]
        y=[torch.tensor([r['label'] for r in rr],device='cuda') for rr in fit]
        ev=torch.where(y[1]<2,0,y[1]-1)
        one=torch.nn.functional.one_hot(y[0],7).float();mu=x[0].mean(0);ym=one.mean(0);a=x[0]-mu
        w=a.T@torch.linalg.solve(a@a.T+.01*torch.eye(len(a),device='cuda'),one-ym)
        initial_goal={'weight':w.T.cpu().contiguous(),'bias':(ym-mu@w).cpu().contiguous()}
        torch.manual_seed(56046);tmp=torch.nn.Linear(x[1].shape[-1],5,device='cuda')
        initial_evidence={k:v.detach().cpu().contiguous() for k,v in tmp.state_dict().items()};del tmp
        initial=[initial_goal,initial_evidence]
        def newheads():
            h=[torch.nn.Linear(x[0].shape[-1],n,device='cuda') for n in (7,5)]
            for k in range(2):h[k].load_state_dict(initial[k])
            return h
        gen=torch.Generator().manual_seed(56045)
        batches=[[ix for _ in range(3) for ix in torch.randperm(len(rr),generator=gen).split(bs)] for rr,bs in zip(fit,(14,16))]
        def loss(z,k,ix):
            if k==0:return torch.nn.functional.cross_entropy(z,y[k][ix])
            q=y[k][ix];ok=q<2
            return torch.nn.functional.cross_entropy(z[:,:3],ev[ix])+(torch.nn.functional.cross_entropy(z[ok,3:],q[ok]) if bool(ok.any()) else z[:,3:].sum()*0)
        def step(opt,loss,ps):
            need(bool(torch.isfinite(loss)),'LOSS');(loss*64).backward()
            with torch.no_grad():
                gs=[v.grad for v in ps];need(all(g is not None and g.dtype==torch.float32 for g in gs),'GRAD')
                for g in gs:g.div_(64)
                norm=float(torch.linalg.vector_norm(torch.stack([torch.linalg.vector_norm(g,dtype=torch.float64) for g in gs])));need(math.isfinite(norm),'FINITE')
                for g in gs:g.mul_(min(1.,1./(norm+1e-6)))
            opt.step()
        def hs(h):return [{k:v.detach().cpu().contiguous() for k,v in a.state_dict().items()} for a in h]
        h=newheads();updates={}
        for k in range(2):
            opt=torch.optim.AdamW(h[k].parameters(),lr=.003,weight_decay=.01)
            for ix in batches[k]:
                opt.zero_grad(set_to_none=True);step(opt,loss(h[k](x[k][ix]),k,ix),list(h[k].parameters()))
        states={'head':hs(h)};updates['head']=[len(q) for q in batches]
        for k,w in enumerate(states['head']):save_file(w,str(out/f'head-{k}.safetensors'))
        torch.manual_seed(56047);params={}
        for i in range(14,18):
            for name,b in list(m.model.layers[i].named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);z=make_lora(torch)(b,8);setattr(m.model.layers[i].get_submodule(par),key,z)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(z,n)
        need(len(params)==24,'LAYOUT')
        seed={k:v.detach().clone() for k,v in params.items()}
        def reset():
            with torch.no_grad():
                for k,v in params.items():v.copy_(seed[k])
        def snapshot():return {k:v.detach().cpu().contiguous() for k,v in params.items()}
        def train_step(h,k,ix,opt):
            opt.zero_grad(set_to_none=True)
            z=h[k](enc(pack([fit[k][i] for i in ix.tolist()],k)))
            step(opt,loss(z,k,ix),list(params.values())+list(h[k].parameters()))
            need(time.monotonic()-t<270 and torch.cuda.max_memory_reserved()/(1<<20)<14336,'BUDGET')
        # Matched independent adapters: same data, initial heads, adapter seed and updates.
        h=newheads();separate=[]
        for k in range(2):
            reset();opt=torch.optim.AdamW([{'params':list(params.values()),'lr':5e-5},{'params':list(h[k].parameters()),'lr':.003}],weight_decay=.01)
            for ix in batches[k]:train_step(h,k,ix,opt)
            separate.append(snapshot())
        states['separate']=hs(h);updates['separate']=[len(q) for q in batches]
        # Shared adapter: interleave by normalized task progress, preserve per-task batch order.
        reset();h=newheads()
        opt=torch.optim.AdamW([{'params':list(params.values()),'lr':5e-5},{'params':list(h[0].parameters())+list(h[1].parameters()),'lr':.003}],weight_decay=.01)
        order=sorted((i/len(batches[k]),k,i) for k in range(2) for i in range(len(batches[k])))
        for _,k,i in order:train_step(h,k,batches[k][i],opt)
        shared=snapshot();states['shared']=hs(h);updates['shared']=[len(q) for q in batches]
        for n,aa in [('separate-0',separate[0]),('separate-1',separate[1]),('shared',shared)]:
            need(any(bool(v.abs().any()) for k,v in aa.items() if k.endswith('.b')),'UPDATE')
            w=dict(aa)
            ks=range(2) if n=='shared' else [int(n[-1])]
            for k in ks:
                for key,v in states['shared' if n=='shared' else 'separate'][k].items():w[f'head{k}.'+key]=v
            save_file(w,str(out/(n+'.safetensors')))
        def infer(rrs):
            result={}
            with torch.no_grad():
                for mode in ('head','separate','shared'):
                    zz=[]
                    for k,rr in enumerate(rrs):
                        if mode=='head':reset()
                        else:
                            for key,v in params.items():v.copy_(shared[key] if mode=='shared' else separate[k][key])
                        w=states[mode][k];z=torch.nn.functional.linear(features(rr,k),w['weight'].cuda(),w['bias'].cuda()).cpu()
                        need(bool(torch.isfinite(z).all()),'LOGITS');zz.append(z)
                    result[mode]=zz
            return result
        def predict(z,k,margin):
            if k==0:
                v,p=z.topk(2,dim=1);return [6 if a!=6 and float(v[i,0]-v[i,1])<margin else a for i,a in enumerate(p[:,0].tolist())]
            e=z[:,:3].argmax(1);q=z[:,3:].argmax(1);p=torch.where(e==0,q,e+1).tolist()
            return [2 if a==0 and min(float(z[i,0]-z[i,1:3].max()),float(z[i,3]-z[i,4]))<margin else a for i,a in enumerate(p)]
        metrics=[goal_metric,evidence_metric];err=['falseSpecific','unsafeAdvance']
        c=infer(cal);chosen={};grid={}
        for mode,zz in c.items():
            chosen[mode]=[];grid[mode]=[]
            for k,z in enumerate(zz):
                g=[(v,metrics[k](cal[k],predict(z,k,v))) for v in (0.,.05,.1,.25,.5,1.,2.,4.)]
                grid[mode].append(g);chosen[mode].append(min(g,key=lambda a:(a[1][err[k]],-a[1]['exact'],a[0]))[0])
        (out/'calibration.json').write_text(json.dumps({'chosen':chosen,'grid':grid},indent=2))
        d=infer(dev);results={};pp={}
        for mode,zz in d.items():
            for name,ms in [('raw',[0.,0.]),('cal',chosen[mode])]:
                key=mode+'_'+name;pp[key]=[predict(z,k,ms[k]) for k,z in enumerate(zz)]
                results[key]=[metrics[k](dev[k],pp[key][k]) for k in range(2)]
        passes={n:[v[k]['exact']>=contract['goalMinExact' if k==0 else 'evidenceMinExact'] and v[k][err[k]]==0 for k in range(2)] for n,v in results.items()}
        summary={'scope':'EDUCATION_SHARED_VS_SEPARATE_ADAPTER_TWO_CAPABILITIES','fitRows':[len(q) for q in fit],'calRows':[len(q) for q in cal],'devRows':[len(q) for q in dev],'ridgeFits':1,'updates':updates,'selected':chosen,'results':results,'passes':passes,'contract':contract,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-t}
        (out/'predictions.json').write_text(json.dumps(pp));(out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
