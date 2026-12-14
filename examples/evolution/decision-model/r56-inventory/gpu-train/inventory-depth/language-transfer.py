"""Train one language only, evaluate both on the same group-disjoint holdout."""
import pathlib,sys,json,hashlib,math,time
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'repair-transfer'))
from metrics import FIELDS
from structured import STATES
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 import torch
 from safetensors.torch import load_file,save_file
 torch.set_num_threads(2)
 base=P.home()/'.cache/domain-harness/v01110';out=P(sys.argv[1])
 p=root.parent/'repair-transfer/train.jsonl';assert sha(p)=='79f64451db215899b55c889c1fb7e927337937ab23147ed4f255b1359b68e48d'
 rows=[json.loads(l) for l in p.read_text().splitlines()];assert len(rows)==514
 cap=base/'r56-depth-readout01/features';f=cap/'train.safetensors';rec=json.loads((cap/'train.json').read_bytes())
 assert rec['sourceSHA256']==sha(p) and rec['featureSHA256']==sha(f)=='c726f8e2f76dbe0c6bb777786e53b24aa69f0dc8291bfa9005da7f8c1e303e88' and rec['ids']==[r['id'] for r in rows]
 z=load_file(str(f));assert all(v.shape==(514,4096) and bool(torch.isfinite(v).all()) for v in z.values())
 sp=base/'r56-depth-readout01/34/summary.json';assert sha(sp)=='690a288cd71090bdd8b125646f4ea1798f0a8e6534c8d93aed74f228cf7bac66'
 folds=json.loads(sp.read_bytes())['foldGroups'];assert len(folds)==5 and sum(map(len,folds))==257 and set(g for v in folds for g in v)=={r['group'] for r in rows}
 st=torch.tensor(STATES,dtype=torch.float32)
 labels=torch.tensor([STATES.index((int(r['target']['ask']),)+tuple(int(k in r['target']['focus']) for k in FIELDS)) for r in rows])
 fits=[];preds={}
 for depth in ('34','42'):
    for lang in ('en','zh'):
        preds[depth,lang]={}
        for i,fold in enumerate(folds):
            hold=set(fold);train=[j for j,r in enumerate(rows) if r['group'] not in hold and r['lang']==lang];test=[j for j,r in enumerate(rows) if r['group'] in hold]
            assert set(rows[j]['group'] for j in train).isdisjoint(rows[j]['group'] for j in test)
            t=time.monotonic();x=z[depth][train].double();y=st[labels[train]].double()*2-1;xm=x.mean(0);ym=y.mean(0);c=x-xm
            g=c@c.T;lam=.1*float(c.square().sum(1).mean());g.diagonal().add_(lam);w=c.T@torch.linalg.solve(g,y-ym);b=ym-xm@w
            assert bool(torch.isfinite(w).all()) and bool(torch.isfinite(b).all())
            fp=out/f'{depth}-{lang}-{i}.safetensors';save_file({'weight':w.T.float().contiguous(),'bias':b.float().contiguous()},str(fp))
            hs=load_file(str(fp));pred=(torch.nn.functional.linear(z[depth][test],hs['weight'],hs['bias'])@st.T).argmax(1)
            for j,k in zip(test,pred.tolist()):assert j not in preds[depth,lang];preds[depth,lang][j]=k
            fits.append({'depth':depth,'trainLanguage':lang,'fold':i,'trainRows':len(train),'testRows':len(test),'fitAndScoreSeconds':time.monotonic()-t,'headSHA256':sha(fp)})
 results={}
 for (d,l),pr in preds.items():
    assert set(pr)==set(range(514))
    for target in ('en','zh'):
        ix=[j for j,r in enumerate(rows) if r['lang']==target];assert len(ix)==257
        a=labels[ix];b=torch.tensor([pr[j] for j in ix]);u=st[a];v=st[b];multi=u[:,1:].sum(1)>1;ex=a==b
        results[f'{d}/{l}->{target}']={'rows':len(ix),'exact':int(ex.sum()),'multiRows':int(multi.sum()),'multiExact':int((ex&multi).sum()),'missingFields':int(((u[:,1:]==1)&(v[:,1:]==0)).sum()),'extraFields':int(((u[:,1:]==0)&(v[:,1:]==1)).sum()),'falseAsk':int(((u[:,0]==0)&(v[:,0]==1)).sum())}
 (out/'summary.json').write_text(json.dumps({'scope':'TRAIN_SOURCE_LANGUAGE_TRANSFER_GROUP_CV_NOT_INDEPENDENT','featureSHA256':rec['featureSHA256'],'foldSHA256':sha(sp),'fits':fits,'results':results},indent=2));print(json.dumps(results),flush=True)
if __name__=='__main__':main()
