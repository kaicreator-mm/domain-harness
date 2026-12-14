"""Fit three fixed depth-specific heads on the exact previously captured train features."""
import pathlib,sys,json,time,hashlib,math
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'repair-transfer'))
from metrics import FIELDS
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 import torch
 from safetensors.torch import load_file,save_file
 torch.set_num_threads(2)
 base=P.home()/'.cache/domain-harness/v01110';out=P(sys.argv[1])
 p=root.parent/'repair-transfer/train.jsonl';assert sha(p)=='79f64451db215899b55c889c1fb7e927337937ab23147ed4f255b1359b68e48d'
 rows=[json.loads(l) for l in p.read_text().splitlines()];assert len(rows)==514
 cap=base/'r56-depth-readout01/features';f=cap/'train.safetensors';rec=json.loads((cap/'train.json').read_bytes())
 assert rec['sourceSHA256']==sha(p) and rec['featureSHA256']==sha(f)=='c726f8e2f76dbe0c6bb777786e53b24aa69f0dc8291bfa9005da7f8c1e303e88' and rec['ids']==[r['id'] for r in rows]
 assert rec['parentSHA256']=='57e1a314988e08161f1a9de5b4456e474321cad67b1b934e7eef1aa9d1513bdc'
 z=load_file(str(f));assert set(z)=={'34','38','42'} and all(v.shape==(514,4096) and bool(torch.isfinite(v).all()) for v in z.values())
 y=torch.tensor([[int(r['target']['ask'])]+[int(k in r['target']['focus']) for k in FIELDS] for r in rows],dtype=torch.float64)*2-1
 assert bool(((y[:,0]>0)==~(y[:,1:]>0).any(1)).all())
 receipts={}
 for d in ('34','38','42'):
    t=time.monotonic();x=z[d].double();xm=x.mean(0);ym=y.mean(0);c=x-xm
    lam=.1*float(c.square().sum(1).mean());assert math.isfinite(lam) and lam>0
    g=c@c.T;g.diagonal().add_(lam);w=c.T@torch.linalg.solve(g,y-ym);b=ym-xm@w
    assert bool(torch.isfinite(w).all()) and bool(torch.isfinite(b).all())
    head=out/(d+'.safetensors');save_file({'weight':w.T.float().contiguous(),'bias':b.float().contiguous()},str(head))
    receipts[d]={'depth':int(d),'trainRows':514,'parameters':28679,'fitSeconds':time.monotonic()-t,'lambda':lam,'headSHA256':sha(head),'trainFeatureSHA256':rec['featureSHA256']}
 (out/'receipt.json').write_text(json.dumps(receipts,indent=2));print(json.dumps(receipts),flush=True)
if __name__=='__main__':main()
