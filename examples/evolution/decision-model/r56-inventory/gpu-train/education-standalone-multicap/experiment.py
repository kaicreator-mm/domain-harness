"""Fresh process strict disk reload of both simulation-passing adapters.
Replay archived diagnostic predictions for technical identity, not a new evaluation."""
import pathlib,sys,json,time,contextlib,fcntl,subprocess,math,shutil,gc
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
import torch
from transformers import AutoModel,AutoTokenizer
from safetensors.torch import load_file
def main():
    torch.set_num_threads(2);t=time.monotonic();out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    encoder_root=base/'r56-cross-domain-encoder-export01';encoder=encoder_root/'encoder18';manifest=encoder_root/'encoder-manifest.json'
    need(sha(manifest)=='496a016b96ae9ae920d4fee4fae2fa22c45b4a99ac178fb04e794f4b0a86ea1e','ENCODER_MANIFEST')
    files=json.loads(manifest.read_text());actual={str(f.relative_to(encoder)) for f in encoder.rglob('*') if f.is_file()}
    need(actual==set(files) and not any(f.is_symlink() for f in encoder.rglob('*')),'ENCODER_FILES')
    for n,v in files.items():need((encoder/n).stat().st_size==v['bytes'] and sha(encoder/n)==v['sha256'],'ENCODER_PIN '+n)
    goal=base/'r56-education-typed-route01';evidence=base/'r56-education-evidence-paired01'
    pins={str(goal):{'summary.json':'b8f3f6906f35860b4a3fdac79b46deec08a7b05d1a49540f865ade93c2a2a143','dev.json':'1275b8647d57c3f314ddcb46a7d30026a643dc6928037098791537ea297f7931','dev-scenarios.json':'fb6f67d6b506dc05dc1b70ab47816b268b2b6816b6f2e16e02754a5ee65223e1','predictions.json':'121e4c69f25ce5072e0155fccba052c9fb391428faa77482a260e5b45e0f2d72','head.safetensors':'1c2ed325e21fb60ea923333cc1de05da758436619f58a6b4b7f97a9da092f4ba','lora.safetensors':'e7c3b2c995dd3dac38a8d2f4c48e7017fa5fcb016ab36410159d1ebf21905907'},str(evidence):{'summary.json':'49a401da02f6b1a8ad6a6402460f4d2129a198b1676943e752cb8af29e599c25','dev.json':'cc60d87ba489ddb57cfec9616daae32df0bc94ae795405547d88ef01d8d96807','predictions.json':'e60cd0a1fad904b57567a85d8a7972b3b7e05bf79097a1b7fb1c79ca844fde83','factor_lora.safetensors':'4bf2e7410c2a07c36f9ffe0e32d52095240b979d9826e015b99de1e61cd7813e'}}
    for d,ns in pins.items():
        for n,v in ns.items():need(sha(P(d)/n)==v,'SOURCE_PIN '+n)
    read=lambda p:json.loads(p.read_text())
    gs,es=read(goal/'summary.json'),read(evidence/'summary.json')
    need(gs['passes']['head_cal'] and gs['passes']['lora_cal'] and es['passes']['factor_lora_cal'],'PRIOR_PASS')
    gd,ed=read(goal/'dev.json'),read(evidence/'dev.json');gsc=read(goal/'dev-scenarios.json')
    gp,ep=read(goal/'predictions.json'),read(evidence/'predictions.json')
    need((len(gd),len(ed),len(gsc))==(56,192,168),'ROWS')
    cfg=[
        ('typed_head',goal/'head.safetensors','head',False,7,gs['selected']['head'],'Classify the requested tutoring assistance, not its answer.'),
        ('typed_lora',goal/'lora.safetensors','lora',True,7,gs['selected']['lora'],'Classify the requested tutoring assistance, not its answer.'),
        ('evidence_lora',evidence/'factor_lora.safetensors','factor_lora',True,5,es['selected']['factor_lora'],'Assess whether the observed evidence is sufficient, missing, or contradictory; if sufficient, decide whether competence is established. Do not generate content.')]
    bundle=out/'bundle';bundle.mkdir()
    assets={}
    for name,f,old,adapt,n,margin,prompt in cfg:
        dest=bundle/(name+'.safetensors');shutil.copyfile(f,dest);need(sha(dest)==sha(f),'COPY')
        assets[name]={'file':dest.name,'sha256':sha(dest),'bytes':dest.stat().st_size,'adapter':adapt,'headOutputs':n,'margin':margin,'prompt':prompt,'labels':['concept_explanation','worked_example','practice_question','answer_feedback','learning_plan','knowledge_check','ASK'] if n==7 else ['evidence_sufficient','evidence_missing','evidence_conflicting','competence_established','competence_not_established']}
    contract={'format':'R56_SCOPED_SHARED_ENCODER_ASSET_SET','baseRelativeDir':str(encoder.relative_to(base)),'manifestRelativePath':str(manifest.relative_to(base)),'manifestSHA256':sha(manifest),'layers':18,'pool':'normalized_last_concat_normalized_user_span_div_sqrt2','adapter':'suffix14-17 rank8 MLP gate/up/down; reset b=0 before non-adapted use','assets':assets,'scope':'ARCHIVED_SIMULATION_PASS_RECIPES_TECHNICAL_PACKAGING_ONLY','productionAuthorized':False}
    (bundle/'contract.json').write_text(json.dumps(contract,indent=2))
    with contextlib.ExitStack() as es:
        for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
            f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100,'GPU_BUSY')
        need(torch.cuda.get_device_capability(0)==(7,0),'SM70')
        need(sha(P(sys.prefix)/'requirements.lock')=='337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2','ENV')
        st=time.monotonic()
        m,info=AutoModel.from_pretrained(encoder,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager',output_loading_info=True)
        need(not any(info.get(k) for k in ('missing_keys','unexpected_keys','mismatched_keys','error_msgs')),'KEYS')
        need(m.config.model_type=='llama' and len(m.layers)==18 and sum(v.numel() for v in m.parameters())==1116809216,'ARCH')
        m.requires_grad_(False);m.to('cuda').eval();tok=AutoTokenizer.from_pretrained(encoder,local_files_only=True,trust_remote_code=False);torch.cuda.synchronize()
        resident=torch.cuda.memory_allocated()/(1<<20);load=time.monotonic()-st
        pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
        def pack(rr,prompt):
            items=[]
            for r in rr:
                msg=[{'role':'system','content':prompt},{'role':'user','content':r['text']}]
                rendered=tok.apply_chat_template(msg,tokenize=False,add_generation_prompt=True,enable_thinking=False)
                ids=tok.apply_chat_template(msg,tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
                e=tok(rendered,add_special_tokens=False,return_offsets_mapping=True);need(e['input_ids']==ids and len(ids)<=256,'TOKEN')
                a=rendered.find(r['text']);need(a>=0 and rendered.count(r['text'])==1,'SPAN')
                ix=[i for i,(s,z) in enumerate(e['offset_mapping']) if s<z and s<a+len(r['text']) and z>a];need(bool(ix),'SPAN');items.append((ids,ix))
            lens=torch.tensor([len(q) for q,_ in items],device='cuda');w=int(lens.max())
            q=torch.tensor([v+[pad]*(w-len(v)) for v,_ in items],device='cuda');mask=(torch.arange(w,device='cuda')[None,:]<lens[:,None]).long()
            span=torch.zeros((len(items),w),device='cuda')
            for j,(_,ix) in enumerate(items):span[j,ix]=1./len(ix)
            return q,mask,lens,span
        def enc(p):
            q,mask,lens,span=p;z=m(input_ids=q,attention_mask=mask,use_cache=False).last_hidden_state.float()
            a=torch.nn.functional.normalize(z[torch.arange(len(q),device='cuda'),lens-1],dim=1)
            b=torch.nn.functional.normalize((z*span[:,:,None]).sum(1),dim=1);return torch.cat((a,b),1)/math.sqrt(2)
        params={}
        for i in range(14,18):
            for name,b in list(m.layers[i].named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);z=make_lora(torch)(b,8);setattr(m.layers[i].get_submodule(par),key,z)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(z,n)
        need(len(params)==24,'LAYOUT')
        result={};torch.cuda.reset_peak_memory_stats()
        def run(name):
            a=assets[name];w=load_file(str(bundle/a['file']),device='cpu');need(sha(bundle/a['file'])==a['sha256'],'ASSET_PIN')
            h=torch.nn.Linear(m.config.hidden_size*2,a['headOutputs'],device='cuda')
            adapt=a['adapter'];keys={'head.weight','head.bias'} if adapt else {'weight','bias'}
            need(set(w)==keys|(set(params) if adapt else set()),'ASSET_KEYS')
            with torch.no_grad():
                for k,v in params.items():
                    if adapt:
                        need(w[k].shape==v.shape and w[k].dtype==v.dtype and bool(torch.isfinite(w[k]).all()),'TENSOR')
                        v.copy_(w[k])
                    elif k.endswith('.b'):v.zero_()
                h.load_state_dict({'weight':w['head.weight' if adapt else 'weight'],'bias':w['head.bias' if adapt else 'bias']},strict=True)
                data=gd if a['headOutputs']==7 else ed
                packs=[pack(data[i:i+24],a['prompt']) for i in range(0,len(data),24)]
                times=[]
                for _ in range(3):
                    st=time.monotonic();z=h(torch.cat([enc(p) for p in packs])).cpu();torch.cuda.synchronize();times.append(time.monotonic()-st)
            need(bool(torch.isfinite(z).all()),'FINITE')
            matches={}
            for tag,margin in [('raw',0.),('cal',a['margin'])]:
                if a['headOutputs']==7:
                    v,k=z.topk(2,dim=1);p=[6 if q!=6 and float(v[i,0]-v[i,1])<margin else q for i,q in enumerate(k[:,0].tolist())]
                    rp=[s['types'].index(p[s['row']]) if p[s['row']] in s['types'] else 2 for s in gsc]
                    old='head' if name=='typed_head' else 'lora';key=old+'_'+tag
                    g=sum(x==y for x,y in zip(p,gp['goal'][key]));r=sum(x==y for x,y in zip(rp,gp['route'][key]));need(g==56 and r==168,'GOAL_REPLAY')
                    matches[tag]={'atomic':g,'route':r}
                else:
                    e=z[:,:3].argmax(1);q=z[:,3:].argmax(1);p=torch.where(e==0,q,e+1).tolist()
                    p=[2 if x==0 and min(float(z[i,0]-z[i,1:3].max()),float(z[i,3]-z[i,4]))<margin else x for i,x in enumerate(p)]
                    n=sum(x==y for x,y in zip(p,ep['factor_lora_'+tag]));need(n==192,'EVIDENCE_REPLAY');matches[tag]={'atomic':n}
            return {'matches':matches,'rows':len(data),'medianEncodeHeadSeconds':sorted(times)[1],'residentWithHeadMiB':torch.cuda.memory_allocated()/(1<<20),'tensors':len(w)}
        for name in ('typed_head','evidence_lora','typed_lora'):result[name]=run(name)
        # Switch back to no-adapter head after two different adapters; check no stale adapter influence.
        repeat=run('typed_head');need(repeat['matches']==result['typed_head']['matches'],'SWITCH')
        total=sum(sum(sum(x.values()) for x in v['matches'].values()) for v in result.values())
        summary={'scope':'SCOPED_SHARED_STANDALONE_ENCODER_RELOAD_ARCHIVED_PARITY','encoderParameters':1116809216,'encoderBytes':sum(v['bytes'] for v in files.values()),'bundleBytes':sum(f.stat().st_size for f in bundle.iterdir()),'residentEncoderMiB':resident,'loadSeconds':load,'results':result,'repeatHeadMatches':repeat['matches'],'totalPredictionAndRouteMatches':total,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'contractSHA':sha(bundle/'contract.json'),'seconds':time.monotonic()-t,'noTrainingOrNewQuality':True,'noOriginalFullModelLoaded':True}
        (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
