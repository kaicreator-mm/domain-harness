"""CPU reference block on synthetic tensors. Explicit RoPE frequencies; no native parity claim."""
import hashlib, io, json, math, resource, time
import torch
import torch.nn.functional as F
from cpu_adapter_core import require, logits_delta, rms


def mask(n, window=None):
    require(type(n) is int and n>0 and (window is None or type(window) is int and window>0), 'MASK')
    d=torch.arange(n)[:,None]-torch.arange(n)[None,:]
    return (d>=0) & ((d<window) if window is not None else True)


def rope(x,freq):
    require(x.shape[-1]==2*freq.numel(),'ROPE_SHAPE')
    angle=torch.arange(x.shape[0],dtype=x.dtype)[:,None,None]*freq[None,None,:]
    a,b=x.chunk(2,-1)
    return torch.cat((a*angle.cos()-b*angle.sin(),b*angle.cos()+a*angle.sin()),-1)


def attention(q,k,v,window=None,scale=1.):
    require(q.ndim==k.ndim==v.ndim==3 and k.shape==v.shape and q.shape[0]==k.shape[0] and q.shape[-1]==k.shape[-1] and q.shape[1]%k.shape[1]==0,'GQA_SHAPE')
    repeat=q.shape[1]//k.shape[1];k=k.repeat_interleave(repeat,1);v=v.repeat_interleave(repeat,1)
    p=(torch.einsum('thd,shd->hts',q,k)*scale).masked_fill(~mask(q.shape[0],window),-torch.inf).softmax(-1)
    return torch.einsum('hts,shd->thd',p,v)


def block(x,w,p,ad=None):
    ad={} if ad is None else ad;mode,d,qh,kvh,freq,window=p
    require(mode in ('DENSE','GEMMA_SWA','GEMMA_FULL'),'MODE')
    gem=mode!='DENSE';full=mode=='GEMMA_FULL'
    require(not full or ('v' not in w and 'v' not in ad),'FULL_V_NOT_INDEPENDENT')
    require(set(ad)<=set(w)&{'q','k','v','o','gate','up','down'},'UNKNOWN_ADAPTER')
    def mat(name,x):
        out=F.linear(x,w[name]);return out+logits_delta(x,*ad[name]) if name in ad else out
    h=rms(x,w['attn_norm']);n=x.shape[0]
    q=mat('q',h).reshape(n,qh,d);k=mat('k',h).reshape(n,kvh,d);v=k if full else mat('v',h).reshape(n,kvh,d)
    if gem:q=rms(q,w['q_norm']);k=rms(k,w['k_norm']);v=rms(v)
    a=mat('o',attention(rope(q,freq),rope(k,freq),v,window,1. if gem else d**-.5).reshape(n,qh*d))
    if gem:a=rms(a,w['post_attn_norm'])
    h=x+a;f=rms(h,w['ffn_norm']);gate=mat('gate',f)
    f=mat('down',(F.gelu(gate,approximate='tanh') if gem else F.silu(gate))*mat('up',f))
    if gem:f=rms(f,w['post_ffn_norm'])
    return (h+f)*w['output_scale'] if gem else h+f


