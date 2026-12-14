import json,pathlib,sys,hashlib
p=pathlib.Path(sys.argv[1])
arms=['base','attention-sft','mlp-sft','joint-sft','mlp-factor','mlp-factor-ask','deep-mlp-sft']
summary={}
for arm in arms:
    f=p/(arm+'.json')
    if not f.is_file():summary[arm]={'status':'MISSING_OR_FAILED'};continue
    r=json.loads(f.read_bytes());m=r['metrics']
    assert r['arm']==arm and m['counts']['rows']==64 and m['groups']==32
    summary[arm]={'status':'ACTUAL_AUTHOR_DIAGNOSTIC','checkpointClass':r['checkpointClass'],'checkpointUpdates':r['checkpointUpdates'],'exact':m['counts']['exact'],'valid':m['counts']['valid'],'askCorrect':m['counts']['ask_correct'],'askTrue':m['counts']['ask_true'],'falseAsk':m['counts']['false_ask'],'askFalse':m['counts']['ask_false'],'focusF1':m['focus_micro_f1'],'pairExact':m['pair_exact'],'pairConsistent':m['pair_consistent'],'overSelection':m['counts']['over_selection'],'underSelection':m['counts']['under_selection'],'slices':m['slices'],'inferenceSeconds':r['inferenceSeconds'],'resultSHA256':hashlib.sha256(f.read_bytes()).hexdigest()}
with (p/'summary.json').open('x') as f:json.dump(summary,f,indent=2)
print(json.dumps(summary),flush=True)
