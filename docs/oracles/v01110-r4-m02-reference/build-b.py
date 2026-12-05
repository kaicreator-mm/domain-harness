#!/usr/bin/env python3
"""Independent finite-state Workshop reference. No imported implementation heuristics or ML.
Simulation law uses a frozen pre-task history (not future measurement labels).
"""
import json,random,itertools,hashlib,functools,pathlib,math
from fractions import Fraction
ROOT=pathlib.Path(__file__).parent
SPLITS=['train','calibration','validation','independent-test']
def dump(p,v):
 p=ROOT/p;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
MACH=['inspection','repair','qc'];IDS=[o+'-'+m for o in ['a','b'] for m in MACH]
@functools.lru_cache(None)
def schedule(ds,h,closed):
 # Enumerate every possible order of the two operations on each machine.
 # For each acyclic ordering, earliest feasible starts minimize completion;
 # shift across closed slots, never split operations.
 best=None;beststarts=None;cl=dict(closed)
 for order in itertools.product((0,1),repeat=3):
  pred={i:([i-1] if i%3 else []) for i in range(6)}
  for i,rev in enumerate(order):
   a,b=(i+3,i) if rev else (i,i+3);pred[b].append(a)
  pending=set(range(6));starts={}
  while pending:
   ready=[i for i in sorted(pending) if all(q in starts for q in pred[i])]
   if not ready:break
   i=ready[0];st=max([starts[q]+ds[q] for q in pred[i]]+[0])
   while st+ds[i]<=h and any(st<=k<st+ds[i] for k in cl.get(MACH[i%3],())):st+=1
   if st+ds[i]>h:break
   starts[i]=st;pending.remove(i)
  if not pending:
   end=max(starts[i]+ds[i] for i in starts)
   if best is None or end<best:best=end;beststarts=[starts[i] for i in range(6)]
 return best,beststarts
def skey(ds,p):return (tuple(ds),p['horizon'],tuple((k,tuple(v)) for k,v in sorted(p['closed'].items())))
panels={}
def solve(ds,p):
 k=skey(ds,p);m,starts=schedule(*k);sid=digest([list(ds),p['horizon'],p['closed']])
 panels[sid]={'id':sid,'tasks':[{'id':id,'machine':MACH[i%3],'duration':ds[i],'after':[IDS[i-1]] if i%3 else []} for i,id in enumerate(IDS)],'horizon':p['horizon'],'closed':p['closed'],'makespan':m,'starts':dict(zip(IDS,starts)) if starts else None}
 return m,sid
def estim(s,t):
 d=[h['duration'] for h in s['history'] if h['workload']==t['workload']]
 return (math.floor(sum(d)/len(d)+.5),max(d)-min(d)) if d else None
def eligible(s):
 missing=[t for t in s['tasks'] if t['duration'] is None]
 if not s['confirmedHypothetical']:return ['stop-ask']
 if not missing:return ['solve-forecast']
 out=['stop-ask'];spent=sum(estim(s,t)[1] for t in s['tasks'] if t['provenance']=='HISTORICAL_ESTIMATE')
 if s['remainingEvidence']:
  for t in missing:
   if t['readAvailable'] and t['id'] not in s['failedReads']:out.append('read-duration:'+t['id'])
   e=estim(s,t)
   if s['allowEstimates'] and e and spent+e[1]<=s['tolerance']:out.append('estimate-duration:'+t['id'])
 return sorted(out)
def advance(s,action,result):
 import copy
 v=copy.deepcopy(s);v['remainingEvidence']-=1
 k,id=action.split(':');t=next(t for t in v['tasks'] if t['id']==id)
 if k=='estimate-duration':t['duration']=result;t['provenance']='HISTORICAL_ESTIMATE'
 elif result is None:v['failedReads'].append(id);v['failedReads'].sort()
 else:t['duration']=result;t['provenance']='SIMULATED_MEASURED'
 return v
def obs(w,id):return None if id in w['failed'] else w['durations'][IDS.index(id)]
def action_cost(s,a):return s['readCost'] if a.startswith('read-') else s['estimateCost'] if a.startswith('estimate-') else 0
def value(s,worlds,records):
 sid=digest(s);cs=eligible(s);native=len(cs)==1
 # Belief is conditioned only on already observed evidence. Same visible
 # state must not have contradictory labels for different hidden worlds.
 if sid in records:return records[sid]['bestValue']
 values={}
 for a in cs:
  if a=='stop-ask':v=(0,Fraction(0))
  elif a=='solve-forecast':
   m,sp=solve([t['duration'] for t in s['tasks']],s['policy'])
   v=(len(worlds),sum((Fraction(abs(m-w['actualMakespan'])) for w in worlds),Fraction(0))) if m is not None else (0,Fraction(0))
  else:
   k,id=a.split(':');t=next(t for t in s['tasks'] if t['id']==id);groups={}
   for w in worlds:
    r=estim(s,t)[0] if k=='estimate-duration' else obs(w,id)
    groups.setdefault(r,[]).append(w)
   completions=0;loss=Fraction(action_cost(s,a)*len(worlds))
   for r,ws in groups.items():
    c,l=value(advance(s,a,r),ws,records);completions+=c;loss+=l
   v=(completions,loss)
  values[a]=v
 best=max(values.values(),key=lambda v:(v[0],-v[1]));allowed=[a for a,v in values.items() if v==best]
 records[sid]={'state':s,'eligible':cs,'decisionOrigin':'NATIVE' if native else 'POLICY','acceptableActions':allowed,'worldIds':[w['id'] for w in worlds],'values':{a:{'completeWorlds':v[0],'sumErrorAndAcquisition':float(v[1])} for a,v in values.items()},'bestValue':best}
 return best
