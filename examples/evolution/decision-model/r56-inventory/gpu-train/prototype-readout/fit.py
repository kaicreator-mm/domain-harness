"""Train-only PCA and fixed ridge, exact existing family splits, no new inference."""
import pathlib,json,hashlib,sys,time,itertools,math,importlib.util
P=pathlib.Path;root=P(__file__).resolve().parent.parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 import torch
 from safetensors.torch import load_file,save_file
 torch.set_num_threads(2);base=P.home()/'.cache/domain-harness/v01110';out=P(sys.argv[1]);results={}
 for domain in ('repair','inventory'):
    if domain=='repair':
        tr=root/'repair-transfer/train.jsonl';pin='79f64451db215899b55c889c1fb7e927337937ab23147ed4f255b1359b68e48d';cap=base/'r56-depth-readout01/features';fp='c726f8e2f76dbe0c6bb777786e53b24aa69f0dc8291bfa9005da7f8c1e303e88';sp=base/'r56-gpu-train-f0cb1ebdf5e2/sample-efficiency/summary.json';assert sha(sp)=='0152f8c3dde8e4ea4f6fa971cc39b00951f40923d6cb38e01bd4b33196a15cfc';s=json.loads(sp.read_bytes());tg,hg=set(s['trainGroups']),set(s['heldGroups']);key='group';nfit,nheld=388,126;mp=root/'repair-transfer/metrics.py'
    else:
        tr=base/'r56-inventory-balanced01/train.jsonl';pin='2e1e79c2b3f16ed3e52f0c063f4f3b0257125710c3d9ae82926fe95e2c0345c5';cap=base/'r56-inventory-depth01/features';fp='550798b030c9edbb2c70eab7545419d251d3b2614df96ffd980908d67be111ac';sp=base/'r56-inventory-objective02/split.json';s=json.loads(sp.read_bytes());tg,hg=set(s['trainFamilies']),set(s['heldFamilies']);assert hashlib.sha256(json.dumps({'trainFamilies':sorted(tg),'heldFamilies':sorted(hg)},sort_keys=True,separators=(',',':')).encode()).hexdigest()==s['splitSHA256']=='b39180c2adc080694a45148444458819254c363a515618838f4eea2ccaf9188c';key='family';nfit,nheld=1536,512;mp=root/'postfit/metrics.py'
    spec=importlib.util.spec_from_file_location(domain+'_metrics',mp);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    assert sha(tr)==pin;rows=[json.loads(l) for l in tr.read_text().splitlines()]
    assert tg.isdisjoint(hg) and tg|hg=={r[key] for r in rows}
    a=[i for i,r in enumerate(rows) if r[key] in tg];b=[i for i,r in enumerate(rows) if r[key] in hg];assert len(a)==nfit and len(b)==nheld
    f=cap/'train.safetensors';rc=json.loads((cap/'train.json').read_bytes());assert sha(f)==fp==rc['featureSHA256'] and rc['sourceSHA256']==pin and rc['ids']==[r['id'] for r in rows]
    x=load_file(str(f))['34'].double();assert x.shape==(len(rows),4096) and bool(torch.isfinite(x).all())
    st=torch.tensor([(1,0,0,0,0,0,0)]+[(0,)+q for q in itertools.product((0,1),repeat=6) if any(q)],dtype=torch.float32)
    y=torch.tensor([[int(r['target']['ask'])]+[int(k in r['target']['focus']) for k in m.FIELDS] for r in rows],dtype=torch.float64)*2-1
    # Fit only on existing training families. Unit normalize without held statistics.
    yidx=(y[:,None,:]==(st.double()*2-1)[None,:,:]).all(2)
    assert bool((yidx.sum(1)==1).all());labels=yidx.long().argmax(1)
    x=torch.nn.functional.normalize(x.float(),dim=1)
    u=x[a];v=labels[a];test=x[b]
    classes=v.unique(sorted=True);t=time.monotonic()
    centroids=torch.stack([u[v==i].mean(0) for i in classes]);centroids=torch.nn.functional.normalize(centroids,dim=1)
    fp=out/f'{domain}-centroids.safetensors';save_file({'centroids':centroids.contiguous(),'classes':classes.contiguous()},str(fp))
    sec=time.monotonic()-t;h=load_file(str(fp));z=test@h['centroids'].T;pred=h['classes'][z.argmax(1)]
    # Fixed 5-nearest-neighbour vote over complete legal states, uniform weighting.
    # Ties use canonical state index, no tuned similarity threshold.
    t=time.monotonic();sim=test@u.T;ix=sim.argsort(dim=1,descending=True,stable=True)[:,:5];votes=torch.nn.functional.one_hot(v[ix],num_classes=64).sum(1);knn=votes.argmax(1)
    ksec=time.monotonic()-t;rr=[rows[i] if domain=='repair' else dict(rows[i],group=rows[i]['family'],slice='ask' if rows[i]['target']['ask'] else 'single' if len(rows[i]['target']['focus'])==1 else 'multi') for i in b]
    for name,pr in [('centroid',pred),('knn5',knn)]:
        q=st[pr].tolist();met=m.score(rr,{r['id']:{'ask':bool(v[0]),'focus':[k for k,z in zip(m.FIELDS,v[1:]) if z]} for r,v in zip(rr,q)})
        f=out/f'{domain}-{name}.json';f.write_text(json.dumps({'scope':'TRAIN_SOURCE_GROUP_HOLDOUT_NOT_INDEPENDENT','metrics':met,'observedClasses':len(classes),'trainRows':nfit,'heldRows':nheld,'centroidSHA256':sha(fp)},indent=2))
        results[f'{domain}/{name}']={'exact':met['counts']['exact'],'rows':nheld,'F1':met['focus_micro_f1'],'multi':met['slices']['multi'],'missing':met['counts']['fn'],'extra':met['counts']['fp'],'falseAsk':met['counts']['false_ask'],'observedClasses':len(classes),'unseenHeldRows':int((~torch.isin(labels[b],classes)).sum()),'fitSeconds':sec if name=='centroid' else 0,'scoreSeconds':ksec if name=='knn5' else None,'resultSHA256':sha(f)}
 (out/'summary.json').write_text(json.dumps(results,indent=2));print(json.dumps(results),flush=True)
if __name__=='__main__':main()
