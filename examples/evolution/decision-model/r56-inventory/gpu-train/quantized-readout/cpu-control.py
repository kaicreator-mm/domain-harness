"""Train fixed ridge on base full-depth fused features, on existing inventory family split."""
import pathlib,sys,json,hashlib,math,time
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'postfit'))
from metrics import FIELDS,score
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 import torch,itertools
 from safetensors.torch import load_file,save_file
 torch.set_num_threads(2);b=P.home()/'.cache/domain-harness/v01110';out=P(sys.argv[1])
 p=b/'r56-inventory-balanced01/train.jsonl';assert sha(p)=='2e1e79c2b3f16ed3e52f0c063f4f3b0257125710c3d9ae82926fe95e2c0345c5'
 rows=[json.loads(l) for l in p.read_text().splitlines()];assert len(rows)==2048
 s=json.loads((b/'r56-inventory-objective02/split.json').read_bytes());tg=set(s['trainFamilies']);hg=set(s['heldFamilies']);assert tg.isdisjoint(hg) and s['splitSHA256']=='b39180c2adc080694a45148444458819254c363a515618838f4eea2ccaf9188c'
 tr=[i for i,r in enumerate(rows) if r['family'] in tg];he=[i for i,r in enumerate(rows) if r['family'] in hg];assert len(tr)==1536 and len(he)==512
 y=torch.tensor([[int(r['target']['ask'])]+[int(k in r['target']['focus']) for k in FIELDS] for r in rows],dtype=torch.float64)*2-1
 st=torch.tensor([(1,0,0,0,0,0,0)]+[(0,)+v for v in itertools.product((0,1),repeat=6) if any(v)],dtype=torch.float32)
 r=b/'r56-base-pooling01/inventory/features';f=r/'train.safetensors';rc=json.loads((r/'train.json').read_bytes());assert sha(f)==rc['featureSHA256']=='5a421c02f7be8762efa3ab03c54769b5b610fbc2bfbfd28a5f60c7afc5334659' and rc['ids']==[v['id'] for v in rows] and rc['parentSHA256'] is None
 z=load_file(str(f));assert set(z)=={'features','userMean'};x=torch.cat((z['features'],z['userMean']),1).double()/math.sqrt(2);assert x.shape==(2048,4096)
 t=time.monotonic();u=x[tr];v=y[tr];xm=u.mean(0);ym=v.mean(0);c=u-xm;g=c@c.T;lam=.1*float(c.square().sum(1).mean());g.diagonal().add_(lam);w=c.T@torch.linalg.solve(g,v-ym)
 fp=out/'head.safetensors';save_file({'weight':w.T.float().contiguous(),'bias':(ym-xm@w).float().contiguous()},str(fp));h=load_file(str(fp));q=st[(torch.nn.functional.linear(x[he].float(),h['weight'],h['bias'])@st.T).argmax(1)].tolist()
 rr=[dict(rows[i],group=rows[i]['family'],slice='ask' if rows[i]['target']['ask'] else 'single' if len(rows[i]['target']['focus'])==1 else 'multi') for i in he]
 m=score(rr,{r['id']:{'ask':bool(a[0]),'focus':[k for k,v in zip(FIELDS,a[1:]) if v]} for r,a in zip(rr,q)})
 result={'scope':'TRAIN_SOURCE_GROUP_HOLDOUT_NOT_INDEPENDENT','base':'MiniCPM5-2B FP16 full42 no adapter','trainRows':1536,'heldRows':512,'splitSHA256':s['splitSHA256'],'headSHA256':sha(fp),'fitScoreSeconds':time.monotonic()-t,'metrics':m}
 (out/'result.json').write_text(json.dumps(result,indent=2));print(json.dumps({'counts':m['counts'],'multi':m['slices']['multi'],'F1':m['focus_micro_f1'],'resultSHA256':sha(out/'result.json')}))
if __name__=='__main__':main()
