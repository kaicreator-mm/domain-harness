"""Frozen depth/representation study; fit-only grouped cross-validation."""
import pathlib,sys,json,re,time,contextlib,fcntl,subprocess,collections
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import save_file
FIELDS=('concept_explanation','worked_example','practice_question','answer_feedback','learning_plan','knowledge_check')
def atom(s):
    return re.sub(r'^(please |请)', '',re.split(r'[:：]',s,maxsplit=1)[-1].strip(),flags=re.I).rstrip('.。?!？')
def main():
    torch.manual_seed(56021);torch.set_num_threads(2);t=time.monotonic()
    out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    tr=root.parent/'education-pilot'/'train.jsonl'
    need(sha(tr)=='f6c57e319ce91de374557ef8d4025f11cdd4fd85332e5807f31dcd014fedfae7','TRAIN_PIN')
    rows=[json.loads(s) for s in tr.read_text().splitlines()][:768]
    need(len(rows)==768 and all('-fit-' in r['group'] for r in rows),'FIT_ONLY')
    pairs=set()
    for a,b in zip(rows[::2],rows[1::2]):
        need(a['group']==b['group'] and a['target']==b['target'],'PAIR')
        if a['slice'] in ('single','ask'):
            pairs.add((6 if a['target']['ask'] else FIELDS.index(a['target']['focus'][0]),atom(a['question']),atom(b['question'])))
    pairs=sorted(pairs);need(len(pairs)==26,'PAIRS')
    counts=collections.Counter(k for k,a,b in pairs);need(min(counts.values())>=2,'CLASS_COVERAGE')
    (out/'fit-pairs.json').write_text(json.dumps(pairs,ensure_ascii=False,indent=2))
    depths=[18,26,34,42];results={}
    with contextlib.ExitStack() as es:
        for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
            f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100,'GPU_BUSY')
        need(torch.cuda.get_device_capability(0)==(7,0),'SM70')
        model=base/'r56-cpm2-fp16-42433e90'
        verify_model(model,model.with_suffix('.manifest.json'),'3a66f0da302fb61c4b5d186c06fd474065e683ffd5adf79371dbb2b777021844')
        need(sha(P(sys.prefix)/'requirements.lock')=='337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2','ENV')
        tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
        m=AutoModelForCausalLM.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager')
        need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH')
        all_layers=list(m.model.layers);m.requires_grad_(False);m.to('cuda').eval()
        pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
        ss=[s for _,a,b in pairs for s in (a,b)]
        batches=[]
        for i in range(0,len(ss),16):
            ids=[tok.apply_chat_template([{'role':'system','content':'Classify the requested tutoring assistance, not its answer.'},{'role':'user','content':s}],tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False) for s in ss[i:i+16]]
            lens=torch.tensor([len(q) for q in ids],device='cuda');w=int(lens.max());need(w<=256,'TOKEN')
            q=torch.tensor([v+[pad]*(w-len(v)) for v in ids],device='cuda')
            mask=(torch.arange(w,device='cuda')[None,:]<lens[:,None]).long()
            batches.append((q,mask,lens))
        def features():
            xx=[]
            with torch.no_grad():
                for q,mask,lens in batches:
                    z=m.model(input_ids=q,attention_mask=mask,use_cache=False).last_hidden_state.float()
                    xx.append(torch.nn.functional.normalize(z[torch.arange(len(q),device='cuda'),lens-1],dim=1))
            return torch.cat(xx)
        y=torch.tensor([k for k,a,b in pairs for _ in (0,1)],device='cuda')
        target=torch.nn.functional.one_hot(y,7).float()
        torch.cuda.reset_peak_memory_stats()
        for depth in depths:
            m.model.layers=torch.nn.ModuleList(all_layers[:depth]);m.config.num_hidden_layers=depth
            _=features();torch.cuda.synchronize()
            times=[]
            for _ in range(3):
                start=time.monotonic();x=features();torch.cuda.synchronize();times.append(time.monotonic()-start)
            need(bool(torch.isfinite(x).all()),'FINITE')
            # Matched leave-one-bilingual-family-out ridge, no fold label leakage.
            pred=[];lam=.01
            for i in range(len(pairs)):
                mask=torch.ones(len(y),device='cuda',dtype=torch.bool);mask[2*i:2*i+2]=False
                a=x[mask];b=target[mask];mu=a.mean(0);ym=b.mean(0);a=a-mu
                w=a.T@torch.linalg.solve(a@a.T+lam*torch.eye(len(a),device='cuda'),b-ym)
                z=(x[2*i:2*i+2]-mu)@w+ym
                pred.extend(z.argmax(1).cpu().tolist())
            truth=y.cpu().tolist()
            # Full fit is archived only as research, not a generalization score.
            mu=x.mean(0);ym=target.mean(0);a=x-mu
            w=a.T@torch.linalg.solve(a@a.T+lam*torch.eye(len(a),device='cuda'),target-ym)
            save_file({'weight':w.T.cpu().contiguous(),'bias':(ym-mu@w).cpu().contiguous()},str(out/f'depth-{depth}.safetensors'))
            results[str(depth)]={'exact':sum(a==b for a,b in zip(pred,truth)),'rows':len(truth),'bothCorrectPairs':sum(pred[i:i+2]==truth[i:i+2] for i in range(0,len(truth),2)),'pairAgreement':sum(pred[i]==pred[i+1] for i in range(0,len(pred),2)),'predictions':pred,'medianEncodeSeconds':sorted(times)[1],'ridgeFits':len(pairs)+1}
        peak=torch.cuda.max_memory_reserved()/(1<<20);need(peak<14336,'VRAM')
    summary={'scope':'FIT_ONLY_GROUPED_DEPTH_RESEARCH_NOT_INDEPENDENT','pairs':len(pairs),'classCounts':dict(counts),'results':results,'backboneUpdates':0,'ridgeFits':4*(len(pairs)+1),'peakReservedMiB':peak,'seconds':time.monotonic()-t,'memoryNote':'all42 weights resident; no depth-specific resident memory claim'}
    (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
