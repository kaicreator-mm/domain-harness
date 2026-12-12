"""Exact matched, descriptive development comparison. No training selection."""
import json,pathlib,sys,hashlib,collections
P=pathlib.Path
def load(p):
    x=json.loads(p.read_bytes())
    m=x['metrics'];d=m['detail']
    assert m['counts']['rows']==64 and len(d)==64 and len({r['id'] for r in d})==64
    return x
def paired(parent,child):
    assert parent['panelSHA256']==child['panelSHA256'] and parent['arm']==child['arm']
    a={x['id']:x for x in parent['metrics']['detail']};b={x['id']:x for x in child['metrics']['detail']}
    assert a.keys()==b.keys() and all(a[k]['target']==b[k]['target'] for k in a)
    g=sum(not a[k]['exact'] and b[k]['exact'] for k in a)
    l=sum(a[k]['exact'] and not b[k]['exact'] for k in a)
    return {'gained':g,'lost':l,'net':g-l,'parentExact':parent['metrics']['counts']['exact'],'candidateExact':child['metrics']['counts']['exact'],'candidateF1':child['metrics']['focus_micro_f1'],'candidateFalseAsk':child['metrics']['counts']['false_ask'],'candidateSlices':child['metrics']['slices'],'candidateInferenceSeconds':child['inferenceSeconds'],'candidateAllFour':child.get('contrastMetrics',{}).get('all_four_exact')}
def main():
    q=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    output={}
    for panel in ('dev','contrast'):
        for arm in ('joint-sft','mlp-factor'):
            parent=base/('r56-inventory-postfit64-01' if panel=='dev' else 'r56-inventory-contrast64-01')/((arm if panel=='dev' else 'parent-'+arm)+'.json')
            a=load(parent)
            for recipe in ('balanced','low-lr'):
                f=q/f'{recipe}-{arm}-{panel}.json'
                key=f'{recipe}/{arm}/{panel}'
                output[key]=paired(a,load(f)) if f.is_file() else {'status':'MISSING_OR_FAILED'}
    with (q/'comparison.json').open('x') as f:json.dump(output,f,indent=2)
    print(json.dumps(output),flush=True)
if __name__=='__main__':main()
