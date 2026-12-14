"""Descriptive inventory-only routing replay over existing author development
outputs. No threshold selection, no new inference, no product authority."""
import json,pathlib,sys,math,hashlib
P=pathlib.Path;ROOT=P(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'postfit'))
from metrics import decode_factor,normalize
THRESHOLDS=(0.,1.,2.,4.,8.,16.,32.)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(ok,why):
    if not ok:raise ValueError(why)
def route_margin(logits):
    # Require the ask bit and every focus bit to be separated from zero.
    # An empty set with negative ask logit is a structural conflict, not confidence.
    p=decode_factor(logits)
    if p is None or (logits[0]<0 and not any(x>=0 for x in logits[1:])):return None
    return min(abs(v) for v in logits)
def replay(factor,joint):
    need(factor['panelSHA256']==joint['panelSHA256'],'PANEL')
    f={d['id']:d for d in factor['metrics']['detail']}
    j={d['id']:d for d in joint['metrics']['detail']}
    need(len(f)==len(j)==64 and f.keys()==j.keys() and set(factor['raw'])==set(f),'EXACT_ROWS')
    for k in f:
        need(f[k]['target']==j[k]['target'],'LABEL')
        need(decode_factor(factor['raw'][k])==f[k]['prediction'],'DECODE_PARITY')
    margins={k:route_margin(factor['raw'][k]) for k in f}
    tables=[]
    for threshold in THRESHOLDS:
        selected={k for k,v in margins.items() if v is not None and v>=threshold}
        pred={k:(f[k] if k in selected else j[k]) for k in f}
        n=len(selected);nf=sum(f[k]['exact'] for k in selected)
        # Only a panel-average modeled cost; real dispatch/batching not measured.
        modeled=factor['inferenceSeconds']+(64-n)/64*joint['inferenceSeconds']
        tables.append({'threshold':threshold,'fastRows':n,'fastCorrect':nf,'fastErrors':n-nf,'fallbackRows':64-n,'routedExact':sum(d['exact'] for d in pred.values()),'falseAsk':sum(d['valid'] and d['prediction']['ask'] and not d['target']['ask'] for d in pred.values()),'missedAsk':sum(d['target']['ask'] and not(d['valid'] and d['prediction']['ask']) for d in pred.values()),'modeledInferenceSeconds':modeled,'factorOnlySeconds':factor['inferenceSeconds'],'jointOnlySeconds':joint['inferenceSeconds']})
    return {'factorExact':factor['metrics']['counts']['exact'],'jointExact':joint['metrics']['counts']['exact'],'structuralConflict':sum(v is None for v in margins.values()),'thresholds':tables,'scope':'DESCRIPTIVE_EXPOSED_AUTHOR_REPLAY_NO_THRESHOLD_SELECTION'}
def paths(base,recipe,panel):
    if recipe=='parent':
        d=base/('r56-inventory-postfit64-01' if panel=='dev' else 'r56-inventory-contrast64-01')
        return [d/((a if panel=='dev' else 'parent-'+a)+'.json') for a in ('mlp-factor','joint-sft')]
    if recipe=='targeted':
        d=base/('r56-inventory-stability01' if panel=='dev' else 'r56-inventory-contrast64-01')
        return [d/((a+'-eval' if panel=='dev' else 'successor-'+a)+'.json') for a in ('mlp-factor','joint-sft')]
    d=base/'r56-inventory-continuation01'
    return [d/f'{recipe}-{a}-{panel}.json' for a in ('mlp-factor','joint-sft')]
def main():
    base=P.home()/'.cache/domain-harness/v01110'
    out=P(sys.argv[1]);results={}
    for recipe in ('parent','targeted','balanced'):
        for panel in ('dev','contrast'):
            f,j=paths(base,recipe,panel)
            result=replay(json.loads(f.read_bytes()),json.loads(j.read_bytes()))
            result.update(factorSHA256=sha(f),jointSHA256=sha(j))
            results[f'{recipe}/{panel}']=result
    with out.open('x') as f:json.dump(results,f,indent=2)
    for k,v in results.items():
        print(k,'factor/joint',v['factorExact'],v['jointExact'],'conflicts',v['structuralConflict'])
        print([(r['threshold'],r['fastRows'],r['fastErrors'],r['routedExact'],round(r['modeledInferenceSeconds'],2)) for r in v['thresholds']])
if __name__=='__main__':main()
