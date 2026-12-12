import pathlib,json,sys,hashlib
P=pathlib.Path
q=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
summary={}
for panel in ('dev','contrast'):
    p=base/('r56-inventory-postfit64-01/mlp-factor.json' if panel=='dev' else 'r56-inventory-contrast64-01/parent-mlp-factor.json')
    parent=json.loads(p.read_bytes())
    a={d['id']:d for d in parent['metrics']['detail']}
    for arm in ('head-supervised','head-retained'):
        f=q/f'{arm}-{panel}.json'
        if not f.is_file():summary[f'{arm}/{panel}']={'status':'MISSING_OR_FAILED'};continue
        r=json.loads(f.read_bytes());b={d['id']:d for d in r['metrics']['detail']}
        assert r['panelSHA256']==parent['panelSHA256'] and len(a)==len(b)==64 and a.keys()==b.keys() and all(a[k]['target']==b[k]['target'] for k in a)
        summary[f'{arm}/{panel}']={'parentExact':parent['metrics']['counts']['exact'],'exact':r['metrics']['counts']['exact'],'gained':sum(not a[k]['exact'] and b[k]['exact'] for k in a),'lost':sum(a[k]['exact'] and not b[k]['exact'] for k in a),'focusF1':r['metrics']['focus_micro_f1'],'falseAsk':r['metrics']['counts']['false_ask'],'allFour':r.get('contrastMetrics',{}).get('all_four_exact'),'inferenceSeconds':r['inferenceSeconds'],'resultSHA256':hashlib.sha256(f.read_bytes()).hexdigest()}
with (q/'summary.json').open('x') as f:json.dump(summary,f,indent=2)
print(json.dumps(summary),flush=True)