def fixture(mode,h,ff,qh,kvh,d,window,dtype=torch.float32):
    g=torch.Generator().manual_seed(30);shapes={'q':(qh*d,h),'k':(kvh*d,h),'o':(h,qh*d),'gate':(ff,h),'up':(ff,h),'down':(h,ff)}
    if mode!='GEMMA_FULL':shapes['v']=(kvh*d,h)
    w={k:torch.randn(s,generator=g,dtype=dtype).div_(math.sqrt(s[1])) for k,s in shapes.items()}
    for k in ('attn_norm','ffn_norm'):w[k]=torch.ones(h,dtype=dtype)
    if mode!='DENSE':
        for k in ('post_attn_norm','post_ffn_norm'):w[k]=torch.ones(h,dtype=dtype)
        w['q_norm']=torch.ones(d,dtype=dtype);w['k_norm']=torch.linspace(.8,1.2,d,dtype=dtype);w['output_scale']=torch.tensor(.8,dtype=dtype)
    freq=(10000. if mode=='GEMMA_SWA' else 1000000. if mode=='GEMMA_FULL' else 5000000.)**(-torch.arange(0,d,2,dtype=dtype)/d)
    # Synthetic proportional-RoPE frequency table, not a native runtime export.
    if mode=='GEMMA_FULL':freq[max(1,d//8):]=0
    return w,(mode,d,qh,kvh,freq,window),g


def tests():
    checks=[]
    def check(name,ok):require(bool(ok),name);checks.append(name)
    def reject(name,fn,reason):
        try:fn()
        except ValueError as e:check(name,str(e)==reason)
        else:raise ValueError(name)
    m=mask(1026,1024);check('1024-window edge',m[1024,1] and not m[1024,0])
    q=torch.randn(5,4,4,dtype=torch.double);k=torch.randn(5,2,4,dtype=torch.double);v=torch.randn_like(k)
    for window in (None,3):
        ref=F.scaled_dot_product_attention(q.transpose(0,1)[None],k.repeat_interleave(2,1).transpose(0,1)[None],v.repeat_interleave(2,1).transpose(0,1)[None],attn_mask=mask(5,window),scale=.5)[0].transpose(0,1)
        check('SDPA reference '+str(window),torch.allclose(attention(q,k,v,window,.5),ref,atol=1e-12))
    for mode in ('DENSE','GEMMA_SWA','GEMMA_FULL'):
        w,p,g=fixture(mode,8,12,2,1,4,3 if mode=='GEMMA_SWA' else None,torch.double)
        x=torch.randn(5,8,generator=g,dtype=torch.double);x1=x.clone();x1[3:]+=10
        check(mode+' causal prefix',torch.allclose(block(x,w,p)[:3],block(x1,w,p)[:3],atol=1e-12,rtol=1e-12))
        a=(torch.randn(2,8,generator=g,dtype=torch.double)*.05).requires_grad_();b=(torch.randn(4,2,generator=g,dtype=torch.double)*.05).requires_grad_()
        check(mode+' K factor gradcheck',torch.autograd.gradcheck(lambda a,b:block(x,w,p,{'k':(a,b)}),(a,b),fast_mode=True,atol=1e-6,rtol=1e-4))
    reject('full V rejected',lambda:block(x,w,p,{'v':(a,b)}),'FULL_V_NOT_INDEPENDENT')
    reject('unknown target rejected',lambda:block(x,w,p,{'bad':(a,b)}),'UNKNOWN_ADAPTER')
    reject('invalid window rejected',lambda:mask(4,0),'MASK')
    return checks


def fit(mode,h,ff,qh,kvh,d,window,steps=6):
    w,p,g=fixture(mode,h,ff,qh,kvh,d,window);x=torch.randn(6,h,generator=g);cal=torch.randn(6,h,generator=g)
    names=('k','o','down');rank=4
    def factors(name,teacher):
        o,i=w[name].shape;a=torch.randn(rank,i,generator=g)*(.15/math.sqrt(i));b=torch.randn(o,rank,generator=g)*.08 if teacher else torch.zeros(o,rank)
        return a.requires_grad_(not teacher),b.requires_grad_(not teacher)
    teacher={n:factors(n,True) for n in names};ad={n:factors(n,False) for n in names};params=[t for pair in ad.values() for t in pair];versions={k:v._version for k,v in w.items()}
    with torch.no_grad():
        base=block(x,w,p);target=block(x,w,p,teacher);ct=block(cal,w,p,teacher)
        require(torch.equal(base,block(x,w,p,ad)),'ZERO_ADAPTER');initial=float(F.mse_loss(base,target));cal0=float(F.mse_loss(block(cal,w,p),ct))
    opt=torch.optim.Adam(params,lr=.0002);curve=[];grad=[];start=time.monotonic()
    for _ in range(steps):
        opt.zero_grad(set_to_none=True);F.mse_loss(block(x,w,p,ad),target).backward()
        require(all(t.grad is not None and bool(torch.isfinite(t.grad).all()) for t in params),'FINITE_GRADIENT')
        grad.append(float(torch.linalg.vector_norm(ad['k'][1].grad)));opt.step()
        with torch.no_grad():curve.append(float(F.mse_loss(block(x,w,p,ad),target)))
    with torch.no_grad():
        final=block(x,w,p,ad);cal1=float(F.mse_loss(block(cal,w,p,ad),ct))
        require(curve[-1]<initial,'NO_TRAIN_GAIN');require(all(v._version==versions[k] and not v.requires_grad and v.grad is None for k,v in w.items()),'BASE_MUTATED')
        f=io.BytesIO();torch.save({k:tuple(t.detach() for t in pair) for k,pair in ad.items()},f);raw=f.getvalue();loaded=torch.load(io.BytesIO(raw),weights_only=True)
        err=float((block(x,w,p,loaded)-final).abs().max());require(err==0,'RELOAD')
    return {'mode':mode,'hidden':h,'ff':ff,'qHeads':qh,'kvHeads':kvh,'headDim':d,'sequenceTokens':6,'window':window,'rank':rank,'baseElements':sum(t.numel() for t in w.values()),'trainableParams':sum(t.numel() for t in params),'targets':list(names),'updates':steps,'initialMSE':initial,'finalMSE':curve[-1],'trainCurve':curve,'calBefore':cal0,'calAfter':cal1,'kBGradientNorms':grad,'checkpointSHA256':hashlib.sha256(raw).hexdigest(),'reloadMaxError':err,'fitSeconds':time.monotonic()-start}


def main():
    torch.set_num_threads(2);torch.manual_seed(30);start=time.monotonic();checks=tests();rows=[]
    for spec in [('DENSE',2048,6144,16,2,128,None),('GEMMA_SWA',3840,15360,16,8,256,1024),('GEMMA_FULL',3840,15360,16,1,512,None)]:rows.append(fit(*spec))
    return {'status':'PASS_SYNTHETIC_REFERENCE_ONLY','torch':torch.__version__,'threads':2,'checks':checks,'fits':rows,'updates':sum(x['updates'] for x in rows),'wallSeconds':time.monotonic()-start,'peakRSSMiB':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,'realModelUpdates':0,'gpu':'NOT_RUN','nativeParity':'NOT_RUN','qualification':'NOT_EVALUATED'}


if __name__=='__main__':print(json.dumps(main(),indent=2))
