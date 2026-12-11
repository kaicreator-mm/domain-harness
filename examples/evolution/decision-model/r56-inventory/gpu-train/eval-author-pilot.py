"""Matched 8-row author diagnostic only, not independent evaluation."""
import os,sys,json,pathlib,contextlib,fcntl,subprocess,time,signal
from train import need,sha,verify_model,make_lora,save
def main():
    need(len(sys.argv) in (7,9,10),'ARGS model manifest manifest_sha dev dev_sha out [adapter adapter_sha [mlp|joint]]')
    modeldir,manifest=map(pathlib.Path,sys.argv[1:3]);msha=sys.argv[3];dev=pathlib.Path(sys.argv[4]);out=pathlib.Path(sys.argv[6])
    verify_model(modeldir,manifest,msha);need(sha(dev)==sys.argv[5],'DEV_SHA')
    d=json.loads(dev.read_bytes());rows=d['rows']
    need(d['scope']=='AUTHOR_DIAGNOSTIC_NOT_INDEPENDENT' and len(rows)==8 and all(r['split']=='dev' for r in rows),'DEV_SCOPE')
    os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
    import torch
    from transformers import AutoTokenizer,AutoModelForCausalLM
    from safetensors.torch import load_file
    tok=AutoTokenizer.from_pretrained(modeldir,local_files_only=True,trust_remote_code=False)
    locks=[pathlib.Path.home()/'.cache/v100-shared-lease/lease.lock',pathlib.Path.home()/'.cache/domain-harness/v100-smoke.lock']
    with contextlib.ExitStack() as es:
        for p in locks:
            f=es.enter_context(p.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.used,memory.total','--format=csv,noheader,nounits'],text=True).strip().splitlines()
        need(len(gpu)==1 and 'V100' in gpu[0] and int(gpu[0].split(',')[1])<100,'GPU_BUSY')
        need(torch.cuda.is_available() and torch.cuda.get_device_capability(0)==(7,0),'SM70')
        model=AutoModelForCausalLM.from_pretrained(modeldir,local_files_only=True,trust_remote_code=False,torch_dtype=torch.float16,attn_implementation='eager').to('cuda').eval()
        if len(sys.argv)>=9:
            ad=pathlib.Path(sys.argv[7]);need(sha(ad)==sys.argv[8],'ADAPTER_SHA')
            state=load_file(str(ad));layers=model.model.layers;params={}
            arm=sys.argv[9] if len(sys.argv)==10 else 'attention'
            modules={'attention':('q_proj','v_proj'),'mlp':('gate_proj','up_proj','down_proj'),'joint':('q_proj','v_proj','gate_proj','up_proj','down_proj')}[arm]
            for i in range(len(layers)-8,len(layers)):
                for name,base in list(layers[i].named_modules()):
                    if name.split('.')[-1] not in modules:continue
                    parent,key=name.rsplit('.',1);m=make_lora(torch)(base,8);setattr(layers[i].get_submodule(parent),key,m)
                    for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(m,n)
            need(set(params)==set(state),'ADAPTER_LAYOUT')
            with torch.no_grad():
                for k,v in params.items():need(v.shape==state[k].shape,'ADAPTER_SHAPE');v.copy_(state[k])
        results=[]
        for r in rows:
            prompt=tok.apply_chat_template(r['messages'][:-1],tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
            need(isinstance(prompt,list) and len(prompt)<=512,'PROMPT')
            x=torch.tensor([prompt],device='cuda')
            with torch.inference_mode():y=model.generate(input_ids=x,attention_mask=torch.ones_like(x),max_new_tokens=64,do_sample=False,use_cache=True)
            text=tok.decode(y[0,len(prompt):],skip_special_tokens=True).strip()
            target=json.loads(r['messages'][2]['content']);valid=False;match=False
            try:
                z=json.loads(text);valid=isinstance(z,dict) and set(z)=={'ask','focus'} and type(z['ask']) is bool and isinstance(z['focus'],list) and all(isinstance(k,str) for k in z['focus']) and len(set(z['focus']))==len(z['focus'])
                match=valid and z['ask']==target['ask'] and set(z['focus'])==set(target['focus'])
            except (ValueError,TypeError):pass
            results.append({'id':r['id'],'valid':valid,'match':match,'output':text})
        receipt={'status':'ACTUAL_AUTHOR_DEV_DIAGNOSTIC','adapterSHA256':sys.argv[8] if len(sys.argv)>=9 else None,'correct':sum(r['match'] for r in results),'valid':sum(r['valid'] for r in results),'denominator':8,'results':results,'qualification':'NOT_QUALIFIED','independent':False,'peakAllocatedMiB':torch.cuda.max_memory_allocated()/(1<<20)}
        save(out,receipt)
        print(json.dumps({k:v for k,v in receipt.items() if k!='results'}))
if __name__=='__main__':
    signal.signal(signal.SIGTERM,lambda *_:(_ for _ in ()).throw(KeyboardInterrupt('TERMINATION')))
    main()
