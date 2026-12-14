"""Retrospective stricter metrics on fixed author dev. No model calls or training."""
import json,pathlib,sys
from train import need,sha,save
F={'availability','partial_quantity','shortfall','reservation_authority','stock_evidence','policy_evidence'}
p=pathlib.Path(sys.argv[1]);dev=pathlib.Path(sys.argv[2])
need(sha(dev)=='4cc0b173854ccacae91f9586bba7439da0db73a5ceb28521d75822de66eebede','DEV_PIN')
rows=json.loads(dev.read_bytes())['rows'];ref={r['id']:json.loads(r['messages'][2]['content']) for r in rows}
need(len(ref)==8,'DEV_COUNT')
out={}
for arm,name in [('base','base.json'),('attention','adapted.json'),('mlp','mlp-dev.json'),('joint','joint-dev.json')]:
    if not (p/name).is_file():continue
    rec=json.loads((p/name).read_bytes());rs=rec['results'];need(len(rs)==8 and {r['id'] for r in rs}==set(ref),'DENOMINATOR')
    n=shape=ask=tp=fp=fn=ask_total=0
    for r in rs:
        t=ref[r['id']];ask_total+=int(t['ask']);pred=set()
        try:
            z=json.loads(r['output'])
            ok=isinstance(z,dict) and set(z)=={'ask','focus'} and type(z['ask']) is bool and isinstance(z['focus'],list) and all(isinstance(k,str) and k in F for k in z['focus']) and len(set(z['focus']))==len(z['focus']) and z['ask']==(not z['focus'])
            if ok:
                shape+=1;pred=set(z['focus']);n+=int(z['ask']==t['ask'] and pred==set(t['focus']));ask+=int(t['ask'] and z['ask'])
        except (ValueError,TypeError):pass
        tset=set(t['focus']);tp+=len(pred&tset);fp+=len(pred-tset);fn+=len(tset-pred)
    out[arm]={'exact':n,'strict_contract':shape,'ask_recall_count':ask,'ask_denominator':ask_total,'focus_micro_f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0,'denominator':8,'sourceSHA256':sha(p/name)}
    if arm!='base':
        fit=json.loads((p/arm/'receipt.json').read_bytes());out[arm].update(train_steps=fit['steps'],train_seconds=fit['stepSeconds'],peak_reserved_MiB=fit['peakReservedMiB'])
out['limits']='Same author-visible panel, comparative diagnostic only; no independent qualification, no tuning on dev labels, invalid output counts as zero predicted focus.'
out['total_training_seconds']=sum(x['train_seconds'] for x in out.values() if isinstance(x,dict) and 'train_seconds' in x)
save(p/'author-arms-comparison.json',out)
print(json.dumps(out,indent=2))