def baseline(s,mode):
 cs=eligible(s)
 if len(cs)==1:return cs[0]
 reads=[a for a in cs if a.startswith('read-')];ests=[a for a in cs if a.startswith('estimate-')]
 if mode=='read-first':return (reads or ['stop-ask'])[0]
 preferred=[a for a in ests if s['estimateCost']+estim(s,next(t for t in s['tasks'] if t['id']==a.split(':')[1]))[1]<=s['readCost']]
 return (preferred or reads or ests or ['stop-ask'])[0]
def trajectory(s,w,choose):
 cost=0;calls=0;steps=[];start=s
 while True:
  a=choose(s);assert a in eligible(s);steps.append({'stateId':digest(s),'action':a})
  if a=='stop-ask':return {'status':'ASK','cost':cost,'evidenceCalls':calls,'solverCalls':0,'steps':steps,'error':None,'loss':None}
  if a=='solve-forecast':
   m,sp=solve([t['duration'] for t in s['tasks']],s['policy'])
   e=None if m is None else abs(m-w['actualMakespan'])
   return {'status':'REJECT' if m is None else 'COMPLETE','cost':cost,'evidenceCalls':calls,'solverCalls':1,'steps':steps,'error':e,'loss':None if e is None else cost+e,'forecastMakespan':m,'scheduleRef':sp,'forecastMeetsDue':m is not None and m<=start['dueSlot'],'actualMeetsDue':w['actualMakespan']<=start['dueSlot'],'provenance':{t['id']:t['provenance'] for t in s['tasks']}}
  cost+=action_cost(s,a);calls+=1;assert calls<=2
  k,id=a.split(':');t=next(t for t in s['tasks'] if t['id']==id);r=estim(s,t)[0] if k=='estimate-duration' else obs(w,id)
  steps[-1]['observedAfterAction']=r;s=advance(s,a,r)
def aggregate(rows):
 n=len(rows);complete=[r for r in rows if r['status']=='COMPLETE']
 return {'worlds':n,'complete':len(complete),'ask':sum(r['status']=='ASK' for r in rows),'reject':sum(r['status']=='REJECT' for r in rows),'costAll':sum(r['cost'] for r in rows),'meanAbsoluteError':sum(r['error'] for r in complete)/len(complete) if complete else None,'meanLossCompleted':sum(r['loss'] for r in complete)/len(complete) if complete else None,'errorWithinTolerance':sum(r['error']<=r['tolerance'] for r in complete),'dueCorrect':sum(r['forecastMeetsDue']==r['actualMeetsDue'] for r in complete)}
