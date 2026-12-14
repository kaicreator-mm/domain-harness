"""Matched last/user-span/fused frozen representations; CPU only."""
import pathlib,sys,json,hashlib,math,time,importlib.util
P=pathlib.Path;root=P(__file__).resolve().parent
PARENT='57e1a314988e08161f1a9de5b4456e474321cad67b1b934e7eef1aa9d1513bdc'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(v,msg):
 if not v:raise ValueError(msg)
def module(p):
 spec=importlib.util.spec_from_file_location('domain_metrics',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def main():
 import torch
 from safetensors.torch import load_file,save_file
 torch.set_num_threads(2);torch.manual_seed(561212)
 domain,cap,out=sys.argv[1],P(sys.argv[2]),P(sys.argv[3]);need(domain in ('repair','inventory'),'DOMAIN')
 base=P.home()/'.cache/domain-harness/v01110'
 if domain=='repair':
    tr=root.parent/'repair-transfer/train.jsonl';pin='79f64451db215899b55c889c1fb7e927337937ab23147ed4f255b1359b68e48d';epochs=8
    panels=[('dev','repair-transfer/dev.json','f9e3a80a2af195170baff1459a9432761c4c5b868c4742cf6af77fa83537725c')]
    met=module(root.parent/'repair-transfer/metrics.py');n=514;arm='inventory'
 else:
    tr=base/'r56-inventory-balanced01/train.jsonl';pin='2e1e79c2b3f16ed3e52f0c063f4f3b0257125710c3d9ae82926fe95e2c0345c5';epochs=2
    panels=[('dev','postfit/diagnostic.json','9b7b9cb07f27ea62f78a9289059c8340f27baedb23c7dbf545f2b04fe27107d6'),('contrast','contrast/panel.json','9a06efef5853882805792bd9290e670bd9fcf3802dd1bd9041b32158d0f7ec7d')]
    met=module(root.parent/'postfit/metrics.py');n=2048;arm='inventory'
 need(sha(tr)==pin,'TRAIN_PIN');rows=[json.loads(l) for l in tr.read_text().splitlines()];need(len(rows)==n,'ROWS')
 fields=tuple(met.FIELDS);need(len(fields)==6,'FIELDS')
 states=[(1,0,0,0,0,0,0)]+[(0,)+tuple((k>>j)&1 for j in range(6)) for k in range(1,64)]
 st=torch.tensor(states,dtype=torch.float32)
 def load(split,rr,pin):
    f=cap/(split+'.safetensors');r=json.loads((cap/(split+'.json')).read_bytes())
    need(r['arm']==arm and r['split']==split and r['ids']==[x['id'] for x in rr] and r['sourceSHA256']==pin and r['featureSHA256']==sha(f) and r['parentSHA256']==PARENT,'CAPTURE_PIN')
    z=load_file(str(f),device='cpu');need(set(z)=={'features','userMean'} and all(x.shape==(len(rr),2048) and bool(torch.isfinite(x).all()) for x in z.values()),'FEATURES')
    return z,r
 def rep(z,name):
    if name=='last':return z['features']
    if name=='mean':return z['userMean']
    return torch.cat((z['features'],z['userMean']),1)/math.sqrt(2)
 train,cr=load('train',rows,pin)
 labels=[]
 for r in rows:
    z=r['target'];need(type(z['ask']) is bool and z['ask']==(not z['focus']) and set(z['focus'])<=set(fields),'TARGET')
    labels.append(states.index((int(z['ask']),)+tuple(int(f in z['focus']) for f in fields)))
 target=torch.tensor(labels);receipts={}
 for name in ('last','mean','fusion'):
    x=rep(train,name);m=torch.nn.Linear(x.shape[1],7)
    torch.nn.init.zeros_(m.weight);torch.nn.init.zeros_(m.bias)
    opt=torch.optim.AdamW(m.parameters(),lr=2e-4,weight_decay=.01);steps=0;t=time.monotonic()
    for ep in range(epochs):
        for i in range(0,n,32):
            loss=torch.nn.functional.cross_entropy(m(x[i:i+32])@st.T,target[i:i+32])
            need(bool(torch.isfinite(loss)),'LOSS')
            opt.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.,error_if_nonfinite=True);opt.step();steps+=1
    sec=time.monotonic()-t;need(steps==epochs*((n+31)//32) and all(bool(torch.isfinite(v).all()) for v in m.parameters()) and bool(m.weight.abs().sum()>0),'FIT')
    f=out/(name+'.safetensors');save_file({k:v.detach().contiguous() for k,v in m.state_dict().items()},str(f))
    receipts[name]={'updates':steps,'parameters':sum(v.numel() for v in m.parameters()),'cpuFitSeconds':sec,'headSHA256':sha(f),'trainFeatureSHA256':cr['featureSHA256']}
 # All heads exported before opening diagnostic feature files.
 result={}
 for panel,rel,h in panels:
    p=root.parent/rel;need(sha(p)==h,'PANEL');rr=json.loads(p.read_bytes())['rows'];need(len(rr)==64,'PANEL_ROWS')
    ev,er=load(panel,rr,h)
    for name in receipts:
        f=out/(name+'.safetensors');need(sha(f)==receipts[name]['headSHA256'],'HEAD')
        x=rep(ev,name);m=torch.nn.Linear(x.shape[1],7);m.load_state_dict(load_file(str(f)));m.eval()
        with torch.inference_mode():raw=m(x).tolist()
        pred={}
        for r,z in zip(rr,raw):
            b=max(states,key=lambda s:sum(v*a for v,a in zip(z,s)));pred[r['id']]={'ask':bool(b[0]),'focus':[v for v,a in zip(fields,b[1:]) if a]}
        q=met.score(rr,pred);c=q['counts']
        fp=out/f'{name}-{panel}.json';fp.write_text(json.dumps({'metrics':q,'raw':dict(zip([r['id'] for r in rr],raw)),'panelSHA256':h,'featureSHA256':er['featureSHA256'],'receipt':receipts[name],'scope':'EXPOSED_AUTHOR_DEV_NOT_INDEPENDENT'},indent=2))
        result[name+'/'+panel]=dict(receipts[name],exact=c['exact'],F1=q['focus_micro_f1'],multi=q['slices']['multi'],falseAsk=c['false_ask'],missingFields=c['fn'],extraFields=c['fp'],resultSHA256=sha(fp))
 with (out/'summary.json').open('x') as f:json.dump(result,f,indent=2)
 print(json.dumps(result),flush=True)
if __name__=='__main__':main()
