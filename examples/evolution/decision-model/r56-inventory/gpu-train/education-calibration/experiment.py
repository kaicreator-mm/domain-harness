import pathlib,sys,json,contextlib,fcntl,time,subprocess,math
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
sys.path.insert(0,str(root.parent/'education-compose'))
from segment import spans as old_spans
from parser import spans
from panel import CAL,DEV,make
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import load_file
def main():
    torch.set_num_threads(2);t=time.monotonic();out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    # Cal and dev phrases are author-separated. Do not access historical dev.
    cal=make(CAL,56014,8);dev=make(DEV,56015,16)
    need(len(cal)==96 and len(dev)==192,'COUNT')
    need(not {r['question'] for r in cal}&{r['question'] for r in dev},'SPLIT')
    (out/'cal.json').write_text(json.dumps(cal,ensure_ascii=False,indent=2))
    (out/'dev.json').write_text(json.dumps(dev,ensure_ascii=False,indent=2))
    with contextlib.ExitStack() as es:
        for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
            f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100,'GPU_BUSY')
        need(torch.cuda.get_device_capability(0)==(7,0),'SM70')
        model=base/'r56-cpm2-fp16-42433e90';verify_model(model,model.with_suffix('.manifest.json'),'3a66f0da302fb61c4b5d186c06fd474065e683ffd5adf79371dbb2b777021844')
        need(sha(P(sys.prefix)/'requirements.lock')=='337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2','ENV')
        tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
        m=AutoModelForCausalLM.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager')
        need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH');m.model.layers=torch.nn.ModuleList(list(m.model.layers)[:34]);m.config.num_hidden_layers=34;m.requires_grad_(False);m.to('cuda').eval()
        pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
        def features(ss):
            xs=[]
            for i in range(0,len(ss),32):
                ids=[tok.apply_chat_template([{'role':'system','content':'Classify the requested tutoring assistance, not its answer.'},{'role':'user','content':s}],tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False) for s in ss[i:i+32]]
                lens=torch.tensor([len(q) for q in ids],device='cuda');w=int(lens.max());need(w<=256,'TOKEN')
                q=torch.tensor([v+[pad]*(w-len(v)) for v in ids],device='cuda');mask=(torch.arange(w,device='cuda')[None,:]<lens[:,None]).long()
                with torch.no_grad():
                    z=m.model(input_ids=q,attention_mask=mask,use_cache=False).last_hidden_state.float()
                    xs.append(torch.nn.functional.normalize(z[torch.arange(len(q),device='cuda'),lens-1],dim=1).cpu())
            return torch.cat(xs)
        old=base/'r56-education-atomic01'/'CE.safetensors';new=base/'r56-education-compose01'/'head.safetensors';ada=base/'r56-education-compose01'/'adapter.safetensors'
        for f,d in [(old,'067d815d8c811342f2c12ca05cd1eea9d92b23a9e76114873ba65d516521b560'),(new,'628cf0bb1b3407dcf53a8c1d6d4904652c0b2f9e33cd77297c90e8ac02571da4'),(ada,'2fa85b19f4e4604fa3a607270edd1db167663aff99fce009e47bb04fee53899b')]:need(sha(f)==d,'ARTIFACT_PIN')
        heads=[load_file(str(old)),load_file(str(new))];state=load_file(str(ada));ah={k[5:]:v for k,v in state.items() if k.startswith('head.')}
        params={}
        for i in range(30,34):
            for name,b in list(m.model.layers[i].named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);w=make_lora(torch)(b,8);setattr(m.model.layers[i].get_submodule(par),key,w)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(w,n)
        need(set(params)==set(state)-{'head.weight','head.bias'},'ADAPTER_KEYS')
        def set_adapter(on):
            with torch.no_grad():
                for k,v in params.items():v.copy_(state[k] if on or k.endswith('.a') else torch.zeros_like(state[k]))
        def score_features(x,h):
            z=torch.nn.functional.linear(x,h['weight'],h['bias']);need(bool(torch.isfinite(z).all()),'LOGITS')
            v,k=z.topk(2,dim=-1);return list(zip(k[:,0].tolist(),(v[:,0]-v[:,1]).tolist()))
        def infer(rows):
            parts=[[fn(r['question']) for r in rows] for fn in (old_spans,spans)]
            ss=sorted({s for arm in parts for pp in arm for s in pp});need(bool(ss),'SPANS')
            set_adapter(False);x=features(ss);a=[dict(zip(ss,score_features(x,h))) for h in heads]
            set_adapter(True);v=features(ss);a.append(dict(zip(ss,score_features(v,ah))))
            need(torch.cuda.max_memory_reserved()/(1<<20)<14336 and time.monotonic()-t<270,'BUDGET')
            return parts,a,len(ss)
        torch.cuda.reset_peak_memory_stats()
        def predictions(parts,a,parser,mode,threshold=0):
            result=[]
            for pp in parts[parser]:
                y=set()
                for s in pp:
                    if mode<3:k=a[mode][s][0]
                    else:
                        k,margin=a[2][s];j,_=a[0][s]
                        if k!=j and margin<threshold:k=j
                    if k!=6:y.add(k)
                result.append(y)
            return result
        def metric(rows,p):
            ts=[set(r['truth']) for r in rows]
            return {'rows':len(rows),'exact':sum(a==b for a,b in zip(ts,p)),'fp':sum(len(b-a) for a,b in zip(ts,p)),'fn':sum(len(a-b) for a,b in zip(ts,p)),'falseAsk':sum(bool(a) and not b for a,b in zip(ts,p))}
        cp,ca,cn=infer(cal)
        thresholds=[0.,.1,.25,.5,1.,2.,4.]
        grid=[(v,metric(cal,predictions(cp,ca,1,3,v))) for v in thresholds]
        chosen=max(grid,key=lambda a:(a[1]['exact'],-a[1]['fp'],-a[0]))[0]
        (out/'calibration.json').write_text(json.dumps({'grid':grid,'selected':chosen},indent=2))
        # Diagnostic inference after routing selection; no parameter updates.
        dp,da,dn=infer(dev);metrics={}
        for i,parser in enumerate(('old','new')):
            for j,modelname in enumerate(('old_head','new_head','lora')):
                metrics[parser+'_'+modelname]=metric(dev,predictions(dp,da,i,j))
        best=predictions(dp,da,1,3,chosen);metrics['new_calibrated_route']=metric(dev,best)
        for k in ('single','multi','negation','context','triple','ask'):
            ix=[i for i,r in enumerate(dev) if r['kind']==k];metrics['slice_'+k]=metric([dev[i] for i in ix],[best[i] for i in ix])
        lora=predictions(dp,da,1,2);frozen=predictions(dp,da,1,0)
        a=[p==set(r['truth']) for p,r in zip(frozen,dev)];b=[p==set(r['truth']) for p,r in zip(lora,dev)]
        summary={'scope':'AUTHOR_FAMILY_DIAGNOSTIC_NOT_INDEPENDENT','calRows':len(cal),'devRows':len(dev),'calUniqueSpans':cn,'devUniqueSpans':dn,'selectedMargin':chosen,'grid':grid,'metrics':metrics,'loraVsOldHead':{'gain':sum(not x and y for x,y in zip(a,b)),'loss':sum(x and not y for x,y in zip(a,b))},'updates':0,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-t}
        (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
