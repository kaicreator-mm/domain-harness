"""Train-only grouped probe on cached frozen representations. CPU only."""
import pathlib,sys,json,hashlib,time,itertools,collections
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'coherent-head'))
from structured import STATES,FIELDS
CORPUS='2e1e79c2b3f16ed3e52f0c063f4f3b0257125710c3d9ae82926fe95e2c0345c5'
PARENT='57e1a314988e08161f1a9de5b4456e474321cad67b1b934e7eef1aa9d1513bdc'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(x,s):
    if not x:raise ValueError(s)
def main():
    import torch
    from safetensors.torch import load_file,save_file
    torch.set_num_threads(2);torch.manual_seed(5612)
    base=P.home()/'.cache/domain-harness/v01110'
    c=base/'r56-inventory-head-retention01'
    cap=json.loads((c/'capture.json').read_bytes())
    f=c/'features.safetensors'
    need(cap['status']=='TRAIN_FEATURES_COMPLETE' and cap['rows']==2048 and cap['corpusSHA256']==CORPUS and cap['parentSHA256']==PARENT and sha(f)==cap['featureSHA256'],'CAPTURE')
    train=base/'r56-inventory-balanced01/train.jsonl';need(sha(train)==CORPUS,'CORPUS')
    rows=[json.loads(l) for l in train.read_text().splitlines()]
    need([r['id'] for r in rows]==cap['ids'],'ROW_ORDER')
    z=load_file(str(f),device='cpu');x,y=z['features'],z['labels']
    need(x.shape==(2048,2048) and y.shape==(2048,7),'LAYOUT')
    need(bool(torch.isfinite(x).all()) and bool(torch.isfinite(y).all()),'FINITE')
    expected=torch.tensor([[int(r['target']['ask'])]+[int(k in r['target']['focus']) for k in FIELDS] for r in rows],dtype=torch.float32)
    need(torch.equal(y,expected),'LABEL_BINDING')
    n=1536
    need({r['family'] for r in rows[:n]}.isdisjoint(r['family'] for r in rows[n:]),'GROUP_OVERLAP')
    need(len({r['family'] for r in rows[:n]})==768 and len({r['family'] for r in rows[n:]})==256,'GROUP_COUNTS')
    old=base/'r56-inventory-unattended01/mlp-factor/adapter.safetensors';need(sha(old)==PARENT,'PARENT')
    a=load_file(str(old),device='cpu')
    states=torch.tensor(STATES,dtype=torch.float32)
    pairs=list(itertools.combinations(range(1,7),2))
    pair_states=torch.stack([states[:,i]*states[:,j] for i,j in pairs],dim=1)
    target=torch.tensor([STATES.index(tuple(int(t) for t in v)) for v in y],dtype=torch.long)
    # Fit two heads from identical parent unary logits. Extra query-dependent
    # pairwise coefficients start at zero. No selection or threshold tuning.
    class Head(torch.nn.Module):
        def __init__(self,interaction):
            super().__init__();self.unary=torch.nn.Linear(2048,7)
            with torch.no_grad():
                self.unary.weight.copy_(a['head.weight']);self.unary.bias.copy_(a['head.bias'])
            self.interaction=torch.nn.Linear(2048,15) if interaction else None
            if self.interaction is not None:
                torch.nn.init.zeros_(self.interaction.weight);torch.nn.init.zeros_(self.interaction.bias)
        def forward(self,x):
            logits=self.unary(x)@states.T
            if self.interaction is not None:logits=logits+self.interaction(x)@pair_states.T
            return logits
    def summarize(scores,lo,hi):
        p=states[scores.argmax(1)];t=y[lo:hi]
        exact=(p==t).all(1)
        multi=t[:,1:].sum(1)>1
        ask=t[:,0].bool()
        return {'rows':hi-lo,'exact':int(exact.sum()),'multiRows':int(multi.sum()),'multiExact':int((exact&multi).sum()),'askRows':int(ask.sum()),'askCorrect':int((p[:,0].bool()&ask).sum()),'falseAsk':int((p[:,0].bool()&~ask).sum()),'omittedFields':int(((t[:,1:]==1)&(p[:,1:]==0)).sum()),'extraFields':int(((t[:,1:]==0)&(p[:,1:]==1)).sum()),'bilingualExact':sum(bool(exact[i:i+2].all()) for i in range(0,len(exact),2))}
    out=P(sys.argv[1]);results={}
    for name,flag in [('unary',False),('pairwise',True)]:
        m=Head(flag);opt=torch.optim.AdamW(m.parameters(),lr=5e-5,weight_decay=.01)
        steps=0;t0=time.monotonic()
        for epoch in range(2):
            for i in range(0,n,32):
                loss=torch.nn.functional.cross_entropy(m(x[i:i+32]),target[i:i+32])
                need(bool(torch.isfinite(loss)),'LOSS')
                opt.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.,error_if_nonfinite=True);opt.step();steps+=1
        elapsed=time.monotonic()-t0
        need(steps==96 and all(bool(torch.isfinite(v).all()) for v in m.parameters()),'FIT')
        path=out/(name+'.safetensors');save_file({k:v.detach().contiguous() for k,v in m.state_dict().items()},str(path))
        m=Head(flag);m.load_state_dict(load_file(str(path)));m.eval()
        with torch.inference_mode():
            trainMetrics=summarize(m(x[:n]),0,n);hold=summarize(m(x[n:]),n,len(x))
        r={'parameters':sum(p.numel() for p in m.parameters()),'updates':steps,'cpuFitSeconds':elapsed,'train':trainMetrics,'heldTrainGroups':hold,'headSHA256':sha(path),'featureSHA256':sha(f),'scope':'TRAIN_ONLY_GROUPED_PROBE_NOT_INDEPENDENT'}
        results[name]=r;print(name,json.dumps(r),flush=True)
    with (out/'summary.json').open('x') as f:json.dump(results,f,indent=2)
if __name__=='__main__':main()
