import pathlib,sys,json,hashlib
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'repair-transfer'))
from metrics import FIELDS,score
from structured import STATES
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 import torch
 from safetensors.torch import load_file,save_file
 torch.set_num_threads(2)
 out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110';cap=out/'eval'
 sp=base/'r56-gpu-train-f0cb1ebdf5e2/sample-efficiency/summary.json';assert sha(sp)=='0152f8c3dde8e4ea4f6fa971cc39b00951f40923d6cb38e01bd4b33196a15cfc'
 p=root.parent/'repair-transfer/train.jsonl';assert sha(p)=='79f64451db215899b55c889c1fb7e927337937ab23147ed4f255b1359b68e48d'
 allrows=[json.loads(l) for l in p.read_text().splitlines()];s=json.loads(sp.read_bytes());tg=set(s['trainGroups']);hg=set(s['heldGroups']);assert tg.isdisjoint(hg)
 tr=[r for r in allrows if r['group'] in tg];he=[r for r in allrows if r['group'] in hg];assert len(tr)==388 and len(he)==126
 c=json.loads((cap/'capture.json').read_bytes());assert c['splitSHA256']==sha(sp) and c['adapterSHA256']==sha(out/'fit/adapter.safetensors')
 def get(name,rows):
    f=cap/(name+'.safetensors');assert c[name+'Ids']==[r['id'] for r in rows] and c[name+'FeatureSHA256']==sha(f)
    z=load_file(str(f))['features'];assert z.shape==(len(rows),4096) and bool(torch.isfinite(z).all());return z
 x=get('train',tr).double();y=torch.tensor([[int(r['target']['ask'])]+[int(k in r['target']['focus']) for k in FIELDS] for r in tr],dtype=torch.float64)*2-1
 xm=x.mean(0);ym=y.mean(0);a=x-xm;g=a@a.T;g.diagonal().add_(.1*float(a.square().sum(1).mean()));w=a.T@torch.linalg.solve(g,y-ym);b=ym-xm@w
 assert bool(torch.isfinite(w).all()) and bool(torch.isfinite(b).all())
 f=out/'refit.safetensors';save_file({'weight':w.T.float().contiguous(),'bias':b.float().contiguous()},str(f))
 h=load_file(str(f));st=torch.tensor(STATES,dtype=torch.float32);z=get('held',he);q=st[(torch.nn.functional.linear(z,h['weight'],h['bias'])@st.T).argmax(1)].tolist()
 m=score(he,{r['id']:{'ask':bool(v[0]),'focus':[k for k,a in zip(FIELDS,v[1:]) if a]} for r,v in zip(he,q)})
 result={'scope':'TRAIN_SOURCE_GROUP_HOLDOUT_NOT_INDEPENDENT','metrics':m,'splitSHA256':sha(sp),'headSHA256':sha(f),'adapterSHA256':c['adapterSHA256'],'fitRows':388,'heldRows':126}
 (out/'refit.json').write_text(json.dumps(result,indent=2));print(json.dumps({'counts':m['counts'],'multi':m['slices']['multi'],'F1':m['focus_micro_f1'],'resultSHA256':sha(out/'refit.json')}))
if __name__=='__main__':main()
