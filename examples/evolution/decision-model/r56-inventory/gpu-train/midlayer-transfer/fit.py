"""Matched fixed ridge on new truncated adapted repair features, no GPU gradient."""
import pathlib,sys,json,hashlib,math,time
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'repair-transfer'))
from metrics import FIELDS,score
from structured import STATES
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 import torch
 from safetensors.torch import load_file,save_file
 torch.set_num_threads(2)
 cap,out=P(sys.argv[1]),P(sys.argv[2]);parent='8b9c40c96a1bc299cf0837ff585e0bb3effefe03fd75c8f542e2d7bb01e41aa2'
 tr=root.parent/'repair-transfer/train.jsonl';tp='79f64451db215899b55c889c1fb7e927337937ab23147ed4f255b1359b68e48d'
 assert sha(tr)==tp;rr=[json.loads(l) for l in tr.read_text().splitlines()];assert len(rr)==514
 def load(split,rows,pin):
    f=cap/(split+'.safetensors');r=json.loads((cap/(split+'.json')).read_bytes())
    assert r['sourceSHA256']==pin and r['ids']==[v['id'] for v in rows] and r['featureSHA256']==sha(f) and r['parentSHA256']==parent
    z=load_file(str(f));assert set(z)=={'34'} and z['34'].shape==(len(rows),4096) and bool(torch.isfinite(z['34']).all())
    return z['34'],r
 x,rec=load('train',rr,tp);x=x.double()
 y=torch.tensor([[int(r['target']['ask'])]+[int(k in r['target']['focus']) for k in FIELDS] for r in rr],dtype=torch.float64)*2-1
 t=time.monotonic();xm=x.mean(0);ym=y.mean(0);c=x-xm;lam=.1*float(c.square().sum(1).mean());g=c@c.T;g.diagonal().add_(lam);w=c.T@torch.linalg.solve(g,y-ym);b=ym-xm@w
 assert bool(torch.isfinite(w).all()) and bool(torch.isfinite(b).all())
 f=out/'head.safetensors';save_file({'weight':w.T.float().contiguous(),'bias':b.float().contiguous()},str(f));hr={'headSHA256':sha(f),'fitSeconds':time.monotonic()-t,'trainRows':514,'parameters':28679,'trainFeatureSHA256':rec['featureSHA256'],'lambda':lam}
 p=root.parent/'repair-transfer/dev.json';pin='f9e3a80a2af195170baff1459a9432761c4c5b868c4742cf6af77fa83537725c';assert sha(p)==pin;dev=json.loads(p.read_bytes())['rows'];assert len(dev)==64
 z,er=load('dev',dev,pin);h=load_file(str(f));s=torch.tensor(STATES,dtype=torch.float32);raw=torch.nn.functional.linear(z,h['weight'],h['bias']);pred=s[(raw@s.T).argmax(1)].tolist()
 m=score(dev,{r['id']:{'ask':bool(v[0]),'focus':[k for k,a in zip(FIELDS,v[1:]) if a]} for r,v in zip(dev,pred)});c=m['counts']
 result={'scope':'EXPOSED_AUTHOR_DEV_NOT_INDEPENDENT','metrics':m,'receipt':hr,'featureSHA256':er['featureSHA256'],'parentSHA256':parent}
 (out/'result.json').write_text(json.dumps(result,indent=2));print(json.dumps({'exact':c['exact'],'F1':m['focus_micro_f1'],'multi':m['slices']['multi'],'falseAsk':c['false_ask'],'askCorrect':c['ask_correct'],'missing':c['fn'],'extra':c['fp'],'resultSHA256':sha(out/'result.json')}),flush=True)
if __name__=='__main__':main()
