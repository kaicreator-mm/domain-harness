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
 data=[encode(r) for r in rows]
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
    # One effective batch always has the same padding width and row order.
    # Prepack immutable inputs once, removing per-step Python token processing.
    packs=[]
    for i in range(0,len(data),64):
        part=data[i:i+64];lengths=[len(ids) for ids,ix in part];width=max(lengths)
        x=torch.tensor([ids+[pad]*(width-len(ids)) for ids,ix in part],dtype=torch.long)
        mask=torch.arange(width)[None,:]<torch.tensor(lengths)[:,None]
        span=torch.zeros((64,width),dtype=torch.float32)
        for j,(ids,ix) in enumerate(part):span[j,ix]=1./len(ix)
        packs.append((x.cuda(),mask.cuda(),span.cuda(),torch.tensor(lengths,device='cuda')-1,(st[y[i:i+64]]*2-1).cuda()))
    need(len(packs)==24,'PACKS')
    initial={k:v.detach().cpu().clone() for k,v in params.items()}
    full_layers=m.model.layers;suffix=torch.nn.ModuleList(list(full_layers)[30:]);need(len(suffix)==4,'SUFFIX')
    prefix_cache={};mode='native'
    def pooled(z,pack,a,b):
        tail=z[torch.arange(b-a,device='cuda'),pack[3][a:b]]
        mean=(z*pack[2][a:b,:,None]).sum(1)
        return torch.cat((tail,mean),dim=1)/math.sqrt(2)
    def forward(pack,a,b):
        x,mask,span,last,labels=pack;xx=x[a:b];pos=torch.arange(xx.shape[1],device='cuda').unsqueeze(0).expand(b-a,-1)
        with torch.autocast('cuda',dtype=torch.float16):
            if mode=='native':
                z=m.model(input_ids=xx,attention_mask=mask[a:b].long(),position_ids=pos,use_cache=False).last_hidden_state.float()
            else:
                cached=prefix_cache[id(pack),a].to('cuda',non_blocking=False)
                z=m.model(inputs_embeds=cached,attention_mask=mask[a:b].long(),position_ids=pos,use_cache=False).last_hidden_state.float()
        return pooled(z,pack,a,b)
    def select(path):
        nonlocal mode
        mode=path
        m.model.layers=full_layers if path=='native' else suffix
        m.config.num_hidden_layers=34 if path=='native' else 4
    def capture():
        # Exact input to layer30; no final norm on prefix. Freeze all prefix parameters.
        need(all(not v.requires_grad for l in full_layers[:30] for v in l.parameters()),'PREFIX_FROZEN')
        select('native')
        refs={};slot=[]
        def hook(mod,args,kwargs):
            need(len(args)==1 and not slot,'HOOK_LAYOUT');slot.append(args[0].detach().cpu().contiguous())
        handle=full_layers[30].register_forward_pre_hook(hook,with_kwargs=True)
        t=time.monotonic()
        try:
            with torch.no_grad():
                for pack in packs:
                    for a in (0,32):
                        z=forward(pack,a,a+32).cpu();need(len(slot)==1,'PREFIX_CAPTURE')
                        x=slot.pop();need(x.dtype==torch.float16 and x.shape[:2]==pack[0][a:a+32].shape and x.shape[2]==2048 and bool(torch.isfinite(x).all()),'CACHE')
                        prefix_cache[id(pack),a]=x
                        refs[id(pack),a]=z
        finally:handle.remove()
        torch.cuda.synchronize();seconds=time.monotonic()-t
        select('cached');worst=0.
        with torch.no_grad():
            for pack in packs:
                for a in (0,32):
                    z=forward(pack,a,a+32).cpu();delta=float((z-refs[id(pack),a]).abs().max());worst=max(worst,delta)
                    need(torch.equal(z,refs[id(pack),a]),'PREFIX_FORWARD_PARITY')
        torch.cuda.synchronize()
        rec={'rows':1536,'microbatches':len(prefix_cache),'cacheBytes':sum(x.numel()*x.element_size() for x in prefix_cache.values()),'captureSeconds':seconds,'allInitialFeaturesBitExact':True,'maxAbsFeatureDelta':worst,'paritySeconds':time.monotonic()-t-seconds}
        save(out/'capture.json',rec);print(json.dumps(rec),flush=True);select('native');return rec
    def reset():
        with torch.no_grad():
            for k,v in params.items():v.copy_(initial[k])
        return torch.optim.AdamW([{'params':[v for k,v in params.items() if not k.startswith('head.')],'lr':5e-5},{'params':list(h.parameters()),'lr':2e-4}],weight_decay=.01)
    # Use fixed loss scale; accumulate all microbatches before a single finite check,
    # FP64 gradient norm clip and AdamW update. Fail closed; no silent skips.
    def update(pack,batch,opt):
        opt.zero_grad(set_to_none=True);losses=[]
        for a in range(0,64,batch):
            b=a+batch;feat=forward(pack,a,b);loss=torch.nn.functional.mse_loss(h(feat),pack[4][a:b])
            need(bool(torch.isfinite(loss)),'NONFINITE_LOSS')
            (loss*(128.*batch/64)).backward();losses.append(loss.detach())
        with torch.no_grad():
            grads=[v.grad for v in params.values()];need(all(g is not None and g.dtype==torch.float32 for g in grads),'GRAD_LAYOUT')
            for g in grads:g.div_(128.)
            norm=torch.linalg.vector_norm(torch.stack([torch.linalg.vector_norm(g,dtype=torch.float64) for g in grads]))
            value=float(norm);need(math.isfinite(value),'NONFINITE_GRAD')
            factor=min(1.,1./(value+1e-6))
            for g in grads:g.mul_(factor)
        opt.step()
        return float(torch.stack(losses).mean()),value
    import statistics
    cap=capture()
    results={};ref=None;ref_loss=None
    for path in ('native','cached'):
        select(path);batch=32;opt=reset()
        update(packs[0],batch,opt);del opt
        opt=reset();torch.cuda.synchronize();torch.cuda.empty_cache();torch.cuda.reset_peak_memory_stats()
        monpath=out/f'{path}-gpu.csv';losses=[];norms=[];secs=[]
        with monpath.open('w') as mf:
            mon=subprocess.Popen(['nvidia-smi','--query-gpu=utilization.gpu,utilization.memory,memory.used,power.draw','--format=csv,noheader,nounits','-lms','200'],stdout=mf,stderr=subprocess.DEVNULL)
            try:
                t=time.monotonic()
                for epoch in range(3):
                    for pack in packs:
                        need(time.monotonic()-t<240,'ARM_BUDGET')
                        t0=time.monotonic();loss,gradnorm=update(pack,batch,opt);torch.cuda.synchronize();secs.append(time.monotonic()-t0)
                        losses.append(loss);norms.append(gradnorm)
                        need(torch.cuda.max_memory_reserved()/(1<<20)<=14336,'MEMORY_BUDGET')
                    print(path,'epoch',epoch+1,'updates',len(secs),flush=True)
                wall=time.monotonic()-t
            finally:
                mon.terminate()
                try:mon.wait(timeout=5)
                except subprocess.TimeoutExpired:mon.kill();mon.wait()
        tensors={k:v.detach().cpu().contiguous() for k,v in params.items()};need(all(bool(torch.isfinite(v).all()) for v in tensors.values()),'PARAMETERS')
        flat=torch.cat([v.flatten() for v in tensors.values()])
        if ref is None:ref=flat.clone();ref_loss=list(losses)
        delta=flat-ref
        samples=[]
        for line in monpath.read_text().splitlines():
            try:
                v=[float(x.strip()) for x in line.split(',')]
                if len(v)==4:samples.append(v)
            except ValueError:pass
        f=out/f'{path}.safetensors';save_file(tensors,str(f))
        rec={'path':path,'rows':4608,'updates':72,'epochs':3,'microbatch':32,'effectiveBatch':64,'seconds':sum(secs),'wallSeconds':wall,'rowsPerSecond':4608/sum(secs),'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'meanLoss':statistics.mean(losses),'lastLoss':losses[-1],'parameterMaxAbsDeltaVsNative':float(delta.abs().max()),'parameterRmsDeltaVsNative':float(delta.square().mean().sqrt()),'maxLossDeltaVsNative':max(abs(a-b) for a,b in zip(losses,ref_loss)),'adapterSHA256':sha(f),'gpuSamples':len(samples),'gpuMeanUtilization':statistics.mean(v[0] for v in samples) if samples else None,'gpuMeanPowerW':statistics.mean(v[3] for v in samples) if samples else None}
        save(out/f'{path}.json',rec);results[path]=rec;print(json.dumps(rec),flush=True)
        del opt,tensors,flat,delta
    select('native')
    summary={'scope':'FROZEN_PREFIX_TRAINING_EXECUTION_PARITY_NOT_QUALITY','sourceSHA256':CORPUS,'splitSHA256':SPLIT,'initialHeadSHA256':sha(hp),'capture':cap,'arms':results,'trainingSpeedup':results['native']['seconds']/results['cached']['seconds'],'captureInclusiveSpeedup':results['native']['seconds']/(results['cached']['seconds']+cap['captureSeconds'])}
    save(out/'summary.json',summary);print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
