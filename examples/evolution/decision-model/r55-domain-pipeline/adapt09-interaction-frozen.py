"""Freeze previous kernel recipe, then predict without reference access."""
import pathlib,json,hashlib,collections,unicodedata,re,sys
import numpy as np
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
def sha(n):return hashlib.sha256((h/n).read_bytes()).hexdigest()
classes=['RELATED','UNRELATED','UNKNOWN']
def norm(a):return a/np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-12)
def counts(s):
 s=unicodedata.normalize('NFKC',s).casefold()
 return collections.Counter(s)
def role_features(x):
 # Literal identifier occurrences only, derived from visible request IDs. Not an entity resolver.
 text=unicodedata.normalize('NFKC',x['span']['text'])
 ids=[r['id'] for r in x['task']['requests']];target=x['claim']['id']
 assert len(ids)==len(set(ids))==2 and target in ids
 c={k:len(re.findall(r'(?<![A-Za-z0-9_])'+re.escape(k)+r'(?![A-Za-z0-9_])',text)) for k in ids}
 a=c[target];b=sum(v for k,v in c.items() if k!=target)
 return [float(a>0),float(b>0),float(a==0 and b==0),float(a>0 and b>0),a/(1+a+b),b/(1+a+b)]
arms=['additive','crossKernel','literalRole','crossAndRole']
def features(xs,vocab=None):
 s=[counts(x['span']['text']) for x in xs];c=[counts(json.dumps(x['claim'],ensure_ascii=False,sort_keys=True)) for x in xs]
 if vocab is None:vocab=[sorted(set().union(*(a.keys() for a in v))) for v in (s,c)]
 def vec(a,v):return norm(np.array([[r.get(k,0) for k in v] for r in a],dtype=float))
 return [vec(s,vocab[0]),vec(c,vocab[1]),norm(np.array([role_features(x) for x in xs],dtype=float))],vocab
def kernels(a,b):
 s,c,r=[x@y.T for x,y in zip(a,b)]
 return [(s+c)/2,(s+c+s*c)/3,r,(s+c+s*c+r)/4]
def fit(out):
 p=read('adapt09-tristate-protocol.json');assert sha('adapt09-tristate-visible.json')==p['pins']['adapt09-tristate-visible.json'] and sha('adapt09-tristate-reference.json')==p['referenceSHA256']
 src=read('adapt09-tristate-visible.json')['rows'];ref=read('adapt09-tristate-reference.json')['rows'];by={r['coordinate']:json.loads(r['request']['messages'][1]['content']) for r in src if r['view']=='direct'}
 assert len(by)==len(ref)==108
 y=np.array([classes.index(r['relevance']) for r in ref]);assert np.bincount(y).tolist()==[36]*3
 a,v=features([by[r['id']] for r in ref]);w=len(y)/(3*np.bincount(y)[y])
 alpha={n:np.linalg.solve(k+np.diag(.1/w),np.eye(3)[y]).tolist() for n,k in zip(arms,kernels(a,a))}
 o={'schema':'dh-r55-frozen-interaction/v1','classes':classes,'recipe':'exact fixed prior kernels lambda .1 balanced classes','vocab':v,'trainFeatures':[x.tolist() for x in a],'alpha':alpha,'trainingRows':108,'visibleSHA256':sha('adapt09-tristate-visible.json'),'referenceSHA256':sha('adapt09-tristate-reference.json'),'qualification':'NOT_QUALIFIED'}
 assert not out.exists();out.write_text(json.dumps(o,separators=(',',':'))+'\n');print('WEIGHTS',hashlib.sha256(out.read_bytes()).hexdigest())
def predict(weight,visible,out):
 w=json.loads(weight.read_bytes());assert w['classes']==classes and w['trainingRows']==108
 rows=json.loads(visible.read_bytes())['rows'];xs=[json.loads(r['request']['messages'][1]['content']) for r in rows]
 a,_=features(xs,w['vocab']);b=[np.array(x) for x in w['trainFeatures']]
 scores={n:k@np.array(w['alpha'][n]) for n,k in zip(arms,kernels(a,b))}
 assert all(np.isfinite(v).all() for v in scores.values())
 o={'weightSHA256':hashlib.sha256(weight.read_bytes()).hexdigest(),'visibleSHA256':hashlib.sha256(visible.read_bytes()).hexdigest(),'rows':[{'id':r['id'],'predictions':{n:classes[v[i].argmax()] for n,v in scores.items()}} for i,r in enumerate(rows)]}
 assert not out.exists();out.write_text(json.dumps(o,indent=2)+'\n')
if sys.argv[1]=='fit':fit(pathlib.Path(sys.argv[2]))
elif sys.argv[1]=='predict':predict(*map(pathlib.Path,sys.argv[2:]))
else:raise ValueError('MODE')
