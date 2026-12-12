"""Isolated weight quantizer calibration against exact FP16 matrices.
No model construction, tokenization, domain data, inference, workflow or tool-loop.
"""
import contextlib,fcntl,hashlib,json,pathlib,resource,subprocess,sys,time
import torch
from safetensors import safe_open
from safetensors.torch import save_file
P=pathlib.Path
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        while b:=f.read(4<<20):h.update(b)
    return h.hexdigest()
def verify(root,manifest,pin,subset=None):
    assert sha(manifest)==pin
    files=json.loads(manifest.read_text())
    for n,v in files.items():
        if subset is not None and n not in subset:continue
        f=root/n;assert not f.is_symlink() and f.stat().st_size==v['bytes'] and sha(f)==v['sha256']
    return files
def unpack(q):
    return torch.stack(((q&15).to(torch.int8)-8,(q>>4).to(torch.int8)-8),-1).flatten(-2)
def pack(q):
    assert int(q.min())>=-7 and int(q.max())<=7
    u=(q.to(torch.int16)+8).to(torch.uint8)
    return (u[...,0::2]|(u[...,1::2]<<4)).contiguous()
def reconstruct(q,s):return (q.half()*s.half()).float()
def group_sse(w,q,s):return (w-reconstruct(q,s)).square().sum(-1,keepdim=True)
def improve(w,q,s,rounds,scale_only):
    bestq=q.clone();bests=s.clone()
    old=group_sse(w,bestq,bests)
    start=float(old.sum())
    trace=[start]
    for j in range(rounds):
        z=bestq.float()
        # Exact least-squares scale for fixed integer codes, then round to
        # actual deployed half precision. Accept only non-increasing group SSE.
        sc=((w*z).sum(-1,keepdim=True)/z.square().sum(-1,keepdim=True).clamp_min(1)).clamp_min(1e-7).half()
        sc=torch.where(z.square().sum(-1,keepdim=True)>0,sc,bests)
        qs=[bestq]
        if not scale_only:qs.append((w/sc.float()).round().clamp(-7,7).to(torch.int8))
        for candidate in qs:
            loss=group_sse(w,candidate,sc);keep=loss<old
            bestq=torch.where(keep,candidate,bestq);bests=torch.where(keep,sc,bests)
            old=torch.minimum(loss,old)
        trace.append(float(old.sum()))
    assert all(a>=b-1e-6*max(1,a) for a,b in zip(trace,trace[1:]))
    assert torch.equal(pack(bestq),pack(unpack(pack(bestq))))
    return bestq,bests,trace
