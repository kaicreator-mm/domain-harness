"""Use original frozen weights without re-fitting; compare raw and canonicalized views."""
import pathlib,json,hashlib,sys
import numpy as np
h=pathlib.Path(__file__).resolve().parent
from importlib.util import spec_from_file_location,module_from_spec
s=spec_from_file_location('binding',h/'adapt09-context-binding.py');m=module_from_spec(s);s.loader.exec_module(m)
# Load exactly the previous numerical recipe, excluding its command-line entry.
src=(h/'adapt09-interaction-frozen.py').read_text();assert src.count("if sys.argv[1]=='fit':")==1
exec(compile(src.split("if sys.argv[1]=='fit':")[0],str(h/'adapt09-interaction-frozen.py'),'exec'),globals())
weight,visible,out=map(pathlib.Path,sys.argv[1:]);w=json.loads(weight.read_bytes())
assert hashlib.sha256(weight.read_bytes()).hexdigest()=='7b0dee3ff49e05bd508db7f99269d823a801a6c451215ce00f99fdea4de1740a'
rows=json.loads(visible.read_bytes())['rows'];xs=[json.loads(r['request']['messages'][1]['content']) for r in rows]
canon=[m.canonicalize(x) for x in xs]
def score(xs):
 a,_=features(xs,w['vocab']);b=[np.array(x) for x in w['trainFeatures']]
 scores={n:k@np.array(w['alpha'][n]) for n,k in zip(arms,kernels(a,b))}
 assert all(np.isfinite(v).all() for v in scores.values())
 return [{n:classes[v[i].argmax()] for n,v in scores.items()} for i in range(len(xs))]
raw=score(xs);normalized=score([x if x is not None else a for a,(x,_) in zip(xs,canon)])
o={'weightSHA256':hashlib.sha256(weight.read_bytes()).hexdigest(),'visibleSHA256':hashlib.sha256(visible.read_bytes()).hexdigest(),'rows':[{'id':r['id'],'status':reason,'normalizedSpan':x['span']['text'] if x is not None else None,'raw':a,'normalized':b if x is not None else None} for r,(x,reason),a,b in zip(rows,canon,raw,normalized)]}
assert not out.exists();out.write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
