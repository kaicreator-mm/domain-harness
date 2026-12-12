"""Single independent GPU arm; train-only, no evaluation, no retry."""
import sys,os,pathlib,json,time,random,math,signal,subprocess,contextlib,fcntl
P=pathlib.Path
ROOT=P(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from train import need,sha,save,verify_model,make_lora
sys.path.insert(0,str(ROOT.parent/'stability'))
from stable_amp import StableScale
from structured import joint_nll
from contracts import DOMAINS,PARENT,REPAIR,CORPUS_PINS
def sha256_text(s):
    import hashlib
    return hashlib.sha256(s.encode()).hexdigest()
def main():
    need(len(sys.argv)==5,'ARGS arm cap corpus out')
    aid,cap,corpus,out=sys.argv[1],float(sys.argv[2]),P(sys.argv[3]),P(sys.argv[4])
    plan=json.loads((ROOT.parent/'overnight/plan.json').read_bytes());s=next(x for x in plan['stages'] if x['id']=='mlp-factor')
    need(aid=='shared' and 0<cap<=360,'SCOPE')
    need(sha(P(sys.prefix)/'requirements.lock')==plan['environment_lock_sha256'],'ENV_PIN')
    base=P.home()/'.cache/domain-harness/v01110'
    initial_path=base/'r56-inventory-unattended01/mlp-factor/adapter.safetensors'
    repair_path=base/'r56-repair-transfer01/transfer/adapter.safetensors'
    need(sha(initial_path)==PARENT and sha(repair_path)==REPAIR,'INITIAL_PIN')
    s=dict(s,lr=5e-5)
    need(not out.exists(),'ALREADY_ATTEMPTED')
    model=base/'r56-cpm2-fp16-42433e90';manifest=model.with_suffix('.manifest.json')
    verify_model(model,manifest,plan['model_manifest_sha256'])
    rows=[json.loads(x) for x in corpus.read_text().splitlines()]
    need(len(rows)==1028 and len({r['id'] for r in rows})==1028,'CORPUS_ROWS')
    need(all(r['domain']==('inventory' if i%4<2 else 'repair') for i,r in enumerate(rows)),'ORDER')
    for r in rows:
        z=r['target'];F=DOMAINS[r['domain']][0];need(type(z['ask']) is bool and z['ask']==(not z['focus']) and set(z['focus'])<=set(F) and len(set(z['focus']))==len(z['focus']),'TARGET')
    out.mkdir(parents=True,exist_ok=False)
    rec={'stage':aid,'status':'PREPARING','actualTrainingSeconds':0.,'updates':0,'capSeconds':cap,'corpusSHA256':sha(corpus),'objective':'dual-head-valid-state-nll','modelManifestSHA256':plan['model_manifest_sha256'],'qualification':'NOT_QUALIFIED','initialAdapterSHA256':PARENT,'repairHeadSHA256':REPAIR,'optimizer':'FRESH_NOT_RESUME','attempted':0,'skipped':0,'overflowEvents':[],'scale':128.,'domainUpdates':{'inventory':0,'repair':0},'recipe':'SHARED_LORA_DUAL_HEAD_REPLAY'}
    save(out/'receipt.json',rec)
    try:
        import torch
        from transformers import AutoModelForCausalLM,AutoTokenizer
        from safetensors.torch import save_file,load_file
        tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
        # tokenize lazily with a per-stage bounded cache, outside training timer
        def enc(r):
            F,SYSTEM=DOMAINS[r['domain']]
            messages=[{'role':'system','content':SYSTEM},{'role':'user','content':r['question']}]
            pr=tok.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
            z=r['target'];y=[int(z['ask'])]+[int(f in z['focus']) for f in F]
            need(isinstance(pr,list) and 0<len(pr)<=512,'PROMPT_TOKENS')
            if s['objective']=='factor':return pr,y,r['domain']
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
            heads={d:torch.nn.Linear(m.config.hidden_size,7,device='cuda',dtype=torch.float32) for d in DOMAINS}
            state=load_file(str(initial_path));repair=load_file(str(repair_path))
            need(set(state)==set(repair)==set(params)|{'head.weight','head.bias'},'INITIAL_LAYOUT')
            with torch.no_grad():
                for k,v in params.items():
                    need(state[k].shape==v.shape and state[k].dtype==v.dtype and bool(torch.isfinite(state[k]).all()),'TENSOR')
                    v.copy_(state[k])
                for d,h in heads.items():
                    source=state if d=='inventory' else repair
                    h.weight.copy_(source['head.weight']);h.bias.copy_(source['head.bias'])
                    params.update({d+'.head.weight':h.weight,d+'.head.bias':h.bias})
            m.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False});m.enable_input_require_grads()
            groups=[{'params':[v for k,v in params.items() if '.head.' not in k],'lr':s['lr']},{'params':[v for k,v in params.items() if '.head.' in k],'lr':.0002}]
            opt=torch.optim.AdamW(groups,weight_decay=.01)
            scaler=StableScale()
            initial={k:v.detach().cpu().clone() for k,v in params.items()}
            rec['status']='TRAINING';rec['parameters']=sum(v.numel() for v in params.values());save(out/'receipt.json',rec)
            rng=random.Random(56);last=0.;lastsave=0.;lastck=0.
            def checkpoint():
                tmp=out/'adapter.tmp.safetensors'
                tensors={k:v.detach().cpu().contiguous() for k,v in params.items()}
                need(all(bool(torch.isfinite(v).all()) for v in tensors.values()),'NONFINITE_PARAMETER')
                save_file(tensors,str(tmp))
                tmp.replace(out/'adapter.safetensors')
                rec['adapterSHA256']=sha(out/'adapter.safetensors');rec['checkpointUpdates']=rec['updates'];rec['checkpointTrainingSeconds']=rec['actualTrainingSeconds'];save(out/'receipt.json',rec)
            stop=False
            for epoch in range(1):
                order=list(range(len(data))) # preserve prebuilt balanced blocks and bilingual pairs
                for i in order:
                    if rec['attempted']>=1028 or rec['actualTrainingSeconds']+max(5.,last*2)>cap:stop=True;break
                    ids,label,domain=data[i];x=torch.tensor([ids],device='cuda')
                    y=torch.tensor(label,device='cuda',dtype=torch.float32)
                    torch.cuda.synchronize();start=time.monotonic()
                    rec['attempted']+=1
                    try:
                        opt.zero_grad(set_to_none=True)
                        with torch.autocast('cuda',dtype=torch.float16):
                            h=m.model(input_ids=x,use_cache=False).last_hidden_state[0,-1].float()
                        with torch.autocast('cuda',enabled=False):
                            logits=heads[domain](h);loss=joint_nll(torch,logits.unsqueeze(0),y.unsqueeze(0))
                        step=scaler.step(torch,opt,params,loss)
                    finally:
                        try:torch.cuda.synchronize()
                        finally:last=time.monotonic()-start;rec['actualTrainingSeconds']+=last
                    rec['scale']=step['scaleAfter']
                    rec['lastLoss']=float(loss.detach());rec['epoch']=epoch+1
                    if step['updated']:rec['updates']+=1;rec['domainUpdates'][domain]+=1;rec['lastFiniteGradNorm']=step['norm']
                    else:
                        rec['skipped']+=1;rec['overflowEvents'].append({'row':rows[i]['id'],'attempt':rec['attempted'],**step})
                        save(out/'receipt.json',rec)
                        need(scaler.consecutive<4 and scaler.skipped<=32 and (rec['attempted']<100 or scaler.skipped/rec['attempted']<=.05),'OVERFLOW_LIMIT')
                    rec['peakReservedMiB']=torch.cuda.max_memory_reserved()/(1<<20)
                    need(rec['peakReservedMiB']<=14336,'MEMORY_HEADROOM')
                    need(rec['actualTrainingSeconds']<=cap,'BUDGET_OVERRUN')
                    if rec['actualTrainingSeconds']-lastsave>=5:
                        save(out/'receipt.json',rec);lastsave=rec['actualTrainingSeconds']
                    if rec['actualTrainingSeconds']-lastck>=60:
                        checkpoint();lastck=rec['actualTrainingSeconds']
                if stop:break
            need(rec['updates']>0 and any(not torch.equal(v.detach().cpu(),initial[k]) for k,v in params.items()),'NO_UPDATE')
            checkpoint()
            rec.update(status='COMPLETE',termination='BUDGET_OR_STEP_LIMIT' if stop else 'DATA_EPOCH_LIMIT',evaluation='MATCHED_AUTHOR_DIAGNOSTIC_PENDING',promotion='NONE')
            save(out/'receipt.json',rec);print(json.dumps(rec),flush=True)
    except BaseException as e:
        rec.update(status='FAILED_NO_RETRY',error=type(e).__name__+': '+str(e));save(out/'receipt.json',rec);raise
if __name__=='__main__':
    signal.signal(signal.SIGTERM,lambda *_:(_ for _ in ()).throw(KeyboardInterrupt('TERMINATION')))
    main()
