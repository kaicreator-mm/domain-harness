"""Matched frozen-head objective/feature study. CPU train only, dev after export."""
import pathlib,sys,json,time
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent.parent/'repair-transfer'))
from frozen_capture_alias import need,sha,CORPUS,PANEL,PARENT
from structured import STATES,FIELDS,decode
from metrics import score
P=pathlib.Path;root=P(__file__).resolve().parent
def main():
 import torch
 from safetensors.torch import load_file,save_file
 torch.set_num_threads(2);torch.manual_seed(561212)
 cap,out,mode=P(sys.argv[1]),P(sys.argv[2]),sys.argv[3];need(mode in ('count','pool'),'MODE')
 tr=root.parent/'repair-transfer/train.jsonl';dv=root.parent/'repair-transfer/dev.json';need(sha(tr)==CORPUS and sha(dv)==PANEL,'SOURCE')
 rows=[json.loads(l) for l in tr.read_text().splitlines()]
 def load(split,rr,pin):
    rec=json.loads((cap/(split+'.json')).read_bytes());f=cap/(split+'.safetensors')
    need(rec['arm']=='rank2' and rec['residualSHA256']==sha(cap.parent/'residual.safetensors') and rec['split']==split and rec['ids']==[r['id'] for r in rr] and rec['sourceSHA256']==pin and rec['featureSHA256']==sha(f) and rec['parentSHA256']==PARENT,'CAPTURE')
    z=load_file(str(f),device='cpu')
    need(all(x.shape==(len(rr),2048) and bool(torch.isfinite(x).all()) for x in z.values()),'FEATURE')
    return z,rec
 train,cr=load('train',rows,CORPUS)
 y=torch.tensor([[int(r['target']['ask'])]+[int(f in r['target']['focus']) for f in FIELDS] for r in rows],dtype=torch.float32)
 st=torch.tensor(STATES,dtype=torch.float32);card=st[:,1:].sum(1)
 target=torch.tensor([STATES.index(tuple(int(t) for t in v)) for v in y])
 recipes=[('unary','features',0.),('count','features',.5)] if mode=='count' else [('last','features',0.),('user-mean','userMean',0.)]
 receipts={}
 for name,field,weight in recipes:
    x=train[field];m=torch.nn.Linear(2048,7)
    torch.nn.init.zeros_(m.weight);torch.nn.init.zeros_(m.bias)
    opt=torch.optim.AdamW(m.parameters(),lr=2e-4,weight_decay=.01);n=0;t=time.monotonic()
    for epoch in range(8):
        for i in range(0,len(x),32):
            s=m(x[i:i+32])@st.T;loss=torch.nn.functional.cross_entropy(s,target[i:i+32])
            if weight:loss=loss+weight*((s.softmax(1)@card-y[i:i+32,1:].sum(1)).square()).mean()
            need(bool(torch.isfinite(loss)),'LOSS')
            opt.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.,error_if_nonfinite=True);opt.step();n+=1
    sec=time.monotonic()-t;need(n==136 and all(bool(torch.isfinite(v).all()) for v in m.parameters()),'FIT')
    f=out/(name+'.safetensors');save_file({k:v.detach().contiguous() for k,v in m.state_dict().items()},str(f))
    receipts[name]={'updates':n,'parameters':14343,'cpuFitSeconds':sec,'headSHA256':sha(f),'trainFeatureSHA256':cr['featureSHA256'],'feature':field,'countWeight':weight}
 # Both heads exported before opening dev features.
 dev=json.loads(dv.read_bytes())['rows'];ev,er=load('dev',dev,PANEL);summary={}
 for name,field,weight in recipes:
    f=out/(name+'.safetensors');need(sha(f)==receipts[name]['headSHA256'],'HEAD')
    m=torch.nn.Linear(2048,7);m.load_state_dict(load_file(str(f)));m.eval()
    with torch.inference_mode():raw=m(ev[field]).tolist()
    pred={r['id']:decode(z) for r,z in zip(dev,raw)};met=score(dev,pred);c=met['counts']
    res=dict(receipts[name],metrics=met,panelSHA256=PANEL,evalFeatureSHA256=er['featureSHA256'],scope='AUTHOR_DEV_NOT_INDEPENDENT')
    (out/(name+'.json')).write_text(json.dumps(res,indent=2))
    summary[name]=dict(receipts[name],exact=c['exact'],F1=met['focus_micro_f1'],multi=met['slices']['multi'],falseAsk=c['false_ask'],askCorrect=c['ask_correct'],omittedFields=c['fn'],extraFields=c['fp'])
 # Evaluate unchanged full-transfer repair head on same rank2 last-token features.
 delta=load_file(str(cap.parent/'residual.safetensors'),device='cpu')
 m=torch.nn.Linear(2048,7);m.load_state_dict({'weight':delta['head.weight'],'bias':delta['head.bias']});m.eval()
 with torch.inference_mode():raw=m(ev['features']).tolist()
 pred={r['id']:decode(z) for r,z in zip(dev,raw)};met=score(dev,pred);c=met['counts']
 summary['original-head']={'updates':0,'exact':c['exact'],'F1':met['focus_micro_f1'],'multi':met['slices']['multi'],'falseAsk':c['false_ask'],'askCorrect':c['ask_correct'],'omittedFields':c['fn'],'extraFields':c['fp'],'residualSHA256':sha(cap.parent/'residual.safetensors')}
 (out/'original-head.json').write_text(json.dumps({'metrics':met,'raw':raw,'panelSHA256':PANEL,'evalFeatureSHA256':er['featureSHA256']},indent=2))
 with (out/'summary.json').open('x') as f:json.dump(summary,f,indent=2)
 print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
