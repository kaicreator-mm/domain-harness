import json,pathlib
from contrast_metrics import compare
p=pathlib.Path(__file__).with_name('panel.json')
r=json.loads(p.read_text())['rows']
perfect={x['id']:x['target'] for x in r}
s=compare(r,perfect)
assert s['all_four_exact']==16 and s['correct_delta_pairs']==32 and s['row_metrics']['counts']['exact']==64
s=compare(r,{x['id']:{'ask':True,'focus':[]} for x in r})
assert s['all_four_exact']==s['correct_delta_pairs']==0
s=compare(r,{x['id']:None for x in r})
assert s['all_four_exact']==s['correct_delta_pairs']==0
# A model that repeats the first prediction for both variants cannot pass the change test.
p={x['id']:next(y['target'] for y in r if y['contrast']==x['contrast'] and y['lang']==x['lang'] and y['variant']=='a') for x in r}
s=compare(r,p)
assert s['row_metrics']['counts']['exact']==32 and s['all_four_exact']==s['correct_delta_pairs']==0
# A single language failure invalidates the four-row family.
p=dict(perfect);p[r[0]['id']]=None
s=compare(r,p)
assert s['all_four_exact']==15 and s['correct_delta_pairs']==31
print('CONTRAST_METRICS_5_CASES_PASS')
