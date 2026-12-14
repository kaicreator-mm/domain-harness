"""Fresh process strict disk reload of both simulation-passing adapters.
Replay archived diagnostic predictions for technical identity, not a new evaluation."""
import pathlib,sys,json,time,contextlib,fcntl,subprocess,math
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import load_file
def main():
    torch.set_num_threads(2);t=time.monotonic();out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    source=base/'r56-education-evidence-paired01'
    pins={'summary.json':'49a401da02f6b1a8ad6a6402460f4d2129a198b1676943e752cb8af29e599c25','contract.json':'01769e9bec92d85a6b095bf15902b826615c43f129eb79d0a100edb21c829033','dev.json':'cc60d87ba489ddb57cfec9616daae32df0bc94ae795405547d88ef01d8d96807','predictions.json':'e60cd0a1fad904b57567a85d8a7972b3b7e05bf79097a1b7fb1c79ca844fde83','factor_lora.safetensors':'4bf2e7410c2a07c36f9ffe0e32d52095240b979d9826e015b99de1e61cd7813e','pair_lora.safetensors':'70225fa61d29e6994ea396980584784d3caf089e5fb146095c3bc8daee0f7120'}
    for n,v in pins.items():need(sha(source/n)==v,'PIN '+n)
    dev=json.loads((source/'dev.json').read_text());expected=json.loads((source/'predictions.json').read_text());prior=json.loads((source/'summary.json').read_text())
    need(len(dev)==192 and all(prior['passes'][n+'_cal'] for n in ('factor_lora','pair_lora')),'PRIOR_PASS')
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
        params={}
        for i in range(14,18):
            for name,b in list(m.model.layers[i].named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);z=make_lora(torch)(b,8);setattr(m.model.layers[i].get_submodule(par),key,z)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(z,n)
        need(len(params)==24,'LAYOUT');h=torch.nn.Linear(m.config.hidden_size*2,5,device='cuda')
        packs=[pack(dev[i:i+24]) for i in range(0,len(dev),24)];result={};torch.cuda.reset_peak_memory_stats()
        for n in ('factor_lora','pair_lora'):
            start=time.monotonic();w=load_file(str(source/(n+'.safetensors')),device='cpu')
            need(set(w)==set(params)|{'head.weight','head.bias'},'KEYS')
            with torch.no_grad():
                for k,v in params.items():
                    need(w[k].shape==v.shape and w[k].dtype==v.dtype and bool(torch.isfinite(w[k]).all()),'TENSOR')
                    v.copy_(w[k])
                h.load_state_dict({'weight':w['head.weight'],'bias':w['head.bias']},strict=True)
                torch.cuda.synchronize();load_seconds=time.monotonic()-start
                start=time.monotonic();z=h(torch.cat([enc(p) for p in packs])).cpu();torch.cuda.synchronize();elapsed=time.monotonic()-start
            need(bool(torch.isfinite(z).all()),'FINITE')
            e=z[:,:3].argmax(1);q=z[:,3:].argmax(1);p=torch.where(e==0,q,e+1).tolist()
            check={}
            for suffix,margin in [('raw',0.),('cal',prior['selected'][n])]:
                pred=[2 if a==0 and min(float(z[i,0]-z[i,1:3].max()),float(z[i,3]-z[i,4]))<margin else a for i,a in enumerate(p)]
                match=sum(a==b for a,b in zip(pred,expected[n+'_'+suffix]));need(match==len(dev),'PREDICTION_REPLAY')
                check[suffix]=match
            result[n]={'predictionMatches':check,'loadSeconds':load_seconds,'encodeAndHeadSeconds':elapsed,'tensors':len(w)}
        summary={'scope':'FRESH_PROCESS_DISK_RELOAD_PREDICTION_PARITY_ONLY','rows':len(dev),'results':result,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-t,'sourcePins':pins,'noNewQualityScore':True}
        (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
