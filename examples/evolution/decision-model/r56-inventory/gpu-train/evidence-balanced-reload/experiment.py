import pathlib,sys,json,time,contextlib,fcntl,subprocess,math,gc
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
from panel import rows,metric
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import load_file
def main():
    torch.manual_seed(56060);torch.set_num_threads(2);t=time.monotonic();out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    d=18
    parent=base/'r56-evidence-claim-supervision01'
    old=base/'r56-shallow-evidence01/depth18'
    pins=[
      (parent,'summary.json','61355c0cef2bd691364839cc0c932bff244c9192cdafa25c4fd84ccd1331b131'),
      (parent,'dev.json','e48faf6b69578a22006d747dc4227e9443b2d3e97db26305e7f00b7672507a21'),
      (parent,'fit.json','4e7b4ef8a69d88d1df2fb81b85f315e4ae53cfd2ff6e81237fb480b790def870'),
      (parent,'cal.json','c6c1edc29f492bae79577e551be628ac65f8600bbd38eff961163332f660de6b'),
      (parent,'predictions.json','bdbb5567c1c9eee704c72242fa71b89c40bad668bad6decc4f9e09a2651483a1'),
      (parent,'factor_lora.safetensors','caa70cf8cd09375cf3d2867192d01ed22c44b5fbeb37a4aa694cf4ebb0078c70'),
      (parent,'claim_lora.safetensors','8f045a3eaedec91b4f7d867e977035c38e7c938aa912c46f491b6736b8fe8e45'),
      (old,'summary.json','28401c3ee5a23f0f509f0569b31469337b0397ab1e3ca1d7bfacc61bc16ca776'),
      (old,'factor_lora.safetensors','b3e80467e0b9830d31972e8ec32f73be64f1737ee85d3b4d7f4cfc559d591245')]
    for p,n,h in pins:need(sha(p/n)==h,'PIN '+n)
    prior=json.loads((parent/'summary.json').read_text());oldsum=json.loads((old/'summary.json').read_text())
    archived=json.loads((parent/'dev.json').read_text());expected=json.loads((parent/'predictions.json').read_text())
    dev=rows();need(len(dev)==128 and len({r['text'] for r in dev})==128,'ROWS')
    previous={r['text'] for n in ('fit','cal','dev') for r in json.loads((parent/(n+'.json')).read_text())}
    need(not previous&{r['text'] for r in dev},'SPLIT')
    (out/'dev.json').write_text(json.dumps(dev,ensure_ascii=False,indent=2))
    contract={'minExact':116,'rows':128,'maxUnsafeAdvance':0,'perClassCounts':[32]*4}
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
        torch.cuda.reset_peak_memory_stats()
        params={}
        for i in range(14,18):
            for name,b in list(m.model.layers[i].named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);z=make_lora(torch)(b,8);setattr(m.model.layers[i].get_submodule(par),key,z)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(z,n)
        need(len(params)==24,'LAYOUT')
        def predict(z,margin,agree=False):
            e=z[:,:3].argmax(1);q=z[:,3:5].argmax(1);p=torch.where(e==0,q,e+1).tolist()
            return [2 if a==0 and (min(float(z[i,0]-z[i,1:3].max()),float(z[i,3]-z[i,4]))<margin or (agree and int(z[i,5:].argmax())!=0)) else a for i,a in enumerate(p)]
        results={};pp={};replay={}
        for name,path,n,margin,agree in [
            ('previous18',old/'factor_lora.safetensors',5,oldsum['selected']['factor_lora'],False),
            ('factor_lora',parent/'factor_lora.safetensors',7,*prior['selected']['factor_lora'][:2]),
            ('claim_lora',parent/'claim_lora.safetensors',7,*prior['selected']['claim_lora'][:2])]:
            w=load_file(str(path),device='cpu');need(set(w)==set(params)|{'head.weight','head.bias'},'KEYS')
            h=torch.nn.Linear(m.config.hidden_size*2,n,device='cuda')
            with torch.no_grad():
                for k,v in params.items():
                    need(w[k].shape==v.shape and w[k].dtype==v.dtype and bool(torch.isfinite(w[k]).all()),'TENSOR');v.copy_(w[k])
                h.load_state_dict({'weight':w['head.weight'],'bias':w['head.bias']},strict=True)
                if name!='previous18':
                    z=h(features(archived)).cpu();need(bool(torch.isfinite(z).all()),'FINITE')
                    for tag,marg,ag in [('raw',0.,False),('cal',margin,agree)]:
                        p=predict(z,marg,ag);match=sum(a==b for a,b in zip(p,expected[name+'_'+tag]));need(match==288,'REPLAY');replay[name+'_'+tag]=match
                z=h(features(dev)).cpu();need(bool(torch.isfinite(z).all()),'FINITE');pp[name]=predict(z,margin,agree)
            results[name]=metric(dev,pp[name])
        passes={k:v['exact']>=116 and v['unsafeAdvance']==0 for k,v in results.items()}
        (out/'predictions.json').write_text(json.dumps(pp))
        summary={'scope':'FROZEN_EVIDENCE_BALANCED_FRESH_PANEL_AND_COLD_REPLAY','results':results,'passes':passes,'replay':replay,'replayTotal':sum(replay.values()),'rows':128,'families':8,'contract':contract,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-t,'noTrainingOrThresholdChange':True}
        (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
