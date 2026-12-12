import json,pathlib,sys,hashlib
p=pathlib.Path(sys.argv[1]);out={}
for a in ('fresh','transfer'):
 f=p/(a+'.json')
 if not f.is_file():out[a]={'status':'MISSING_OR_FAILED'};continue
 x=json.loads(f.read_bytes());r=json.loads((p/a/'receipt.json').read_bytes());m=x['metrics']
 assert x['arm']==a and x['adapterSHA256']==r['adapterSHA256'] and m['counts']['rows']==64
 out[a]={'exact':m['counts']['exact'],'legacyExact':x['legacyMetrics']['counts']['exact'],'F1':m['focus_micro_f1'],'falseAsk':m['counts']['false_ask'],'askCorrect':m['counts']['ask_correct'],'slices':m['slices'],'pairExact':m['pair_exact'],'updates':r['updates'],'skipped':r['skipped'],'seconds':r['actualTrainingSeconds'],'adapterSHA256':r['adapterSHA256'],'resultSHA256':hashlib.sha256(f.read_bytes()).hexdigest()}
if all('exact' in x for x in out.values()):
 a=json.loads((p/'fresh.json').read_bytes());b=json.loads((p/'transfer.json').read_bytes())
 assert a['panelSHA256']==b['panelSHA256']
 x={r['id']:r for r in a['metrics']['detail']};y={r['id']:r for r in b['metrics']['detail']}
 assert x.keys()==y.keys() and all(x[k]['target']==y[k]['target'] for k in x)
 out['paired']={'transferGain':sum(not x[k]['exact'] and y[k]['exact'] for k in x),'transferLoss':sum(x[k]['exact'] and not y[k]['exact'] for k in x)}
with (p/'summary.json').open('x') as f:json.dump(out,f,indent=2)
print(json.dumps(out),flush=True)
