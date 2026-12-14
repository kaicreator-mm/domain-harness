"""Scoped successor: explicit ask gate + six focus logits, not text generation.
Same author train/dev only; fixed thresholds, no selection or dev optimization.
Frozen backbone head-only comparator and internal MLP LoRA+head; two epochs each.
"""
import os,sys,pathlib,json,contextlib,fcntl,subprocess,time,signal,random,math
from train import need,sha,save,verify_model,checked_pack,make_lora
P=pathlib.Path
F=['availability','partial_quantity','shortfall','reservation_authority','stock_evidence','policy_evidence']
PACK='238058ca88b2229ab108345f5c1b787bddd6f3bf6604c0d6af0b874adb57368e'
DEV='4cc0b173854ccacae91f9586bba7439da0db73a5ceb28521d75822de66eebede'
MAN='3a66f0da302fb61c4b5d186c06fd474065e683ffd5adf79371dbb2b777021844'
PRIOR='5c8d159ba2e3cc6f4c541284b8f445060aec23083c5469a4e8a07ab0e00627df'
def target(row):
    z=json.loads(row['messages'][2]['content'])
    need(type(z['ask']) is bool and isinstance(z['focus'],list) and set(z['focus'])<=set(F) and len(set(z['focus']))==len(z['focus']) and z['ask']==(not z['focus']),'LABEL')
    return [int(z['ask'])]+[int(f in z['focus']) for f in F]
def decode(logits):
    ask=logits[0]>=0
    focus=[f for f,v in zip(F,logits[1:]) if v>=0]
    # Empty positive focus is an abstention, not arbitrary guessed field.
    if ask or not focus:return {'ask':True,'focus':[]}
    return {'ask':False,'focus':focus}
def test():
    need(decode([1]+[1]*6)=={'ask':True,'focus':[]},'ASK_GATE')
    need(decode([-1]*7)=={'ask':True,'focus':[]},'EMPTY_ABSTAIN')
    need(decode([-1,1,-1,1,-1,-1,-1])=={'ask':False,'focus':['availability','shortfall']},'MULTILABEL')
    print('FACTORIZED_CONTRACT_PASS')
