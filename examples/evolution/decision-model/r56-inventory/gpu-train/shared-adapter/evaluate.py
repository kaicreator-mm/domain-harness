"""Shared adapter fresh-process actual inference, separate schema-bound heads."""
import pathlib,sys,json,contextlib,fcntl,subprocess,time,importlib.util
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,save,verify_model,make_lora
from contracts import DOMAINS,PARENT,REPAIR
from structured import STATES
def module(path):
 spec=importlib.util.spec_from_file_location('domain_metrics',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def main():
 import torch
 from transformers import AutoModelForCausalLM,AutoTokenizer
 from safetensors.torch import load_file
 out=P(sys.argv[1]);rp=out/'fit/receipt.json';rec=json.loads(rp.read_bytes())
 need(rec['status']=='COMPLETE' and rec['initialAdapterSHA256']==PARENT and rec['repairHeadSHA256']==REPAIR and rec['updates']==1028 and rec['domainUpdates']=={'inventory':514,'repair':514},'COMPLETE_MATCHED_EXPOSURE')
 path=out/'fit/adapter.safetensors';need(sha(path)==rec['adapterSHA256'],'ADAPTER')
 need(sha(out/'train.jsonl')==rec['corpusSHA256'],'TRAIN')
 plan=json.loads((root.parent/'overnight/plan.json').read_bytes());need(sha(P(sys.prefix)/'requirements.lock')==plan['environment_lock_sha256'],'ENV')
 model=P.home()/'.cache/domain-harness/v01110/r56-cpm2-fp16-42433e90';verify_model(model,model.with_suffix('.manifest.json'),plan['model_manifest_sha256'])
 tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
 panels=[('inventory','dev','postfit/diagnostic.json','9b7b9cb07f27ea62f78a9289059c8340f27baedb23c7dbf545f2b04fe27107d6'),('inventory','contrast','contrast/panel.json','9a06efef5853882805792bd9290e670bd9fcf3802dd1bd9041b32158d0f7ec7d'),('repair','dev','repair-transfer/dev.json','f9e3a80a2af195170baff1459a9432761c4c5b868c4742cf6af77fa83537725c')]
 with contextlib.ExitStack() as es:
    for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
        f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
    need(int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100,'GPU_BUSY')
    need(torch.cuda.is_available() and torch.cuda.get_device_capability(0)==(7,0),'SM70')
    m=AutoModelForCausalLM.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager').to('cuda');m.requires_grad_(False);m.eval()
    need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH')
    params={}
    for i in range(34,42):
        layer=m.model.layers[i]
        for name,b in list(layer.named_modules()):
            if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
            par,key=name.rsplit('.',1);w=make_lora(torch)(b,8);setattr(layer.get_submodule(par),key,w)
            for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(w,n)
    heads={d:torch.nn.Linear(2048,7,device='cuda',dtype=torch.float32) for d in DOMAINS}
    for d,h in heads.items():params.update({d+'.head.weight':h.weight,d+'.head.bias':h.bias})
    state=load_file(str(path));need(set(state)==set(params),'LAYOUT')
    with torch.no_grad():
        for k,v in params.items():
            need(v.shape==state[k].shape and v.dtype==state[k].dtype and bool(torch.isfinite(state[k]).all()),'TENSOR');v.copy_(state[k])
    m.eval();m.requires_grad_(False);summary={}
    for d,name,rel,pin in panels:
        p=root.parent/rel;need(sha(p)==pin,'PANEL')
        rows=json.loads(p.read_bytes())['rows'];need(len(rows)==64,'ROWS');fields,system=DOMAINS[d]
        metrics=module(root.parent/('postfit/metrics.py' if d=='inventory' else 'repair-transfer/metrics.py'));need(tuple(metrics.FIELDS)==tuple(fields),'FIELD_ORDER')
        raw={};pred={};sec=0.
        with torch.inference_mode():
            for r in rows:
                ids=tok.apply_chat_template([{'role':'system','content':system},{'role':'user','content':r['question']}],tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
                need(isinstance(ids,list) and 0<len(ids)<=512,'PROMPT');x=torch.tensor([ids],device='cuda');torch.cuda.synchronize();t=time.monotonic()
                z=heads[d](m.model(input_ids=x,use_cache=False).last_hidden_state[0,-1].float()).tolist();torch.cuda.synchronize();sec+=time.monotonic()-t
                import math
                need(all(math.isfinite(v) for v in z),'LOGITS')
                b=max(STATES,key=lambda a:sum(v*t for v,t in zip(z,a)));raw[r['id']]=z;pred[r['id']]={'ask':bool(b[0]),'focus':[v for v,a in zip(fields,b[1:]) if a]}
        q=metrics.score(rows,pred);f=out/f'{d}-{name}.json';save(f,{'domain':d,'panelSHA256':pin,'adapterSHA256':rec['adapterSHA256'],'metrics':q,'raw':raw,'inferenceSeconds':sec,'scope':'EXPOSED_AUTHOR_DEV_NOT_INDEPENDENT'})
        summary[d+'/'+name]={'exact':q['counts']['exact'],'F1':q['focus_micro_f1'],'falseAsk':q['counts']['false_ask'],'slices':q['slices'],'resultSHA256':sha(f)}
    save(out/'summary.json',summary);print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
