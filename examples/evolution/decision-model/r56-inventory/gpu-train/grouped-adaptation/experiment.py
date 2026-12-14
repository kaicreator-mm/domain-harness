"""One bounded, physically truncated inventory adapter fit; matched head-only control."""
import pathlib,sys,json,contextlib,fcntl,subprocess,time,math
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,save,verify_model,make_lora
sys.path.insert(0,str(root.parent/'repair-transfer'))
from evaluate import SYSTEM,CORPUS,PANEL,PLAN,norm
sys.path.insert(0,str(root.parent/'stability'))
from stable_amp import StableScale
from structured import STATES,FIELDS
from metrics import score
TRAIN_FEATURE='c726f8e2f76dbe0c6bb777786e53b24aa69f0dc8291bfa9005da7f8c1e303e88'
SPLIT='0152f8c3dde8e4ea4f6fa971cc39b00951f40923d6cb38e01bd4b33196a15cfc'
CONTRAST='9a06efef5853882805792bd9290e670bd9fcf3802dd1bd9041b32158d0f7ec7d'
def main():
 import torch
 from safetensors.torch import load_file,save_file
 torch.set_num_threads(2);torch.manual_seed(56)
 mode,out=sys.argv[1],P(sys.argv[2]);need(mode in ('control','fit','eval'),'MODE')
 base=P.home()/'.cache/domain-harness/v01110';prior=base/'r56-depth-readout01'
 need((prior/'state').read_text().strip()=='DEPTH_TERMINAL_NO_PROMOTION','PREDECESSOR')
 planp=root.parent/'overnight/plan.json';need(sha(planp)==PLAN,'PLAN');plan=json.loads(planp.read_bytes())
 need(sha(P(sys.prefix)/'requirements.lock')==plan['environment_lock_sha256'],'ENV')
 tr=root.parent/'repair-transfer/train.jsonl';need(sha(tr)==CORPUS,'TRAIN')
 rows=[json.loads(l) for l in tr.read_text().splitlines()];need(len(rows)==514 and len({r['id'] for r in rows})==514,'ROWS')
 allrows=rows
 sp=base/'r56-gpu-train-f0cb1ebdf5e2/sample-efficiency/summary.json';need(sha(sp)==SPLIT,'SPLIT_PIN')
 split=json.loads(sp.read_bytes());tg=set(split['trainGroups']);hg=set(split['heldGroups'])
 need(len(tg)==194 and len(hg)==63 and tg.isdisjoint(hg) and tg|hg=={r['group'] for r in allrows},'GROUPS')
 train=[i for i,r in enumerate(allrows) if r['group'] in tg];held=[i for i,r in enumerate(allrows) if r['group'] in hg]
 need(len(train)==388 and len(held)==126,'SPLIT_ROWS')
 rows=[allrows[i] for i in train];hold=[allrows[i] for i in held]
 st=torch.tensor(STATES,dtype=torch.float32)
 y=[]
 for r in rows:
    z=r['target'];need(type(z['ask']) is bool and z['ask']==(not z['focus']) and set(z['focus'])<=set(FIELDS),'TARGET')
    y.append(STATES.index((int(z['ask']),)+tuple(int(k in z['focus']) for k in FIELDS)))
 y=torch.tensor(y)
 hp=out.parent/'control/initial.safetensors'
 if mode=='control':
    f=prior/'features/train.safetensors';rr=json.loads((prior/'features/train.json').read_bytes())
    need(sha(f)==TRAIN_FEATURE==rr['featureSHA256'] and rr['ids']==[v['id'] for v in allrows] and rr['sourceSHA256']==CORPUS,'FEATURE_PIN')
    z=load_file(str(f))['34'];need(z.shape==(514,4096) and bool(torch.isfinite(z).all()),'FEATURE')
    x=z[train].double();v=st[y].double()*2-1;xm=x.mean(0);ym=v.mean(0);c=x-xm;g=c@c.T;g.diagonal().add_(.1*float(c.square().sum(1).mean()));w=c.T@torch.linalg.solve(g,v-ym)
    save_file({'weight':w.T.float().contiguous(),'bias':(ym-xm@w).float().contiguous()},str(hp))
 INITIAL_HEAD=sha(hp)
 init=load_file(str(hp));need(init['weight'].shape==(7,4096) and init['bias'].shape==(7,),'HEAD')
 if mode!='control':
    cr=json.loads((out.parent/'control/receipt.json').read_bytes());need(cr['initialHeadSHA256']==INITIAL_HEAD and cr['splitSHA256']==SPLIT and cr['trainRows']==388,'INITIAL_RECEIPT')
 def head(device):
    h=torch.nn.Linear(4096,7,device=device,dtype=torch.float32);h.load_state_dict(init);return h
 def panels():
    yield 'held',hold,SPLIT
 def result(name,rr,pin,raw,rec):
    need(raw.shape==(126,7) and bool(torch.isfinite(raw).all()),'LOGITS')
    pred=st[(raw@st.T).argmax(1)].tolist()
    p={r['id']:{'ask':bool(v[0]),'focus':[k for k,a in zip(FIELDS,v[1:]) if a]} for r,v in zip(rr,pred)}
    m=score(rr,p);c=m['counts'];dest=out/(name+'.json')
    save(dest,{'metrics':m,'receipt':rec,'panelSHA256':pin,'scope':'TRAIN_SOURCE_GROUP_HOLDOUT_NOT_INDEPENDENT'})
    return {'exact':c['exact'],'F1':m['focus_micro_f1'],'multi':m['slices']['multi'],'falseAsk':c['false_ask'],'askCorrect':c['ask_correct'],'missingFields':c['fn'],'extraFields':c['fp'],'resultSHA256':sha(dest)}
 if mode=='control':
    x=z[train];h=head('cpu');opt=torch.optim.AdamW(h.parameters(),lr=2e-4,weight_decay=.01);t=time.monotonic()
    for i in range(0,388,4):
        loss=torch.nn.functional.cross_entropy(h(x[i:i+4])@st.T,y[i:i+4]);need(bool(torch.isfinite(loss)),'LOSS')
        opt.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(h.parameters(),1.,error_if_nonfinite=True);opt.step()
    f=out/'head.safetensors';save_file({k:v.detach().contiguous() for k,v in h.state_dict().items()},str(f))
    rec={'updates':97,'trainRows':388,'fitSeconds':time.monotonic()-t,'headSHA256':sha(f),'initialHeadSHA256':INITIAL_HEAD,'splitSHA256':SPLIT,'parameters':28679}
    save(out/'receipt.json',rec);print(json.dumps(rec),flush=True);return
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
 if mode=='fit':data=[encode(r) for r in rows]
 with contextlib.ExitStack() as es:
    for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
        f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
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
    def forward(part):
        lengths=[len(ids) for ids,ix in part];width=max(lengths)
        x=torch.tensor([ids+[pad]*(width-len(ids)) for ids,ix in part],device='cuda')
        mask=torch.tensor([[1]*n+[0]*(width-n) for n in lengths],device='cuda')
        pos=torch.arange(width,device='cuda').unsqueeze(0).expand(len(part),-1)
        with torch.autocast('cuda',dtype=torch.float16):
            z=m.model(input_ids=x,attention_mask=mask,position_ids=pos,use_cache=False).last_hidden_state.float()
        return torch.stack([torch.cat((z[j,n-1],z[j,ix].mean(0)))/math.sqrt(2) for j,((ids,ix),n) in enumerate(zip(part,lengths))])
    if mode=='fit':
        rec={'status':'TRAINING','depth':34,'rank':8,'layers':[30,31,32,33],'updates':0,'attempted':0,'skipped':0,'trainRows':388,'actualTrainingSeconds':0.,'initialHeadSHA256':INITIAL_HEAD,'splitSHA256':SPLIT,'corpusSHA256':CORPUS,'parameters':sum(v.numel() for v in params.values()),'modelManifestSHA256':plan['model_manifest_sha256']}
        old={k:v.detach().cpu().clone() for k,v in params.items()}
        opt=torch.optim.AdamW([{'params':[v for k,v in params.items() if not k.startswith('head.')],'lr':5e-5},{'params':list(h.parameters()),'lr':2e-4}],weight_decay=.01)
        scaler=StableScale();states=st.cuda();last=0.
        try:
            for i in range(0,388,4):
                need(rec['actualTrainingSeconds']+max(5.,last*2)<=180,'TRAIN_TIME_BUDGET')
                torch.cuda.synchronize();t=time.monotonic();opt.zero_grad(set_to_none=True)
                x=forward(data[i:i+4])
                with torch.autocast('cuda',enabled=False):loss=torch.nn.functional.cross_entropy(h(x)@states.T,y[i:i+4].cuda())
                q=scaler.step(torch,opt,params,loss);torch.cuda.synchronize();last=time.monotonic()-t
                rec['actualTrainingSeconds']+=last;rec['attempted']+=1;rec['updates']+=int(q['updated']);rec['skipped']+=int(not q['updated']);rec['scale']=q['scaleAfter'];rec['peakReservedMiB']=torch.cuda.max_memory_reserved()/(1<<20)
                need(rec['skipped']==0 and rec['peakReservedMiB']<=14336,'NUMERICAL_OR_MEMORY_HOLD')
                if rec['attempted']%16==0:save(out/'receipt.json',rec)
            need(rec['updates']==97 and rec['actualTrainingSeconds']<=180,'UPDATES')
            need(any(not torch.equal(v.detach().cpu(),old[k]) for k,v in params.items() if not k.startswith('head.')),'NO_LORA_UPDATE')
            tensors={k:v.detach().cpu().contiguous() for k,v in params.items()};need(all(bool(torch.isfinite(v).all()) for v in tensors.values()),'PARAMETERS')
            f=out/'adapter.safetensors';save_file(tensors,str(f));rec.update(status='COMPLETE',adapterSHA256=sha(f));save(out/'receipt.json',rec);print(json.dumps(rec),flush=True)
        except BaseException as e:
            rec.update(status='FAILED_NO_RETRY',error=str(e));save(out/'receipt.json',rec);raise
    else:
        rec=json.loads((out.parent/'fit/receipt.json').read_bytes());f=out.parent/'fit/adapter.safetensors'
        need(rec['status']=='COMPLETE' and rec['updates']==97 and rec['skipped']==0 and rec['depth']==34 and rec['corpusSHA256']==CORPUS and rec['splitSHA256']==SPLIT and rec['adapterSHA256']==sha(f),'FIT_RECEIPT')
        z=load_file(str(f));need(set(z)==set(params),'ADAPTER_LAYOUT')
        cp=out.parent/'control/head.safetensors';cr=json.loads((out.parent/'control/receipt.json').read_bytes())
        need(cr['updates']==97 and cr['trainRows']==388 and cr['initialHeadSHA256']==INITIAL_HEAD and sha(cp)==cr['headSHA256'],'CONTROL')
        # Initial adapter B is zero: verify base path, evaluate both fixed heads
        # on the same batch features before loading the new dedicated adapter.
        need(all(not bool(v.abs().any()) for k,v in params.items() if k.endswith('.b')),'ZERO_INITIAL_DELTA')
        ctrl=head('cuda');ctrl.load_state_dict(load_file(str(cp)));ctrl.eval();h.eval();m.eval()
        results={}
        for name,rr,pin in panels():
            data=[encode(r) for r in rr];raw0=[];raw1=[]
            with torch.inference_mode():
                for i in range(0,len(data),4):
                    x=forward(data[i:i+4]);raw0.append(h(x).cpu());raw1.append(ctrl(x).cpu())
            results['frozen']=result('frozen-'+name,rr,pin,torch.cat(raw0),{'headSHA256':INITIAL_HEAD})
            results['headOnly']=result('control-'+name,rr,pin,torch.cat(raw1),cr)
            with torch.no_grad():
                for k,v in params.items():
                    need(z[k].shape==v.shape and z[k].dtype==v.dtype and bool(torch.isfinite(z[k]).all()),'ADAPTER_TENSOR');v.copy_(z[k])
            m.requires_grad_(False);h.requires_grad_(False);raw=[];feat=[]
            with torch.inference_mode():
                for i in range(0,len(data),4):
                    x=forward(data[i:i+4]);raw.append(h(x).cpu());feat.append(x.cpu())
            results['joint']=result('joint-'+name,rr,pin,torch.cat(raw),rec)
            hf=out/'held.safetensors';save_file({'features':torch.cat(feat).contiguous()},str(hf))
            train_data=[encode(r) for r in rows];feat=[]
            with torch.inference_mode():
                for i in range(0,len(train_data),4):feat.append(forward(train_data[i:i+4]).cpu())
            tf=out/'train.safetensors';save_file({'features':torch.cat(feat).contiguous()},str(tf))
            save(out/'capture.json',{'splitSHA256':SPLIT,'adapterSHA256':sha(f),'trainIds':[r['id'] for r in rows],'heldIds':[r['id'] for r in hold],'trainFeatureSHA256':sha(tf),'heldFeatureSHA256':sha(hf)})
        save(out/'summary.json',results);print(json.dumps(results),flush=True)
if __name__=='__main__':main()
