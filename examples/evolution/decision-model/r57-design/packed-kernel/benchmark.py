"""Standalone numerical kernel benchmark: selected archived weight matrices and random vectors.
Not model inference, workflow execution, training, or an admission path.
"""
import contextlib,fcntl,hashlib,json,math,pathlib,subprocess,sys,time
import torch,triton,triton.language as tl
from safetensors import safe_open
P=pathlib.Path
@triton.jit
def dequant(Q,S,W,N:tl.constexpr,BITS:tl.constexpr,BLOCK:tl.constexpr):
    i=tl.program_id(0)*BLOCK+tl.arange(0,BLOCK)
    if BITS==4:
        packed=tl.load(Q+i//2,i<N,other=0).to(tl.int32)
        q=((packed>>((i%2)*4))&15)-8
    else:
        q=tl.load(Q+i,i<N,other=0).to(tl.int32)
    s=tl.load(S+i//64,i<N,other=0).to(tl.float32)
    tl.store(W+i,q.to(tl.float32)*s,i<N)
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        while b:=f.read(4<<20):h.update(b)
    return h.hexdigest()
def base(q,s,bits,o,i):
    if bits==4:
        a=(q&15).to(torch.int8)-8;b=(q>>4).to(torch.int8)-8
        q=torch.stack((a,b),-1).flatten(-2)
    return (q.to(torch.float16)*s).reshape(o,i)
def candidate(q,s,bits,o,i):
    w=torch.empty((o,i),device=q.device,dtype=torch.float16)
    dequant[(triton.cdiv(o*i,1024),)](q,s,w,o*i,bits,1024,num_warps=4)
    return w
def bench(f):
    for _ in range(3):f()
    torch.cuda.synchronize()
    a=torch.cuda.Event(enable_timing=True);b=torch.cuda.Event(enable_timing=True)
    v=[]
    for _ in range(5):
        a.record()
        for _ in range(10):f()
        b.record();b.synchronize();v.append(a.elapsed_time(b)/10)
    return sorted(v)[2]
def main():
    torch.set_num_threads(2)
    assert sha(P(sys.prefix)/'requirements.lock')=='337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2'
    root=P.home()/'.cache/domain-harness/v01110/r56-encoder-quant-export01'
    pins={8:'2f0eaf2833be327612f8b380077ca650668d1549b3eb9e68fa348973e5ceac8e',4:'8b8675280edbf8224c6e3916d5cb45f93016ae8dc28091dd28af685a1e199a0c'}
    for bits,pin in pins.items():
        mf=root/f'q{bits}-manifest.json';assert sha(mf)==pin
        v=json.loads(mf.read_text())['encoder.safetensors'];f=root/f'q{bits}'/'encoder.safetensors'
        assert not f.is_symlink() and f.stat().st_size==v['bytes'] and sha(f)==v['sha256']
    with contextlib.ExitStack() as stack:
        for p in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
            f=stack.enter_context(p.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        assert int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100
        assert torch.cuda.get_device_capability(0)==(7,0)
        torch.manual_seed(1874)
        torch.cuda.reset_peak_memory_stats()
        for bits in (8,4):
            with safe_open(str(root/f'q{bits}'/'encoder.safetensors'),framework='pt',device='cpu') as f:
                for name in ('layers.0.self_attn.k_proj','layers.0.self_attn.q_proj','layers.0.mlp.gate_proj','layers.0.mlp.down_proj'):
                    q=f.get_tensor(name+'.qweight').contiguous().cuda();s=f.get_tensor(name+'.scale').contiguous().cuda()
                    o,g,k=q.shape;i=g*64
                    assert k==(32 if bits==4 else 64) and s.shape==(o,g,1)
                    w0=base(q,s,bits,o,i);w1=candidate(q,s,bits,o,i)
                    assert torch.equal(w0,w1),'DEQUANT_PARITY'
                    m={'bits':bits,'name':name,'shape':[o,i],'exactWeightElements':o*i,'dequantMs':{'baseline':bench(lambda:base(q,s,bits,o,i)),'fused':bench(lambda:candidate(q,s,bits,o,i))},'matmul':[]}
                    for n in (1,16,64):
                        x=torch.randn((n,i),device='cuda',dtype=torch.float16)
                        assert torch.equal(torch.nn.functional.linear(x,w0),torch.nn.functional.linear(x,w1)),'MATMUL_PARITY'
                        a=bench(lambda:torch.nn.functional.linear(x,base(q,s,bits,o,i)))
                        b=bench(lambda:torch.nn.functional.linear(x,candidate(q,s,bits,o,i)))
                        c=bench(lambda:torch.nn.functional.linear(x,w0))
                        m['matmul'].append({'rows':n,'baselineMs':a,'fusedMs':b,'cachedFP16Ms':c,'exactOutputElements':n*o})
                    print(json.dumps(m),flush=True)
                    del q,s,w0,w1,x
        torch.cuda.synchronize()
        print(json.dumps({'terminal':'PASS','device':torch.cuda.get_device_name(0),'peakAllocatedMiB':torch.cuda.max_memory_allocated()/(1<<20),'torch':torch.__version__,'triton':triton.__version__,'newModelCalls':0,'newFitUpdates':0,'qualification':False}),flush=True)
if __name__=='__main__':main()
