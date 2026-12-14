"""Frozen representation capture for repair; one native model load per arm.
Separate train and development feature files; no parameter updates."""
import pathlib,sys,json,contextlib,fcntl,subprocess,time
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,save,verify_model,make_lora
sys.path.insert(0,str(root.parent/'continuation'))
from evaluate import SYSTEM as INVENTORY_SYSTEM,PLAN
REPAIR_SYSTEM='Classify the requested repair quote intake information, not actual repairs or quote approval. Return JSON with focus (a list from tenant_scope, service_identity, quote_amount, inspection_status, rule_source, rule_validity), or ask=true and empty focus if the requested information is unclear. Never infer actual facts, approve a quote, or authorize a repair.'
PARENT='57e1a314988e08161f1a9de5b4456e474321cad67b1b934e7eef1aa9d1513bdc'
def main():
    arm,out=sys.argv[1],P(sys.argv[2]);need(arm=='inventory','ARM')
    base=P.home()/'.cache/domain-harness/v01110'
    need((base/'r56-inventory-pooling01/state').read_text().strip()=='INVENTORY_POOL_TERMINAL_NO_PROMOTION','PREDECESSOR')
    planpath=root.parent/'overnight/plan.json';need(sha(planpath)==PLAN,'PLAN')
    plan=json.loads(planpath.read_bytes());need(sha(P(sys.prefix)/'requirements.lock')==plan['environment_lock_sha256'],'ENV')
    panels=[('inventory-dev','postfit/diagnostic.json','9b7b9cb07f27ea62f78a9289059c8340f27baedb23c7dbf545f2b04fe27107d6',INVENTORY_SYSTEM),('inventory-contrast','contrast/panel.json','9a06efef5853882805792bd9290e670bd9fcf3802dd1bd9041b32158d0f7ec7d',INVENTORY_SYSTEM),('repair-dev','repair-transfer/dev.json','f9e3a80a2af195170baff1459a9432761c4c5b868c4742cf6af77fa83537725c',REPAIR_SYSTEM)]
    batches=[]
    for name,rel,pin,system in panels:
        path=root.parent/rel;need(sha(path)==pin,'PANEL')
        rr=json.loads(path.read_bytes())['rows'];need(len(rr)==64,'ROWS')
        for variant in ('original','framed'):
            rows=[]
            for r in rr:
                need(r['lang'] in ('en','zh'),'LANG')
                q=r['question'] if variant=='original' else ('Request:\n' if r['lang']=='en' else '请求：\n')+r['question']+'\n'
                rows.append(dict(r,question=q))
            batches.append((name+'-'+variant,rows,pin,system))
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
        if arm=='inventory':
            path=base/'r56-inventory-unattended01/mlp-factor/adapter.safetensors';need(sha(path)==PARENT,'PARENT')
            state=load_file(str(path));params={}
            for i in range(34,42):
                layer=m.model.layers[i]
                for name,b in list(layer.named_modules()):
                    if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                    par,key=name.rsplit('.',1);w=make_lora(torch)(b,8);setattr(layer.get_submodule(par),key,w)
                    for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(w,n)
            need(set(params)=={k for k in state if not k.startswith('head.')},'LAYOUT')
            with torch.no_grad():
                for k,v in params.items():
                    need(v.shape==state[k].shape and v.dtype==state[k].dtype and bool(torch.isfinite(state[k]).all()),'TENSOR')
                    v.copy_(state[k])
            m.requires_grad_(False);m.eval()
        for name,rows,pin,SYSTEM in batches:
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
            save(out/(name+'.json'),{'arm':arm,'split':name,'rows':len(rows),'ids':[r['id'] for r in rows],'sourceSHA256':pin,'featureSHA256':sha(f),'parentSHA256':PARENT if arm=='inventory' else None,'transform':'identity' if name.endswith('-original') else 'REQUEST_PREFIX_NEWLINE_SUFFIX','questionSHA256':__import__('hashlib').sha256(json.dumps([r['question'] for r in rows],ensure_ascii=False,separators=(',',':')).encode()).hexdigest(),'modelManifestSHA256':plan['model_manifest_sha256'],'inferenceSeconds':sec,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20)})
            print('CAPTURE',arm,name,len(rows),sec,flush=True)
if __name__=='__main__':main()
