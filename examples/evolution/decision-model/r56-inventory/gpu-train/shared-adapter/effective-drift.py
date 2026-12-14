"""Read-only actual effective B@A update distance, via rank-sized Gram matrices."""
import pathlib,json,sys,hashlib,collections,math
P=pathlib.Path
from contracts import PARENT,REPAIR
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 import torch
 from safetensors.torch import load_file
 torch.set_num_threads(2)
 base=P.home()/'.cache/domain-harness/v01110';out=P(sys.argv[1])
 p=base/'r56-inventory-unattended01/mlp-factor/adapter.safetensors';q=base/'r56-repair-transfer01/transfer/adapter.safetensors'
 assert sha(p)==PARENT and sha(q)==REPAIR
 a,b=load_file(str(p),device='cpu'),load_file(str(q),device='cpu')
 assert set(a)==set(b)
 def inner(A,B,C,D):return float(((B.T@D)*(A@C.T)).sum())
 g=collections.defaultdict(lambda:[0.,0.,0.]);n=0
 for k in a:
    if not k.endswith('.a'):continue
    k2=k[:-2]+'.b';A,B,C,D=(v.double() for v in (a[k],a[k2],b[k],b[k2]))
    assert A.shape==C.shape and B.shape==D.shape and all(bool(torch.isfinite(v).all()) for v in (A,B,C,D))
    u,v,w=inner(A,B,A,B),inner(C,D,C,D),inner(A,B,C,D)
    for group in ('all',k.split('.')[-2]):
        for i,t in enumerate((u,v,w)):g[group][i]+=t
    n+=1
 assert n==24
 result={k:{'relativeEffectiveDelta':math.sqrt(max(0.,u+v-2*w)/u),'effectiveCosine':w/math.sqrt(u*v)} for k,(u,v,w) in g.items()}
 result.update(modules=n,parentSHA256=PARENT,repairSHA256=REPAIR,scope='DESCRIPTIVE_EFFECTIVE_UPDATE_DISTANCE_NOT_CAUSAL')
 out.write_text(json.dumps(result,indent=2));print(json.dumps(result))
if __name__=='__main__':main()
