"""Actual packed weight-only resident quantization; native FP16 dequantized matmul.
Archived diagnostic replay for quantization comparison, not fresh quality qualification."""
import pathlib,sys,json,time,contextlib,fcntl,subprocess,math,gc,shutil
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha
import torch
from transformers import AutoModel,AutoTokenizer,AutoConfig
from safetensors.torch import save_file,load_file
class QuantLinear(torch.nn.Module):
    def __init__(self,linear,bits):
        super().__init__();self.bits=bits
        w=linear.weight.detach().float();o,i=w.shape
        need(i%64==0 and linear.bias is None,'GEOMETRY')
        self.shape=(o,i);g=w.reshape(o,i//64,64);limit=127 if bits==8 else 7
        scale=(g.abs().amax(-1,keepdim=True)/limit).clamp_min(1e-7).half()
        q=(g/scale.float()).round().clamp(-limit,limit).to(torch.int8)
        if bits==4:
            u=(q.to(torch.int16)+8).to(torch.uint8)
            q=(u[...,0::2]|(u[...,1::2]<<4)).contiguous()
        self.register_buffer('qweight',q.contiguous());self.register_buffer('scale',scale.contiguous())
    def forward(self,x):
        q=self.qweight
        if self.bits==4:
            a=(q&15).to(torch.int8)-8;b=(q>>4).to(torch.int8)-8
            q=torch.stack((a,b),-1).flatten(-2)
        w=(q.to(x.dtype)*self.scale.to(x.dtype)).reshape(self.shape)
        return torch.nn.functional.linear(x,w)
def main():
    torch.set_num_threads(2);t=time.monotonic();out=P(sys.argv[1]);stage=sys.argv[2]
    base=P.home()/'.cache/domain-harness/v01110'
    ex=base/'r56-cross-domain-encoder-export01';model=ex/'encoder18';manifest=ex/'encoder-manifest.json'
    prior=base/'r56-encoder-weight-quant01';data=base/'r56-cross-domain-fresh01'
    need(sha(prior/'summary.json')=='59cba5b7722803b151b0a0d27053299c95eeaa00cda967ca61304f2796df31ab','RESULT_PIN')
    need(sha(prior/'predictions.json')=='02cc8a3fd1dc2c4494cb7bd12e2afefd865b87d2699698cb854d5bae931f5bd7','PRED_PIN')
    need(sha(data/'dev.json')=='759e004cacfd441ee3a01100546c84a249eb9149a8a1473feea75e8202248806','DEV_PIN')
    need(sha(P(sys.prefix)/'requirements.lock')=='337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2','ENV')
    headpins={8:'50e8c55baad81d648b438d41d4910467f2d3051b8aae8502f5278fac6013f7d9',4:'7a6ad7573a1500b9a1f7e07bf2f2b94e63a83aa16ba003c30ee424a943fd5d40'}
    if stage=='export':
        need(shutil.disk_usage(out).free>6*(1<<30),'DISK')
        need(sha(manifest)=='496a016b96ae9ae920d4fee4fae2fa22c45b4a99ac178fb04e794f4b0a86ea1e','MANIFEST')
        files=json.loads(manifest.read_text())
        for n,v in files.items():
            f=model/n;need(not f.is_symlink() and f.stat().st_size==v['bytes'] and sha(f)==v['sha256'],'MODEL_FILE')
        records={}
        for bits in (8,4):
            dest=out/f'q{bits}';dest.mkdir()
            m=AutoModel.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager')
            need(len(m.layers)==18,'ARCH');count=0
            for layer in m.layers:
                for n,b in list(layer.named_modules()):
                    if isinstance(b,torch.nn.Linear):
                        par,key=n.rsplit('.',1);setattr(layer.get_submodule(par),key,QuantLinear(b,bits));count+=1
            need(count==126,'MODULES');del b,layer
            sd={k:v.detach().cpu().contiguous() for k,v in m.state_dict().items()}
            save_file(sd,str(dest/'encoder.safetensors'));del sd,m;gc.collect()
            shutil.copyfile(model/'config.json',dest/'config.json')
            tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False);tok.save_pretrained(dest);del tok
            head=prior/f'head-{bits}.safetensors';need(sha(head)==headpins[bits],'HEAD_PIN');shutil.copyfile(head,dest/'intent-head.safetensors')
            c={'format':'R56_PACKED_GROUP64_ENCODER','bits':bits,'layers':18,'groupSize':64,'scale':'float16','linearExecution':'dequantize_fp16_per_forward','embedding':'fp16','norms':'fp16','pooling':'normalized_last_concat_normalized_user_span_div_sqrt2','knownDomain':True,'qualification':'TECHNICAL_RESEARCH_ONLY'}
            (dest/'contract.json').write_text(json.dumps(c,indent=2))
            fs={str(f.relative_to(dest)):{'bytes':f.stat().st_size,'sha256':sha(f)} for f in sorted(dest.rglob('*')) if f.is_file()}
            size=sum(v['bytes'] for v in fs.values());need(size<(1.6 if bits==8 else 1.2)*(1<<30),'SIZE')
            (out/f'q{bits}-manifest.json').write_text(json.dumps(fs,indent=2))
            records[str(bits)]={'bytes':size,'files':len(fs),'manifestSHA':sha(out/f'q{bits}-manifest.json')}
        (out/'export.json').write_text(json.dumps({'records':records,'seconds':time.monotonic()-t},indent=2));return
    need(stage=='reload','STAGE');rec=json.loads((out/'export.json').read_text())['records']
    dev=json.loads((data/'dev.json').read_text());expected=json.loads((prior/'predictions.json').read_text());need(len(dev)==168,'ROWS')
    with contextlib.ExitStack() as es:
        for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
            f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100,'GPU_BUSY')
        need(torch.cuda.get_device_capability(0)==(7,0),'SM70')
        results={}
        for bits in (8,4):
            dest=out/f'q{bits}';mf=out/f'q{bits}-manifest.json'
            need(sha(mf)==rec[str(bits)]['manifestSHA'],'MANIFEST_PIN');fs=json.loads(mf.read_text())
            need(set(fs)=={str(f.relative_to(dest)) for f in dest.rglob('*') if f.is_file()},'FILE_SET')
            for n,v in fs.items():
                f=dest/n;need(not f.is_symlink() and f.stat().st_size==v['bytes'] and sha(f)==v['sha256'],'FILE_PIN')
            # Construct new model from compressed package config only, never load original weights.
            st=time.monotonic();config=AutoConfig.from_pretrained(dest,local_files_only=True,trust_remote_code=False)
            m=AutoModel.from_config(config,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager')
            sd=load_file(str(dest/'encoder.safetensors'),device='cpu');count=0
            for i,layer in enumerate(m.layers):
                for n,b in list(layer.named_modules()):
                    if not isinstance(b,torch.nn.Linear):continue
                    par,key=n.rsplit('.',1);prefix=f'layers.{i}.{n}.'
                    q,scale=sd[prefix+'qweight'],sd[prefix+'scale'];o,ii=b.weight.shape
                    need(q.shape==(o,ii//64,64 if bits==8 else 32) and scale.shape==(o,ii//64,1) and q.dtype==(torch.int8 if bits==8 else torch.uint8) and scale.dtype==torch.float16,'LAYOUT')
                    z=QuantLinear.__new__(QuantLinear);torch.nn.Module.__init__(z);z.bits=bits;z.shape=(o,ii)
                    z.register_buffer('qweight',q);z.register_buffer('scale',scale);setattr(layer.get_submodule(par),key,z);count+=1
            need(count==126,'COUNT');del b,z,layer
            m.load_state_dict(sd,strict=True,assign=True);del sd
            m.requires_grad_(False);m.to('cuda').eval();gc.collect();torch.cuda.empty_cache();torch.cuda.synchronize()
            resident=torch.cuda.memory_allocated()/(1<<20);load_seconds=time.monotonic()-st
            tok=AutoTokenizer.from_pretrained(dest,local_files_only=True,trust_remote_code=False);pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
            prompts=['Classify the requested tutoring assistance, not its answer.','Classify the requested workshop planning information, not its answer.']
            def pack(rr):
                items=[]
                for r in rr:
                    msg=[{'role':'system','content':prompts[r['domain']]},{'role':'user','content':r['text']}]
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
            h=load_file(str(dest/'intent-head.safetensors'),device='cuda');torch.cuda.reset_peak_memory_stats()
            pp=[];s=time.monotonic()
            with torch.no_grad():
                for i in range(0,len(dev),24):
                    rr=dev[i:i+24];q,mask,lens,span=pack(rr);z=m(input_ids=q,attention_mask=mask,use_cache=False).last_hidden_state.float()
                    a=torch.nn.functional.normalize(z[torch.arange(len(q),device='cuda'),lens-1],dim=1)
                    b=torch.nn.functional.normalize((z*span[:,:,None]).sum(1),dim=1);x=torch.cat((a,b),1)/math.sqrt(2)
                    logits=torch.nn.functional.linear(x,h['weight'],h['bias']);need(bool(torch.isfinite(logits).all()),'FINITE')
                    d=torch.tensor([r['domain'] for r in rr],device='cuda');pp+=logits.masked_fill(torch.arange(14,device='cuda')[None,:]//7!=d[:,None],-1e4).argmax(1).cpu().tolist()
            torch.cuda.synchronize();matches=sum(a==b for a,b in zip(pp,expected[str(bits)]['retrained']))
            need(matches==168,'REPLAY')
            results[str(bits)]={'rows':168,'matches':matches,'residentMiB':resident,'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'loadSeconds':load_seconds,'encodeAndHeadSeconds':time.monotonic()-s}
            del m,h,tok,q,mask,lens,span,z,a,b,x,logits,d;gc.collect();torch.cuda.empty_cache()
        summary={'scope':'STANDALONE_PACKED_ENCODER_FRESH_PROCESS_RELOAD','export':rec,'reload':results,'totalMatches':sum(v['matches'] for v in results.values()),'seconds':time.monotonic()-t,'noNewQualityScore':True}
        (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
