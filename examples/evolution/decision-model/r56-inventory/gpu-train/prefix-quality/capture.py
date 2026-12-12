"""One bounded, physically truncated inventory adapter fit; matched head-only control."""
import pathlib,sys,json,contextlib,fcntl,subprocess,time,math,hashlib,collections
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,save,verify_model,make_lora
sys.path.insert(0,str(root.parent/'continuation'))
from evaluate import SYSTEM,CORPUS,PANEL,PLAN,norm
sys.path.insert(0,str(root.parent/'stability'))
from stable_amp import StableScale
sys.path.insert(0,str(root.parent/'coherent-head'))
from structured import STATES,FIELDS
from metrics import score
TRAIN_FEATURE='550798b030c9edbb2c70eab7545419d251d3b2614df96ffd980908d67be111ac'
CONTRAST='9a06efef58515362805792bd9290e670bd9fcf3802dd1bd9041b32158d0f7ec7d'
def main():
 import torch
 from safetensors.torch import load_file,save_file
 torch.set_num_threads(2);torch.manual_seed(56)
 out=P(sys.argv[1]);need(out.is_dir(),'OUTPUT')
 base=P.home()/'.cache/domain-harness/v01110';prior=base/'r56-inventory-depth01'
 need((prior/'state').read_text().strip()=='INVENTORY_DEPTH_TERMINAL_NO_PROMOTION','PREDECESSOR')
 planp=root.parent/'overnight/plan.json';need(sha(planp)==PLAN,'PLAN');plan=json.loads(planp.read_bytes())
 need(sha(P(sys.prefix)/'requirements.lock')==plan['environment_lock_sha256'],'ENV')
 tr=base/'r56-inventory-balanced01/train.jsonl';need(sha(tr)==CORPUS,'TRAIN')
 rows=[json.loads(l) for l in tr.read_text().splitlines()];need(len(rows)==2048 and len({r['id'] for r in rows})==2048,'ROWS')
 allrows=rows
 families=collections.defaultdict(list)
 for i,r in enumerate(allrows):families[r['family']].append(i)
 need(len(families)==1024 and all(len(v)==2 and {allrows[j]['lang'] for j in v}=={'en','zh'} and allrows[v[0]]['target']==allrows[v[1]]['target'] for v in families.values()),'FAMILIES')
 ordered=sorted(families,key=lambda k:hashlib.sha256(('r56-objective-fixed-v1:'+k).encode()).hexdigest())
 tg=set(ordered[:768]);hg=set(ordered[768:])
 train=[i for i,r in enumerate(allrows) if r['family'] in tg];held=[i for i,r in enumerate(allrows) if r['family'] in hg]
 need(len(train)==1536 and len(held)==512 and not {norm(allrows[i]['question']) for i in train}&{norm(allrows[i]['question']) for i in held},'SPLIT')
 rows=[allrows[i] for i in train];hold=[allrows[i] for i in held]
 SPLIT=hashlib.sha256(json.dumps({'trainFamilies':sorted(tg),'heldFamilies':sorted(hg)},sort_keys=True,separators=(',',':')).encode()).hexdigest()
 st=torch.tensor(STATES,dtype=torch.float32)
 y=[]
 for r in rows:
    z=r['target'];need(type(z['ask']) is bool and z['ask']==(not z['focus']) and set(z['focus'])<=set(FIELDS),'TARGET')
    y.append(STATES.index((int(z['ask']),)+tuple(int(k in z['focus']) for k in FIELDS)))
 y=torch.tensor(y)
 hp=base/'r56-inventory-objective02/initial.safetensors'
 need(sha(hp)=='b177967a6f1b601b8c69486839aaede8342345b7609d99c1a2348deef1f13849' and SPLIT=='b39180c2adc080694a45148444458819254c363a515618838f4eea2ccaf9188c','INITIAL')
 init=load_file(str(hp));need(init['weight'].shape==(7,4096) and init['bias'].shape==(7,),'HEAD')
 def head(device):
    h=torch.nn.Linear(4096,7,device=device,dtype=torch.float32);h.load_state_dict(init);return h
 from transformers import AutoModelForCausalLM,AutoTokenizer
 model=base/'r56-cpm2-fp16-42433e90';verify_model(model,model.with_suffix('.manifest.json'),plan['model_manifest_sha256'])
 tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
 def encode(r):
    msgs=[{'role':'system','content':SYSTEM},{'role':'user','content':r['question']}]
    ids=tok.apply_chat_template(msgs,tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
    rendered=tok.apply_chat_template(msgs,tokenize=False,add_generation_prompt=True,enable_thinking=False)
    enc=tok(rendered,add_special_tokens=False,return_offsets_mapping=True);need(enc['input_ids']==ids and len(ids)<=512,'TOKEN')
    q=r['question'];a=rendered.find(q);need(a>=0 and rendered.count(q)==1,'QUESTION')
    ix=[i for i,(s,e) in enumerate(enc['offset_mapping']) if s<e and s<a+len(q) and e>a]
    need(bool(ix) and ix==list(range(ix[0],ix[-1]+1)),'SPAN')
    return ids,ix
 data=[encode(r) for r in allrows]
 prior=base/'r56-prefix-cache-training01';f=prior/'cached.safetensors'
 need(sha(prior/'summary.json')=='3a0aaa73a812b0c308bb8c4c2b7e37d8a976f687db42804ce27f2e95d59cff04' and sha(f)==sha(prior/'native.safetensors')=='05bc611ab717823721c3323ab3179d1567f6eeb6d5ddf3b3bacf96e79eb4a93b','SEALED_ADAPTER')
 with contextlib.ExitStack() as es:
    for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
        lk=es.enter_context(lock.open('a'));fcntl.flock(lk,fcntl.LOCK_EX|fcntl.LOCK_NB)
    need(int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100,'GPU_BUSY')
    need(torch.cuda.is_available() and torch.cuda.get_device_capability(0)==(7,0),'SM70')
    m=AutoModelForCausalLM.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager')
    need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH')
    m.model.layers=torch.nn.ModuleList(list(m.model.layers)[:34]);m.config.num_hidden_layers=34;m.requires_grad_(False);m.to('cuda');m.eval()
    params={}
    for i in range(30,34):
        layer=m.model.layers[i]
        for name,b in list(layer.named_modules()):
            if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
            par,key=name.rsplit('.',1);w=make_lora(torch)(b,8);setattr(layer.get_submodule(par),key,w)
            for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(w,n)
    h=head('cuda');params.update({'head.weight':h.weight,'head.bias':h.bias})
    need(len(params)==26 and all(v.dtype==torch.float32 for v in params.values()),'LAYOUT')
    pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id;need(isinstance(pad,int),'PAD')
    def forward(ix):
        part=[data[j] for j in ix];lengths=[len(ids) for ids,span in part];width=max(lengths)
        x=torch.tensor([ids+[pad]*(width-len(ids)) for ids,span in part],device='cuda')
        lens=torch.tensor(lengths,device='cuda');mask=(torch.arange(width,device='cuda')[None,:]<lens[:,None]).long()
        span=torch.zeros((len(ix),width),dtype=torch.float32)
        for j,(ids,positions) in enumerate(part):span[j,positions]=1./len(positions)
        pos=torch.arange(width,device='cuda').unsqueeze(0).expand(len(ix),-1)
        with torch.autocast('cuda',dtype=torch.float16):
            z=m.model(input_ids=x,attention_mask=mask,position_ids=pos,use_cache=False).last_hidden_state.float()
        return torch.cat((z[torch.arange(len(ix),device='cuda'),lens-1],(z*span.cuda()[:,:,None]).sum(1)),1)/math.sqrt(2)
    results={}
    rr=[dict(allrows[i],group=allrows[i]['family'],slice='ask' if allrows[i]['target']['ask'] else 'single' if len(allrows[i]['target']['focus'])==1 else 'multi') for i in held]
    need(score(rr,{r['id']:r['target'] for r in rr})['counts']['exact']==512,'METRIC_SCHEMA')
    def save_score(name,raw):
        need(raw.shape==(512,7) and bool(torch.isfinite(raw).all()),'LOGITS')
        q=st[(raw@st.T).argmax(1)].tolist()
        met=score(rr,{r['id']:{'ask':bool(v[0]),'focus':[k for k,z in zip(FIELDS,v[1:]) if z]} for r,v in zip(rr,q)})
        fp=out/(name+'.json');save(fp,{'scope':'EXPOSED_TRAIN_SOURCE_GROUP_HOLDOUT_NOT_INDEPENDENT','metrics':met,'splitSHA256':SPLIT})
        results[name]={'exact':met['counts']['exact'],'multi':met['slices']['multi'],'F1':met['focus_micro_f1'],'missing':met['counts']['fn'],'extra':met['counts']['fp'],'falseAsk':met['counts']['false_ask'],'resultSHA256':sha(fp)}
    def capture(indices):
        feat=[];raw=[];t=time.monotonic()
        with torch.inference_mode():
            for j in range(0,len(indices),32):
                v=forward(indices[j:j+32]);need(bool(torch.isfinite(v).all()),'FEATURE')
                feat.append(v.cpu());raw.append(h(v).cpu())
        torch.cuda.synchronize();return torch.cat(feat),torch.cat(raw),time.monotonic()-t
    # Identical native evaluation batches for the initial head and fixed adapted head.
    need(all(not bool(v.abs().any()) for k,v in params.items() if k.endswith('.b')),'ZERO_INITIAL_DELTA')
    _,raw,t0=capture(held);save_score('frozen',raw)
    z=load_file(str(f));need(set(z)==set(params),'ADAPTER_LAYOUT')
    with torch.no_grad():
        for k,v in params.items():
            need(z[k].shape==v.shape and z[k].dtype==v.dtype and bool(torch.isfinite(z[k]).all()),'ADAPTER_TENSOR');v.copy_(z[k])
    m.requires_grad_(False);h.requires_grad_(False)
    x,_,t1=capture(train);fp=out/'train.safetensors';save_file({'features':x.contiguous()},str(fp))
    v,raw,t2=capture(held);ep=out/'held.safetensors';save_file({'features':v.contiguous()},str(ep));save_score('joint',raw)
    need(torch.cuda.max_memory_reserved()/(1<<20)<=14336,'MEMORY')
    save(out/'capture.json',{'sourceSHA256':CORPUS,'splitSHA256':SPLIT,'adapterSHA256':sha(f),'trainIds':[allrows[i]['id'] for i in train],'heldIds':[allrows[i]['id'] for i in held],'trainFeatureSHA256':sha(fp),'heldFeatureSHA256':sha(ep),'nativeRows':2560,'seconds':t0+t1+t2,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'results':results})
    print(json.dumps(results),flush=True)
if __name__=='__main__':main()
