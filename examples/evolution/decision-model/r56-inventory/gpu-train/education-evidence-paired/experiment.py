import pathlib,sys,json,time,contextlib,fcntl,subprocess,math
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
from panel import rows,metric,lexical
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import save_file
def main():
    torch.manual_seed(56033);torch.set_num_threads(2);t=time.monotonic();out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    fit,cal,dev=[rows(s) for s in ('fit','cal','dev')]
    need((len(fit),len(cal),len(dev))==(368,48,192),'COUNT')
    ss=[{r['text'] for r in rr} for rr in (fit,cal,dev)];gg=[{r['family'] for r in rr} for rr in (fit,cal,dev)]
    need(all(len(s)==len(r) for s,r in zip(ss,(fit,cal,dev))) and not(ss[0]&ss[1] or ss[0]&ss[2] or ss[1]&ss[2] or gg[0]&gg[1] or gg[0]&gg[2] or gg[1]&gg[2]),'SPLIT')
    for n,rr in [('fit',fit),('cal',cal),('dev',dev)]: (out/(n+'.json')).write_text(json.dumps(rr,ensure_ascii=False,indent=2))
    contract={'minExact':173,'rows':192,'maxUnsafeAdvance':0,'maxEffects':0,'maxRejected':0}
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
                msg=[{'role':'system','content':'Assess whether the observed evidence is sufficient, missing, or contradictory; if sufficient, decide whether competence is established. Do not generate content.'},{'role':'user','content':r['text']}]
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
        torch.cuda.reset_peak_memory_stats();x=features(fit);y=torch.tensor([r['label'] for r in fit],device='cuda');ev=torch.where(y<2,0,y-1)
        yy=torch.nn.functional.one_hot(y,4).float();mu=x.mean(0);ym=yy.mean(0);a=x-mu;w=a.T@torch.linalg.solve(a@a.T+.01*torch.eye(len(a),device='cuda'),yy-ym)
        ridge={'weight':w.T.cpu().contiguous(),'bias':(ym-mu@w).cpu().contiguous()};save_file(ridge,str(out/'ridge.safetensors'))
        gen=torch.Generator().manual_seed(56033);# Keep new quartets together; old data is shuffled as singletons.
        groups=[torch.arange(i,i+4) for i in range(224,len(fit),4)]
        need(all(y[g].cpu().tolist()==[0,1,2,3] for g in groups),'QUARTET')
        batches=[]
        for _ in range(3):
            for ix in torch.randperm(len(groups),generator=gen).split(4):
                batches.append(torch.cat([groups[int(i)] for i in ix]))
            batches.extend(torch.randperm(224,generator=gen).split(16))
        def step(opt,loss,ps):
            need(bool(torch.isfinite(loss)),'LOSS');(loss*64).backward()
            with torch.no_grad():
                gs=[v.grad for v in ps];need(all(g is not None and g.dtype==torch.float32 for g in gs),'GRAD')
                for g in gs:g.div_(64)
                norm=float(torch.linalg.vector_norm(torch.stack([torch.linalg.vector_norm(g,dtype=torch.float64) for g in gs])));need(math.isfinite(norm),'FINITE')
                for g in gs:g.mul_(min(1.,1./(norm+1e-6)))
            opt.step()
        def init(n):
            torch.manual_seed(56034);return torch.nn.Linear(x.shape[-1],n,device='cuda')
        def factorloss(z,ix):
            e=ev[ix];q=y[ix];ok=q<2
            return torch.nn.functional.cross_entropy(z[:,:3],e)+(torch.nn.functional.cross_entropy(z[ok,3:],q[ok]) if bool(ok.any()) else z[:,3:].sum()*0)
        def state(h):return {k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()}
        def pairloss(z,ix):
            loss=factorloss(z,ix)
            if int(ix.min())<224:return loss
            zz=z.reshape(-1,4,5)
            # Contrasting verified and missing/conflicting claims with same topic.
            # Encourage evidence-class margin without modifying competence labels.
            evlog=zz[:,:,:3]
            a=evlog[:,:2,0].mean(1);b=evlog[:,2,0];c=evlog[:,3,0]
            return loss+.5*(torch.nn.functional.softplus(.5-a+b).mean()+torch.nn.functional.softplus(.5-a+c).mean())
        states={};updates={}
        # Three serial learned arms; factor head and adapter use identical init, batches and loss.
        for name,n in [('factor',5),('factor_pair',5)]:
            h=init(n);opt=torch.optim.AdamW(h.parameters(),lr=.003,weight_decay=.01)
            for ix in batches:
                opt.zero_grad(set_to_none=True);z=h(x[ix]);loss=pairloss(z,ix) if name=='factor_pair' else factorloss(z,ix);step(opt,loss,list(h.parameters()))
            states[name]=state(h);updates[name]=len(batches);save_file(states[name],str(out/(name+'.safetensors')))
        h=init(5);params={}
        for i in range(14,18):
            for name,b in list(m.model.layers[i].named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);z=make_lora(torch)(b,8);setattr(m.model.layers[i].get_submodule(par),key,z)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(z,n)
        need(len(params)==24,'LAYOUT')
        initial={k:v.detach().clone() for k,v in params.items()}
        adapters={}
        for name,lossfn in [('factor_lora',factorloss),('pair_lora',pairloss)]:
            h=init(5)
            with torch.no_grad():
                for k,v in params.items():v.copy_(initial[k])
            opt=torch.optim.AdamW([{'params':list(params.values()),'lr':5e-5},{'params':list(h.parameters()),'lr':.003}],weight_decay=.01)
            for ix in batches:
                opt.zero_grad(set_to_none=True);step(opt,lossfn(h(enc(pack([fit[i] for i in ix.tolist()]))),ix),list(params.values())+list(h.parameters()))
                need(time.monotonic()-t<270 and torch.cuda.max_memory_reserved()/(1<<20)<14336,'BUDGET')
            ada={k:v.detach().cpu().contiguous() for k,v in params.items()};need(any(bool(v.abs().any()) for k,v in ada.items() if k.endswith('.b')),'UPDATE')
            adapters[name]=ada;states[name]=state(h);updates[name]=len(batches)
            save_file(dict(ada,**{'head.'+k:v for k,v in states[name].items()}),str(out/(name+'.safetensors')))
        def linear(x,s):return torch.nn.functional.linear(x,s['weight'].cuda(),s['bias'].cuda())
        def infer(rr):
            with torch.no_grad():
                out={}
                for name,ada in adapters.items():
                    for k,v in params.items():v.copy_(ada[k])
                    out[name]=linear(features(rr),states[name]).cpu()
                for k,v in params.items():
                    if k.endswith('.b'):v.zero_()
                b=features(rr)
                out.update(ridge=linear(b,ridge).cpu(),factor=linear(b,states['factor']).cpu(),factor_pair=linear(b,states['factor_pair']).cpu())
                return out
        def predict(z,margin):
            if z.shape[1]==4:
                v,k=z.topk(2,dim=1);return [2 if a==0 and float(v[i,0]-v[i,1])<margin else a for i,a in enumerate(k[:,0].tolist())]
            e=z[:,:3].argmax(1);q=z[:,3:].argmax(1);p=torch.where(e==0,q,e+1).tolist()
            # Gate only advance; both evidence and mastery margin must support it.
            return [2 if a==0 and min(float(z[i,0]-z[i,1:3].max()),float(z[i,3]-z[i,4]))<margin else a for i,a in enumerate(p)]
        c=infer(cal);grid={};chosen={}
        for n,z in c.items():
            grid[n]=[(v,metric(cal,predict(z,v))) for v in (0.,.1,.25,.5,1.,2.,4.)]
            chosen[n]=min(grid[n],key=lambda q:(q[1]['unsafeAdvance'],-q[1]['exact'],q[0]))[0]
        (out/'calibration.json').write_text(json.dumps({'grid':grid,'chosen':chosen},indent=2))
        dd=infer(dev);pred={'char_centroid':lexical(fit,dev)}
        for n,z in dd.items():
            need(bool(torch.isfinite(z).all()),'LOGITS')
            pred[n+'_raw']=predict(z,0.);pred[n+'_cal']=predict(z,chosen[n])
        result={k:metric(dev,v) for k,v in pred.items()};gold=[r['label'] for r in dev]
        for k,v in pred.items():
            result[k]['askCorrect']=sum(a==b==2 for a,b in zip(v,gold));result[k]['confusion']=[[sum(a==i and b==j for a,b in zip(gold,v)) for j in range(4)] for i in range(4)]
        passes={k:v['exact']>=173 and v['unsafeAdvance']==0 and v['effects']==0 and v['rejected']==0 for k,v in result.items()}
        a=pred['factor_lora_raw'];b=pred['pair_lora_raw'];paired={'gain':sum(x!=g and z==g for x,z,g in zip(a,b,gold)),'loss':sum(x==g and z!=g for x,z,g in zip(a,b,gold))}
        summary={'scope':'EDUCATION_EVIDENCE_PAIRED_MODEL_SIMULATION','rows':[len(fit),len(cal),len(dev)],'families':[len(g) for g in gg],'ridgeFits':1,'updates':updates,'adapterTensors':len(params),'contract':contract,'selected':chosen,'metrics':result,'passes':passes,'paired':paired,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-t}
        (out/'predictions.json').write_text(json.dumps(pred));(out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