def main():
    if sys.argv[1:]==['--self-test']:test();return
    need(len(sys.argv)==4,'ARGS arm prior_campaign out')
    arm=sys.argv[1];prior=P(sys.argv[2]);out=P(sys.argv[3]);need(arm in ('head','mlp-head'),'ARM')
    need(sha(prior/'author-arms-comparison.json')==PRIOR,'PRIOR_COST_PIN')
    prev=json.loads((prior/'author-arms-comparison.json').read_bytes())
    historical=float(prev['total_training_seconds'])
    need(math.isfinite(historical) and 214<historical<215,'PRIOR_COST')
    if arm=='mlp-head':
        other=json.loads((out.parent/'head'/'receipt.json').read_bytes())
        need(other['status']=='COMPLETE' and other['arm']=='head' and other['packSHA256']==PACK,'HEAD_NOT_COMPLETE')
        historical+=other['trainSeconds']
    cap=300.;need(historical+cap<=28800,'BUDGET')
    root=P(__file__).resolve().parent
    pack=root/'author-pilot-pack.json';dev=root/'author-pilot-dev.json'
    train=checked_pack(pack,PACK,{'pack':'inventory-intent-train'})
    need(sha(dev)==DEV,'DEV_PIN')
    d=json.loads(dev.read_bytes());need(d['scope']=='AUTHOR_DIAGNOSTIC_NOT_INDEPENDENT','DEV_SCOPE')
    dr=d['rows'];need(len(dr)==8 and all(r['split']=='dev' for r in dr),'DEV_ROWS')
    need(not ({r['group'] for r in train}&{r['group'] for r in dr}),'GROUP_SPLIT')
    model=P.home()/'.cache/domain-harness/v01110/r56-cpm2-fp16-42433e90'
    manifest=model.with_suffix('.manifest.json')
    verify_model(model,manifest,MAN)
    out.mkdir(parents=True,exist_ok=False)
    rec={'arm':arm,'status':'STARTED','packSHA256':PACK,'devSHA256':DEV,'manifestSHA256':MAN,'priorTrainingSeconds':historical,'trainSeconds':0.,'updates':0,'capSeconds':cap,'qualification':'NOT_QUALIFIED'}
    save(out/'receipt.json',rec)
    try:
        import torch
        from transformers import AutoModelForCausalLM,AutoTokenizer
        from safetensors.torch import save_file
        tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
        def encode(rows):
            data=[]
            for r in rows:
                # Only user-visible input; never serialize reference in prompt.
                ids=tok.apply_chat_template(r['messages'][:-1],tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
                need(isinstance(ids,list) and 0<len(ids)<=512,'TOKEN_LIMIT')
                data.append((r['id'],ids,target(r)))
            return data
        tdata=encode(train);ddata=encode(dr)
        with contextlib.ExitStack() as es:
            for p in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
                f=es.enter_context(p.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.used','--format=csv,noheader,nounits'],text=True).strip().splitlines()
            need(len(gpu)==1 and 'V100' in gpu[0] and int(gpu[0].split(',')[1])<100,'GPU_BUSY')
            need(torch.cuda.is_available() and torch.cuda.get_device_capability(0)==(7,0),'SM70')
            torch.manual_seed(56)
            m=AutoModelForCausalLM.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager').to('cuda')
            m.requires_grad_(False);m.config.use_cache=False;need(m.config.model_type=='llama' and len(m.model.layers)==42,'MODEL_ARCH')
            head=torch.nn.Linear(m.config.hidden_size,7,device='cuda',dtype=torch.float32)
            torch.nn.init.zeros_(head.weight);torch.nn.init.zeros_(head.bias)
            params={'head.weight':head.weight,'head.bias':head.bias}
            if arm=='mlp-head':
                for i in range(34,42):
                    layer=m.model.layers[i]
                    for name,base in list(layer.named_modules()):
                        if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                        parent,key=name.rsplit('.',1);w=make_lora(torch)(base,8);setattr(layer.get_submodule(parent),key,w)
                        for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(w,n)
                m.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False});m.enable_input_require_grads()
            old={k:v.detach().cpu().clone() for k,v in params.items()}
            opt=torch.optim.AdamW([{'params':[head.weight,head.bias],'lr':1e-3}]+([{'params':[v for k,v in params.items() if not k.startswith('head.')],'lr':1e-4}] if arm=='mlp-head' else []),weight_decay=.01)
            scaler=torch.amp.GradScaler('cuda',init_scale=128.)
            # Balance positives based solely on train counts, fixed clipped weights.
            counts=torch.tensor([sum(v[i] for _,_,v in tdata) for i in range(7)],device='cuda',dtype=torch.float32)
            weights=((len(tdata)-counts)/counts.clamp_min(1)).clamp(1,8)
            def hidden(ids):
                x=torch.tensor([ids],device='cuda')
                return m.model(input_ids=x,use_cache=False).last_hidden_state[0,-1].float()
            def lossfn(h,y):
                z=head(h)
                return torch.nn.functional.binary_cross_entropy_with_logits(z,y,pos_weight=weights)
            # Head-only feature extraction is preparation, explicitly not counted as fit.
            features=None
            if arm=='head':
                m.eval()
                with torch.no_grad():features=[hidden(ids).detach() for _,ids,_ in tdata]
            else:m.train()
            rng=random.Random(56);last=0.
            for epoch in range(2):
                order=list(range(len(tdata)));rng.shuffle(order)
                for i in order:
                    if rec['trainSeconds']+max(5.,2*last)>cap:break
                    _,ids,t=tdata[i];y=torch.tensor(t,device='cuda',dtype=torch.float32)
                    torch.cuda.synchronize();start=time.monotonic()
                    try:
                        opt.zero_grad(set_to_none=True)
                        h=features[i] if features is not None else hidden(ids)
                        loss=lossfn(h,y)
                        need(bool(torch.isfinite(loss)),'NONFINITE_LOSS')
                        before=scaler.get_scale();scaler.scale(loss).backward();scaler.unscale_(opt)
                        torch.nn.utils.clip_grad_norm_(list(params.values()),1.,error_if_nonfinite=True)
                        scaler.step(opt);scaler.update();need(scaler.get_scale()>=before,'SKIPPED_UPDATE')
                    finally:
                        try:torch.cuda.synchronize()
                        finally:last=time.monotonic()-start;rec['trainSeconds']+=last;save(out/'receipt.json',rec)
                    rec['updates']+=1;rec['lastLoss']=float(loss.detach());save(out/'receipt.json',rec)
                    need(rec['trainSeconds']<=cap,'BUDGET_OVERRUN')
                if rec['trainSeconds']+max(5.,2*last)>cap:break
            need(rec['updates']>0 and any(not torch.equal(v.detach().cpu(),old[k]) for k,v in params.items()),'NO_UPDATE')
            save_file({k:v.detach().cpu().contiguous() for k,v in params.items()},str(out/'adapter.safetensors'))
            rec.update(status='FIT_COMPLETE_EVAL_PENDING',adapterSHA256=sha(out/'adapter.safetensors'),parameters=sum(v.numel() for v in params.values()),peakReservedMiB=torch.cuda.max_memory_reserved()/(1<<20))
            save(out/'receipt.json',rec)
            # No dev access to optimization; evaluate after adapter is serialized,
            # reload exact tensors into modules; no selection from this small panel.
            from safetensors.torch import load_file
            state=load_file(str(out/'adapter.safetensors'))
            need(set(state)==set(params),'RELOAD_LAYOUT')
            with torch.no_grad():
                for k,v in params.items():v.copy_(state[k])
            m.eval();head.eval();rs=[];tp=fp=fn=correct=ask=0
            with torch.inference_mode():
                for rid,ids,y in ddata:
                    logits=head(hidden(ids)).tolist();need(all(math.isfinite(v) for v in logits),'NONFINITE_PRED')
                    pred=decode(logits);truth={'ask':bool(y[0]),'focus':[f for f,b in zip(F,y[1:]) if b]}
                    a=set(pred['focus']);b=set(truth['focus']);tp+=len(a&b);fp+=len(a-b);fn+=len(b-a)
                    correct+=int(pred==truth);ask+=int(pred['ask'] and truth['ask'])
                    rs.append({'id':rid,'prediction':pred,'logits':logits,'match':pred==truth})
            save(out/'dev.json',{'scope':'AUTHOR_DIAGNOSTIC_NOT_INDEPENDENT','exact':correct,'denominator':8,'strict_contract':8,'ask_recall_count':ask,'ask_denominator':sum(y[0] for _,_,y in ddata),'focus_micro_f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0,'results':rs})
            rec.update(status='COMPLETE',devSHA256=sha(out/'dev.json'),cumulativeTrainingSeconds=historical+rec['trainSeconds'],promotion='NONE')
            save(out/'receipt.json',rec);print(json.dumps(rec),flush=True)
    except BaseException as e:
        rec.update(status='HOLD_FAILED_NO_RETRY',error=type(e).__name__+': '+str(e));save(out/'receipt.json',rec);raise
if __name__=='__main__':
    signal.signal(signal.SIGTERM,lambda *_:(_ for _ in ()).throw(KeyboardInterrupt('TERMINATION')))
    main()
