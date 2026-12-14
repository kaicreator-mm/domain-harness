import pathlib,sys,json,hashlib,time,math
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'repair-transfer'))
from metrics import FIELDS,score
from structured import STATES
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 import torch
 from safetensors.torch import save_file,load_file
 torch.set_num_threads(2)
 cap=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
 p=root.parent/'repair-transfer/train.jsonl';assert sha(p)=='79f64451db215899b55c889c1fb7e927337937ab23147ed4f255b1359b68e48d'
 rows=[json.loads(l) for l in p.read_text().splitlines()];assert len(rows)==514
 s=base/'r56-gpu-train-f0cb1ebdf5e2/sample-efficiency/summary.json';assert sha(s)=='0152f8c3dde8e4ea4f6fa971cc39b00951f40923d6cb38e01bd4b33196a15cfc'
 sp=json.loads(s.read_bytes());tg=set(sp['trainGroups']);hg=set(sp['heldGroups']);assert tg.isdisjoint(hg)
 tr=[i for i,r in enumerate(rows) if r['group'] in tg];he=[i for i,r in enumerate(rows) if r['group'] in hg];assert len(tr)==388 and len(he)==126
 f=cap/'features.json';rec=json.loads((cap/'receipt.json').read_bytes());assert rec['sourceSHA256']==sha(p) and rec['featureSHA256']==sha(f)
 z=json.loads(f.read_bytes());assert [r['id'] for r in z]==[r['id'] for r in rows]
 x=torch.tensor([r['embedding'] for r in z],dtype=torch.float64);assert x.shape==(514,rec['dimension']) and bool(torch.isfinite(x).all())
 y=torch.tensor([[int(r['target']['ask'])]+[int(k in r['target']['focus']) for k in FIELDS] for r in rows],dtype=torch.float64)*2-1
 t=time.monotonic();u=x[tr];v=y[tr];xm=u.mean(0);ym=v.mean(0);c=u-xm;g=c@c.T;lam=.1*float(c.square().sum(1).mean());assert lam>0
 g.diagonal().add_(lam);w=c.T@torch.linalg.solve(g,v-ym);b=ym-xm@w;assert bool(torch.isfinite(w).all()) and bool(torch.isfinite(b).all())
 fp=cap/'head.safetensors';save_file({'weight':w.T.float().contiguous(),'bias':b.float().contiguous()},str(fp));h=load_file(str(fp))
 st=torch.tensor(STATES,dtype=torch.float32);v=st[(torch.nn.functional.linear(x[he].float(),h['weight'],h['bias'])@st.T).argmax(1)].tolist();rr=[rows[i] for i in he]
 m=score(rr,{r['id']:{'ask':bool(a[0]),'focus':[k for k,b in zip(FIELDS,a[1:]) if b]} for r,a in zip(rr,v)})
 result={'scope':'TRAIN_SOURCE_GROUP_HOLDOUT_NOT_INDEPENDENT','model':rec['model'],'trainRows':388,'heldRows':126,'headSHA256':sha(fp),'featureSHA256':rec['featureSHA256'],'splitSHA256':sha(s),'fitScoreSeconds':time.monotonic()-t,'metrics':m}
 (cap/'result.json').write_text(json.dumps(result,indent=2));print(json.dumps({'model':rec['model'],'counts':m['counts'],'F1':m['focus_micro_f1'],'multi':m['slices']['multi'],'resultSHA256':sha(cap/'result.json')}),flush=True)
if __name__=='__main__':main()
