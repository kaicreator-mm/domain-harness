"""D1-05 pure feature and native comparison operators; fit is deferred."""
def avg(x):return sum(x)/len(x) if x else 0.0
def tabular(v,full=True):
 t,b,l,a=[v[k] for k in ('temperature','vibration','load','age')]
 return (t,b,l,a,t*l,a*b) if full else (t,b,l,a)
def temporal(v,full=True):
 h=v['history'];x=[r['signal'] for r in h];last=h[-1]
 return (last['signal'],last['load'],avg(x),avg([z>.65 for z in x[:-1]]),avg(x[-3:]),len(x)) if full else (last['signal'],last['load'])
def set_features(v,binding,full=True):
 c=next(x for x in v['candidates'] if x['id']==binding and x['eligible'])
 x=(c['quality'],c['load'],c['capacity']);p=[z['load'] for z in v['candidates'] if z['eligible'] and z['id']!=binding]
 return x+(avg(p),max(p,default=0.0)) if full else x
def graph_features(v,binding,full=True):
 by={x['id']:x for x in v['nodes']};c=by[binding];assert c['candidate'] and c['eligible']
 adj={i:set() for i in by}
 for a,b in v['edges']:adj[a].add(b);adj[b].add(a)
 first=adj[binding];second=set().union(*(adj[i] for i in first))-first-{binding}
 x=(c['signal'],avg([by[i]['signal'] for i in sorted(first)]))
 a=[by[i]['signal'] for i in sorted(second)]
 return x+(avg(a),max(a,default=0.0),len(a),int(not a)) if full else x
def legal(v,s):
 if s.endswith('risk'):
  return ['INSPECT'] if v['unsafe'] and v['inspectAvailable'] else ['ASK'] if v['unsafe'] else ['MONITOR']+(['INSPECT'] if v['inspectAvailable'] else [])+['ASK']
 if s=='set-ranking':return [x['id'] for x in v['candidates'] if x['eligible']]+['ASK']
 return [x['id'] for x in v['nodes'] if x['candidate'] and x['eligible']]+['ASK']
def choose(mask,scores,tol=1e-9):
 assert mask and len(set(mask))==len(mask) and set(mask)<=set(scores)
 best=min(scores[a] for a in mask)
 return sorted(a for a in mask if scores[a]-best<=tol)[0]
def risk_cost(p):return {'MONITOR':8*p,'INSPECT':2,'ASK':3}
def bin4(x):return min(3,max(0,int(4*x)))
def shrink(total,n,prior):return (total+5*prior)/(n+5)
