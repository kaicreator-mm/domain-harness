"""V100 FP16 internal LoRA. Training step wall intervals only, bounded passes.
Offline model loading; no provider calls, evaluation, calibration or test input.
Standalone stage runner, not automatic qualification/promotion.
"""
import os,sys,json,time,hashlib,pathlib,argparse,random,contextlib,fcntl,subprocess,signal,unicodedata
from collections import Counter
ROOT=pathlib.Path(__file__).resolve().parent
MODEL_REV='42433e90dad95123ab87729fd7011e7110629556'
def need(c,msg):
    if not c: raise ValueError(msg)
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(8<<20),b''):h.update(b)
    return h.hexdigest()
def save(p,x):
    t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,indent=2)+'\n');t.replace(p)
def queue():
    q=json.loads((ROOT/'queue.json').read_text())
    need(sum(s['seconds'] for s in q['stages'])==28800,'QUEUE_BUDGET')
    return q
def checked_pack(p,expected,stage):
    need(sha(p)==expected,'PACK_HASH')
    x=json.loads(p.read_bytes())
    need(x.get('schema')=='dh-r56-gpu-train-pack/v1' and x.get('packId')==stage['pack'],'PACK_SCOPE')
    need(x.get('admission')=='RESEARCH_FIT_APPROVED' and x.get('rights')=='RESEARCH_TRAIN_ALLOWED' and x.get('lineage')=='GROUP_SPLIT_VERIFIED','DATA_NOT_ADMITTED')
    need(isinstance(x.get('scopeReceipt'),str) and x['scopeReceipt'],'SCOPE_RECEIPT')
    rows=x.get('rows');need(isinstance(rows,list) and len(rows)>=128,'INSUFFICIENT_DIVERSE_ROWS_FOR_LONG_STAGE')
    groups=set();questions=set();ids=set()
    for r in rows:
        need(set(r)=={'id','family','group','split','messages','sourceSHA256','annotationSHA256'},'ROW_FIELDS')
        need(r['split']=='train' and all(isinstance(r[k],str) and r[k] for k in ('id','family','group')),'TRAIN_ONLY')
        need(r['id'] not in ids,'ROW_ID');ids.add(r['id'])
        need(all(isinstance(r[k],str) and len(r[k])==64 and all(c in '0123456789abcdef' for c in r[k]) for k in ('sourceSHA256','annotationSHA256')),'ROW_DIGEST')
        m=r['messages'];need(isinstance(m,list) and len(m)==3 and [z.get('role') for z in m]==['system','user','assistant'],'MESSAGES')
        need(all(set(z)=={'role','content'} and isinstance(z['content'],str) and z['content'].strip() and not any(c in z['content'] for c in ('<|','<s>','</s>')) for z in m),'MESSAGE_CONTENT')
        q=unicodedata.normalize('NFKC',m[1]['content']).casefold()
        q=' '.join(q.split());need(q not in questions,'DUPLICATE_QUESTION');questions.add(q);groups.add(r['group'])
    need(len(groups)>=64,'INSUFFICIENT_GROUPS')
    # Group isolation, rights, labels and actual controller receipt must be verified
    # by the caller; the pack cannot authenticate its own declarations.
    return rows
def verify_model(model,manifest,expected):
    need(sha(manifest)==expected,'MODEL_MANIFEST_HASH')
    x=json.loads(manifest.read_text())
    need(x['repo']=='openbmb/MiniCPM5-2B' and x['revision']==MODEL_REV,'MODEL_REVISION')
    files=x['files'];need('config.json' in files and any(n.endswith('.safetensors') for n in files),'MODEL_FILES')
    for name,h in files.items():
        p=model/name;need(p.resolve().is_relative_to(model.resolve()) and p.is_file() and sha(p)==h,'MODEL_FILE:'+name)
    # Reject extra checkpoint/config/tokenizer artifacts not present in manifest.
    actual={str(p.relative_to(model)) for p in model.rglob('*') if p.is_file() and '.cache' not in p.relative_to(model).parts}
    need(actual==set(files),'MODEL_EXTRA_OR_MISSING_FILES')
def make_lora(torch):
    class LoRA(torch.nn.Module):
        def __init__(self,base,rank):
            super().__init__();self.base=base;self.base.requires_grad_(False)
            self.a=torch.nn.Parameter(torch.empty(rank,base.in_features,device=base.weight.device,dtype=torch.float32))
            self.b=torch.nn.Parameter(torch.zeros(base.out_features,rank,device=base.weight.device,dtype=torch.float32))
            torch.nn.init.normal_(self.a,std=.01);self.scale=1.
        def forward(self,x):
            return self.base(x)+(x@self.a.to(x.dtype).T@self.b.to(x.dtype).T)*self.scale
    return LoRA
