"""Technical export/reload of the feature-only 18-layer candidate."""
import pathlib,sys,json,time,contextlib,fcntl,subprocess,gc,shutil,math
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model
import torch
from transformers import AutoModelForCausalLM,AutoModel,AutoTokenizer
from safetensors.torch import load_file
def main():
    torch.set_num_threads(2);t=time.monotonic()
    out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    need(shutil.disk_usage(out).free>6*(1<<30),'DISK_BUDGET')
    dest=out/'encoder18';need(not dest.exists(),'EXPORT_EXISTS')
    examples=[(0,'Explain the concept of proportionality.'),(0,'Please set a practice problem.'),(0,'Check my completed calculation.'),(0,'I am not sure what to request.'),(0,'请解释比例关系。'),(0,'请给我一道独立练习。'),(0,'检查我做完的计算。'),(0,'我还没想好要问什么。'),(1,'Which task is being discussed?'),(1,'What is the expected duration?'),(1,'When is the shift?'),(1,'Is the equipment available?'),(1,'讨论的是哪项任务？'),(1,'预计需要多长时间？'),(1,'班次是什么时候？'),(1,'设备是否可用？')]
    prompts=['Classify the requested tutoring assistance, not its answer.','Classify the requested workshop planning information, not its answer.']
    with contextlib.ExitStack() as es:
        for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
            f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100,'GPU_BUSY')
        need(torch.cuda.get_device_capability(0)==(7,0),'SM70')
        model=base/'r56-cpm2-fp16-42433e90';verify_model(model,model.with_suffix('.manifest.json'),'3a66f0da302fb61c4b5d186c06fd474065e683ffd5adf79371dbb2b777021844')
        need(sha(P(sys.prefix)/'requirements.lock')=='337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2','ENV')
        head=base/'r56-cross-domain-fresh01'/'18-specific-concat.safetensors'
        need(sha(head)=='8b5942caac80b6b518307293c107bf29a43ed418c1d090ae7fbdcac441e1efdc','HEAD_PIN')
        weights=load_file(str(head),device='cuda')
        tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
        def pack(tokenizer):
            items=[]
            for d,s in examples:
                msg=[{'role':'system','content':prompts[d]},{'role':'user','content':s}]
                rendered=tokenizer.apply_chat_template(msg,tokenize=False,add_generation_prompt=True,enable_thinking=False)
                ids=tokenizer.apply_chat_template(msg,tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
                e=tokenizer(rendered,add_special_tokens=False,return_offsets_mapping=True);need(e['input_ids']==ids and len(ids)<=256,'TOKEN')
                a=rendered.find(s);need(a>=0 and rendered.count(s)==1,'SPAN')
                ix=[i for i,(u,v) in enumerate(e['offset_mapping']) if u<v and u<a+len(s) and v>a];need(bool(ix),'SPAN');items.append((ids,ix))
            pad=tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id
            lens=torch.tensor([len(q) for q,_ in items],device='cuda');w=int(lens.max())
            q=torch.tensor([v+[pad]*(w-len(v)) for v,_ in items],device='cuda');mask=(torch.arange(w,device='cuda')[None,:]<lens[:,None]).long()
            span=torch.zeros((len(items),w),device='cuda')
            for j,(_,ix) in enumerate(items):span[j,ix]=1./len(ix)
            return q,mask,lens,span
        p=pack(tok)
        def feat(encoder,p):
            q,mask,lens,span=p
            with torch.no_grad():
                z=encoder(input_ids=q,attention_mask=mask,use_cache=False).last_hidden_state.float()
                a=torch.nn.functional.normalize(z[torch.arange(len(q),device='cuda'),lens-1],dim=1)
                b=torch.nn.functional.normalize((z*span[:,:,None]).sum(1),dim=1)
                return torch.cat((a,b),1)/math.sqrt(2)
        def logits(x):return torch.nn.functional.linear(x,weights['weight'],weights['bias'])
        m=AutoModelForCausalLM.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager')
        need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH')
        m.model.layers=torch.nn.ModuleList(list(m.model.layers)[:18]);m.config.num_hidden_layers=18;m.requires_grad_(False);m.to('cuda').eval()
        with torch.no_grad():
            ref=feat(m.model,p);ref_logits=logits(ref).cpu();ref=ref.cpu()
        resident_lm=torch.cuda.memory_allocated()/(1<<20)
        encoder=m.model;del m;gc.collect();torch.cuda.empty_cache();torch.cuda.synchronize()
        resident_encoder=torch.cuda.memory_allocated()/(1<<20)
        count=sum(v.numel() for v in encoder.parameters());need(count>0 and len(encoder.layers)==18,'LAYOUT')
        # Save an actual standalone feature extractor, not the causal LM wrapper.
        encoder.to('cpu');gc.collect();torch.cuda.empty_cache()
        start=time.monotonic();encoder.save_pretrained(dest,safe_serialization=True,max_shard_size='1GB');tok.save_pretrained(dest)
        shutil.copyfile(head,dest/'intent-head.safetensors')
        contract={'format':'R56_RESEARCH_ENCODER18','layers':18,'pool':'normalized_last_concat_normalized_user_span_div_sqrt2','knownDomain':True,'prompts':prompts,'headSHA':sha(dest/'intent-head.safetensors'),'sourceModelManifestSHA':'3a66f0da302fb61c4b5d186c06fd474065e683ffd5adf79371dbb2b777021844','qualification':'RESEARCH_ONLY'}
        (dest/'intent-contract.json').write_text(json.dumps(contract,indent=2))
        export_seconds=time.monotonic()-start
        del encoder,tok;gc.collect();torch.cuda.empty_cache();torch.cuda.synchronize()
        need(not any(f.is_symlink() for f in dest.rglob('*')),'SYMLINK')
        files={str(f.relative_to(dest)):{'bytes':f.stat().st_size,'sha256':sha(f)} for f in sorted(dest.rglob('*')) if f.is_file()}
        size=sum(v['bytes'] for v in files.values());need(0<size<4*(1<<30),'EXPORT_SIZE')
        manifest=out/'encoder-manifest.json';manifest.write_text(json.dumps(files,indent=2))
        # Fresh instance reload from export files, strict loading info.
        start=time.monotonic()
        r,info=AutoModel.from_pretrained(dest,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager',output_loading_info=True)
        need(not info.get('missing_keys') and not info.get('unexpected_keys') and not info.get('mismatched_keys') and not info.get('error_msgs'),'RELOAD_KEYS')
        need(len(r.layers)==18 and sum(v.numel() for v in r.parameters())==count,'RELOAD_LAYOUT')
        r.requires_grad_(False);r.to('cuda').eval();torch.cuda.synchronize();reload_seconds=time.monotonic()-start
        tok2=AutoTokenizer.from_pretrained(dest,local_files_only=True,trust_remote_code=False);p2=pack(tok2)
        need(all(torch.equal(a,b) for a,b in zip(p,p2)),'TOKEN_PARITY')
        weights2=load_file(str(dest/'intent-head.safetensors'),device='cuda');need(all(torch.equal(weights[k],weights2[k]) for k in weights),'HEAD_PARITY')
        torch.cuda.reset_peak_memory_stats()
        resident_reload=torch.cuda.memory_allocated()/(1<<20)
        z=feat(r,p2);delta=float((z.cpu()-ref).abs().max());ld=float((logits(z).cpu()-ref_logits).abs().max())
        need(delta<=1e-6 and ld<=1e-5,'FEATURE_PARITY')
        del z;times=[]
        for _ in range(7):
            start=time.monotonic();z=feat(r,p2);torch.cuda.synchronize();times.append(time.monotonic()-start);del z
        summary={'scope':'RESEARCH_ONLY_STANDALONE_ENCODER_EXPORT_PARITY','rows':len(examples),'encoderParameters':count,'exportBytes':size,'files':len(files),'residentTruncatedLM_MiB':resident_lm,'residentEncoderMiB':resident_encoder,'residentReloadMiB':resident_reload,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'featureMaxAbsDelta':delta,'logitMaxAbsDelta':ld,'medianEncodeSeconds':sorted(times)[3],'exportSeconds':export_seconds,'reloadSeconds':reload_seconds,'manifestSHA':sha(manifest),'elapsedSeconds':time.monotonic()-t}
        need(summary['elapsedSeconds']<270 and summary['peakReservedMiB']<14336,'BUDGET')
        (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
