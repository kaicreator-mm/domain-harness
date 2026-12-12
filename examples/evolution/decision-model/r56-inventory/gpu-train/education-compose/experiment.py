import pathlib,sys,json,contextlib,fcntl,time,subprocess,re,math
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
sys.path.insert(0,str(root.parent/'education-pilot'))
from metrics import FIELDS
from baseline import predict
from panel import FIT,PANEL
from segment import spans
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import save_file,load_file
def atom(s):
    return re.sub(r'^(please |请)', '',re.split(r'[:：]',s,maxsplit=1)[-1].strip(),flags=re.I).rstrip('.。?!？')
def main():
    torch.manual_seed(56013);torch.set_num_threads(2);t=time.monotonic()
    out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    tr=root.parent/'education-pilot'/'train.jsonl'
    need(sha(tr)=='f6c57e319ce91de374557ef8d4025f11cdd4fd85332e5807f31dcd014fedfae7','TRAIN_PIN')
    fit=[json.loads(s) for s in tr.read_text().splitlines()][:768]
    need(len(fit)==768 and all('-fit-' in r['group'] for r in fit),'SPLIT')
    pairs=set((6 if a['target']['ask'] else FIELDS.index(a['target']['focus'][0]),atom(a['question']),atom(b['question'])) for a,b in zip(fit[::2],fit[1::2]) if a['slice'] in ('single','ask'))
    pairs=sorted(pairs|{(k,a,b) for k,v in enumerate(FIT) for a,b in v})
    texts=[(k,s) for k,a,b in pairs for s in (a,b)]
    need(len(pairs)==54,'FIT_PAIRS')
    (out/'fit-data.json').write_text(json.dumps(pairs,ensure_ascii=False,indent=2))
    with contextlib.ExitStack() as es:
        for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
            f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100,'GPU_BUSY')
        need(torch.cuda.get_device_capability(0)==(7,0),'SM70')
        model=base/'r56-cpm2-fp16-42433e90';verify_model(model,model.with_suffix('.manifest.json'),'3a66f0da302fb61c4b5d186c06fd474065e683ffd5adf79371dbb2b777021844')
        need(sha(P(sys.prefix)/'requirements.lock')=='337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2','ENV')
        tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
        m=AutoModelForCausalLM.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager')
        need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH');m.model.layers=torch.nn.ModuleList(list(m.model.layers)[:34]);m.config.num_hidden_layers=34;m.requires_grad_(False);m.to('cuda').eval()
        pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
        def pack(ss):
            ids=[tok.apply_chat_template([{'role':'system','content':'Classify the requested tutoring assistance, not its answer.'},{'role':'user','content':s}],tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False) for s in ss]
            lens=torch.tensor([len(q) for q in ids],device='cuda');w=int(lens.max());need(w<=256,'TOKEN')
            q=torch.tensor([v+[pad]*(w-len(v)) for v in ids],device='cuda');mask=(torch.arange(w,device='cuda')[None,:]<lens[:,None]).long();return q,mask,lens
        def enc(p):
            q,mask,lens=p
            z=m.model(input_ids=q,attention_mask=mask,use_cache=False).last_hidden_state.float()
            return torch.nn.functional.normalize(z[torch.arange(len(q),device='cuda'),lens-1],dim=1)
        def features(ss):
            with torch.no_grad():return torch.cat([enc(pack(ss[i:i+16])) for i in range(0,len(ss),16)])
        old=base/'r56-education-atomic01'/'CE.safetensors';need(sha(old)=='067d815d8c811342f2c12ca05cd1eea9d92b23a9e76114873ba65d516521b560','HEAD_PIN')
        state=load_file(str(old));y=torch.tensor([k for k,s in texts],device='cuda');ss=[s for k,s in texts];x=features(ss)
        h=torch.nn.Linear(x.shape[-1],7,device='cuda');h.load_state_dict(state)
        opt=torch.optim.AdamW(h.parameters(),lr=.003,weight_decay=.01)
        gen=torch.Generator().manual_seed(56013);batches=[torch.randperm(len(ss),generator=gen).split(12) for _ in range(3)]
        updates=0
        for epoch in batches:
            for ix in epoch:
                opt.zero_grad();loss=torch.nn.functional.cross_entropy(h(x[ix]),y[ix]);need(bool(torch.isfinite(loss)),'LOSS');loss.backward();opt.step();updates+=1
        head={k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()};save_file(head,str(out/'head.safetensors'))
        # New atomic CE objective, one matched suffix4 rank8 arm from same initial head.
        h.load_state_dict(state);params={}
        for i in range(30,34):
            layer=m.model.layers[i]
            for name,b in list(layer.named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);w=make_lora(torch)(b,8);setattr(layer.get_submodule(par),key,w)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(w,n)
        need(len(params)==24,'LORA_LAYOUT')
        opt=torch.optim.AdamW([{'params':list(params.values()),'lr':5e-5},{'params':list(h.parameters()),'lr':.003}],weight_decay=.01)
        torch.cuda.reset_peak_memory_stats();nfit=0
        for epoch in batches:
            for ix in epoch:
                opt.zero_grad(set_to_none=True);z=enc(pack([ss[i] for i in ix.tolist()]))
                loss=torch.nn.functional.cross_entropy(h(z),y[ix]);need(bool(torch.isfinite(loss)),'LOSS');(loss*64).backward()
                with torch.no_grad():
                    grads=[v.grad for v in list(params.values())+list(h.parameters())];need(all(g is not None and g.dtype==torch.float32 for g in grads),'GRAD')
                    for g in grads:g.div_(64)
                    norm=float(torch.linalg.vector_norm(torch.stack([torch.linalg.vector_norm(g,dtype=torch.float64) for g in grads])));need(math.isfinite(norm),'GRAD_FINITE')
                    for g in grads:g.mul_(min(1.,1./(norm+1e-6)))
                opt.step();nfit+=1;need(torch.cuda.max_memory_reserved()/(1<<20)<14336 and time.monotonic()-t<270,'BUDGET')
        tensors={k:v.detach().cpu().contiguous() for k,v in params.items()}
        need(any(bool(v.abs().any()) for k,v in tensors.items() if k.endswith('.b')),'ACTUAL_UPDATE')
        tensors.update({'head.'+k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()});save_file(tensors,str(out/'adapter.safetensors'))
        # Fresh utterances accessed only after fitting. No prior dev or atomic diagnostic used.
        cases=[(set(ks),s) for ks,a,b in PANEL for s in (a,b)]
        need(not {s.casefold() for _,s in texts}&{s.casefold() for _,s in cases},'OVERLAP')
        parts=[spans(s) for _,s in cases];flat=[s for pp in parts for s in pp]
        need(bool(flat),'SPANS')
        def classes(z):return h(z).argmax(-1).cpu().tolist()
        def assemble(cs):
            pred=[];j=0
            for pp in parts:pred.append(set(cs[j:j+len(pp)])-{6});j+=len(pp)
            need(j==len(cs),'SPAN_COUNT');return pred
        acls=classes(features(flat));adapt=assemble(acls)
        with torch.no_grad():
            for k,v in params.items():
                if k.endswith('.b'):v.zero_()
        h.load_state_dict(head);frozencls=classes(features(flat));frozen=assemble(frozencls)
        h.load_state_dict(state);oldcls=classes(features(flat));oldpred=assemble(oldcls)
        whole=classes(features([s for _,s in cases]));whole=[{k}-{6} for k in whole]
        def d0(s):return {FIELDS.index(k) for k in predict(s)['focus']}
        d0full=[d0(s) for _,s in cases];d0seg=[set().union(*(d0(s) for s in pp)) for pp in parts]
        hybrid=[]
        for s,k in zip(flat,frozencls):
            d=d0(s);hybrid.append(d if len(d)==1 else ({k}-{6}))
        hp=[];j=0
        for pp in parts:hp.append(set().union(*hybrid[j:j+len(pp)]));j+=len(pp)
        metrics={}
        for name,pr in [('D0_full',d0full),('D0_segment',d0seg),('old_atomic',oldpred),('CE_head',frozen),('CE_LoRA',adapt),('whole_old_head',whole),('D0_first_CE_fallback',hp)]:
            metrics[name]={'exact':sum(p==k for p,(k,s) in zip(pr,cases)),'rows':len(cases),'fp':sum(len(p-k) for p,(k,s) in zip(pr,cases)),'fn':sum(len(k-p) for p,(k,s) in zip(pr,cases)),'falseAsk':sum(not p and bool(k) for p,(k,s) in zip(pr,cases))}
        (out/'predictions.json').write_text(json.dumps([{'question':s,'truth':sorted(k),'spans':pp,'head':sorted(f),'lora':sorted(a),'hybrid':sorted(b)} for (k,s),pp,f,a,b in zip(cases,parts,frozen,adapt,hp)],ensure_ascii=False,indent=2))
        summary={'scope':'AUTHOR_DIAGNOSTIC_FRESH_UTTERANCES_REAL_SEGMENTATION','fitPairs':len(pairs),'headUpdates':updates,'loraUpdates':nfit,'backboneAdapterTensors':len(params),'diagnosticRows':len(cases),'spans':len(flat),'metrics':metrics,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'seconds':time.monotonic()-t}
        (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
