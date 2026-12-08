"""CPU Q8 activation and mixed integer dot reference; not CUDA MMVQ/MMQ parity.
Pinned GGML e18d1b21505423004e48b85403e3c699407e97c1:
ggml-quants.c 40ffe1e6bfda4797708607684c0de332aec3e06e,
ggml-cpu/quants.c 44ea9fae55f119ca3f45b6de1c8122dfc978e40b.
"""
import ctypes, json, pathlib, sys, time, resource
import numpy as np
import torch
from cpu_quant_adapter import require, decode, fixture_bytes, halves, LAYOUT, delta, sha


def q8(x, kind):
    require(kind in (8,15),'ACTIVATION_TYPE')
    n=32 if kind==8 else 256
    require(x.dtype==np.float32 and x.ndim==2 and x.shape[1]%n==0 and x.size>0 and np.isfinite(x).all(),'ACTIVATION_INPUT')
    v=x.reshape(-1,n);idx=np.abs(v).argmax(1);peak=v[np.arange(len(v)),idx,None]
    if kind==8:
        d=np.abs(peak)/np.float32(127);inv=np.divide(np.float32(1),d,out=np.zeros_like(d),where=d!=0)
        t=v*inv;q=np.copysign(np.floor(np.abs(t)+np.float32(.5)),t).clip(-127,127).astype(np.int8)
        d=d.astype(np.float16).astype(np.float32)
    else:
        inv=np.divide(np.float32(-127),peak,out=np.zeros_like(peak),where=peak!=0)
        d=np.divide(np.float32(1),inv,out=np.zeros_like(inv),where=inv!=0)
        q=np.rint(v*inv).clip(-127,127).astype(np.int8)
    require(np.isfinite(d).all(),'ACTIVATION_SCALE')
    sums=q.reshape(-1,n//16,16).sum(-1,dtype=np.int32)
    return d,q,sums


def mixed_dot(raw,typ,x):
    require(typ in LAYOUT,'WEIGHT_TYPE');n,size,_=LAYOUT[typ];i=x.shape[1];require(i%n==0 and len(raw)%(i//n*size)==0,'WEIGHT_SHAPE')
    o=len(raw)//(i//n*size);require(o>0,'WEIGHT_SHAPE');b=i//n
    d8,q8v,sums=q8(x,8 if typ==2 else 15);d8=d8.reshape(-1,b);q8v=q8v.reshape(-1,b,n).astype(np.int32);sums=sums.reshape(-1,b,n//16)
    w=np.frombuffer(raw,np.uint8).reshape(o,b,size);out=[]
    # Bounded output tiling, integer group reductions, float32 scale arithmetic.
    for off in range(0,o,64):
        z=w[off:off+64];r=z.reshape(-1,size);rows=len(z)
        if typ==2:
            q=np.concatenate((r[:,2:]&15,r[:,2:]>>4),1).astype(np.int32).reshape(rows,b,n)-8
            dw=halves(r[:,:2]).reshape(rows,b)
            dot=np.einsum('obn,tbn->tob',q,q8v,dtype=np.int32)
            val=dot.astype(np.float32)*dw[None]*d8[:,None]
        elif typ==12:
            s=r[:,4:16];q=r[:,16:].reshape(-1,4,32)
            sc=np.concatenate((s[:,:4]&63,(s[:,8:]&15)|((s[:,:4]>>6)<<4)),1).astype(np.int32).reshape(rows,b,8)
            mn=np.concatenate((s[:,4:8]&63,(s[:,8:]>>4)|((s[:,4:8]>>6)<<4)),1).astype(np.int32).reshape(rows,b,8)
            q=np.stack((q&15,q>>4),2).reshape(rows,b,8,32).astype(np.int32)
            dot=np.einsum('obgn,tbgn->tobg',q,q8v.reshape(-1,b,8,32),dtype=np.int32)
            a=(dot*sc[None]).sum(-1,dtype=np.int32);c=np.einsum('obg,tbg->tob',mn,sums.reshape(-1,b,8,2).sum(-1,dtype=np.int32),dtype=np.int32)
            val=a.astype(np.float32)*halves(r[:,:2]).reshape(rows,b)[None]*d8[:,None]-c.astype(np.float32)*halves(r[:,2:4]).reshape(rows,b)[None]*d8[:,None]
        else:
            ql=r[:,:128].reshape(-1,2,64);qh=r[:,128:192].reshape(-1,2,32)
            lo=np.stack((ql[:,:,:32]&15,ql[:,:,32:]&15,ql[:,:,:32]>>4,ql[:,:,32:]>>4),2)
            hi=np.stack(tuple((qh>>j)&3 for j in (0,2,4,6)),2)
            q=(lo|(hi<<4)).reshape(rows,b,16,16).astype(np.int32)-32
            sc=r[:,192:208].view(np.int8).astype(np.int32).reshape(rows,b,16)
            dot=np.einsum('obgn,tbgn->tobg',q,q8v.reshape(-1,b,16,16),dtype=np.int32)
            val=(dot*sc[None]).sum(-1,dtype=np.int32).astype(np.float32)*halves(r[:,208:210]).reshape(rows,b)[None]*d8[:,None]
        out.append(val.sum(-1,dtype=np.float32))
    result=np.concatenate(out,1);require(np.isfinite(result).all(),'NONFINITE_DOT');return result


class MixedSTE(torch.autograd.Function):
    @staticmethod
    def forward(ctx,x,w,raw,typ):
        require(x.device.type=='cpu' and x.dtype==torch.float32 and not w.requires_grad,'CPU_FROZEN_BASE')
        ctx.save_for_backward(w)
        return torch.from_numpy(mixed_dot(raw,typ,x.detach().contiguous().numpy()))
    @staticmethod
    def backward(ctx,g):
        w,=ctx.saved_tensors
        return g@w,None,None,None


def test_and_fit(lib):
    checks=[];comparisons=[];fits=[]
    def check(name,ok):require(bool(ok),name);checks.append(name)
    def reject(name,fn):
        try:fn()
        except ValueError:checks.append(name)
        else:raise ValueError(name)
    rng=np.random.default_rng(32)
    for typ,(n,size,name) in LAYOUT.items():
        x=rng.normal(size=(5,n*3)).astype(np.float32);x[0]=0;x[1,0]=4;x[1,1]=-4
        d,q,s=q8(x,8 if typ==2 else 15);cd=np.zeros_like(d);cq=np.zeros_like(q);cs=np.zeros_like(s)
        lib.ref_q8(8 if typ==2 else 15,x.ctypes.data,cd.ctypes.data,cq.ctypes.data,cs.ctypes.data,len(q))
        check(name+' activation scales',np.array_equal(d,cd));check(name+' activation codes',np.array_equal(q,cq));check(name+' activation sums',np.array_equal(s,cs))
        raw=fixture_bytes(typ,n*3,17,typ+32);w=decode(raw,typ,n*3,17);actual=mixed_dot(raw,typ,x);ref=np.empty_like(actual)
        lib.ref_mixed(typ,raw,d.ctypes.data,q.ctypes.data,ref.ctypes.data,5,17,3)
        err=float(np.max(np.abs(ref-actual)));check(name+' integer dot C parity',np.allclose(ref,actual,atol=2e-5,rtol=2e-5))
        deq=(d*q).reshape(x.shape);floatref=deq@w.T;check(name+' dequantized dot parity',np.allclose(floatref,actual,atol=2e-5,rtol=2e-5))
        comparisons.append({'weight':name,'activation':'Q8_0' if typ==2 else 'Q8_K','activationBlocks':len(q),'dotCount':actual.size,'scalarMaxError':err,'dequantDotMaxError':float(np.max(np.abs(floatref-actual))),'unquantizedDotMaxDifference':float(np.max(np.abs(x@w.T-actual)))})
        reject(name+' NaN activation',lambda:q8(np.full((1,n),np.nan,np.float32),8 if typ==2 else 15))
        t=torch.tensor(x,requires_grad=True);wt=torch.tensor(w);z=MixedSTE.apply(t,wt,raw,typ);z.sum().backward();check(name+' STE surrogate gradient',torch.equal(t.grad,torch.ones_like(z)@wt))
        check(name+' frozen weights',wt.grad is None and not wt.requires_grad)
        # Two low-rank projections separated by nonlinearity, frozen mixed-dot base in each.
        # The first adapter receives gradient through the second quantized projection.
        g=torch.Generator().manual_seed(32+typ);dim=512;raw=fixture_bytes(typ,dim,dim,100+typ);w=torch.from_numpy(decode(raw,typ,dim,dim));h=torch.randn(8,dim,generator=g)*.1
        a=(torch.randn(4,dim,generator=g)*.02).requires_grad_();b=torch.zeros(dim,4,requires_grad=True)
        ta=torch.randn(4,dim,generator=g)*.1;tb=torch.randn(dim,4,generator=g)*.1
        def forward(a,b):
            v=torch.tanh(MixedSTE.apply(h,w,raw,typ)+delta(h,a,b));return MixedSTE.apply(v,w,raw,typ)
        with torch.no_grad():target=forward(ta,tb);base=forward(a,b);initial=float((base-target).square().mean());zero=torch.equal(base,forward(a,b))
        opt=torch.optim.Adam([a,b],lr=.003);curve=[];grad=[]
        for _ in range(8):
            opt.zero_grad();loss=(forward(a,b)-target).square().mean();loss.backward();checkfinite=all(bool(torch.isfinite(t.grad).all()) for t in (a,b));require(checkfinite,'NONFINITE_GRAD');grad.append(float(b.grad.norm()));opt.step()
            with torch.no_grad():curve.append(float((forward(a,b)-target).square().mean()))
        check(name+' upstream STE adapter gradient',grad[0]>0 and all(np.isfinite(grad)));check(name+' bounded fit gain',curve[-1]<initial);check(name+' frozen base after fit',w.grad is None and not w.requires_grad)
        fits.append({'weight':name,'updates':8,'dim':dim,'rank':4,'params':a.numel()+b.numel(),'initialMSE':initial,'finalMSE':curve[-1],'curve':curve,'firstGradientNorm':grad[0]})
    return checks,comparisons,fits

if __name__=='__main__':
    torch.set_num_threads(2);start=time.monotonic();lib=ctypes.CDLL(str(pathlib.Path(sys.argv[1]).resolve()));lib.ref_q8.argtypes=[ctypes.c_int]+[ctypes.c_void_p]*4+[ctypes.c_int];lib.ref_mixed.argtypes=[ctypes.c_int,ctypes.c_char_p]+[ctypes.c_void_p]*3+[ctypes.c_int]*3;lib.ref_q8.restype=lib.ref_mixed.restype=None
    checks,comparisons,fits=test_and_fit(lib);print(json.dumps({'status':'PASS_CPU_SYNTHETIC_ONLY','checks':checks,'comparisons':comparisons,'fits':fits,'updates':sum(v['updates'] for v in fits),'torch':torch.__version__,'numpy':np.__version__,'wallSeconds':time.monotonic()-start,'peakRSSMiB':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,'gpu':'NOT_RUN','nativeParity':'NOT_RUN','realModelUpdates':0},indent=2))
