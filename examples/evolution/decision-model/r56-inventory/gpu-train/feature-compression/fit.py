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
    u=x[a];xm=u.mean(0);c=u-xm;y=torch.tensor([[int(r['target']['ask'])]+[int(k in r['target']['focus']) for k in m.FIELDS] for r in rows],dtype=torch.float64)*2-1;v=y[a];ym=v.mean(0)
    t=time.monotonic();ev,vec=torch.linalg.eigh(c@c.T);ev=ev.flip(0);vec=vec.flip(1);assert bool((ev[:256]>0).all());proj=(c.T@vec[:,:256])/ev[:256].sqrt();sec=time.monotonic()-t
    assert float((proj.T@proj-torch.eye(256,dtype=torch.float64)).abs().max())<1e-5
    st=torch.tensor([(1,0,0,0,0,0,0)]+[(0,)+q for q in itertools.product((0,1),repeat=6) if any(q)],dtype=torch.float32)
    # All heads fixed before scoring any held labels.
    receipts={};total=float(ev.clamp_min(0).sum())
    for k in (32,128,256,4096):
        t=time.monotonic();pr=proj[:,:k] if k<4096 else None;z=c@pr if pr is not None else c;g=z@z.T;lam=.1*float(z.square().sum(1).mean());g.diagonal().add_(lam);w=z.T@torch.linalg.solve(g,v-ym)
        assert bool(torch.isfinite(w).all())
        f=out/f'{domain}-{k}.safetensors';params={'weight':w.T.float().contiguous(),'bias':ym.float().contiguous(),'center':xm.float().contiguous()}
        if pr is not None:params['projection']=pr.float().contiguous()
        save_file(params,str(f));receipts[k]={'headSHA256':sha(f),'dimension':k,'ridgeFitSeconds':time.monotonic()-t,'pcaFitSeconds':sec if pr is not None else 0.,'retainedVariance':float(ev[:k].clamp_min(0).sum())/total if pr is not None else 1.,'cacheBytesPerRow':k*4,'storedParameters':sum(t.numel() for t in params.values())}
    rr=[rows[i] if domain=='repair' else dict(rows[i],group=rows[i]['family'],slice='ask' if rows[i]['target']['ask'] else 'single' if len(rows[i]['target']['focus'])==1 else 'multi') for i in b]
    for k,rec in receipts.items():
        f=out/f'{domain}-{k}.safetensors';assert sha(f)==rec['headSHA256'];h=load_file(str(f));z=x[b].float()-h['center']
        if 'projection' in h:z=z@h['projection']
        q=st[(torch.nn.functional.linear(z,h['weight'],h['bias'])@st.T).argmax(1)].tolist()
        mtr=m.score(rr,{r['id']:{'ask':bool(v[0]),'focus':[k for k,z in zip(m.FIELDS,v[1:]) if z]} for r,v in zip(rr,q)})
        f=out/f'{domain}-{k}.json';f.write_text(json.dumps({'scope':'TRAIN_SOURCE_GROUP_HOLDOUT_NOT_INDEPENDENT','receipt':rec,'metrics':mtr},indent=2))
        results[f'{domain}/{k}']=dict(rec,exact=mtr['counts']['exact'],rows=nheld,multi=mtr['slices']['multi'],F1=mtr['focus_micro_f1'],missing=mtr['counts']['fn'],extra=mtr['counts']['fp'],falseAsk=mtr['counts']['false_ask'],resultSHA256=sha(f))
 (out/'summary.json').write_text(json.dumps(results,indent=2));print(json.dumps(results),flush=True)
if __name__=='__main__':main()
