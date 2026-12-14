"""CPU-only matched semantic and parameter-drift analysis of completed receipts.
No inference, fitting, threshold selection, or independent qualification."""
import pathlib,sys,json,hashlib,math,collections
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'coherent-head'))
from structured import decode
sys.path.insert(0,str(root.parent/'postfit'))
from metrics import score,decode_factor
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(ok,msg):
    if not ok:raise ValueError(msg)
def metrics(x,rows):
    ds=x['metrics']['detail'];d={z['id']:z for z in ds}
    check(len(ds)==len(d)==64 and set(d)=={z['id'] for z in rows},'ROWS')
    check(all(d[z['id']]['target']==z['target'] for z in rows),'TARGET')
    # Distinguish valid subset omissions, extra fields, substitutions,
    # explicit/implicit abstention and malformed outputs.
    counts=collections.Counter();by=collections.defaultdict(collections.Counter)
    for z in ds:
        t=z['target'];p=z['prediction'];a=set(t['focus'])
        if p is None:k='invalid'
        elif p==t:k='exact'
        elif t['ask']:k='missed_ask'
        elif p['ask']:k='false_ask'
        else:
            b=set(p['focus'])
            k='subset_omission' if b<a else 'superset_extra' if a<b else 'substitution'
        counts[k]+=1;by[str(len(a))][k]+=1
    return dict(counts),{k:dict(v) for k,v in sorted(by.items())}
def delta(torch,old,new):
    check(set(old)==set(new),'TENSOR_KEYS')
    groups=collections.defaultdict(lambda:dict(params=0,baseSq=0.,deltaSq=0.,dot=0.,newSq=0.))
    for k,a in old.items():
        b=new[k];check(a.shape==b.shape and a.dtype==b.dtype,'LAYOUT')
        check(bool(torch.isfinite(a).all()) and bool(torch.isfinite(b).all()),'FINITE')
        a=a.double();b=b.double()
        g='head' if k.startswith('head.') else k.split('.')[-2]
        v=groups[g];v['params']+=a.numel();v['baseSq']+=float(a.square().sum());v['deltaSq']+=float((b-a).square().sum());v['newSq']+=float(b.square().sum());v['dot']+=float((a*b).sum())
    def finish(v):
        return {'parameters':v['params'],'deltaL2':math.sqrt(v['deltaSq']),'relativeDeltaL2':math.sqrt(v['deltaSq']/v['baseSq']) if v['baseSq'] else None,'cosine':v['dot']/math.sqrt(v['baseSq']*v['newSq']) if v['baseSq']*v['newSq'] else None}
    total={k:sum(v[k] for v in groups.values()) for k in ('params','baseSq','deltaSq','newSq','dot')}
    return {'all':finish(total),'groups':{k:finish(v) for k,v in groups.items()}}
def main():
    import torch
    from safetensors.torch import load_file
    torch.set_num_threads(2)
    base=P.home()/'.cache/domain-harness/v01110';out=P(sys.argv[1]);result={}
    campaign=base/'r56-inventory-unattended01'
    ledger=json.loads((campaign/'campaign.json').read_bytes())
    check(sha(campaign/'campaign.json')=='16246c3a5aa96353a7cb94b8f19bef6f8b4c4352fc79a862ad715fdbf53723cc','HISTORY')
    for arm in ('joint-sft','mlp-factor'):
        evt=next(x for x in ledger['stages'] if x['stage']==arm)
        olddir=campaign/arm;check(sha(olddir/'receipt.json')==evt['receiptSHA256'],'PARENT_RECEIPT')
        orec=json.loads((olddir/'receipt.json').read_bytes())
        f=olddir/'adapter.safetensors';check(sha(f)==orec['adapterSHA256'],'PARENT_ADAPTER')
        old=load_file(str(f),device='cpu')
        for name,folder in [('parent',olddir),('targeted',base/'r56-inventory-stability01'/arm),('balanced',base/'r56-inventory-balanced01'/arm),('low-lr',base/'r56-inventory-continuation01/r56-inventory-low-lr01'/arm)]:
            rp=folder/'receipt.json'
            if not rp.is_file():continue
            rec=json.loads(rp.read_bytes())
            if name!='parent' and rec['status']!='COMPLETE':continue
            f=folder/'adapter.safetensors';check(sha(f)==rec['adapterSHA256'],'ADAPTER_PIN')
            if name!='parent':check(rec['initialAdapterSHA256']==orec['adapterSHA256'],'PARENT_LINK')
            v={'adapterSHA256':sha(f),'receiptSHA256':sha(rp),'updates':rec['checkpointUpdates'],'drift':delta(torch,old,load_file(str(f),device='cpu')),'panels':{}}
            for panel in ('dev','contrast'):
                rows=json.loads((root.parent/('postfit/diagnostic.json' if panel=='dev' else 'contrast/panel.json')).read_bytes())['rows']
                if name=='parent':ep=base/('r56-inventory-postfit64-01' if panel=='dev' else 'r56-inventory-contrast64-01')/((arm if panel=='dev' else 'parent-'+arm)+'.json')
                elif name=='targeted':ep=base/('r56-inventory-stability01' if panel=='dev' else 'r56-inventory-contrast64-01')/((arm+'-eval' if panel=='dev' else 'successor-'+arm)+'.json')
                else:ep=base/'r56-inventory-continuation01'/f'{name}-{arm}-{panel}.json'
                if not ep.is_file():continue
                x=json.loads(ep.read_bytes());check(x['adapterSHA256']==v['adapterSHA256'],'EVAL_ADAPTER_LINK')
                c,k=metrics(x,rows)
                m={'counts':c,'byTargetCardinality':k,'resultSHA256':sha(ep)}
                if arm=='mlp-factor':
                    check(all(decode_factor(x['raw'][z['id']])==z['prediction'] for z in x['metrics']['detail']),'LEGACY_PARITY')
                    new=score(rows,{k:decode(z) for k,z in x['raw'].items()})
                    cc,kk=metrics({'metrics':new},rows);m['coherentCounts']=cc;m['coherentByTargetCardinality']=kk
                v['panels'][panel]=m
            result[f'{arm}/{name}']=v
            print(json.dumps({'arm':arm,'recipe':name,'relativeDelta':v['drift']['all']['relativeDeltaL2'],'groupRelativeDelta':{k:g['relativeDeltaL2'] for k,g in v['drift']['groups'].items()},'panels':v['panels']},ensure_ascii=False),flush=True)
    with out.open('x') as f:json.dump(result,f,indent=2)
if __name__=='__main__':main()
