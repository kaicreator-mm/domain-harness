import pathlib,json,sys,hashlib
P=pathlib.Path
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 out=P(sys.argv[1]);a=json.loads((out/'1.json').read_bytes());res={}
 for batch in (4,8):
    b=json.loads((out/f'{batch}.json').read_bytes());assert a['arm']=='1' and b['arm']==str(batch) and a['parentSHA256']==b['parentSHA256']
    for d in ('inventory','repair'):
        x,y=a['results'][d],b['results'][d];assert x['panelSHA256']==y['panelSHA256'] and x['headSHA256']==y['headSHA256']
        u,v=[{r['id']:r for r in q['metrics']['detail']} for q in (x,y)];assert u.keys()==v.keys() and all(u[k]['target']==v[k]['target'] for k in u)
        z=[abs(c-e) for k in u for c,e in zip(x['raw'][k],y['raw'][k])]
        res[f'{d}/{batch}']={'rows':len(u),'serialExact':x['metrics']['counts']['exact'],'batchExact':y['metrics']['counts']['exact'],'identicalPredictions':sum(u[k]['prediction']==v[k]['prediction'] for k in u),'gained':sum(not u[k]['exact'] and v[k]['exact'] for k in u),'lost':sum(u[k]['exact'] and not v[k]['exact'] for k in u),'meanAbsLogitDelta':sum(z)/len(z),'maxAbsLogitDelta':max(z),'serialSeconds':x['forwardSeconds'],'batchSeconds':y['forwardSeconds'],'speedup':x['forwardSeconds']/y['forwardSeconds'],'peakReservedMiB':b['peakReservedMiB']}
 (out/'summary.json').write_text(json.dumps({'scope':'SINGLE_RUN_NATIVE_BATCH_FORWARD_EXPOSED_DEV','results':res,'sourceSHA256':{str(k):sha(out/f'{k}.json') for k in (1,4,8)}},indent=2));print(json.dumps(res))
if __name__=='__main__':main()
