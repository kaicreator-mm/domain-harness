"""Train-only fixed regularized least-squares head, on existing adapted features."""
import pathlib,sys,json,math,time,hashlib,importlib.util,itertools
P=pathlib.Path;root=P(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(v,msg):
 if not v:raise ValueError(msg)
def main():
 import torch
 from safetensors.torch import load_file,save_file
 torch.set_num_threads(2)
 base=P.home()/'.cache/domain-harness/v01110';out=P(sys.argv[1]);res={}
 states=torch.tensor([(1,0,0,0,0,0,0)]+[(0,)+b for b in itertools.product((0,1),repeat=6) if any(b)],dtype=torch.float32)
 for domain in ('repair','inventory'):
    if domain=='repair':
        tr=root.parent/'repair-transfer/train.jsonl';pin='79f64451db215899b55c889c1fb7e927337937ab23147ed4f255b1359b68e48d';cap=base/'r56-repair-pool01/features'
        panels=[('dev','repair-transfer/dev.json','f9e3a80a2af195170baff1459a9432761c4c5b868c4742cf6af77fa83537725c')]
        mp=root.parent/'repair-transfer/metrics.py';n=514
    else:
        tr=base/'r56-inventory-balanced01/train.jsonl';pin='2e1e79c2b3f16ed3e52f0c063f4f3b0257125710c3d9ae82926fe95e2c0345c5';cap=base/'r56-inventory-pooling01/features'
        panels=[('dev','postfit/diagnostic.json','9b7b9cb07f27ea62f78a9289059c8340f27baedb23c7dbf545f2b04fe27107d6'),('contrast','contrast/panel.json','9a06efef5853882805792bd9290e670bd9fcf3802dd1bd9041b32158d0f7ec7d')]
        mp=root.parent/'postfit/metrics.py';n=2048
    spec=importlib.util.spec_from_file_location('domain_metrics',mp);met=importlib.util.module_from_spec(spec);spec.loader.exec_module(met)
    need(sha(tr)==pin,'TRAIN');rows=[json.loads(l) for l in tr.read_text().splitlines()];need(len(rows)==n,'ROWS')
    def load(split,rr,h):
        f=cap/(split+'.safetensors');r=json.loads((cap/(split+'.json')).read_bytes())
        need(r['sourceSHA256']==h and r['featureSHA256']==sha(f) and r['ids']==[v['id'] for v in rr] and r['parentSHA256']=='57e1a314988e08161f1a9de5b4456e474321cad67b1b934e7eef1aa9d1513bdc','CAPTURE')
        z=load_file(str(f));need(set(z)=={'features','userMean'} and all(v.shape==(len(rr),2048) and bool(torch.isfinite(v).all()) for v in z.values()),'FEATURE')
        return torch.cat((z['features'],z['userMean']),1)/math.sqrt(2)
    x=load('train',rows,pin).double()
    y=torch.tensor([[int(r['target']['ask'])]+[int(f in r['target']['focus']) for f in met.FIELDS] for r in rows],dtype=torch.float64)*2-1
    need(bool(((y[:,0]>0)==~(y[:,1:]>0).any(1)).all()),'TARGET')
    # Fixed lambda relative to mean centered feature norm; no dev-dependent choices.
    t=time.monotonic();xm=x.mean(0);ym=y.mean(0);xc=x-xm
    scale=float(xc.square().sum(1).mean());need(math.isfinite(scale) and scale>0,'SCALE')
    g=xc@xc.T;g.diagonal().add_(.1*scale)
    coeff=torch.linalg.solve(g,y-ym);w=xc.T@coeff;b=ym-xm@w
    sec=time.monotonic()-t;need(bool(torch.isfinite(w).all()) and bool(torch.isfinite(b).all()),'FIT')
    head=out/(domain+'.safetensors');save_file({'weight':w.T.float().contiguous(),'bias':b.float().contiguous()},str(head))
    h=sha(head);params=load_file(str(head));need(sha(head)==h,'RELOAD')
    for name,rel,pin in panels:
        p=root.parent/rel;need(sha(p)==pin,'PANEL');rr=json.loads(p.read_bytes())['rows'];v=load(name,rr,pin)
        z=torch.nn.functional.linear(v,params['weight'],params['bias']);need(bool(torch.isfinite(z).all()),'LOGITS')
        bs=states[(z@states.T).argmax(1)].tolist()
        pred={r['id']:{'ask':bool(a[0]),'focus':[k for k,t in zip(met.FIELDS,a[1:]) if t]} for r,a in zip(rr,bs)}
        m=met.score(rr,pred);c=m['counts'];f=out/(domain+'-'+name+'.json')
        f.write_text(json.dumps({'scope':'EXPOSED_AUTHOR_DEV_NOT_INDEPENDENT','metrics':m,'headSHA256':h},indent=2))
        res[domain+'/'+name]={'fitRows':n,'parameters':28679,'cpuFitSeconds':sec,'ridgeLambda':.1*scale,'headSHA256':h,'exact':c['exact'],'F1':m['focus_micro_f1'],'multi':m['slices']['multi'],'falseAsk':c['false_ask'],'missingFields':c['fn'],'extraFields':c['fp'],'resultSHA256':sha(f)}
 (out/'summary.json').write_text(json.dumps(res,indent=2));print(json.dumps(res),flush=True)
if __name__=='__main__':main()