def selftest(cuda):
    import torch
    d='cuda' if cuda else 'cpu'
    if cuda:need(torch.cuda.is_available() and torch.cuda.get_device_capability(0)==(7,0),'SM70')
    base=torch.nn.Linear(8,6,device=d,dtype=torch.float16 if cuda else torch.float32)
    m=make_lora(torch)(base,4);opt=torch.optim.AdamW([m.a,m.b],lr=.01)
    x=torch.randn(4,8,device=d,dtype=base.weight.dtype);target=torch.randn(4,6,device=d)
    b0=m.b.detach().clone();w0=base.weight.detach().clone()
    for _ in range(2):
        opt.zero_grad();loss=(m(x).float()-target).square().mean();loss.backward();opt.step()
    need(torch.equal(base.weight,w0) and not torch.equal(m.b,b0),'ACTUAL_UPDATE')
    if cuda:torch.cuda.synchronize()
    print(json.dumps({'status':'TINY_LORA_SMOKE_PASS','device':d,'baseFrozen':True,'adapterUpdated':True,'domainFit':False}))
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--self-test',choices=['cpu','cuda']);ap.add_argument('--stage');ap.add_argument('--pack',type=pathlib.Path);ap.add_argument('--pack-sha');ap.add_argument('--model',type=pathlib.Path);ap.add_argument('--model-manifest',type=pathlib.Path);ap.add_argument('--model-manifest-sha');ap.add_argument('--out',type=pathlib.Path);ap.add_argument('--seconds',type=float);ap.add_argument('--max-steps',type=int,default=10000);ap.add_argument('--initial-adapter',type=pathlib.Path);ap.add_argument('--initial-sha');a=ap.parse_args()
    if a.self_test:selftest(a.self_test=='cuda');return
    stages={x['id']:x for x in queue()['stages']}
    need(a.stage in stages and all([a.pack,a.pack_sha,a.model,a.model_manifest,a.model_manifest_sha,a.out]),'ARGS')
    s=stages[a.stage];cap=a.seconds if a.seconds is not None else s['seconds']
    need(0<cap<=s['seconds'] and 0<a.max_steps<=10000,'BUDGET')
    need((s['initial']=='base' and not a.initial_adapter) or (s['initial']!='base' and a.initial_adapter and a.initial_sha),'INITIAL_ADAPTER_REQUIRED')
    rows=checked_pack(a.pack,a.pack_sha,s);verify_model(a.model,a.model_manifest,a.model_manifest_sha)
    os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
    import torch
    from transformers import AutoModelForCausalLM,AutoTokenizer
    from safetensors.torch import save_file,load_file
    tok=AutoTokenizer.from_pretrained(a.model,local_files_only=True,trust_remote_code=False)
    model_rows=[]
    for row in rows:
        m=row['messages']
        # Use exact local tokenizer template; strict assistant token prefix.
        prompt=tok.apply_chat_template(m[:-1],tokenize=True,add_generation_prompt=True,return_dict=False,enable_thinking=False)
        full=tok.apply_chat_template(m,tokenize=True,add_generation_prompt=False,return_dict=False,enable_thinking=False)
        need(isinstance(prompt,list) and isinstance(full,list) and 0<len(prompt)<len(full)<=512 and full[:len(prompt)]==prompt,'TOKEN_PREFIX_OR_LENGTH')
        model_rows.append((full,[-100]*len(prompt)+full[len(prompt):]))
    a.out.mkdir(parents=True,exist_ok=False)
    ledger={'stage':a.stage,'packSHA256':a.pack_sha,'modelManifestSHA256':a.model_manifest_sha,'capSeconds':cap,'stepSeconds':0.,'steps':0,'rows':len(rows),'status':'STARTED','qualification':'NOT_QUALIFIED'}
    save(a.out/'receipt.json',ledger)
    locks=[pathlib.Path.home()/'.cache/v100-shared-lease/lease.lock',pathlib.Path.home()/'.cache/domain-harness/v100-smoke.lock']
    try:
        with contextlib.ExitStack() as es:
            for p in locks:
                f=es.enter_context(p.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.used,memory.total','--format=csv,noheader,nounits'],text=True).strip().splitlines()
            need(len(gpu)==1 and 'V100' in gpu[0] and int(gpu[0].split(',')[1])<100,'GPU_BUSY_OR_WRONG_DEVICE')
            need(torch.cuda.is_available() and torch.cuda.get_device_capability(0)==(7,0),'SM70')
            torch.manual_seed(56)
            model=AutoModelForCausalLM.from_pretrained(a.model,local_files_only=True,trust_remote_code=False,torch_dtype=torch.float16,attn_implementation='eager').to('cuda')
            need(model.config.model_type=='llama','MODEL_ARCH')
            model.requires_grad_(False);model.config.use_cache=False;model.train()
            # Last 8 decoder layers only for first bounded V100 recipe.
            layers=model.model.layers;need(len(layers)==42,'LAYER_COUNT')
            wrappers={}
            for i in range(len(layers)-8,len(layers)):
                for name,base in list(layers[i].named_modules()):
                    if name.split('.')[-1] not in s['modules']:continue
                    need(isinstance(base,torch.nn.Linear),'LINEAR_MODULE')
                    parent,key=name.rsplit('.',1);m=make_lora(torch)(base,s['rank']);setattr(layers[i].get_submodule(parent),key,m);wrappers[f'{i}.{name}']=m
            need(bool(wrappers),'NO_LORA_TARGETS')
            params={f'{k}.{n}':getattr(m,n) for k,m in wrappers.items() for n in ('a','b')}
            if a.initial_adapter:
                need(sha(a.initial_adapter)==a.initial_sha,'INITIAL_ADAPTER_HASH')
                previous=load_file(str(a.initial_adapter))
                need(set(previous)==set(params),'ADAPTER_LAYOUT')
                with torch.no_grad():
                    for k,v in params.items():need(previous[k].shape==v.shape,'ADAPTER_SHAPE');v.copy_(previous[k])
            model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False});model.enable_input_require_grads()
            opt=torch.optim.AdamW(list(params.values()),lr=1e-4,weight_decay=.01)
            scaler=torch.amp.GradScaler('cuda',init_scale=128.)
            initial={k:v.detach().cpu().clone() for k,v in params.items()}
            rng=random.Random(56);last=0.;losses=[]
            for epoch in range(s['max_epochs']):
                indices=list(range(len(model_rows)));rng.shuffle(indices)
                for i in indices:
                    # Avoid starting a new step near the stage cap; single step may overrun prediction.
                    if ledger['steps']>=a.max_steps or ledger['stepSeconds']+max(5.,last*2)>cap:break
                    seq,label=model_rows[i];x=torch.tensor([seq],device='cuda');y=torch.tensor([label],device='cuda')
                    torch.cuda.synchronize();t=time.monotonic()
                    try:
                        opt.zero_grad(set_to_none=True)
                        with torch.autocast('cuda',dtype=torch.float16):loss=model(input_ids=x,labels=y).loss
                        need(bool(torch.isfinite(loss)),'NONFINITE_LOSS')
                        before=scaler.get_scale();scaler.scale(loss).backward();scaler.unscale_(opt)
                        torch.nn.utils.clip_grad_norm_(list(params.values()),1.,error_if_nonfinite=True)
                        scaler.step(opt);scaler.update()
                    finally:
                        try:torch.cuda.synchronize()
                        finally:
                            last=time.monotonic()-t;ledger['stepSeconds']+=last
                            save(a.out/'receipt.json',ledger)
                    need(scaler.get_scale()>=before,'SKIPPED_UPDATE')
                    ledger['steps']+=1;losses.append(float(loss.detach()))
                    ledger['lastLoss']=losses[-1];ledger['peakAllocatedMiB']=torch.cuda.max_memory_allocated()/(1<<20);ledger['peakReservedMiB']=torch.cuda.max_memory_reserved()/(1<<20)
                    save(a.out/'receipt.json',ledger)
                    need(ledger['stepSeconds']<=cap,'TRAINING_BUDGET_OVERRUN')
                if ledger['steps']>=a.max_steps or ledger['stepSeconds']+max(5.,last*2)>cap:break
            need(ledger['steps']>0 and any(not torch.equal(v.detach().cpu(),initial[k]) for k,v in params.items()),'NO_PARAMETER_UPDATE')
            save_file({k:v.detach().cpu().contiguous() for k,v in params.items()},str(a.out/'adapter.safetensors'))
            ledger.update(status='ACTUAL_INTERNAL_LORA_STAGE_COMPLETE',adapterSHA256=sha(a.out/'adapter.safetensors'),parameters=sum(x.numel() for x in params.values()),trainedLayers=8,lossFirst=losses[0],lossLast=losses[-1],evaluation='NOT_RUN',promotion='NONE')
            save(a.out/'receipt.json',ledger)
            del opt,model,params,wrappers;torch.cuda.empty_cache()
    except BaseException as e:
        ledger.update(status='HOLD_FAILED_ATTEMPT_NO_RETRY',error=type(e).__name__+': '+str(e));save(a.out/'receipt.json',ledger);raise
if __name__=='__main__':
    def stop(*_):raise KeyboardInterrupt('TERMINATION_REQUEST')
    signal.signal(signal.SIGTERM,stop)
    main()
