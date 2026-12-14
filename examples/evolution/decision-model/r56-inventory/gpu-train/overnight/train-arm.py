"""Single independent GPU arm; train-only, no evaluation, no retry."""
import sys,os,pathlib,json,time,random,math,signal,subprocess,contextlib,fcntl
P=pathlib.Path
ROOT=P(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from train import need,sha,save,verify_model,make_lora
F=['availability','partial_quantity','shortfall','reservation_authority','stock_evidence','policy_evidence']
SYSTEM='Classify the requested inventory information, not the inventory facts. Return JSON with focus (a list from availability, partial_quantity, shortfall, reservation_authority, stock_evidence, policy_evidence), or ask=true and empty focus when the request cannot be resolved. Never predict stock, permission consumption, reservation or executable action.'
CORPUS='9691c85612ae141714e1569ce5c1cc47b836c74bb44dc1026bfb0ebde9e57bbf'
def main():
    need(len(sys.argv)==5,'ARGS arm cap corpus out')
    aid,cap,corpus,out=sys.argv[1],float(sys.argv[2]),P(sys.argv[3]),P(sys.argv[4])
    plan=json.loads((ROOT/'plan.json').read_bytes());s=next(x for x in plan['stages'] if x['id']==aid)
    need(0<cap<=s['cap'],'BUDGET');need(not out.exists(),'ALREADY_ATTEMPTED')
    model=P.home()/'.cache/domain-harness/v01110/r56-cpm2-fp16-42433e90';manifest=model.with_suffix('.manifest.json')
    need(sha(corpus)==CORPUS,'CORPUS_PIN');verify_model(model,manifest,plan['model_manifest_sha256'])
    rows=[json.loads(x) for x in corpus.read_text().splitlines()]
    need(len(rows)==31960 and len({r['id'] for r in rows})==31960,'CORPUS_ROWS')
    for r in rows:
        z=r['target'];need(type(z['ask']) is bool and z['ask']==(not z['focus']) and set(z['focus'])<=set(F) and len(set(z['focus']))==len(z['focus']),'TARGET')
    out.mkdir(parents=True,exist_ok=False)
    rec={'stage':aid,'status':'PREPARING','actualTrainingSeconds':0.,'updates':0,'capSeconds':cap,'corpusSHA256':CORPUS,'objective':s['objective'],'modelManifestSHA256':plan['model_manifest_sha256'],'qualification':'NOT_QUALIFIED'}
    save(out/'receipt.json',rec)
    try:
        import torch
        from transformers import AutoModelForCausalLM,AutoTokenizer
        from safetensors.torch import save_file
        tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
        # tokenize lazily with a per-stage bounded cache, outside training timer
        def enc(r):
            messages=[{'role':'system','content':SYSTEM},{'role':'user','content':r['question']}]
            pr=tok.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
            z=r['target'];y=[int(z['ask'])]+[int(f in z['focus']) for f in F]
            need(isinstance(pr,list) and 0<len(pr)<=512,'PROMPT_TOKENS')
            if s['objective']=='factor':return pr,y
            full=tok.apply_chat_template(messages+[{'role':'assistant','content':json.dumps(z,separators=(',',':'))}],tokenize=True,add_generation_prompt=False,enable_thinking=False,return_dict=False)
            need(isinstance(full,list) and len(pr)<len(full)<=512 and full[:len(pr)]==pr,'TOKEN_PREFIX')
            return full,[-100]*len(pr)+full[len(pr):]
        # Tokenize every record before acquiring GPU, so malformed corpus never
        # partially trains. Time and peak RSS here are not GPU training time.
        data=[enc(r) for r in rows]
        rec['tokenizedRows']=len(data);rec['maxSequenceTokens']=max(len(x[0]) for x in data)
        save(out/'receipt.json',rec)
        with contextlib.ExitStack() as es:
            for p in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
                f=es.enter_context(p.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.used,memory.total','--format=csv,noheader,nounits'],text=True).strip().splitlines()
            need(len(gpu)==1 and 'V100' in gpu[0] and int(gpu[0].split(',')[1])<100,'GPU_BUSY')
            need(torch.cuda.is_available() and torch.cuda.get_device_capability(0)==(7,0),'SM70')
            torch.manual_seed(56)
            m=AutoModelForCausalLM.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager').to('cuda')
            m.requires_grad_(False);m.config.use_cache=False;m.train()
            need(m.config.model_type=='llama' and len(m.model.layers)==42,'MODEL_ARCH')
            params={}
            for i in range(42-s['layers'],42):
                layer=m.model.layers[i]
                for name,base in list(layer.named_modules()):
                    if name.split('.')[-1] not in s['modules']:continue
                    need(isinstance(base,torch.nn.Linear),'MODULE_TYPE')
                    parent,key=name.rsplit('.',1);w=make_lora(torch)(base,s['rank']);setattr(layer.get_submodule(parent),key,w)
                    for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(w,n)
            need(bool(params),'EMPTY_ADAPTER')
            head=None
            if s['objective']=='factor':
                head=torch.nn.Linear(m.config.hidden_size,7,device='cuda',dtype=torch.float32)
                torch.nn.init.zeros_(head.weight);torch.nn.init.zeros_(head.bias)
                params.update({'head.weight':head.weight,'head.bias':head.bias})
                counts=torch.tensor([sum(y[i] for _,y in data) for i in range(7)],device='cuda',dtype=torch.float32)
                weights=((len(data)-counts)/counts.clamp_min(1)).clamp(1,8)
                weights[0]*=s['ask_weight']
            m.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False});m.enable_input_require_grads()
            groups=[{'params':[v for k,v in params.items() if not k.startswith('head.')],'lr':s['lr']}]
            if head is not None:groups.append({'params':[head.weight,head.bias],'lr':.001})
            opt=torch.optim.AdamW(groups,weight_decay=.01)
            scaler=torch.amp.GradScaler('cuda',init_scale=128.)
            initial={k:v.detach().cpu().clone() for k,v in params.items()}
            rec['status']='TRAINING';rec['parameters']=sum(v.numel() for v in params.values());save(out/'receipt.json',rec)
            rng=random.Random(56);last=0.;lastsave=0.;lastck=0.
            def checkpoint():
                tmp=out/'adapter.tmp.safetensors'
                save_file({k:v.detach().cpu().contiguous() for k,v in params.items()},str(tmp))
                tmp.replace(out/'adapter.safetensors')
                rec['adapterSHA256']=sha(out/'adapter.safetensors');rec['checkpointUpdates']=rec['updates'];rec['checkpointTrainingSeconds']=rec['actualTrainingSeconds'];save(out/'receipt.json',rec)
            stop=False
            for epoch in range(plan['max_epochs']):
                order=list(range(len(data)));rng.shuffle(order)
                for i in order:
                    if rec['updates']>=plan['max_updates_per_stage'] or rec['actualTrainingSeconds']+max(5.,last*2)>cap:stop=True;break
                    ids,label=data[i];x=torch.tensor([ids],device='cuda')
                    y=torch.tensor(label,device='cuda',dtype=torch.float32) if head is not None else torch.tensor([label],device='cuda')
                    torch.cuda.synchronize();start=time.monotonic()
                    try:
                        opt.zero_grad(set_to_none=True)
                        with torch.autocast('cuda',dtype=torch.float16):
                            if head is None:loss=m(input_ids=x,labels=y).loss
                            else:
                                h=m.model(input_ids=x,use_cache=False).last_hidden_state[0,-1].float()
                                logits=head(h).float();loss=torch.nn.functional.binary_cross_entropy_with_logits(logits,y,pos_weight=weights)
                        need(bool(torch.isfinite(loss)),'NONFINITE_LOSS')
                        before=scaler.get_scale();scaler.scale(loss).backward();scaler.unscale_(opt)
                        torch.nn.utils.clip_grad_norm_(list(params.values()),1.,error_if_nonfinite=True)
                        scaler.step(opt);scaler.update();need(scaler.get_scale()>=before,'SKIPPED_UPDATE')
                    finally:
                        try:torch.cuda.synchronize()
                        finally:last=time.monotonic()-start;rec['actualTrainingSeconds']+=last
                    rec['updates']+=1;rec['lastLoss']=float(loss.detach());rec['epoch']=epoch+1
                    rec['peakReservedMiB']=torch.cuda.max_memory_reserved()/(1<<20)
                    need(rec['peakReservedMiB']<=14336,'MEMORY_HEADROOM')
                    need(rec['actualTrainingSeconds']<=cap,'BUDGET_OVERRUN')
                    if rec['actualTrainingSeconds']-lastsave>=5:
                        save(out/'receipt.json',rec);lastsave=rec['actualTrainingSeconds']
                    if rec['actualTrainingSeconds']-lastck>=plan['checkpoint_train_interval_seconds']:
                        checkpoint();lastck=rec['actualTrainingSeconds']
                if stop:break
            need(rec['updates']>0 and any(not torch.equal(v.detach().cpu(),initial[k]) for k,v in params.items()),'NO_UPDATE')
            checkpoint()
            rec.update(status='COMPLETE',termination='BUDGET_OR_STEP_LIMIT' if stop else 'DATA_EPOCH_LIMIT',evaluation='DEFERRED_UNTIL_CAMPAIGN_END',promotion='NONE')
            save(out/'receipt.json',rec);print(json.dumps(rec),flush=True)
    except BaseException as e:
        rec.update(status='FAILED_NO_RETRY',error=type(e).__name__+': '+str(e));save(out/'receipt.json',rec);raise
if __name__=='__main__':
    signal.signal(signal.SIGTERM,lambda *_:(_ for _ in ()).throw(KeyboardInterrupt('TERMINATION')))
    main()
