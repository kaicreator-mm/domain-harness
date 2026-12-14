"""In-memory FP16 LoRA merge vs exact runtime adapter, matched native inference."""
import pathlib,sys,json,contextlib,fcntl,subprocess,time,math,hashlib,importlib.util,itertools
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,save,verify_model,make_lora
from importlib.util import spec_from_file_location,module_from_spec
PARENT='57e1a314988e08161f1a9de5b4456e474321cad67b1b934e7eef1aa9d1513bdc'
def module(name,path):
 s=spec_from_file_location(name,path);m=module_from_spec(s);s.loader.exec_module(m);return m
def main():
 import torch
 from safetensors.torch import load_file
 from transformers import AutoModelForCausalLM,AutoTokenizer
 arm,out=sys.argv[1],P(sys.argv[2]);need(arm in ('1','4','8'),'ARM');batch=int(arm)
 base=P.home()/'.cache/domain-harness/v01110';model=base/'r56-cpm2-fp16-42433e90';manifest=model.with_suffix('.manifest.json')
 planpath=root.parent/'overnight/plan.json';need(sha(planpath)=='6baf463d1e22d86ddbdc982dbac9c4c1af7e398fbaa82943ebc126564df1e510','PLAN')
 plan=json.loads(planpath.read_bytes());need(sha(P(sys.prefix)/'requirements.lock')==plan['environment_lock_sha256'],'ENV')
 verify_model(model,manifest,plan['model_manifest_sha256'])
 source=base/'r56-inventory-unattended01/mlp-factor/adapter.safetensors';need(sha(source)==PARENT,'PARENT')
 # Read exact system strings from source syntax without executing eval modules.
 import ast
 def system(p):
    return next(ast.literal_eval(x.value) for x in ast.parse(p.read_text()).body if isinstance(x,ast.Assign) and any(isinstance(k,ast.Name) and k.id=='SYSTEM' for k in x.targets))
 specs=[('inventory','postfit/diagnostic.json','9b7b9cb07f27ea62f78a9289059c8340f27baedb23c7dbf545f2b04fe27107d6',root.parent/'continuation/evaluate.py',root.parent/'postfit/metrics.py',base/'r56-inventory-pooling01/results/fusion.safetensors','69f02b19ba3ccde391da1acd305bb8b64801086fb21258361e45ea4d034938bc'),('repair','repair-transfer/dev.json','f9e3a80a2af195170baff1459a9432761c4c5b868c4742cf6af77fa83537725c',root.parent/'repair-transfer/evaluate.py',root.parent/'repair-transfer/metrics.py',base/'r56-gpu-train-77c3fee24ba5/repair-fusion/fusion.safetensors','c5f9608fc4e8eb6cb3e23eeacbfac2e6d10871e1381213ee0127178c63e798e2')]
 tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
 batches=[]
 for d,rel,pin,sy,mp,h,hp in specs:
    p=root.parent/rel;need(sha(p)==pin and sha(h)==hp,'PANEL_HEAD')
    rows=json.loads(p.read_bytes())['rows'];need(len(rows)==64,'ROWS');system_text=system(sy)
    entries=[]
    for r in rows:
        msgs=[{'role':'system','content':system_text},{'role':'user','content':r['question']}]
        ids=tok.apply_chat_template(msgs,tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
        rendered=tok.apply_chat_template(msgs,tokenize=False,add_generation_prompt=True,enable_thinking=False)
        enc=tok(rendered,add_special_tokens=False,return_offsets_mapping=True);need(enc['input_ids']==ids and len(ids)<=512,'TOKEN')
        q=r['question'];a=rendered.find(q);need(a>=0 and rendered.count(q)==1,'QUESTION')
        ix=[i for i,(s,e) in enumerate(enc['offset_mapping']) if s<e and s<a+len(q) and e>a];need(bool(ix) and ix==list(range(ix[0],ix[-1]+1)),'SPAN')
        entries.append((ids,ix))
    batches.append((d,rows,entries,module(d,mp),h,hp,pin))
 state=load_file(str(source));results={}
 with contextlib.ExitStack() as es:
    for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
        f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
    need(int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100,'GPU_BUSY')
    need(torch.cuda.is_available() and torch.cuda.get_device_capability(0)==(7,0),'SM70')
    m=AutoModelForCausalLM.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager').to('cuda')
    m.requires_grad_(False);m.eval();need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH')
    used=set();torch.cuda.synchronize();t=time.monotonic()
    with torch.no_grad():
        for i in range(34,42):
            layer=m.model.layers[i]
            for name,b in list(layer.named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                prefix=f'{i}.{name}';ak,bk=prefix+'.a',prefix+'.b'
                A,B=state[ak],state[bk];need(A.shape==(8,b.in_features) and B.shape==(b.out_features,8) and bool(torch.isfinite(A).all()) and bool(torch.isfinite(B).all()),'LAYOUT')
                used.update((ak,bk))
                par,key=name.rsplit('.',1);w=make_lora(torch)(b,8);setattr(layer.get_submodule(par),key,w);w.a.copy_(A);w.b.copy_(B)
        need(used==set(state)-{'head.weight','head.bias'} and len(used)==48,'KEYS')
    torch.cuda.synchronize();prepare=time.monotonic()-t;m.requires_grad_(False);m.eval()
    states=[(1,0,0,0,0,0,0)]+[(0,)+b for b in itertools.product((0,1),repeat=6) if any(b)]
    st=torch.tensor(states,dtype=torch.float32)
    for d,rows,entries,met,h,hp,pin in batches:
        hs=load_file(str(h));raw=[];seconds=[];features=[]
        with torch.inference_mode():
            def forward(part):
                lengths=[len(ids) for ids,ix in part];width=max(lengths)
                # Right padding, explicit valid-token mask and position IDs.
                pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
                need(isinstance(pad,int),'PAD')
                x=torch.tensor([ids+[pad]*(width-len(ids)) for ids,ix in part],device='cuda')
                mask=torch.tensor([[1]*n+[0]*(width-n) for n in lengths],device='cuda')
                pos=torch.arange(width,device='cuda').unsqueeze(0).expand(len(part),-1)
                z=m.model(input_ids=x,attention_mask=mask,position_ids=pos,use_cache=False).last_hidden_state.float()
                return torch.stack([torch.cat((z[j,n-1],z[j,ix].mean(0)))/math.sqrt(2) for j,((ids,ix),n) in enumerate(zip(part,lengths))])
            forward(entries[:batch]);torch.cuda.synchronize()
            for i in range(0,len(entries),batch):
                part=entries[i:i+batch];torch.cuda.synchronize();t=time.monotonic()
                f=forward(part);torch.cuda.synchronize();seconds.append(time.monotonic()-t);features.extend(f.cpu().unbind(0))
        x=torch.stack(features);need(bool(torch.isfinite(x).all()),'FEATURE')
        z=torch.nn.functional.linear(x,hs['weight'],hs['bias']);need(bool(torch.isfinite(z).all()),'LOGITS')
        b=st[(z@st.T).argmax(1)].tolist()
        pred={r['id']:{'ask':bool(a[0]),'focus':[k for k,v in zip(met.FIELDS,a[1:]) if v]} for r,a in zip(rows,b)}
        q=met.score(rows,pred)
        results[d]={'metrics':q,'raw':dict(zip([r['id'] for r in rows],z.tolist())),'forwardSeconds':sum(seconds),'batchSeconds':seconds,'batchSize':batch,'panelSHA256':pin,'headSHA256':hp}
    rec={'arm':arm,'scope':'EXPOSED_AUTHOR_DEV_BATCH_PARITY_NOT_QUALIFIED','parentSHA256':PARENT,'prepareSeconds':prepare,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'results':results}
    need(sha(source)==PARENT,'SOURCE_UNCHANGED')
    save(out,rec);print(arm,{d:{'exact':v['metrics']['counts']['exact'],'forwardSeconds':v['forwardSeconds']} for d,v in results.items()},flush=True)
if __name__=='__main__':main()
