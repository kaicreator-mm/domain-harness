"""Train explicit query-dependent cardinality scores alongside unary state scores."""
import pathlib,sys,json,hashlib,math,time
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'repair-transfer'))
from metrics import FIELDS,score
from structured import STATES
TRAIN='79f64451db215899b55c889c1fb7e927337937ab23147ed4f255b1359b68e48d'
DEV='f9e3a80a2af195170baff1459a9432761c4c5b868c4742cf6af77fa83537725c'
PARENT='57e1a314988e08161f1a9de5b4456e474321cad67b1b934e7eef1aa9d1513bdc'
SPLIT='0152f8c3dde8e4ea4f6fa971cc39b00951f40923d6cb38e01bd4b33196a15cfc'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(v,msg):
 if not v:raise ValueError(msg)
def main():
 import torch
 from safetensors.torch import load_file,save_file
 torch.set_num_threads(2);torch.manual_seed(561212)
 base=P.home()/'.cache/domain-harness/v01110';out=P(sys.argv[1])
 cap=base/'r56-repair-pool01/features'
 tr=root.parent/'repair-transfer/train.jsonl';dv=root.parent/'repair-transfer/dev.json'
 need(sha(tr)==TRAIN and sha(dv)==DEV,'SOURCE')
 rows=[json.loads(l) for l in tr.read_text().splitlines()]
 need(len(rows)==514,'ROWS')
 def load(split,rr,pin):
    f=cap/(split+'.safetensors');r=json.loads((cap/(split+'.json')).read_bytes())
    need(r['arm']=='inventory' and r['split']==split and r['ids']==[v['id'] for v in rr] and r['sourceSHA256']==pin and r['featureSHA256']==sha(f) and r['parentSHA256']==PARENT,'CAPTURE')
    z=load_file(str(f),device='cpu')
    need(set(z)=={'features','userMean'} and all(v.shape==(len(rr),2048) and bool(torch.isfinite(v).all()) for v in z.values()),'FEATURE')
    return torch.cat((z['features'],z['userMean']),1)/math.sqrt(2),r
 x,cr=load('train',rows,TRAIN)
 st=torch.tensor(STATES,dtype=torch.float32);counts=st[:,1:].sum(1).long()
 labels=[]
 for r in rows:
    z=r['target'];need(type(z['ask']) is bool and z['ask']==(not z['focus']) and set(z['focus'])<=set(FIELDS),'TARGET')
    labels.append(STATES.index((int(z['ask']),)+tuple(int(k in z['focus']) for k in FIELDS)))
 y=torch.tensor(labels)
 splitpath=base/'r56-gpu-train-f0cb1ebdf5e2/sample-efficiency/summary.json';need(sha(splitpath)==SPLIT,'SPLIT_PIN')
 split=json.loads(splitpath.read_bytes());tg=set(split['trainGroups']);hg=set(split['heldGroups'])
 need(len(tg)==194 and len(hg)==63 and tg.isdisjoint(hg) and tg|hg=={r['group'] for r in rows},'GROUPS')
 fit=[i for i,r in enumerate(rows) if r['group'] in tg];held=[i for i,r in enumerate(rows) if r['group'] in hg]
 need(len(fit)==388 and len(held)==126,'GROUP_ROWS')
 class Head(torch.nn.Module):
    def __init__(self,card):
        super().__init__();self.unary=torch.nn.Linear(4096,7)
        self.card=torch.nn.Linear(4096,7) if card else None
        for p in self.parameters():torch.nn.init.zeros_(p)
    def forward(self,x):
        z=self.unary(x)@st.T
        if self.card is not None:z=z+self.card(x)[:,counts]
        return z
 receipts={}
 # No choice based on either holdout or exposed dev. Four fits all exported first.
 for scope,ix in [('grouped',fit),('full',list(range(len(rows))))]:
    for name,card in [('unary',False),('cardinality',True)]:
        m=Head(card);opt=torch.optim.AdamW(m.parameters(),lr=2e-4,weight_decay=.01);steps=0;t=time.monotonic()
        for ep in range(8):
            for i in range(0,len(ix),32):
                ids=ix[i:i+32];loss=torch.nn.functional.cross_entropy(m(x[ids]),y[ids])
                need(bool(torch.isfinite(loss)),'LOSS')
                opt.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.,error_if_nonfinite=True);opt.step();steps+=1
        sec=time.monotonic()-t;need(steps==8*((len(ix)+31)//32) and all(bool(torch.isfinite(p).all()) for p in m.parameters()),'FIT')
        f=out/f'{scope}-{name}.safetensors';save_file({k:v.detach().contiguous() for k,v in m.state_dict().items()},str(f))
        receipts[scope,name]={'updates':steps,'parameters':sum(v.numel() for v in m.parameters()),'cpuFitSeconds':sec,'headSHA256':sha(f),'trainFeatureSHA256':cr['featureSHA256']}
 dev=json.loads(dv.read_bytes())['rows'];v,dr=load('dev',dev,DEV)
 results={}
 for scope,rr,xx in [('grouped',[rows[i] for i in held],x[held]),('full',dev,v)]:
    for name,card in [('unary',False),('cardinality',True)]:
        f=out/f'{scope}-{name}.safetensors';rec=receipts[scope,name];need(sha(f)==rec['headSHA256'],'HEAD')
        m=Head(card);m.load_state_dict(load_file(str(f)));m.eval()
        with torch.inference_mode():predstate=st[m(xx).argmax(1)].tolist()
        pred={r['id']:{'ask':bool(b[0]),'focus':[k for k,t in zip(FIELDS,b[1:]) if t]} for r,b in zip(rr,predstate)}
        q=score(rr,pred);c=q['counts']
        result=dict(rec,rows=len(rr),exact=c['exact'],F1=q['focus_micro_f1'],multi=q['slices']['multi'],falseAsk=c['false_ask'],missingFields=c['fn'],extraFields=c['fp'],countExact=sum(len(pred[r['id']]['focus'])==len(r['target']['focus']) for r in rr))
        p=out/f'{scope}-{name}-result.json';p.write_text(json.dumps({'metrics':q,'receipt':rec,'scope':'TRAIN_SOURCE_GROUP_HOLDOUT_NOT_INDEPENDENT' if scope=='grouped' else 'EXPOSED_AUTHOR_DEV_NOT_INDEPENDENT'},indent=2))
        results[scope+'/'+name]=dict(result,resultSHA256=sha(p))
 (out/'summary.json').write_text(json.dumps({'trainSHA256':TRAIN,'devSHA256':DEV,'groupSplitSHA256':SPLIT,'results':results},indent=2))
 print(json.dumps(results),flush=True)
if __name__=='__main__':main()