def build():
 rng=random.Random(628119);workloads=list(range(1,101));rng.shuffle(workloads)
 # Prior history is independently authored before simulated task outcomes.
 # Workload pools are disjoint across partitions; the shared external table
 # is fixed before generation, not trained on validation/test outcomes.
 hist={w:([2,2,3] if i%3==0 else [1,2,3] if i%3==1 else [2,3,3]) for i,w in enumerate(workloads)}
 dump('B/prior-history.json',[{'workload':w,'duration':d,'source':'simulated-pre-task-history-v1','record':f'H{w}-{i}'} for w,ds in hist.items() for i,d in enumerate(ds)])
 pools={s:workloads[i*25:(i+1)*25] for i,s in enumerate(SPLITS)}
 counts={'train':4,'calibration':1,'validation':1,'independent-test':2}
 used=set();summary={}
 for split in SPLITS:
  inputs=[];refs=[];states={};metrics={k:[] for k in ['reference','read-first','empirical']};pairs=set()
  for archetype in range(8):
   for repeat in range(counts[split]):
    while True:
     a,b=rng.sample(pools[split],2)
     if (a,b) not in pairs:pairs.add((a,b));break
    fid=f'B-{split}-{archetype+1}-{repeat+1}'
    missing=[] if archetype==0 else [1,4] if archetype in (5,6) else [1 if (repeat+archetype)%2 else 4]
    ds=[rng.choice([1,2]),2,rng.choice([1,2]),rng.choice([1,2]),2,rng.choice([1,2])]
    # All latent actual schedules feasible; closure may alter optimal makespan.
    p={'revision':'sim-policy-'+fid,'horizon':12,'closed':{'repair':[rng.choice([0,1,2,3])] } if (archetype+repeat)%3==0 else {}}
    support=[list(dict.fromkeys(hist[a if i==1 else b])) for i in missing]
    latent=[]
    for vals in itertools.product(*support):
     truth=ds.copy()
     for i,v in zip(missing,vals):truth[i]=v
     m,sp=solve(truth,p)
     if m is None:break
     latent.append((truth,m,sp))
    else:
     pass
    if len(latent)!=math.prod(map(len,support)):
     p['closed']={};latent=[]
     for vals in itertools.product(*support):
      truth=ds.copy()
      for i,v in zip(missing,vals):truth[i]=v
      m,sp=solve(truth,p);assert m is not None
      latent.append((truth,m,sp))
    tolerance=[0,2,0,2,0,3,2,0][archetype];readCost=[0,3,1,3,2,2,3,1][archetype]+(repeat%2)
    estimateCost=0 if repeat%2==0 else 1
    tasks=[]
    for i,id in enumerate(IDS):
     readAvailable=i not in missing or not(archetype in (3,4) or archetype==6 and i==4)
     tasks.append({'id':id,'order':id[0],'stage':MACH[i%3],'machine':MACH[i%3],'duration':None if i in missing else ds[i],'after':[IDS[i-1]] if i%3 else [],'workload':a if i<3 else b,'readAvailable':readAvailable,'provenance':'MISSING' if i in missing else 'SIMULATED_KNOWN'})
    s={'confirmedHypothetical':True,'allowEstimates':archetype not in (2,4,7),'remainingEvidence':2,'tolerance':tolerance,'readCost':readCost,'estimateCost':estimateCost,'policy':p,'dueSlot':rng.choice([6,7,8,9,10]),'tasks':tasks,'history':[{'workload':w,'duration':d} for w in [a,b] for d in hist[w]],'failedReads':[],'solved':False}
    sem=digest({**s,'policy':{k:v for k,v in p.items() if k!='revision'}});assert sem not in used;used.add(sem)
    worlds=[]
    for truth,m,sp in latent:
     # For missing-duration read reliability control, success and failure
     # worlds have equal declared probability. Failure known only after read.
     variants=[[],[IDS[missing[0]]]] if archetype==7 else [[]]
     for failed in variants:worlds.append({'id':fid+'-w'+str(len(worlds)+1),'durations':truth,'failed':failed,'actualMakespan':m,'actualScheduleRef':sp})
    records={};best=value(s,worlds,records)
    inputs.append({'id':fid,'family':fid,'sourceGroup':'sim-family:'+fid,'split':split,'scopeId':'workshop.forecast-evidence-policy/v1','sourceKind':'INDEPENDENT_SYNTHETIC_SIMULATOR','input':s,'law':'uniform unique historical duration support; read-failure cohort success/failure equiprobable; no hidden truth in input'})
    rowrefs=[]
    for sid,r in records.items():
     assert sid not in states;states[sid]={'family':fid,'stateId':sid,'input':r['state'],'eligible':r['eligible'],'decisionOrigin':r['decisionOrigin']}
     rowrefs.append({'stateId':sid,'acceptableActions':r['acceptableActions'],'worldIds':r['worldIds'],'actionValues':r['values'],'decisionOrigin':r['decisionOrigin']})
    # Compute the expected oracle and native controls on every latent scenario.
    results=[]
    for w in worlds:
     t={k:trajectory(s,w,(lambda st:records[digest(st)]['acceptableActions'][0]) if k=='reference' else (lambda st,k=k:baseline(st,k))) for k in metrics}
     for k,r in t.items():metrics[k].append({**r,'tolerance':s['tolerance']})
     results.append({'worldId':w['id'],'trajectories':t})
    refs.append({'id':fid,'inputDigest':digest(s),'worlds':worlds,'referenceStates':rowrefs,'controls':results,'bestInitial':{'completeWorlds':best[0],'sumErrorAndAcquisition':float(best[1])}})
  dump('B/'+split+'/inputs.json',inputs);dump('B/'+split+'/states.json',list(states.values()));dump('B/'+split+'/references.json',refs)
  summary[split]={'families':len(inputs),'states':len(states),'policyStates':sum(r['decisionOrigin']=='POLICY' for r in states.values()),'worlds':sum(len(r['worlds']) for r in refs),'controls':{k:aggregate(v) for k,v in metrics.items()}}
 dump('B/schedule-panel.json',list(panels.values()));dump('B/summary.json',summary)
 print(json.dumps({'B':summary,'schedulePanel':len(panels)},ensure_ascii=False))
if __name__=='__main__':build()
