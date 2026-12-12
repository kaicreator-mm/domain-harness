"""Fit-side family CV of prompt and representation; no old diagnostic scoring."""
import pathlib,sys,json,time,contextlib,fcntl,subprocess,math
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model
sys.path.insert(0,str(root.parent/'cross-domain-depth'))
from panel import rows
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import save_file
def main():
    torch.manual_seed(56027);torch.set_num_threads(2);t=time.monotonic()
    out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    fit=rows('fit');need(len(fit)==168 and len({r['group'] for r in fit})==42,'FIT')
    fold=torch.tensor([int(r['group'].split('-')[-1]) for r in fit],device='cpu')
    need(set(fold.tolist())=={0,1,2} and all(int((fold==i).sum())==56 for i in range(3)),'FOLD')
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
        y=torch.tensor([r['label']+7*r['domain'] for r in fit],device='cuda')
        domain=y//7;yy=torch.nn.functional.one_hot(y,14).float();fold=fold.cuda()
        prompts={'generic':'Classify the requested information or assistance; do not answer it.','specific':['Classify the requested tutoring assistance, not its answer.','Classify the requested workshop planning information, not its answer.']}
        def pack(mode):
            items=[]
            for r in fit:
                prompt=prompts[mode] if mode=='generic' else prompts[mode][r['domain']]
                msg=[{'role':'system','content':prompt},{'role':'user','content':r['text']}]
                rendered=tok.apply_chat_template(msg,tokenize=False,add_generation_prompt=True,enable_thinking=False)
                ids=tok.apply_chat_template(msg,tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
                e=tok(rendered,add_special_tokens=False,return_offsets_mapping=True);need(e['input_ids']==ids and len(ids)<=256,'TOKEN')
                a=rendered.find(r['text']);need(a>=0 and rendered.count(r['text'])==1,'SPAN')
                ix=[i for i,(s,z) in enumerate(e['offset_mapping']) if s<z and s<a+len(r['text']) and z>a];need(bool(ix),'SPAN')
                items.append((ids,ix))
            pp=[]
            for i in range(0,len(items),24):
                chunk=items[i:i+24];lens=torch.tensor([len(q) for q,_ in chunk],device='cuda');w=int(lens.max())
                q=torch.tensor([v+[pad]*(w-len(v)) for v,_ in chunk],device='cuda');mask=(torch.arange(w,device='cuda')[None,:]<lens[:,None]).long()
                span=torch.zeros((len(chunk),w),device='cuda')
                for j,(_,ix) in enumerate(chunk):span[j,ix]=1./len(ix)
                pp.append((q,mask,lens,span))
            return pp
        def feats(pp):
            last=[];mean=[]
            with torch.no_grad():
                for q,mask,lens,span in pp:
                    z=m.model(input_ids=q,attention_mask=mask,use_cache=False).last_hidden_state.float()
                    last.append(torch.nn.functional.normalize(z[torch.arange(len(q),device='cuda'),lens-1],dim=1))
                    mean.append(torch.nn.functional.normalize((z*span[:,:,None]).sum(1),dim=1))
            a=torch.cat(last);b=torch.cat(mean);return {'last':a,'mean':b,'concat':torch.cat((a,b),1)/math.sqrt(2)}
        def ridge(x,targets):
            mu=x.mean(0);ym=targets.mean(0);a=x-mu
            w=a.T@torch.linalg.solve(a@a.T+.01*torch.eye(len(a),device='cuda'),targets-ym)
            return w,ym-mu@w
        def metrics(pr):
            hit=pr==y
            return {'exact':int(hit.sum()),'education':int((hit&(domain==0)).sum()),'workshop':int((hit&(domain==1)).sum()),'rows':len(y)}
        result={};fits=0;torch.cuda.reset_peak_memory_stats()
        for d in (18,34):
            m.model.layers=torch.nn.ModuleList(layers[:d]);m.config.num_hidden_layers=d
            for mode in ('generic','specific'):
                p=pack(mode);ff=feats(p)
                for pool,x in ff.items():
                    need(bool(torch.isfinite(x).all()),'FINITE')
                    pred=torch.full_like(y,-1)
                    for i in range(3):
                        # Same family, both languages and both prefixes are held out together.
                        a=fold!=i;b=~a
                        w,v=ridge(x[a],yy[a]);fits+=1
                        z=x[b]@w+v
                        z=z.masked_fill(torch.arange(14,device='cuda')[None,:]//7!=domain[b,None],-1e4)
                        pred[b]=z.argmax(1)
                    need(bool((pred>=0).all()),'PRED')
                    key=f'{d}-{mode}-{pool}';result[key]=metrics(pred)
                    w,v=ridge(x,yy);fits+=1
                    save_file({'weight':w.T.cpu().contiguous(),'bias':v.cpu().contiguous()},str(out/(key+'.safetensors')))
                need(time.monotonic()-t<270 and torch.cuda.max_memory_reserved()/(1<<20)<14336,'BUDGET')
        summary={'scope':'FIT_ONLY_GROUPED_CROSS_DOMAIN_POOLING_RESEARCH','rows':len(fit),'families':42,'folds':3,'ridgeFits':fits,'backboneUpdates':0,'results':result,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-t}
        (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
