"""CPU best rank-r approximation of actual effective repair-minus-inventory LoRA."""
import pathlib,sys,json,hashlib,math
P=pathlib.Path
PARENT='57e1a314988e08161f1a9de5b4456e474321cad67b1b934e7eef1aa9d1513bdc'
REPAIR='7bb27d37d34131764c0cee660e3ed218d818f4645835ef078d1181807765e83e'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 import torch
 from safetensors.torch import load_file,save_file
 torch.set_num_threads(2)
 base=P.home()/'.cache/domain-harness/v01110';out=P(sys.argv[1])
 p=base/'r56-inventory-unattended01/mlp-factor/adapter.safetensors';q=base/'r56-repair-transfer01/transfer/adapter.safetensors'
 assert sha(p)==PARENT and sha(q)==REPAIR
 a,b=load_file(str(p),device='cpu'),load_file(str(q),device='cpu')
 assert set(a)==set(b)
 # Delta = [B_repair,-B_parent] [A_repair;A_parent].
 # QR on thin factors and SVD of 16x16 core, not dense weight matrices.
 total=0.;error={r:0. for r in (1,2,4,8,16)};params=0;res={};detail={}
 for k in sorted(a):
    if not k.endswith('.a'):continue
    k2=k[:-2]+'.b';A,B,C,D=[x.double() for x in (a[k],a[k2],b[k],b[k2])]
    assert A.shape==C.shape and B.shape==D.shape and A.shape[0]==B.shape[1]==8
    assert all(bool(torch.isfinite(v).all()) for v in (A,B,C,D))
    L=torch.cat((D,-B),dim=1);R=torch.cat((C,A),dim=0)
    Ql,Rl=torch.linalg.qr(L,mode='reduced');Qr,Rr=torch.linalg.qr(R.T,mode='reduced')
    U,S,V=torch.linalg.svd(Rl@Rr.T,full_matrices=False)
    e=float(S.square().sum());total+=e
    for r in error:error[r]+=float(S[r:].square().sum())
    # fixed rank2, decided before any semantic evaluation.
    root=S[:2].sqrt()
    ar=(root[:,None]*(V[:2]@Qr.T)).float().contiguous()
    br=((Ql@U[:,:2])*root[None,:]).float().contiguous()
    # Verify actual exported factors' residual norm using small Gram matrices.
    X=torch.cat((L, -br.double()),dim=1);Y=torch.cat((R,ar.double()),dim=0)
    actual=float(((X.T@X)*(Y@Y.T)).sum())
    expected=float(S[2:].square().sum())
    assert abs(actual-expected)<=1e-6*max(1.,e)
    res[k]=ar;res[k2]=br;params+=ar.numel()+br.numel()
    detail[k[:-2]]={'rank2RelativeError':math.sqrt(max(0,actual)/e) if e else 0.,'singularValues':S.tolist()}
 assert len(detail)==24 and params==393216
 res['head.weight']=b['head.weight'];res['head.bias']=b['head.bias']
 path=out/'residual.safetensors';save_file(res,str(path))
 rec={'scope':'CPU_EFFECTIVE_DELTA_APPROXIMATION_NOT_SEMANTIC_EVIDENCE','parentSHA256':PARENT,'repairSHA256':REPAIR,'residualSHA256':sha(path),'rank':2,'residualParameters':params,'headParameters':14343,'modules':len(detail),'relativeErrors':{str(r):math.sqrt(v/total) for r,v in error.items()},'details':detail}
 (out/'receipt.json').write_text(json.dumps(rec,indent=2))
 print(json.dumps({k:v for k,v in rec.items() if k!='details'}))
if __name__=='__main__':main()
