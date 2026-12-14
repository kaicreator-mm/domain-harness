"""Read-only frozen parent representation capture, training rows only."""
import sys,pathlib,json,os,time,fcntl,contextlib,subprocess
P=pathlib.Path;root=P(__file__).resolve().parent;sys.path.insert(0,str(root.parent))
from train import need,sha,save,verify_model,make_lora
SYSTEM='Classify the requested inventory information, not the inventory facts. Return JSON with focus (a list from availability, partial_quantity, shortfall, reservation_authority, stock_evidence, policy_evidence), or ask=true and empty focus when the request cannot be resolved. Never predict stock, permission consumption, reservation or executable action.'
CORPUS='2e1e79c2b3f16ed3e52f0c063f4f3b0257125710c3d9ae82926fe95e2c0345c5'
PARENT='57e1a314988e08161f1a9de5b4456e474321cad67b1b934e7eef1aa9d1513bdc'
F=['availability','partial_quantity','shortfall','reservation_authority','stock_evidence','policy_evidence']
def main():
    out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    need((base/'r56-inventory-continuation01/state').read_text().strip()=='CONTINUATION_TERMINAL_NO_PROMOTION','PREDECESSOR')
    plan=json.loads((root.parent/'overnight/plan.json').read_bytes())
    need(sha(P(sys.prefix)/'requirements.lock')==plan['environment_lock_sha256'],'ENV_PIN')
    corpus=base/'r56-inventory-balanced01/train.jsonl';need(sha(corpus)==CORPUS,'TRAIN_PIN')
    parent=base/'r56-inventory-unattended01/mlp-factor/adapter.safetensors';need(sha(parent)==PARENT,'PARENT_PIN')
    model=base/'r56-cpm2-fp16-42433e90';verify_model(model,model.with_suffix('.manifest.json'),plan['model_manifest_sha256'])
    rows=[json.loads(l) for l in corpus.read_text().splitlines()];need(len(rows)==2048,'ROWS')
    import torch
    from transformers import AutoTokenizer,AutoModelForCausalLM
    from safetensors.torch import load_file,save_file
    tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
    with contextlib.ExitStack() as es:
        for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
            f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100,'GPU_BUSY')
        need(torch.cuda.get_device_capability(0)==(7,0),'SM70')
        m=AutoModelForCausalLM.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager').to('cuda')
        m.requires_grad_(False)
        need(m.config.model_type=='llama' and len(m.model.layers)==42,'MODEL_ARCH')
        params={}
        for i in range(34,42):
            layer=m.model.layers[i]
            for name,b in list(layer.named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);w=make_lora(torch)(b,8);setattr(layer.get_submodule(par),key,w)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(w,n)
        head=torch.nn.Linear(m.config.hidden_size,7,device='cuda',dtype=torch.float32)
        params.update({'head.weight':head.weight,'head.bias':head.bias})
        state=load_file(str(parent));need(set(state)==set(params),'LAYOUT')
        with torch.no_grad():
            for k,v in params.items():
                need(v.shape==state[k].shape and v.dtype==state[k].dtype and bool(torch.isfinite(state[k]).all()),'TENSOR')
                v.copy_(state[k])
        m.requires_grad_(False);m.eval();head.requires_grad_(False);head.eval()
        xs=[];ys=[];ret=[];ids=[];teacher=[];seconds=0.
        with torch.inference_mode():
            for i,r in enumerate(rows):
                z=r['target'];need(type(z['ask']) is bool and z['ask']==(not z['focus']) and set(z['focus'])<=set(F),'TARGET')
                prompt=tok.apply_chat_template([{'role':'system','content':SYSTEM},{'role':'user','content':r['question']}],tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
                need(isinstance(prompt,list) and 0<len(prompt)<=512,'PROMPT')
                x=torch.tensor([prompt],device='cuda');torch.cuda.synchronize();t=time.monotonic()
                h=m.model(input_ids=x,use_cache=False).last_hidden_state[0,-1].float()
                logits=head(h);torch.cuda.synchronize();seconds+=time.monotonic()-t
                need(bool(torch.isfinite(h).all()) and bool(torch.isfinite(logits).all()),'FEATURE_FINITE')
                xs.append(h.cpu());teacher.append(logits.cpu());ys.append([int(z['ask'])]+[int(f in z['focus']) for f in F]);ret.append(r['replaySource']=='retention');ids.append(r['id'])
                if (i+1)%256==0:print('CAPTURE_ROWS',i+1,flush=True)
        save_file({'features':torch.stack(xs).contiguous(),'teacher':torch.stack(teacher).contiguous(),'labels':torch.tensor(ys,dtype=torch.float32),'retention':torch.tensor(ret,dtype=torch.bool)},str(out/'features.safetensors'))
        save(out/'capture.json',{'status':'TRAIN_FEATURES_COMPLETE','rows':len(ids),'ids':ids,'featureSHA256':sha(out/'features.safetensors'),'corpusSHA256':CORPUS,'parentSHA256':PARENT,'modelManifestSHA256':plan['model_manifest_sha256'],'inferenceSeconds':seconds,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'scope':'TRAIN_ONLY'})
if __name__=='__main__':main()
