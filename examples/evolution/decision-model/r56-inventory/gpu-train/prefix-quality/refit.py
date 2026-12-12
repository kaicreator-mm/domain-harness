import pathlib,sys,json,hashlib,time,itertools
P=pathlib.Path;root=P(__file__).resolve().parent.parent
sys.path.insert(0,str(root/'postfit'))
from metrics import FIELDS,score
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 import torch
 from safetensors.torch import load_file,save_file
 torch.set_num_threads(2);base=P.home()/'.cache/domain-harness/v01110';out=P(sys.argv[1])
 cap=json.loads((out/'capture.json').read_bytes());p=base/'r56-inventory-balanced01/train.jsonl'
 assert sha(p)==cap['sourceSHA256']=='2e1e79c2b3f16ed3e52f0c063f4f3b0257125710c3d9ae82926fe95e2c0345c5'
 assert cap['adapterSHA256']=='05bc611ab717823721c3323ab3179d1567f6eeb6d5ddf3b3bacf96e79eb4a93b'
 rows=[json.loads(l) for l in p.read_text().splitlines()];assert len(rows)==2048
 sp=json.loads((base/'r56-inventory-objective02/split.json').read_bytes());tg=set(sp['trainFamilies']);hg=set(sp['heldFamilies'])
 assert tg.isdisjoint(hg) and hashlib.sha256(json.dumps({'trainFamilies':sorted(tg),'heldFamilies':sorted(hg)},sort_keys=True,separators=(',',':')).encode()).hexdigest()==sp['splitSHA256']==cap['splitSHA256']=='b39180c2adc080694a45148444458819254c363a515618838f4eea2ccaf9188c'
 tr=[r for r in rows if r['family'] in tg];he=[r for r in rows if r['family'] in hg];assert len(tr)==1536 and len(he)==512
 def get(name,rr):
    f=out/(name+'.safetensors');assert cap[name+'Ids']==[r['id'] for r in rr] and sha(f)==cap[name+'FeatureSHA256'];z=load_file(str(f))['features'];assert z.shape==(len(rr),4096) and bool(torch.isfinite(z).all());return z
 x=get('train',tr).double();y=torch.tensor([[int(r['target']['ask'])]+[int(k in r['target']['focus']) for k in FIELDS] for r in tr],dtype=torch.float64)*2-1
 t=time.monotonic();xm=x.mean(0);ym=y.mean(0);c=x-xm;g=c@c.T;g.diagonal().add_(.1*float(c.square().sum(1).mean()));w=c.T@torch.linalg.solve(g,y-ym);b=ym-xm@w
 assert bool(torch.isfinite(w).all()) and bool(torch.isfinite(b).all())
 fp=out/'refit.safetensors';save_file({'weight':w.T.float().contiguous(),'bias':b.float().contiguous()},str(fp));h=load_file(str(fp))
 st=torch.tensor([(1,0,0,0,0,0,0)]+[(0,)+q for q in itertools.product((0,1),repeat=6) if any(q)],dtype=torch.float32)
 v=get('held',he);q=st[(torch.nn.functional.linear(v,h['weight'],h['bias'])@st.T).argmax(1)].tolist()
 rr=[dict(r,group=r['family'],slice='ask' if r['target']['ask'] else 'single' if len(r['target']['focus'])==1 else 'multi') for r in he]
 m=score(rr,{r['id']:{'ask':bool(v[0]),'focus':[k for k,z in zip(FIELDS,v[1:]) if z]} for r,v in zip(rr,q)})
 f=out/'refit.json';f.write_text(json.dumps({'scope':'EXPOSED_TRAIN_SOURCE_GROUP_HOLDOUT_NOT_INDEPENDENT','metrics':m,'headSHA256':sha(fp),'fitSeconds':time.monotonic()-t,'captureSHA256':sha(out/'capture.json')},indent=2))
 print(json.dumps({'counts':m['counts'],'multi':m['slices']['multi'],'F1':m['focus_micro_f1'],'resultSHA256':sha(f)}),flush=True)
if __name__=='__main__':main()
