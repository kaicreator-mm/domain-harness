import pathlib,sys,json,hashlib
P=pathlib.Path
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 out=P(sys.argv[1]);a,b=[json.loads((out/(k+'.json')).read_bytes()) for k in ('runtime','merged')]
 assert a['arm']=='runtime' and b['arm']=='merged' and a['parentSHA256']==b['parentSHA256']
 r={}
 for d in ('inventory','repair'):
    x,y=a['results'][d],b['results'][d];assert x['panelSHA256']==y['panelSHA256'] and x['headSHA256']==y['headSHA256']
    u,v=[{m['id']:m for m in s['metrics']['detail']} for s in (x,y)]
    assert u.keys()==v.keys() and all(u[k]['target']==v[k]['target'] for k in u)
    dif=[abs(c-e) for k in u for c,e in zip(x['raw'][k],y['raw'][k])]
    r[d]={'rows':len(u),'runtimeExact':x['metrics']['counts']['exact'],'mergedExact':y['metrics']['counts']['exact'],'identicalPredictions':sum(u[k]['prediction']==v[k]['prediction'] for k in u),'gained':sum(not u[k]['exact'] and v[k]['exact'] for k in u),'lost':sum(u[k]['exact'] and not v[k]['exact'] for k in u),'meanAbsLogitDelta':sum(dif)/len(dif),'maxAbsLogitDelta':max(dif),'runtimeSeconds':x['forwardSeconds'],'mergedSeconds':y['forwardSeconds'],'forwardSpeedup':x['forwardSeconds']/y['forwardSeconds']}
 (out/'summary.json').write_text(json.dumps({'scope':'EXPOSED_DEV_SINGLE_RUN_NATIVE_TIMING','results':r,'runtimeSHA256':sha(out/'runtime.json'),'mergedSHA256':sha(out/'merged.json')},indent=2));print(json.dumps(r))
if __name__=='__main__':main()
