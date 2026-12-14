import pathlib,sys,json,hashlib
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'postfit'))
sys.path.insert(0,str(root.parent/'contrast'))
from metrics import score,decode_factor
from contrast_metrics import compare
from structured import decode
def main():
    base=P.home()/'.cache/domain-harness/v01110';out=P(sys.argv[1]);results={}
    for recipe in ('parent','targeted','balanced'):
        for panel in ('dev','contrast'):
            if recipe=='parent':
                f=base/('r56-inventory-postfit64-01/mlp-factor.json' if panel=='dev' else 'r56-inventory-contrast64-01/parent-mlp-factor.json')
            elif recipe=='targeted':
                f=base/('r56-inventory-stability01/mlp-factor-eval.json' if panel=='dev' else 'r56-inventory-contrast64-01/successor-mlp-factor.json')
            else:f=base/'r56-inventory-continuation01'/f'balanced-mlp-factor-{panel}.json'
            p=root.parent/('postfit/diagnostic.json' if panel=='dev' else 'contrast/panel.json')
            x=json.loads(f.read_bytes());rows=json.loads(p.read_bytes())['rows']
            assert x['panelSHA256']==hashlib.sha256(p.read_bytes()).hexdigest()
            old={d['id']:d for d in x['metrics']['detail']}
            assert set(old)==set(x['raw'])=={r['id'] for r in rows}
            assert all(old[k]['prediction']==decode_factor(x['raw'][k]) for k in old)
            pred={k:decode(v) for k,v in x['raw'].items()}
            m=score(rows,pred);new={d['id']:d for d in m['detail']}
            c=lambda a:{k:a['counts'][k] for k in ('exact','valid','ask_correct','false_ask','missed_ask','over_selection','under_selection')}
            result={'original':c(x['metrics']),'coherent':c(m),'originalF1':x['metrics']['focus_micro_f1'],'coherentF1':m['focus_micro_f1'],'changed':sum(old[k]['prediction']!=pred[k] for k in old),'gained':sum(not old[k]['exact'] and new[k]['exact'] for k in old),'lost':sum(old[k]['exact'] and not new[k]['exact'] for k in old),'inputSHA256':hashlib.sha256(f.read_bytes()).hexdigest()}
            if panel=='contrast':result.update(originalAllFour=x['contrastMetrics']['all_four_exact'],coherentAllFour=compare(rows,pred)['all_four_exact'])
            results[f'{recipe}/{panel}']=result;print(recipe,panel,json.dumps(result),flush=True)
    with out.open('x') as f:json.dump(results,f,indent=2)
if __name__=='__main__':main()
