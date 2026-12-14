"""Fixed ridge readouts at three depths, all weights sealed before evaluation."""
import pathlib,sys,json,time,hashlib,math,itertools
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'postfit'))
from metrics import FIELDS,score
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 import torch
 from safetensors.torch import load_file,save_file
 torch.set_num_threads(2)
 base=P.home()/'.cache/domain-harness/v01110';cap=P(sys.argv[1]);out=P(sys.argv[2])
 train=base/'r56-inventory-balanced01/train.jsonl';pin='2e1e79c2b3f16ed3e52f0c063f4f3b0257125710c3d9ae82926fe95e2c0345c5'
 assert sha(train)==pin;rows=[json.loads(l) for l in train.read_text().splitlines()];assert len(rows)==2048
 def load(name,rr,h):
    f=cap/(name+'.safetensors');r=json.loads((cap/(name+'.json')).read_bytes())
    assert r['arm']=='inventory' and r['split']==name and r['sourceSHA256']==h and r['ids']==[v['id'] for v in rr] and r['featureSHA256']==sha(f) and r['parentSHA256']=='57e1a314988e08161f1a9de5b4456e474321cad67b1b934e7eef1aa9d1513bdc'
    z=load_file(str(f));assert set(z)=={'34','38','42'} and all(v.shape==(len(rr),4096) and bool(torch.isfinite(v).all()) for v in z.values())
    return z,r
 z,rec=load('train',rows,pin)
 y=torch.tensor([[int(r['target']['ask'])]+[int(k in r['target']['focus']) for k in FIELDS] for r in rows],dtype=torch.float64)*2-1
 assert bool(((y[:,0]>0)==~(y[:,1:]>0).any(1)).all())
 receipts={}
 for d in ('34','38','42'):
    t=time.monotonic();x=z[d].double();xm=x.mean(0);ym=y.mean(0);c=x-xm
    lam=.1*float(c.square().sum(1).mean());assert math.isfinite(lam) and lam>0
    g=c@c.T;g.diagonal().add_(lam);w=c.T@torch.linalg.solve(g,y-ym);b=ym-xm@w
    assert bool(torch.isfinite(w).all()) and bool(torch.isfinite(b).all())
    head=out/(d+'.safetensors');save_file({'weight':w.T.float().contiguous(),'bias':b.float().contiguous()},str(head))
    receipts[d]={'depth':int(d),'trainRows':2048,'parameters':28679,'fitSeconds':time.monotonic()-t,'lambda':lam,'headSHA256':sha(head),'trainFeatureSHA256':rec['featureSHA256']}
 (out/'receipt.json').write_text(json.dumps(receipts,indent=2))
 states=torch.tensor([(1,0,0,0,0,0,0)]+[(0,)+b for b in itertools.product((0,1),repeat=6) if any(b)],dtype=torch.float32)
 results={}
 for name,rel,h in [('dev','postfit/diagnostic.json','9b7b9cb07f27ea62f78a9289059c8340f27baedb23c7dbf545f2b04fe27107d6'),('contrast','contrast/panel.json','9a06efef5853882805792bd9290e670bd9fcf3802dd1bd9041b32158d0f7ec7d')]:
    p=root.parent/rel;assert sha(p)==h;rr=json.loads(p.read_bytes())['rows'];assert len(rr)==64
    ev,er=load(name,rr,h)
    for d in receipts:
        fp=out/(d+'.safetensors');assert sha(fp)==receipts[d]['headSHA256']
        hs=load_file(str(fp));raw=torch.nn.functional.linear(ev[d],hs['weight'],hs['bias']);assert bool(torch.isfinite(raw).all())
        b=states[(raw@states.T).argmax(1)].tolist()
        pred={r['id']:{'ask':bool(v[0]),'focus':[k for k,t in zip(FIELDS,v[1:]) if t]} for r,v in zip(rr,b)}
        m=score(rr,pred);c=m['counts'];f=out/f'{d}-{name}.json'
        f.write_text(json.dumps({'metrics':m,'receipt':receipts[d],'featureSHA256':er['featureSHA256'],'scope':'EXPOSED_AUTHOR_DEV_DEPTH_READOUT_NOT_INDEPENDENT'},indent=2))
        results[d+'/'+name]=dict(receipts[d],exact=c['exact'],F1=m['focus_micro_f1'],multi=m['slices']['multi'],falseAsk=c['false_ask'],askCorrect=c['ask_correct'],askTotal=c['ask_true'],missingFields=c['fn'],extraFields=c['fp'],resultSHA256=sha(f))
 (out/'summary.json').write_text(json.dumps(results,indent=2));print(json.dumps(results),flush=True)
if __name__=='__main__':main()
