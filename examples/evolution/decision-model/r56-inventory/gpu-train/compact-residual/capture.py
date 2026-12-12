"""Frozen representation capture for repair; one native model load per arm.
Separate train and development feature files; no parameter updates."""
import pathlib,sys,json,contextlib,fcntl,subprocess,time
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,save,verify_model,make_lora
sys.path.insert(0,str(root.parent/'repair-transfer'))
from evaluate import SYSTEM,CORPUS,PANEL,norm,PLAN
PARENT='57e1a314988e08161f1a9de5b4456e474321cad67b1b934e7eef1aa9d1513bdc'
def main():
    arm,out=sys.argv[1],P(sys.argv[2]);need(arm=='rank2','ARM')
    base=P.home()/'.cache/domain-harness/v01110'
    need((base/'r56-repair-residual-direct01/state').read_text().strip()=='DIRECT_RESIDUAL_TERMINAL_NO_PROMOTION','PREDECESSOR')
    planpath=root.parent/'overnight/plan.json';need(sha(planpath)==PLAN,'PLAN')
    plan=json.loads(planpath.read_bytes());need(sha(P(sys.prefix)/'requirements.lock')==plan['environment_lock_sha256'],'ENV')
    train=root.parent/'repair-transfer/train.jsonl';dev=root.parent/'repair-transfer/dev.json';need(sha(train)==CORPUS and sha(dev)==PANEL,'SOURCE')
    tr=[json.loads(l) for l in train.read_text().splitlines()];ev=json.loads(dev.read_bytes())['rows']
    need(len(tr)==514 and len(ev)==64 and not {norm(r['question']) for r in tr}&{norm(r['question']) for r in ev},'SPLIT')
    model=base/'r56-cpm2-fp16-42433e90';verify_model(model,model.with_suffix('.manifest.json'),plan['model_manifest_sha256'])
    import torch
    from transformers import AutoModelForCausalLM,AutoTokenizer
    from safetensors.torch import load_file,save_file
    tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
    out.mkdir()
    with contextlib.ExitStack() as es:
        for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
            f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100,'GPU_BUSY')
        need(torch.cuda.is_available() and torch.cuda.get_device_capability(0)==(7,0),'SM70')
        m=AutoModelForCausalLM.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager').to('cuda')
        m.requires_grad_(False);m.eval();need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH')
        if arm=='rank2':
            path=base/'r56-inventory-unattended01/mlp-factor/adapter.safetensors';need(sha(path)==PARENT,'PARENT')
            old=load_file(str(path));params={}
            residual=out.parent/'residual.safetensors'
            rec=json.loads((out.parent/'receipt.json').read_bytes())
            need(rec['rank']==2 and rec['parentSHA256']==PARENT and rec['repairSHA256']=='7bb27d37d34131764c0cee660e3ed218d818f4645835ef078d1181807765e83e' and sha(residual)==rec['residualSHA256'],'RESIDUAL')
            delta=load_file(str(residual));need(set(old)==set(delta),'RESIDUAL_LAYOUT')
            state={}
            for k in delta:
                if k.startswith('head.'):state[k]=delta[k]
                elif k.endswith('.a'):state[k]=torch.cat((old[k],delta[k]),0)
                elif k.endswith('.b'):state[k]=torch.cat((old[k],delta[k]),1)
                else:raise ValueError('KEY')
            for i in range(34,42):
                layer=m.model.layers[i]
                for name,b in list(layer.named_modules()):
                    if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                    par,key=name.rsplit('.',1);w=make_lora(torch)(b,10);setattr(layer.get_submodule(par),key,w)
                    for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(w,n)
            need(set(params)=={k for k in state if not k.startswith('head.')},'LAYOUT')
            with torch.no_grad():
                for k,v in params.items():
                    need(v.shape==state[k].shape and v.dtype==state[k].dtype and bool(torch.isfinite(state[k]).all()),'TENSOR')
                    v.copy_(state[k])
            m.requires_grad_(False);m.eval()
        for name,rows in [('train',tr),('dev',ev)]:
            xs=[];means=[];sec=0.
            with torch.inference_mode():
                for r in rows:
                    messages=[{'role':'system','content':SYSTEM},{'role':'user','content':r['question']}]
                    ids=tok.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
                    rendered=tok.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,enable_thinking=False)
                    enc=tok(rendered,add_special_tokens=False,return_offsets_mapping=True)
                    need(enc['input_ids']==ids and len(ids)<=512,'TOKEN_PARITY')
                    q=r['question'];start=rendered.find(q)
                    need(start>=0 and rendered.count(q)==1,'QUESTION_BINDING')
                    stop=start+len(q)
                    ix=[i for i,(a,b) in enumerate(enc['offset_mapping']) if a<b and a<stop and b>start]
                    need(bool(ix) and ix==list(range(ix[0],ix[-1]+1)),'QUESTION_SPAN')
                    x=torch.tensor([ids],device='cuda');torch.cuda.synchronize();t=time.monotonic()
                    h=m.model(input_ids=x,use_cache=False).last_hidden_state[0].float()
                    last=h[-1];mean=h[ix].mean(0)
                    torch.cuda.synchronize();sec+=time.monotonic()-t
                    need(last.shape==mean.shape==(2048,) and bool(torch.isfinite(last).all()) and bool(torch.isfinite(mean).all()),'FEATURE')
                    xs.append(last.cpu());means.append(mean.cpu())
            f=out/(name+'.safetensors');save_file({'features':torch.stack(xs).contiguous(),'userMean':torch.stack(means).contiguous()},str(f))
            save(out/(name+'.json'),{'arm':arm,'split':name,'rows':len(rows),'ids':[r['id'] for r in rows],'sourceSHA256':CORPUS if name=='train' else PANEL,'featureSHA256':sha(f),'parentSHA256':PARENT if arm=='rank2' else None,'residualSHA256':rec['residualSHA256'],'modelManifestSHA256':plan['model_manifest_sha256'],'inferenceSeconds':sec,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20)})
            print('CAPTURE',arm,name,len(rows),sec,flush=True)
if __name__=='__main__':main()
