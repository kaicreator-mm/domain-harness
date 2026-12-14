"""Paired change metrics: require valid predictions, exact target deltas.
No oracle routing or threshold selection."""
import pathlib,sys
from collections import defaultdict
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent.parent/'postfit'))
from metrics import normalize,score
def delta(a,b):
    return (b['ask']-a['ask'],frozenset(b['focus'])-frozenset(a['focus']),frozenset(a['focus'])-frozenset(b['focus']))
def compare(rows,pred):
    base=score(rows,pred);groups=defaultdict(dict);slices={}
    for r in rows:
        groups[r['contrast']][(r['variant'],r['lang'])]=r
    details=[]
    for cid,g in groups.items():
        assert set(g)=={('a','en'),('a','zh'),('b','en'),('b','zh')}
        row=g['a','en'];c={'contrast':cid,'slice':row['slice'],'languages':{}}
        for l in ('en','zh'):
            a,b=g['a',l],g['b',l];x,y=normalize(pred[a['id']]),normalize(pred[b['id']])
            good=x is not None and y is not None
            changed=good and x!=y
            both=good and x==normalize(a['target']) and y==normalize(b['target'])
            d=good and delta(x,y)==delta(normalize(a['target']),normalize(b['target']))
            c['languages'][l]={'both_exact':both,'correct_delta':d,'changed':changed,'valid_pair':good}
        c['all_four_exact']=all(x['both_exact'] for x in c['languages'].values())
        c['both_languages_correct_delta']=all(x['correct_delta'] for x in c['languages'].values())
        details.append(c)
        s=slices.setdefault(c['slice'],{'contrasts':0,'all_four_exact':0,'both_languages_correct_delta':0})
        s['contrasts']+=1;s['all_four_exact']+=c['all_four_exact'];s['both_languages_correct_delta']+=c['both_languages_correct_delta']
    return {'row_metrics':base,'contrast_count':len(groups),'all_four_exact':sum(c['all_four_exact'] for c in details),'both_languages_correct_delta':sum(c['both_languages_correct_delta'] for c in details),'language_pairs':2*len(groups),'exact_language_pairs':sum(v['both_exact'] for c in details for v in c['languages'].values()),'correct_delta_pairs':sum(v['correct_delta'] for c in details for v in c['languages'].values()),'slices':slices,'contrasts':details}
