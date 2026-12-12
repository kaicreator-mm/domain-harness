"""Bounded manual loss scale, FP32 adapter gradients and FP64 norm.
Skip only nonfinite gradients, never apply them. Not a full optimizer resume.
"""
import math
class StableScale:
    def __init__(self,scale=128.,ceiling=512.,floor=1.,growth_interval=512):
        self.scale=scale;self.ceiling=ceiling;self.floor=floor;self.growth_interval=growth_interval
        self.good=0;self.skipped=0;self.consecutive=0
    def step(self,torch,opt,params,loss):
        if not bool(torch.isfinite(loss)):raise RuntimeError('NONFINITE_LOSS')
        before=self.scale
        (loss*before).backward()
        grads=[(k,p.grad) for k,p in params.items() if p.grad is not None]
        if not grads:raise RuntimeError('NO_GRAD')
        if any(g.dtype!=torch.float32 for _,g in grads):raise RuntimeError('GRAD_DTYPE')
        with torch.no_grad():
            for _,g in grads:g.div_(before)
            # Norms in FP64 avoid FP32 norm-accumulator overflow.
            norms=torch.stack([torch.linalg.vector_norm(g,dtype=torch.float64) for _,g in grads])
            finite=torch.isfinite(norms)
            if not bool(finite.all()):
                bad=[k for (k,_),ok in zip(grads,finite.tolist()) if not ok]
                opt.zero_grad(set_to_none=True);self.skipped+=1;self.consecutive+=1;self.good=0
                self.scale=max(self.floor,before/2)
                return {'updated':False,'scaleBefore':before,'scaleAfter':self.scale,'bad':bad,'norm':None}
            norm=float(torch.linalg.vector_norm(norms))
            if not math.isfinite(norm):raise RuntimeError('NONFINITE_AGGREGATE_NORM')
            factor=min(1.,1./(norm+1e-6))
            for _,g in grads:g.mul_(factor)
        opt.step()
        self.good+=1;self.consecutive=0
        if self.good>=self.growth_interval:
            self.scale=min(self.ceiling,before*2);self.good=0
        return {'updated':True,'scaleBefore':before,'scaleAfter':self.scale,'bad':[],'norm':norm}
def selftest(torch,device):
    p=torch.nn.Parameter(torch.tensor([1.,2.],device=device))
    opt=torch.optim.AdamW([p],lr=.01);s=StableScale(growth_interval=1)
    old=p.detach().clone()
    # Finite loss with deliberate nonfinite backward gradient.
    hook=p.register_hook(lambda g:torch.full_like(g,float('inf')))
    r=s.step(torch,opt,{'p':p},p.square().sum());hook.remove()
    assert not r['updated'] and s.scale==64 and torch.equal(p,old) and not opt.state
    opt.zero_grad(set_to_none=True)
    r=s.step(torch,opt,{'p':p},p.square().sum())
    assert r['updated'] and s.scale==128 and not torch.equal(p,old)
    print('OVERFLOW_SKIP_RECOVERY_PASS',device,flush=True)
if __name__=='__main__':
    import sys,torch
    selftest(torch,sys.argv[1] if len(sys.argv)>1 else 'cpu')
