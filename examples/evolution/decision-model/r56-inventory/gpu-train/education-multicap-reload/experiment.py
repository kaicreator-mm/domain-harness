import pathlib,sys,json,time,contextlib,fcntl,subprocess,math
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
from safetensors.torch import load_file
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import save_file
def main():
    torch.manual_seed(56045);torch.set_num_threads(2);t=time.monotonic();out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    old=base/'r56-education-typed-route01';shared=base/'r56-education-shared-adapter01'
    pins=[
        (old,'dev.json','1275b8647d57c3f314ddcb46a7d30026a643dc6928037098791537ea297f7931'),
        (old,'predictions.json','121e4c69f25ce5072e0155fccba052c9fb391428faa77482a260e5b45e0f2d72'),
        (old,'head.safetensors','1c2ed325e21fb60ea923333cc1de05da758436619f58a6b4b7f97a9da092f4ba'),
        (old,'lora.safetensors','e7c3b2c995dd3dac38a8d2f4c48e7017fa5fcb016ab36410159d1ebf21905907'),
        (shared,'dev.json','7e8a7f9e328baceca6c23761b66bb83a8d66f7551322b8b3eeaee4edbe482a47'),
        (shared,'predictions.json','643e8273af0e738cf713852726aa6f989e88081847ad194d5fe6a63c4ccd0fed'),
        (shared,'separate-0.safetensors','d240d1919375545747533b705b02ab750f52aa2c86a1133510f9c52256012497'),
        (shared,'separate-1.safetensors','147f2b67bf36a8ab4edfee46a890839ecf535d45f1059ebe6e2e464df3c23bd2'),
        (shared,'shared.safetensors','47ad06631ff8c883d770919b378fa2966b7fbd269595d908e80ebc40c6345070')]
    for d,n,v in pins:need(sha(d/n)==v,'PIN '+n)
    od=json.loads((old/'dev.json').read_text());op=json.loads((old/'predictions.json').read_text())['goal']
    sd=json.loads((shared/'dev.json').read_text());sp=json.loads((shared/'predictions.json').read_text())
    need(len(od)==56 and [len(r) for r in sd]==[56,192],'COUNT')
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
        params={}
        for i in range(14,18):
            for name,b in list(m.model.layers[i].named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);z=make_lora(torch)(b,8);setattr(m.model.layers[i].get_submodule(par),key,z)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(z,n)
        need(len(params)==24,'LAYOUT');torch.cuda.reset_peak_memory_stats()
        def run(d,n,rr,k,prefix,expected,adapter):
            w=load_file(str(d/n),device='cpu')
            keys={prefix+'weight',prefix+'bias'}
            need(set(w)==keys|(set(params) if adapter else set()) or (n=='shared.safetensors' and set(w)==set(params)|{'head0.weight','head0.bias','head1.weight','head1.bias'}),'KEYS')
            with torch.no_grad():
                for key,v in params.items():
                    if adapter:
                        need(w[key].shape==v.shape and w[key].dtype==v.dtype and bool(torch.isfinite(w[key]).all()),'TENSOR')
                        v.copy_(w[key])
                    elif key.endswith('.b'):v.zero_()
                h=torch.nn.Linear(m.config.hidden_size*2,7 if k==0 else 5,device='cuda')
                h.load_state_dict({'weight':w[prefix+'weight'],'bias':w[prefix+'bias']},strict=True)
                z=h(features(rr,k)).cpu()
                need(bool(torch.isfinite(z).all()),'LOGITS')
                if k==0:p=z.argmax(1).tolist()
                else:
                    e=z[:,:3].argmax(1);q=z[:,3:].argmax(1);p=torch.where(e==0,q,e+1).tolist()
            matches=sum(a==b for a,b in zip(p,expected))
            need(len(p)==len(expected) and matches==len(p),'PREDICTION_REPLAY')
            return {'rows':len(p),'matches':matches}
        result={}
        for n,adapter,prefix in [('head',False,''),('lora',True,'head.')]:
            result['prior-'+n]=run(old,n+'.safetensors',od,0,prefix,op[n+'_cal'],adapter)
        for k in range(2):
            result['separate-'+str(k)]=run(shared,f'separate-{k}.safetensors',sd[k],k,f'head{k}.',sp['separate_cal'][k],True)
            result['shared-'+str(k)]=run(shared,'shared.safetensors',sd[k],k,f'head{k}.',sp['shared_cal'][k],True)
        summary={'scope':'FRESH_PROCESS_MODEL_ASSET_REPLAY_ONLY','results':result,'totalMatches':sum(v['matches'] for v in result.values()),'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-t,'noNewQualityScore':True}
        (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
