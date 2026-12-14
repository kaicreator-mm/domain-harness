from replay import route_margin,replay
from metrics import decode_factor
assert route_margin([-3,4,-2,-3,-4,-5,-6])==2
assert route_margin([-3,-4,-2,-3,-4,-5,-6]) is None
assert route_margin([3,-4,-2,-3,-4,-5,-6])==2
assert route_margin([float('nan')]*7) is None
f={'panelSHA256':'a','raw':{},'metrics':{'detail':[],'counts':{'exact':32}},'inferenceSeconds':3}
j={'panelSHA256':'a','metrics':{'detail':[],'counts':{'exact':64}},'inferenceSeconds':36}
for i in range(64):
 k=str(i);z=[-3,4,-2,-3,-4,-5,-6] if i%2==0 else [-.5,4,-2,-3,-4,-5,-6]
 t={'ask':False,'focus':['availability' if i%2==0 else 'shortfall']}
 p=decode_factor(z);f['raw'][k]=z
 f['metrics']['detail'].append({'id':k,'target':t,'prediction':p,'valid':True,'exact':p==t})
 j['metrics']['detail'].append({'id':k,'target':t,'prediction':t,'valid':True,'exact':True})
r=replay(f,j)['thresholds']
assert r[0]['fastRows']==64 and r[0]['routedExact']==32
assert r[1]['fastRows']==32 and r[1]['routedExact']==64
assert r[-1]['fastRows']==0 and r[-1]['modeledInferenceSeconds']==39
print('ROUTE_REPLAY_FIXTURES_PASS')
