"""CPU-only lexical control. Fixed recipe, no dev-driven tuning or deployment."""
import pathlib,sys,json,hashlib,math,collections,re,unicodedata,time
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'coherent-head'))
from structured import decode,joint_nll
sys.path.insert(0,str(root.parent/'postfit'))
from metrics import FIELDS,decode_factor,score
sys.path.insert(0,str(root.parent/'contrast'))
from contrast_metrics import compare
CORPUS='2e1e79c2b3f16ed3e52f0c063f4f3b0257125710c3d9ae82926fe95e2c0345c5'
PANELS={'dev':('postfit/diagnostic.json','9b7b9cb07f27ea62f78a9289059c8340f27baedb23c7dbf545f2b04fe27107d6'),'contrast':('contrast/panel.json','9a06efef5853882805792bd9290e670bd9fcf3802dd1bd9041b32158d0f7ec7d')}
DIM=16384
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def norm(s):return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())
def features(s):
    s='^'+norm(s)+'$';tokens=re.findall(r'\w+|[^\w\s]',s)
    strings=['c'+s[i:i+n] for n in (2,3,4) for i in range(len(s)-n+1)]
    strings+=['w'+v for v in tokens]+['b'+a+' '+b for a,b in zip(tokens,tokens[1:])]
    c=collections.Counter()
    for v in strings:
        h=int.from_bytes(hashlib.blake2b(v.encode(),digest_size=8,person=b'dh56lex1').digest(),'little')
        c[h%DIM]+=1 if h>>63 else -1
    c={k:v for k,v in c.items() if v}
    if not c:raise ValueError('EMPTY_FEATURE')
    length=math.sqrt(sum(v*v for v in c.values()))
    return [(k,v/length) for k,v in sorted(c.items())]
def pack(torch,rows):
    idx=[];weights=[];offsets=[0]
    for r in rows:
        fs=features(r['question'])
        idx.extend(k for k,v in fs);weights.extend(v for k,v in fs);offsets.append(len(idx))
    return torch.tensor(idx,dtype=torch.long),torch.tensor(offsets,dtype=torch.long),torch.tensor(weights,dtype=torch.float32)
def labels(torch,rows):
    return torch.tensor([[int(r['target']['ask'])]+[int(f in r['target']['focus']) for f in FIELDS] for r in rows],dtype=torch.float32)
def main():
    import torch
    from safetensors.torch import save_file,load_file
    torch.set_num_threads(2);torch.manual_seed(5612)
    out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110';train=base/'r56-inventory-balanced01/train.jsonl'
    assert sha(train)==CORPUS
    rows=[json.loads(l) for l in train.read_text().splitlines()]
    assert len(rows)==2048 and len({norm(r['question']) for r in rows})==2048
    batches=[(pack(torch,rows[i:i+32]),labels(torch,rows[i:i+32])) for i in range(0,len(rows),32)]
    y=labels(torch,rows);pos=((len(y)-y.sum(0))/y.sum(0).clamp_min(1)).clamp(1,4)
    class Head(torch.nn.Module):
        def __init__(self):
            super().__init__();self.w=torch.nn.EmbeddingBag(DIM,7,mode='sum',include_last_offset=True);self.b=torch.nn.Parameter(torch.zeros(7))
            torch.nn.init.zeros_(self.w.weight)
        def forward(self,x):
            ids,offsets,weights=x
            return self.w(ids,offsets,per_sample_weights=weights)+self.b
    for obj in ('weighted-bce','valid-state-nll'):
        m=Head();opt=torch.optim.AdamW(m.parameters(),lr=.01,weight_decay=.01)
        steps=0;t=time.monotonic();losses=[]
        for epoch in range(2):
            for x,y in batches:
                z=m(x)
                loss=torch.nn.functional.binary_cross_entropy_with_logits(z,y,pos_weight=pos) if obj=='weighted-bce' else joint_nll(torch,z,y)
                assert bool(torch.isfinite(loss))
                opt.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.,error_if_nonfinite=True);opt.step();steps+=1;losses.append(float(loss.detach()))
        assert steps==128 and all(bool(torch.isfinite(p).all()) for p in m.parameters()) and bool(m.w.weight.abs().sum()>0)
        elapsed=time.monotonic()-t
        d=out/obj;d.mkdir()
        f=d/'head.safetensors';save_file({k:v.detach().contiguous() for k,v in m.state_dict().items()},str(f))
        rec={'recipe':obj,'status':'CPU_TRAIN_COMPLETE','trainSHA256':CORPUS,'updates':steps,'exposures':4096,'parameters':DIM*7+7,'cpuTrainingSeconds':elapsed,'initialLoss':losses[0],'lastLoss':losses[-1],'headSHA256':sha(f),'qualification':'NOT_QUALIFIED'}
        (d/'receipt.json').write_text(json.dumps(rec,indent=2))
        # actual reload from disk before inference
        m=Head();m.load_state_dict(load_file(str(f)));m.eval()
        for panel,(rel,h) in PANELS.items():
            path=root.parent/rel;assert sha(path)==h
            rr=json.loads(path.read_bytes())['rows']
            assert len(rr)==64 and not {norm(r['question']) for r in rr}&{norm(r['question']) for r in rows}
            x=pack(torch,rr)
            t=time.monotonic()
            with torch.inference_mode():raw=m(x).tolist()
            infer=time.monotonic()-t
            logits={r['id']:z for r,z in zip(rr,raw)}
            result={'panelSHA256':h,'headSHA256':sha(f),'scope':'EXPOSED_AUTHOR_DEV_LEXICAL_CONTROL','raw':logits,'inferenceSecondsCPU':infer,'legacy':score(rr,{k:decode_factor(z) for k,z in logits.items()}),'coherent':score(rr,{k:decode(z) for k,z in logits.items()})}
            if panel=='contrast':result['coherentContrast']=compare(rr,{k:decode(z) for k,z in logits.items()})
            (d/(panel+'.json')).write_text(json.dumps(result,indent=2))
            print(json.dumps({'recipe':obj,'panel':panel,'legacyExact':result['legacy']['counts']['exact'],'coherentExact':result['coherent']['counts']['exact'],'coherentF1':result['coherent']['focus_micro_f1'],'falseAsk':result['coherent']['counts']['false_ask'],'askCorrect':result['coherent']['counts']['ask_correct'],'multi':result['coherent']['slices']['multi'],'allFour':result.get('coherentContrast',{}).get('all_four_exact'),'cpuTrainingSeconds':elapsed,'parameters':rec['parameters'],'updates':steps,'headSHA256':rec['headSHA256']}),flush=True)
if __name__=='__main__':main()
