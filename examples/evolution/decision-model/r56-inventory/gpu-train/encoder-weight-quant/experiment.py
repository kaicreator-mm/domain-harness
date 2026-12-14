"""Actual packed weight-only resident quantization; native FP16 dequantized matmul.
Archived diagnostic replay for quantization comparison, not fresh quality qualification."""
import pathlib,sys,json,time,contextlib,fcntl,subprocess,math,gc
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha
import torch
from transformers import AutoModel,AutoTokenizer
from safetensors.torch import save_file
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
    torch.manual_seed(56050);torch.set_num_threads(2);t=time.monotonic()
    out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    ex=base/'r56-cross-domain-encoder-export01';model=ex/'encoder18';manifest=ex/'encoder-manifest.json'
    need(sha(manifest)=='496a016b96ae9ae920d4fee4fae2fa22c45b4a99ac178fb04e794f4b0a86ea1e','MANIFEST')
    files=json.loads(manifest.read_text())
    need(set(files)=={str(f.relative_to(model)) for f in model.rglob('*') if f.is_file()},'FILES')
    for n,v in files.items():
        f=model/n;need(not f.is_symlink() and f.stat().st_size==v['bytes'] and sha(f)==v['sha256'],'MODEL_FILE')
    prior=base/'r56-cross-domain-fresh01'
    pins={'fit.json':'7297eb56f86c23de75c1fb450c57b977e12791b41169d2f59baedc333018382b','cal.json':'6e73706b51bdf017c7907491d6b35a1b2e0f9a4005222a5c77fa8a977ce27129','dev.json':'759e004cacfd441ee3a01100546c84a249eb9149a8a1473feea75e8202248806','18-specific-concat.safetensors':'8b5942caac80b6b518307293c107bf29a43ed418c1d090ae7fbdcac441e1efdc'}
    for n,v in pins.items():need(sha(prior/n)==v,'DATA_PIN')
    fit,cal,dev=[json.loads((prior/(s+'.json')).read_text()) for s in ('fit','cal','dev')]
    need([len(r) for r in (fit,cal,dev)]==[280,28,168],'COUNT')
    contract={'minExact':152,'maxLossVsFP16':3,'minResidentSavingQ8':.25,'minResidentSavingQ4':.45}
    (out/'contract.json').write_text(json.dumps(contract))
    with contextlib.ExitStack() as es:
        for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
            f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100,'GPU_BUSY')
        need(torch.cuda.get_device_capability(0)==(7,0),'SM70')
        need(sha(P(sys.prefix)/'requirements.lock')=='337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2','ENV')
        tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
        prompts=['Classify the requested tutoring assistance, not its answer.','Classify the requested workshop planning information, not its answer.']
        pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
        def pack(rr):
            items=[]
            for r in rr:
                msg=[{'role':'system','content':prompts[r['domain']]},{'role':'user','content':r['text']}]
                rendered=tok.apply_chat_template(msg,tokenize=False,add_generation_prompt=True,enable_thinking=False)
                ids=tok.apply_chat_template(msg,tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
                e=tok(rendered,add_special_tokens=False,return_offsets_mapping=True);need(e['input_ids']==ids and len(ids)<=256,'TOKEN')
                a=rendered.find(r['text']);need(a>=0 and rendered.count(r['text'])==1,'SPAN')
                ix=[i for i,(s,z) in enumerate(e['offset_mapping']) if s<z and s<a+len(r['text']) and z>a];need(bool(ix),'SPAN')
                items.append((ids,ix))
            lens=torch.tensor([len(q) for q,_ in items],device='cuda');w=int(lens.max())
            q=torch.tensor([v+[pad]*(w-len(v)) for v,_ in items],device='cuda');mask=(torch.arange(w,device='cuda')[None,:]<lens[:,None]).long()
            span=torch.zeros((len(items),w),device='cuda')
            for j,(_,ix) in enumerate(items):span[j,ix]=1./len(ix)
            return q,mask,lens,span
        packs=[[pack(rr[i:i+24]) for i in range(0,len(rr),24)] for rr in (fit,cal,dev)]
        y=torch.tensor([r['label']+7*r['domain'] for r in fit],device='cuda')
        def labels(rr):return torch.tensor([r['label']+7*r['domain'] for r in rr],device='cuda')
        def mask(z,d):return z.masked_fill(torch.arange(14,device='cuda')[None,:]//7!=d[:,None],-1e4)
        def score(z,rr):
            yy=labels(rr);pr=mask(z,yy//7).argmax(1);hit=pr==yy
            return {'rows':len(rr),'exact':int(hit.sum()),'education':int((hit&(yy//7==0)).sum()),'workshop':int((hit&(yy//7==1)).sum())},pr.cpu().tolist()
        from safetensors.torch import load_file
        archived=load_file(str(prior/'18-specific-concat.safetensors'),device='cuda')
        gen=torch.Generator().manual_seed(56050);batches=[ix for _ in range(3) for ix in torch.randperm(len(fit),generator=gen).split(24)]
        ref=None;result={};pred={};states={};all_peak=0
        for bits in (16,8,4):
            start=time.monotonic()
            m,info=AutoModel.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager',output_loading_info=True)
            need(not info.get('missing_keys') and not info.get('unexpected_keys') and not info.get('mismatched_keys') and len(m.layers)==18,'RELOAD')
            count=0;quantized=0
            if bits!=16:
                for layer in m.layers:
                    for n,b in list(layer.named_modules()):
                        if not isinstance(b,torch.nn.Linear):continue
                        par,key=n.rsplit('.',1);z=QuantLinear(b,bits);quantized+=b.weight.numel()
                        setattr(layer.get_submodule(par),key,z);count+=1
                del b,z,layer
                need(count==126,'LINEAR_COUNT')
            m.requires_grad_(False);m.to('cuda').eval();gc.collect();torch.cuda.empty_cache();torch.cuda.synchronize()
            resident=torch.cuda.memory_allocated()/(1<<20)
            model_bytes=sum(v.numel()*v.element_size() for v in m.parameters())+sum(v.numel()*v.element_size() for v in m.buffers())
            torch.cuda.reset_peak_memory_stats()
            def enc(p):
                q,mask_,lens,span=p
                with torch.no_grad():
                    z=m(input_ids=q,attention_mask=mask_,use_cache=False).last_hidden_state.float()
                    a=torch.nn.functional.normalize(z[torch.arange(len(q),device='cuda'),lens-1],dim=1)
                    b=torch.nn.functional.normalize((z*span[:,:,None]).sum(1),dim=1)
                    return torch.cat((a,b),1)/math.sqrt(2)
            def features(pp):return torch.cat([enc(p) for p in pp])
            x=features(packs[0]);cx=features(packs[1])
            one=torch.nn.functional.one_hot(y,14).float();mu=x.mean(0);ym=one.mean(0);a=x-mu
            w=a.T@torch.linalg.solve(a@a.T+.01*torch.eye(len(a),device='cuda'),one-ym)
            h=torch.nn.Linear(x.shape[-1],14,device='cuda')
            h.load_state_dict({'weight':w.T,'bias':ym-mu@w})
            opt=torch.optim.AdamW(h.parameters(),lr=.003,weight_decay=.01)
            for ix in batches:
                opt.zero_grad(set_to_none=True);loss=torch.nn.functional.cross_entropy(mask(h(x[ix]),y[ix]//7),y[ix]);need(bool(torch.isfinite(loss)),'LOSS');loss.backward()
                norm=torch.nn.utils.clip_grad_norm_(h.parameters(),1.);need(bool(torch.isfinite(norm)),'GRAD');opt.step()
            state={k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()};save_file(state,str(out/f'head-{bits}.safetensors'))
            with torch.no_grad():calScore=score(h(cx),cal)[0]
            # Fixed recipe, no diagnostic-based fitting or threshold selection.
            _=features(packs[2]);torch.cuda.synchronize();times=[]
            for _ in range(3):
                st=time.monotonic();dx=features(packs[2]);torch.cuda.synchronize();times.append(time.monotonic()-st)
            with torch.no_grad():
                old= torch.nn.functional.linear(dx,archived['weight'],archived['bias'])
                fresh=h(dx)
            oldscore,oldp=score(old,dev);newscore,newp=score(fresh,dev)
            if bits==16:ref=dx.cpu()
            cos=float(torch.nn.functional.cosine_similarity(dx.cpu(),ref).mean());delta=float((dx.cpu()-ref).abs().max())
            peak=torch.cuda.max_memory_reserved()/(1<<20);all_peak=max(all_peak,peak)
            result[str(bits)]={'residentAllocatedMiB':resident,'modelTensorBytes':model_bytes,'quantizedLinearModules':count,'quantizedWeightElements':quantized,'peakReservedMiB':peak,'medianEncodeSeconds':sorted(times)[1],'loadQuantFitSeconds':time.monotonic()-start,'featureCosineMean':cos,'featureMaxAbsDelta':delta,'archivedHead':oldscore,'retrainedHead':newscore,'calRetrainedHead':calScore,'optimizerUpdates':len(batches)}
            pred[str(bits)]={'archived':oldp,'retrained':newp}
            need(time.monotonic()-t<260 and peak<14336,'BUDGET')
            del m,h,opt,x,cx,dx,old,fresh,a,w,mu,ym,one,_;gc.collect();torch.cuda.empty_cache()
        r=result['16'];passes={}
        for bits in ('8','4'):
            z=result[bits];saving=1-z['residentAllocatedMiB']/r['residentAllocatedMiB'];z['residentSaving']=saving
            z['retrainedPredictionParity']=sum(a==b for a,b in zip(pred['16']['retrained'],pred[bits]['retrained']))
            passes[bits]=z['retrainedHead']['exact']>=contract['minExact'] and z['retrainedHead']['exact']>=r['retrainedHead']['exact']-contract['maxLossVsFP16'] and saving>=contract['minResidentSavingQ'+bits]
        summary={'scope':'ARCHIVED_DIAGNOSTIC_QUANTIZATION_TECHNICAL_COMPARISON','fitRows':len(fit),'calRows':len(cal),'replayRows':len(dev),'ridgeFits':3,'optimizerUpdates':sum(v['optimizerUpdates'] for v in result.values()),'results':result,'passes':passes,'contract':contract,'peakReservedMiB':all_peak,'seconds':time.monotonic()-t,'limits':'FP16 embedding and norms retained; packed weights dequantized per forward, no native integer GEMM or exported compressed checkpoint; no new generalization claim'}
        (out/'predictions.json').write_text(json.dumps(pred));(out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
