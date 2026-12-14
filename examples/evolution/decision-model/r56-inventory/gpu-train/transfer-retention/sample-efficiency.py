"""Fixed nested training-set learning curves; no exposed diagnostic labels."""
import sys,pathlib,json,hashlib,random,time,collections
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'repair-transfer'))
from structured import STATES,FIELDS,joint_nll
CORPUS='79f64451db215899b55c889c1fb7e927337937ab23147ed4f255b1359b68e48d'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(v,msg):
 if not v:raise ValueError(msg)
def main():
 import torch
 from safetensors.torch import load_file,save_file
 torch.set_num_threads(2);torch.manual_seed(561212)
 out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
 t=root.parent/'repair-transfer/train.jsonl';need(sha(t)==CORPUS,'CORPUS')
 rows=[json.loads(x) for x in t.read_text().splitlines()]
 groups=collections.defaultdict(list)
 for i,r in enumerate(rows):groups[r['group']].append(i)
 need(len(groups)==257 and all(len(v)==2 for v in groups.values()),'GROUPS')
 # Stratified fixed heldout: shuffle within cardinality, retain approximately 1/4.
 rng=random.Random(561214);buckets=collections.defaultdict(list)
 for g,ix in groups.items():buckets[len(rows[ix[0]]['target']['focus'])].append(g)
 train=[];hold=[]
 for k,gs in sorted(buckets.items()):
    rng.shuffle(gs);n=max(1,len(gs)//4);hold.extend(gs[:n]);train.extend(gs[n:])
 rng.shuffle(train);rng.shuffle(hold)
 need(set(train).isdisjoint(hold),'SPLIT')
 y=torch.tensor([[int(r['target']['ask'])]+[int(f in r['target']['focus']) for f in FIELDS] for r in rows],dtype=torch.float32)
 st=torch.tensor(STATES,dtype=torch.float32)
 held=[i for g in hold for i in groups[g]]
 results={}
 for arm in ('base','inventory','user-mean'):
    cap=base/('r56-repair-pool01/features' if arm=='user-mean' else 'r56-repair-frozen01/'+arm)
    rec=json.loads((cap/'train.json').read_bytes());f=cap/'train.safetensors'
    need(rec['sourceSHA256']==CORPUS and rec['ids']==[r['id'] for r in rows] and rec['featureSHA256']==sha(f),'FEATURE_PIN')
    need(rec['parentSHA256']==(None if arm=='base' else '57e1a314988e08161f1a9de5b4456e474321cad67b1b934e7eef1aa9d1513bdc'),'PARENT')
    x=load_file(str(f),device='cpu')['userMean' if arm=='user-mean' else 'features']
    need(x.shape==(514,2048) and bool(torch.isfinite(x).all()),'FEATURE')
    for n in (16,32,64,128,len(train)):
        ids=[i for g in train[:n] for i in groups[g]]
        m=torch.nn.Linear(2048,7);torch.nn.init.zeros_(m.weight);torch.nn.init.zeros_(m.bias)
        opt=torch.optim.AdamW(m.parameters(),lr=2e-4,weight_decay=.01);steps=0;t0=time.monotonic()
        for ep in range(8):
            for i in range(0,len(ids),32):
                ix=ids[i:i+32];loss=joint_nll(torch,m(x[ix]),y[ix])
                need(bool(torch.isfinite(loss)),'LOSS')
                opt.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.,error_if_nonfinite=True);opt.step();steps+=1
        sec=time.monotonic()-t0
        f=out/f'{arm}-{n}.safetensors';save_file({k:v.detach().contiguous() for k,v in m.state_dict().items()},str(f))
        m=torch.nn.Linear(2048,7);m.load_state_dict(load_file(str(f)));m.eval()
        with torch.inference_mode():q=st[(m(x[held])@st.T).argmax(1)];v=y[held];ex=(q==v).all(1);multi=v[:,1:].sum(1)>1
        z={'trainGroups':n,'heldGroups':len(hold),'heldRows':len(held),'updates':steps,'cpuFitSeconds':sec,'exact':int(ex.sum()),'multiExact':int((ex&multi).sum()),'multiRows':int(multi.sum()),'falseAsk':int(((q[:,0]==1)&(v[:,0]==0)).sum()),'missingFields':int(((v[:,1:]==1)&(q[:,1:]==0)).sum()),'extraFields':int(((v[:,1:]==0)&(q[:,1:]==1)).sum()),'headSHA256':sha(f)}
        results[f'{arm}/{n}']=z;print(arm,n,z['exact'],z['multiExact'],z['updates'],flush=True)
 with (out/'summary.json').open('x') as f:json.dump({'scope':'SYNTHETIC_TRAIN_SOURCE_GROUP_HOLDOUT_NOT_INDEPENDENT','trainGroups':train,'heldGroups':hold,'results':results},f,indent=2)
if __name__=='__main__':main()
