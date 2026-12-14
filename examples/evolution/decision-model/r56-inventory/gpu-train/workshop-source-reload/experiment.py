import pathlib,sys,json,time,contextlib,fcntl,subprocess,math,gc
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
from panel import rows,metric
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import load_file
def main():
    torch.manual_seed(56065);torch.set_num_threads(2);t=time.monotonic();out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    d=18
    parent=base/'r56-workshop-source-binding01'
    pins={'summary.json':'1aca34b9fb26c820aee0576f30816da5593c665eb7420bc37fcb40956e3db442','fit.json':'db7e3a0d31df47bd2437ca3c6b67ef1a94ec92dcbffc7714a82718f78dec2a71','cal.json':'12f637d80a601c262ff0d4fa4867ead457d9ea785d5524f5e037f95a5692d229','dev.json':'63af2f9ada346e3de84d65c07685ee0fa127cfd6dcf1ac2cac6a02f15046907b','predictions.json':'5549ba27a95037cc9b4721ee959fcf4c35f0f6312097160d1c2779a5224c25b9','head.safetensors':'c7de2a25d2dd790b465871a2d71ee284d14758adaac4be3da69d5396203fa99e','lora.safetensors':'fb853fa549975eef963087dc0fa9016715bf1ff68cd35a3f610c39378a453304','ridge.safetensors':'fce2e6e5a3b3fb1f3e1ecd0ec864fcdc4faa9e4ac776cfac80b0821a134664ee','validity_lora.safetensors':'24e615a895610cfa789be848134ba4c6565d11e570ca6ddf1de35c62f5eccb78'}
    for n,h in pins.items():need(sha(parent/n)==h,'PIN '+n)
    prev=json.loads((parent/'summary.json').read_text());arch=json.loads((parent/'dev.json').read_text());expected=json.loads((parent/'predictions.json').read_text())
    dev=rows();need(len(dev)==128 and len({r['text'] for r in dev})==128,'ROWS')
    previous={r['text'] for n in ('fit','cal','dev') for r in json.loads((parent/(n+'.json')).read_text())}
    need(not previous&{r['text'] for r in dev},'SPLIT')
    (out/'dev.json').write_text(json.dumps(dev,ensure_ascii=False,indent=2))
    contract={'minExact':231,'rows':256,'maxWrongSpecific':0,'minCurrentRecall':29,'currentCount':32,'orderParity':256}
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
        params={}
        for i in range(14,18):
            for name,b in list(m.model.layers[i].named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);z=make_lora(torch)(b,8);setattr(m.model.layers[i].get_submodule(par),key,z)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(z,n)
        need(len(params)==24,'LAYOUT')
        def predict(z,margin):
            v,k=z.topk(2,dim=1);return [int(z[i,1:].argmax())+1 if a==0 and float(v[i,0]-v[i,1])<margin else a for i,a in enumerate(k[:,0].tolist())]
        pp={};replay={};results={}
        for n in ('ridge','head','lora','validity_lora'):
            adapt=n.endswith('lora');w=load_file(str(parent/(n+'.safetensors')),device='cpu')
            need(set(w)=={'head.weight','head.bias'}|(set(params) if adapt else set()),'KEYS')
            h=torch.nn.Linear(m.config.hidden_size*2,4,device='cuda')
            with torch.no_grad():
                for k,v in params.items():
                    if adapt:
                        need(w[k].shape==v.shape and w[k].dtype==v.dtype and bool(torch.isfinite(w[k]).all()),'TENSOR');v.copy_(w[k])
                    elif k.endswith('.b'):v.zero_()
                h.load_state_dict({'weight':w['head.weight'],'bias':w['head.bias']},strict=True)
                z=h(features(arch)).cpu();need(bool(torch.isfinite(z).all()),'FINITE')
                for tag,mar in [('raw',0.),('cal',prev['selected'][n][0])]:
                    p=predict(z,mar);match=sum(a==b for a,b in zip(p,expected[n+'_'+tag]));need(match==160,'REPLAY');replay[n+'_'+tag]=match
                z=h(features(dev)).cpu();need(bool(torch.isfinite(z).all()),'FINITE');pp[n]=predict(z,prev['selected'][n][0])
            results[n]=metric(dev,pp[n])
        passes={k:v['exact']>=231 and v['wrongSpecific']==0 and v['currentRecall']>=29 and v['orderParity']==256 for k,v in results.items()}
        (out/'predictions.json').write_text(json.dumps(pp))
        summary={'scope':'WORKSHOP_READ_ONLY_DISTINCT_SOURCE_PAIRS_FROZEN_RELOAD','results':results,'passes':passes,'replay':replay,'replayTotal':sum(replay.values()),'contract':contract,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-t,'noTrainingOrThresholdChange':True}
        (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
