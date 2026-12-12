"""Frozen representation capture for repair; one native model load per arm.
Separate train and development feature files; no parameter updates."""
import pathlib,sys,json,contextlib,fcntl,subprocess,time
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,save,verify_model,make_lora
sys.path.insert(0,str(root.parent/'repair-transfer'))
from evaluate import SYSTEM,CORPUS,PANEL,norm,PLAN
from metrics import FIELDS,score
from structured import STATES
PARENT='57e1a314988e08161f1a9de5b4456e474321cad67b1b934e7eef1aa9d1513bdc'
def main():
    depth,out=int(sys.argv[1]),P(sys.argv[2]);need(depth in (34,38,42),'DEPTH');arm='inventory'
    base=P.home()/'.cache/domain-harness/v01110'
    need((base/'r56-depth-readout01/state').read_text().strip()=='DEPTH_TERMINAL_NO_PROMOTION','PREDECESSOR')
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
        rec=json.loads((out.parent/'heads/receipt.json').read_bytes())[str(depth)]
        head=out.parent/'heads'/f'{depth}.safetensors'
        need(rec['depth']==depth and rec['trainRows']==514 and rec['headSHA256']==sha(head) and rec['trainFeatureSHA256']=='c726f8e2f76dbe0c6bb777786e53b24aa69f0dc8291bfa9005da7f8c1e303e88','HEAD')
        hs=load_file(str(head));need(hs['weight'].shape==(7,4096) and hs['bias'].shape==(7,),'HEAD_LAYOUT')
        entries=[]
        for r in ev:
            messages=[{'role':'system','content':SYSTEM},{'role':'user','content':r['question']}]
            ids=tok.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
            rendered=tok.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,enable_thinking=False)
            enc=tok(rendered,add_special_tokens=False,return_offsets_mapping=True)
            need(enc['input_ids']==ids and len(ids)<=512,'TOKEN_PARITY')
            q=r['question'];start=rendered.find(q);need(start>=0 and rendered.count(q)==1,'QUESTION_BINDING')
            ix=[i for i,(a,b) in enumerate(enc['offset_mapping']) if a<b and a<start+len(q) and b>start]
            need(bool(ix) and ix==list(range(ix[0],ix[-1]+1)),'QUESTION_SPAN')
            entries.append((ids,ix))
        def feature(h,ix):
            h=h[0].float();return torch.cat((h[-1],h[ix].mean(0)))/(2**.5)
        # Four fixed prefix witnesses, full graph first, then remove tail blocks.
        reference=[]
        with torch.inference_mode():
            for ids,ix in entries[:4]:
                y=m.model(input_ids=torch.tensor([ids],device='cuda'),use_cache=False,output_hidden_states=True)
                need(len(y.hidden_states)==43,'FULL_DEPTH')
                h=y.last_hidden_state if depth==42 else m.model.norm(y.hidden_states[depth])
                reference.append(feature(h,ix).cpu())
            del y,h
        # Mutate only this fresh process's in-memory layer list. Never write the model.
        m.model.layers=torch.nn.ModuleList(list(m.model.layers)[:depth]);m.config.num_hidden_layers=depth
        if hasattr(m.model,'config'):m.model.config.num_hidden_layers=depth
        need(len(m.model.layers)==depth,'TRUNCATION')
        del params,state
        torch.cuda.empty_cache()
        counts=[0]*depth;hooks=[]
        for i,layer in enumerate(m.model.layers):
            def count(module,args,result,i=i):counts[i]+=1
            hooks.append(layer.register_forward_hook(count))
        with torch.inference_mode():
            dif=[]
            for (ids,ix),ref in zip(entries[:4],reference):
                h=m.model(input_ids=torch.tensor([ids],device='cuda'),use_cache=False).last_hidden_state
                z=feature(h,ix).cpu();dif.append(float((z-ref).abs().max()))
            need(counts==[4]*depth,'WITNESS_EXECUTION_COUNT')
            need(max(dif)<=.02,'PREFIX_NUMERICAL_PARITY')
            for hook in hooks:hook.remove()
            torch.cuda.synchronize();torch.cuda.reset_peak_memory_stats();features=[];seconds=[]
            for ids,ix in entries:
                x=torch.tensor([ids],device='cuda');torch.cuda.synchronize();t=time.monotonic()
                z=feature(m.model(input_ids=x,use_cache=False).last_hidden_state,ix)
                torch.cuda.synchronize();seconds.append(time.monotonic()-t);features.append(z.cpu())
        x=torch.stack(features);need(x.shape==(64,4096) and bool(torch.isfinite(x).all()),'FEATURE')
        raw=torch.nn.functional.linear(x,hs['weight'],hs['bias']);st=torch.tensor(STATES,dtype=torch.float32)
        b=st[(raw@st.T).argmax(1)].tolist()
        pred={r['id']:{'ask':bool(v[0]),'focus':[k for k,a in zip(FIELDS,v[1:]) if a]} for r,v in zip(ev,b)}
        q=score(ev,pred);need(sha(path)==PARENT,'PARENT_UNCHANGED')
        result={'scope':'EXPOSED_AUTHOR_DEV_FIXED_DEPTH_RUNTIME','depth':depth,'actualLayerCount':len(m.model.layers),'witnessMaxAbsDelta':max(dif),'witnessLayerCalls':counts,'forwardSeconds':sum(seconds),'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'metrics':q,'headSHA256':rec['headSHA256'],'panelSHA256':PANEL,'parentSHA256':PARENT}
        save(out/'result.json',result)
        print(json.dumps({k:v for k,v in result.items() if k!='metrics'}),q['counts'],flush=True)
if __name__=='__main__':main()
