"""Matched bilingual-pair consistency objective on existing immutable repair features."""
import pathlib,sys,json,hashlib,math,time,collections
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
 base=P.home()/'.cache/domain-harness/v01110';out=P(sys.argv[1]);cap=base/'r56-repair-pool01/features'
 tr=root.parent/'repair-transfer/train.jsonl';dv=root.parent/'repair-transfer/dev.json'
 need(sha(tr)==TRAIN and sha(dv)==DEV,'SOURCE')
 rows=[json.loads(l) for l in tr.read_text().splitlines()];need(len(rows)==514,'ROWS')
 def load(split,rr,pin):
    f=cap/(split+'.safetensors');r=json.loads((cap/(split+'.json')).read_bytes())
    need(r['arm']=='inventory' and r['split']==split and r['ids']==[v['id'] for v in rr] and r['sourceSHA256']==pin and r['featureSHA256']==sha(f) and r['parentSHA256']==PARENT,'CAPTURE')
    z=load_file(str(f),device='cpu');need(set(z)=={'features','userMean'} and all(v.shape==(len(rr),2048) and bool(torch.isfinite(v).all()) for v in z.values()),'FEATURE')
    return torch.cat((z['features'],z['userMean']),1)/math.sqrt(2),r
 x,cr=load('train',rows,TRAIN);st=torch.tensor(STATES,dtype=torch.float32)
 labels=[];groups=collections.defaultdict(list)
 for i,r in enumerate(rows):
    z=r['target'];need(type(z['ask']) is bool and z['ask']==(not z['focus']) and set(z['focus'])<=set(FIELDS),'TARGET')
    labels.append(STATES.index((int(z['ask']),)+tuple(int(k in z['focus']) for k in FIELDS)))
    groups[r['group']].append(i)
 need(len(groups)==257 and all(len(v)==2 and {rows[i]['lang'] for i in v}=={'en','zh'} and labels[v[0]]==labels[v[1]] for v in groups.values()),'PAIRS')
 y=torch.tensor(labels)
 splitpath=base/'r56-gpu-train-f0cb1ebdf5e2/sample-efficiency/summary.json';need(sha(splitpath)==SPLIT,'SPLIT')
 split=json.loads(splitpath.read_bytes());tg=set(split['trainGroups']);hg=set(split['heldGroups'])
 need(len(tg)==194 and len(hg)==63 and tg.isdisjoint(hg) and tg|hg==set(groups),'GROUPS')
 fit=[i for g,v in groups.items() if g in tg for i in v];held=[i for g,v in groups.items() if g in hg for i in v];full=[i for v in groups.values() for i in v]
 need(len(fit)==388 and len(held)==126 and len(full)==514,'GROUP_ROWS')
 receipts={}
 for scope,ix in [('grouped',fit),('full',full)]:
    for name,weight in [('nll',0.),('consistency',.25)]:
        m=torch.nn.Linear(4096,7);torch.nn.init.zeros_(m.weight);torch.nn.init.zeros_(m.bias)
        opt=torch.optim.AdamW(m.parameters(),lr=2e-4,weight_decay=.01);steps=0;t=time.monotonic()
        for ep in range(8):
            for i in range(0,len(ix),32):
                ids=ix[i:i+32];need(len(ids)%2==0,'PAIR_BATCH')
                s=m(x[ids])@st.T;loss=torch.nn.functional.cross_entropy(s,y[ids])
                if weight:
                    lp=s.log_softmax(1).reshape(-1,2,64);a,b=lp[:,0],lp[:,1]
                    # Symmetric KL on complete legal-state distributions.
                    loss=loss+weight*.5*((a.exp()*(a-b)).sum(1)+(b.exp()*(b-a)).sum(1)).mean()
                need(bool(torch.isfinite(loss)),'LOSS');opt.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.,error_if_nonfinite=True);opt.step();steps+=1
        sec=time.monotonic()-t;need(steps==8*((len(ix)+31)//32) and all(bool(torch.isfinite(p).all()) for p in m.parameters()) and bool(m.weight.abs().sum()>0),'FIT')
        f=out/f'{scope}-{name}.safetensors';save_file({k:v.detach().contiguous() for k,v in m.state_dict().items()},str(f))
        receipts[scope,name]={'updates':steps,'parameters':28679,'cpuFitSeconds':sec,'consistencyWeight':weight,'headSHA256':sha(f),'trainFeatureSHA256':cr['featureSHA256']}
 # Seal all heads before reading the diagnostic feature file or scoring either split.
 dev=json.loads(dv.read_bytes())['rows'];v,dr=load('dev',dev,DEV);results={}
 for scope,rr,xx in [('grouped',[rows[i] for i in held],x[held]),('full',dev,v)]:
    for name in ('nll','consistency'):
        f=out/f'{scope}-{name}.safetensors';rec=receipts[scope,name];need(sha(f)==rec['headSHA256'],'HEAD')
        m=torch.nn.Linear(4096,7);m.load_state_dict(load_file(str(f)));m.eval()
        with torch.inference_mode():b=st[(m(xx)@st.T).argmax(1)].tolist()
        pred={r['id']:{'ask':bool(a[0]),'focus':[k for k,t in zip(FIELDS,a[1:]) if t]} for r,a in zip(rr,b)}
        q=score(rr,pred);c=q['counts'];p=out/f'{scope}-{name}-result.json'
        p.write_text(json.dumps({'metrics':q,'receipt':rec,'scope':'TRAIN_SOURCE_GROUP_HOLDOUT_NOT_INDEPENDENT' if scope=='grouped' else 'EXPOSED_AUTHOR_DEV_NOT_INDEPENDENT'},indent=2))
        results[scope+'/'+name]=dict(rec,rows=len(rr),exact=c['exact'],F1=q['focus_micro_f1'],groups=q['groups'],pairExact=q['pair_exact'],pairConsistent=q['pair_consistent'],multi=q['slices']['multi'],falseAsk=c['false_ask'],missingFields=c['fn'],extraFields=c['fp'],resultSHA256=sha(p))
 (out/'summary.json').write_text(json.dumps({'trainSHA256':TRAIN,'devSHA256':DEV,'groupSplitSHA256':SPLIT,'results':results},indent=2));print(json.dumps(results),flush=True)
if __name__=='__main__':main()
