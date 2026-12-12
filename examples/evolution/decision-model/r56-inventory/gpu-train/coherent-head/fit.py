"""Matched CPU-only supervised and teacher-retained head adaptation."""
import sys,pathlib,json,time,math,os
P=pathlib.Path;root=P(__file__).resolve().parent;sys.path.insert(0,str(root.parent))
from train import need,sha,save
from structured import joint_nll
CORPUS='2e1e79c2b3f16ed3e52f0c063f4f3b0257125710c3d9ae82926fe95e2c0345c5'
PARENT='57e1a314988e08161f1a9de5b4456e474321cad67b1b934e7eef1aa9d1513bdc'
def fit(torch,x,y,teacher,ret,w,b,distill,steps=128,batch=32):
    h=torch.nn.Linear(x.shape[1],7,dtype=torch.float32)
    with torch.no_grad():h.weight.copy_(w);h.bias.copy_(b)
    opt=torch.optim.AdamW(h.parameters(),lr=5e-5,weight_decay=.01)
    # Match order and exposure, no label-dependent selection.
    need(len(x)%batch==0,'BATCH')
    weights=((len(y)-y.sum(0))/y.sum(0).clamp_min(1)).clamp(1,4)
    t0=time.monotonic();losses=[]
    for i in range(steps):
        j=(i*batch)%len(x);s=slice(j,j+batch);z=h(x[s]);yy=y[s]
        sup=joint_nll(torch,z,yy)
        loss=sup
        if distill and bool(ret[s].any()):
            mask=ret[s];t=2.;q=torch.sigmoid(teacher[s][mask]/t)
            # KL equivalent up to teacher entropy constant, only retention rows.
            loss=loss+1.*t*t*torch.nn.functional.binary_cross_entropy_with_logits(z[mask]/t,q)
        need(bool(torch.isfinite(loss)),'LOSS')
        opt.zero_grad(set_to_none=True);loss.backward()
        torch.nn.utils.clip_grad_norm_(h.parameters(),1.,error_if_nonfinite=True);opt.step()
        losses.append(float(sup.detach()))
    need(all(bool(torch.isfinite(v).all()) for v in h.parameters()),'PARAMETERS')
    return h,{'updates':steps,'examples':steps*batch,'cpuFitSeconds':time.monotonic()-t0,'firstSupervisedLoss':losses[0],'lastSupervisedLoss':losses[-1],'weightDeltaL2':float((h.weight.detach()-w).norm()),'biasDeltaL2':float((h.bias.detach()-b).norm())}
def selftest(torch):
    torch.manual_seed(5612);x=torch.randn(32,12);y=(torch.rand(32,7)>.5).float();w=torch.randn(7,12)*.01;b=torch.zeros(7);t=x@w.T+b;r=torch.arange(32)%2==0
    before=w.clone();a,ra=fit(torch,x,y,t,r,w,b,False,steps=4,batch=8);c,rc=fit(torch,x,y,t,r,w,b,True,steps=4,batch=8)
    need(ra['updates']==rc['updates']==4 and ra['weightDeltaL2']>0 and rc['weightDeltaL2']>0,'SELFTEST_UPDATE')
    need(torch.equal(w,before) and not torch.equal(a.weight,c.weight),'SELFTEST_CONTRAST')
    print('HEAD_RETENTION_CPU_SELFTEST_PASS')
def main():
    import torch
    torch.set_num_threads(2)
    if sys.argv[1]=='--self-test':
        torch.manual_seed(5612)
        from structured import STATES
        x=torch.randn(32,12);y=torch.tensor([STATES[i] for i in range(32)],dtype=torch.float32)
        w=torch.randn(7,12)*.01;b=torch.zeros(7);t=x@w.T+b;r=torch.arange(32)%2==0;before=w.clone()
        h,rec=fit(torch,x,y,t,r,w,b,False,steps=4,batch=8)
        need(rec['updates']==4 and rec['weightDeltaL2']>0 and torch.equal(w,before),'SELFTEST')
        print('COHERENT_HEAD_CPU_ACTUAL_UPDATE_PASS');return
    from safetensors.torch import load_file,save_file
    out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    capture=base/'r56-inventory-head-retention01'
    need((capture/'state').read_text().strip()=='HEAD_RETENTION_TERMINAL_NO_PROMOTION','PREDECESSOR')
    cap=json.loads((capture/'capture.json').read_bytes());need(cap['status']=='TRAIN_FEATURES_COMPLETE' and cap['rows']==2048 and cap['corpusSHA256']==CORPUS and cap['parentSHA256']==PARENT,'CAPTURE')
    f=capture/'features.safetensors';need(sha(f)==cap['featureSHA256'],'FEATURE_PIN');d=load_file(str(f))
    p=base/'r56-inventory-unattended01/mlp-factor/adapter.safetensors';need(sha(p)==PARENT,'PARENT_PIN');state=load_file(str(p))
    x,y,t,r=(d[k] for k in ('features','labels','teacher','retention'))
    need(x.shape==(2048,2048) and y.shape==t.shape==(2048,7) and r.shape==(2048,) and int(r.sum())==1376,'SHAPE')
    need(all(bool(torch.isfinite(a).all()) for a in (x,y,t)),'FINITE')
    for name,distill in [('head-coherent',False)]:
        a=out/name;a.mkdir()
        h,rec=fit(torch,x,y,t,r,state['head.weight'],state['head.bias'],distill)
        result=dict(state);result['head.weight']=h.weight.detach().contiguous();result['head.bias']=h.bias.detach().contiguous()
        need(all(torch.equal(v,state[k]) for k,v in result.items() if not k.startswith('head.')),'FROZEN_LORA')
        save_file(result,str(a/'adapter.safetensors'))
        rec.update(status='COMPLETE',stage='mlp-factor',recipe=name,corpusSHA256=CORPUS,initialAdapterSHA256=PARENT,adapterSHA256=sha(a/'adapter.safetensors'),featureSHA256=sha(f),modelManifestSHA256=cap['modelManifestSHA256'],parameters=sum(v.numel() for v in result.values()),trainableParameters=14343,checkpointUpdates=rec['updates'],checkpointTrainingSeconds=0.,scope='CPU_HEAD_FIT_NO_GPU_UPDATES',objective='VALID_STATE_NLL',qualification='NOT_QUALIFIED',promotion='NONE')
        save(a/'receipt.json',rec);print(json.dumps(rec),flush=True)
if __name__=='__main__':main()