def main():
    torch.set_num_threads(2)
    assert sha(P(sys.prefix)/'requirements.lock')=='337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2'
    base=P.home()/'.cache/domain-harness/v01110'
    ex=base/'r56-cross-domain-encoder-export01';fp=ex/'encoder18'
    pr=base/'r56-encoder-quant-export01'
    idx='model.safetensors.index.json'
    mf='496a016b96ae9ae920d4fee4fae2fa22c45b4a99ac178fb04e794f4b0a86ea1e'
    verify(fp,ex/'encoder-manifest.json',mf,{idx,*[f'model-0000{i}-of-00003.safetensors' for i in (1,2,3)]})
    pins={4:'8b8675280edbf8224c6e3916d5cb45f93016ae8dc28091dd28af685a1e199a0c',8:'2f0eaf2833be327612f8b380077ca650668d1549b3eb9e68fa348973e5ceac8e'}
    for bits,pin in pins.items():verify(pr/f'q{bits}',pr/f'q{bits}-manifest.json',pin,{'encoder.safetensors'})
    wm=json.loads((fp/idx).read_text())['weight_map']
    out=P(sys.argv[1]);assert out.is_dir() and not (out/'selected-calibrated-q4.safetensors').exists()
    rows=[];tensors={};started=time.monotonic()
    with contextlib.ExitStack() as stack:
        for p in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
            f=stack.enter_context(p.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        assert int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100
        assert torch.cuda.get_device_capability(0)==(7,0)
        torch.cuda.reset_peak_memory_stats()
        f4=stack.enter_context(safe_open(str(pr/'q4'/'encoder.safetensors'),framework='pt',device='cpu'))
        f8=stack.enter_context(safe_open(str(pr/'q8'/'encoder.safetensors'),framework='pt',device='cpu'))
        for li in (0,9,17):
            for name in ('self_attn.k_proj','self_attn.q_proj','mlp.gate_proj','mlp.down_proj'):
                k=f'layers.{li}.{name}'
                with safe_open(str(fp/wm[k+'.weight']),framework='pt',device='cpu') as fw:w=fw.get_tensor(k+'.weight').cuda().float()
                o,i=w.shape;assert i%64==0
                q0=unpack(f4.get_tensor(k+'.qweight').cuda());s0=f4.get_tensor(k+'.scale').cuda()
                q8=f8.get_tensor(k+'.qweight').cuda();s8=f8.get_tensor(k+'.scale').cuda()
                g=w.reshape(o,i//64,64)
                assert q0.shape==q8.shape==g.shape and s0.shape==s8.shape==(o,i//64,1)
                assert bool(torch.isfinite(g).all()) and bool(torch.isfinite(s0).all()) and float(s0.min())>0
                a,sa,ta=improve(g,q0,s0,1,True)
                b,sb,tb=improve(g,q0,s0,4,False)
                assert torch.equal(unpack(pack(b)),b)
                candidates={'q4_maxabs':(q0,s0),'q4_scale_only':(a,sa),'q4_alternating4':(b,sb),'q8_reference':(q8,s8)}
                sq=float(w.square().sum());metrics={}
                for key,(q,s) in candidates.items():
                    z=reconstruct(q,s).reshape(o,i)
                    metrics[key]={'weightSSE':float((w-z).square().sum()),'weightSignal':sq,'outputs':{}}
                # No activation examples used in calibration. Independent synthetic
                # numerical probes: isotropic and heteroskedastic columns, 64 rows each.
                for j,dist in enumerate(('isotropic','heteroskedastic')):
                    gen=torch.Generator(device='cuda');gen.manual_seed(57170+li*100+j)
                    x=torch.randn((64,i),device='cuda',generator=gen,dtype=torch.float32)
                    if j:x=x*torch.linspace(.25,2,i,device='cuda')
                    y=x@w.T;sig=float(y.square().sum())
                    for key,(q,s) in candidates.items():
                        z=reconstruct(q,s).reshape(o,i)
                        yz=x@z.T
                        metrics[key]['outputs'][dist]={'sse':float((y-yz).square().sum()),'signal':sig,'elements':y.numel()}
                for key in ('q4_scale_only','q4_alternating4'):
                    assert metrics[key]['weightSSE']<=metrics['q4_maxabs']['weightSSE']*(1+1e-6)
                # Save selected calibrated matrices only; no complete model artifact,
                # never overwrite or repackage a historical checkpoint.
                tensors[k+'.qweight']=pack(b).cpu()
                tensors[k+'.scale']=sb.cpu().contiguous()
                row={'matrix':k,'shape':[o,i],'elements':o*i,'metrics':metrics,'scaleOnlyTrace':ta,'alternatingTrace':tb}
                rows.append(row);print(json.dumps(row),flush=True)
                del w,g,q0,s0,q8,s8,a,sa,b,sb,candidates,z,y,yz,x
        assert len(rows)==12 and len(tensors)==24
        torch.cuda.synchronize()
        peak=torch.cuda.max_memory_allocated()/(1<<20)
    artifact=out/'selected-calibrated-q4.safetensors'
    save_file(tensors,str(artifact))
    with safe_open(str(artifact),framework='pt',device='cpu') as f:
        assert set(f.keys())==set(tensors)
        assert all(torch.equal(f.get_tensor(k),v) for k,v in tensors.items())
    summary={'status':'SCOPED_WEIGHT_CALIBRATION_COMPLETE','baseManifest':mf,'packedManifests':pins,'matrices':len(rows),'elements':sum(r['elements'] for r in rows),'rows':rows,'calibrationRounds':4,'selectedArtifact':{'sha256':sha(artifact),'bytes':artifact.stat().st_size,'tensorCount':len(tensors),'reloadExact':True},'seconds':time.monotonic()-started,'peakAllocatedMiB':peak,'newModelCalls':0,'newModelFitUpdates':0,'qualification':False,'scope':'weight-domain optimization and synthetic linear numerical error only; not task or model quality'}
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps({k:v for k,v in summary.items() if k!='rows'}),flush=True)
if __name__=='__main__':main()
