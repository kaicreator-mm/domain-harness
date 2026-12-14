"""Train-only CPU fitting followed by fixed development scoring."""
import pathlib,sys,json,time
P=pathlib.Path;root=P(__file__).resolve().parent
from structured import joint_nll,decode,FIELDS
from metrics import score,decode_factor
from frozen_capture_alias import need,sha,CORPUS,PANEL,PARENT
def main():
    import torch
    from safetensors.torch import load_file,save_file
    torch.set_num_threads(2);torch.manual_seed(561212)
    arm,out=sys.argv[1],P(sys.argv[2]);need(arm in ('base','inventory'),'ARM')
    tr=root/'train.jsonl';dv=root/'dev.json';need(sha(tr)==CORPUS and sha(dv)==PANEL,'SOURCE')
    rows=[json.loads(l) for l in tr.read_text().splitlines()]
    def load(split,rr,pin):
        rec=json.loads((out/(split+'.json')).read_bytes());f=out/(split+'.safetensors')
        need(rec['arm']==arm and rec['split']==split and rec['rows']==len(rr) and rec['ids']==[r['id'] for r in rr] and rec['sourceSHA256']==pin and rec['featureSHA256']==sha(f) and rec['parentSHA256']==(PARENT if arm=='inventory' else None),'CAPTURE')
        x=load_file(str(f),device='cpu')['features'];need(x.shape==(len(rr),2048) and bool(torch.isfinite(x).all()),'FEATURE')
        return x,rec
    x,c=load('train',rows,CORPUS)
    y=torch.tensor([[int(r['target']['ask'])]+[int(f in r['target']['focus']) for f in FIELDS] for r in rows],dtype=torch.float32)
    m=torch.nn.Linear(2048,7);torch.nn.init.zeros_(m.weight);torch.nn.init.zeros_(m.bias)
    opt=torch.optim.AdamW(m.parameters(),lr=2e-4,weight_decay=.01)
    n=0;t=time.monotonic()
    for epoch in range(8):
        for i in range(0,len(x),32):
            loss=joint_nll(torch,m(x[i:i+32]),y[i:i+32])
            need(bool(torch.isfinite(loss)),'LOSS')
            opt.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.,error_if_nonfinite=True);opt.step();n+=1
    elapsed=time.monotonic()-t
    need(n==136 and bool(m.weight.abs().sum()>0) and all(bool(torch.isfinite(v).all()) for v in m.parameters()),'FIT')
    f=out/'head.safetensors';save_file({k:v.detach().contiguous() for k,v in m.state_dict().items()},str(f))
    rec={'arm':arm,'updates':n,'exposures':4112,'trainableParameters':14343,'cpuTrainingSeconds':elapsed,'headSHA256':sha(f),'trainFeatureSHA256':c['featureSHA256'],'scope':'FROZEN_REPRESENTATION_REPAIR_AUTHOR_RESEARCH'}
    (out/'receipt.json').write_text(json.dumps(rec,indent=2))
    # Development feature file read only after completed training and export.
    dev=json.loads(dv.read_bytes())['rows'];v,e=load('dev',dev,PANEL)
    m=torch.nn.Linear(2048,7);m.load_state_dict(load_file(str(f)));m.eval()
    with torch.inference_mode():z=m(v).tolist()
    raw={r['id']:q for r,q in zip(dev,z)}
    result={'arm':arm,'headSHA256':sha(f),'panelSHA256':PANEL,'evalFeatureSHA256':e['featureSHA256'],'metrics':score(dev,{k:decode(z) for k,z in raw.items()}),'legacyMetrics':score(dev,{k:decode_factor(z) for k,z in raw.items()}),'raw':raw}
    (out/'result.json').write_text(json.dumps(result,indent=2))
    print(json.dumps({'arm':arm,'exact':result['metrics']['counts']['exact'],'F1':result['metrics']['focus_micro_f1'],'falseAsk':result['metrics']['counts']['false_ask'],'askCorrect':result['metrics']['counts']['ask_correct'],'multi':result['metrics']['slices']['multi'],'updates':n,'cpuTrainingSeconds':elapsed}),flush=True)
if __name__=='__main__':main()
