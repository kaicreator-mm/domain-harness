"""Five-fold group CV, fixed recipes, train-source only; no development access."""
import pathlib,sys,json,hashlib,math,random,time,collections
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'repair-transfer'))
from metrics import FIELDS
from structured import STATES
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 import torch
 from safetensors.torch import load_file,save_file
 torch.set_num_threads(2);torch.manual_seed(561212)
 out=P(sys.argv[1]);cap=P(sys.argv[2]);depth=sys.argv[3];assert depth=='34';base=P.home()/'.cache/domain-harness/v01110'
 tr=root.parent/'repair-transfer/train.jsonl';pin='79f64451db215899b55c889c1fb7e927337937ab23147ed4f255b1359b68e48d';assert sha(tr)==pin
 rows=[json.loads(l) for l in tr.read_text().splitlines()];assert len(rows)==514
 f=cap/'train.safetensors';rec=json.loads((cap/'train.json').read_bytes())
 assert rec['sourceSHA256']==pin and rec['ids']==[r['id'] for r in rows] and rec['featureSHA256']==sha(f)=='84f411bcf5545ded79c364cae775c7c1b6a132edd76c9f6a82f0481db9a33872' and rec['parentSHA256']=='8b9c40c96a1bc299cf0837ff585e0bb3effefe03fd75c8f542e2d7bb01e41aa2'
 z=load_file(str(f));assert set(z)=={'34'} and all(v.shape==(514,4096) and bool(torch.isfinite(v).all()) for v in z.values())
 x=z[depth];st=torch.tensor(STATES,dtype=torch.float32)
 groups=collections.defaultdict(list);labels=[]
 for i,r in enumerate(rows):
    t=r['target'];assert t['ask']==(not t['focus']) and set(t['focus'])<=set(FIELDS)
    labels.append(STATES.index((int(t['ask']),)+tuple(int(k in t['focus']) for k in FIELDS)));groups[r['group']].append(i)
 assert len(groups)==257 and all(len(v)==2 and labels[v[0]]==labels[v[1]] and {rows[i]['lang'] for i in v}=={'en','zh'} for v in groups.values())
 y=torch.tensor(labels);rng=random.Random(561216);buckets=collections.defaultdict(list)
 for g,v in groups.items():buckets[len(rows[v[0]]['target']['focus'])].append(g)
 folds=[[] for _ in range(5)];offset=0
 for k,gs in sorted(buckets.items()):
    rng.shuffle(gs)
    for j,g in enumerate(gs):folds[(offset+j)%5].append(g)
    offset=(offset+len(gs))%5
 assert set(g for v in folds for g in v)==set(groups) and sum(map(len,folds))==257
 results=[];preds={'ridge':{}}
 for i,fold in enumerate(folds):
    h=set(fold);train=[j for g,v in groups.items() if g not in h for j in v];test=[j for g,v in groups.items() if g in h for j in v]
    assert not set(train)&set(test);xx=x[train];yy=y[train]
    for name in ('ridge',):
        t=time.monotonic();m=torch.nn.Linear(4096,7);steps=0
        if name=='nll':
            torch.nn.init.zeros_(m.weight);torch.nn.init.zeros_(m.bias);opt=torch.optim.AdamW(m.parameters(),lr=2e-4,weight_decay=.01)
            for ep in range(8):
                for j in range(0,len(train),32):
                    loss=torch.nn.functional.cross_entropy(m(xx[j:j+32])@st.T,yy[j:j+32]);assert bool(torch.isfinite(loss))
                    opt.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.,error_if_nonfinite=True);opt.step();steps+=1
        else:
            u=xx.double();v=st[yy].double()*2-1;xm=u.mean(0);ym=v.mean(0);c=u-xm;g=c@c.T;g.diagonal().add_(.1*float(c.square().sum(1).mean()));w=c.T@torch.linalg.solve(g,v-ym)
            with torch.no_grad():m.weight.copy_(w.T.float());m.bias.copy_((ym-xm@w).float())
        sec=time.monotonic()-t;assert all(bool(torch.isfinite(v).all()) for v in m.parameters())
        fp=out/f'{i}-{name}.safetensors';save_file({k:v.detach().contiguous() for k,v in m.state_dict().items()},str(fp));m=torch.nn.Linear(4096,7);m.load_state_dict(load_file(str(fp)));m.eval()
        with torch.inference_mode():b=(m(x[test])@st.T).argmax(1)
        for j,k in zip(test,b.tolist()):assert j not in preds[name];preds[name][j]=k
        results.append({'fold':i,'method':name,'trainRows':len(train),'testRows':len(test),'exact':int((b==y[test]).sum()),'steps':steps,'cpuFitSeconds':sec,'headSHA256':sha(fp)})
 summary={}
 for name,pr in preds.items():
    assert set(pr)==set(range(514));b=torch.tensor([pr[i] for i in range(514)]);v=st[y];q=st[b];ex=b==y;multi=v[:,1:].sum(1)>1
    summary[name]={'exact':int(ex.sum()),'rows':514,'multiExact':int((ex&multi).sum()),'multiRows':int(multi.sum()),'missingFields':int(((v[:,1:]==1)&(q[:,1:]==0)).sum()),'extraFields':int(((v[:,1:]==0)&(q[:,1:]==1)).sum()),'pairExact':sum(all(bool(ex[j]) for j in ix) for ix in groups.values()),'falseAsk':int(((q[:,0]==1)&(v[:,0]==0)).sum())}
 (out/'summary.json').write_text(json.dumps({'scope':'TRAIN_SOURCE_GROUP_CV_NOT_INDEPENDENT','foldGroups':folds,'results':results,'summary':summary,'trainSHA256':pin,'featureSHA256':rec['featureSHA256'],'depth':int(depth)},indent=2));print(json.dumps({'summary':summary,'folds':results}))
if __name__=='__main__':main()
