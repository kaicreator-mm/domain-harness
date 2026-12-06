import copy,json
from pathlib import Path
import numpy as np
from update_technical import project_events,digest
p=json.loads(Path("prior.json").read_bytes());w=np.array(p["params"]["coef"]+[p["params"]["bias"]]);e=json.loads(Path("events.json").read_bytes())
project_events(e,w);observed=next(i for i,x in enumerate(e) if x["observed"]);unobserved=next(i for i,x in enumerate(e) if not x["observed"])
def alter_native(z):
    z["nativeResult"]["loss"]=7;z["nativeResultDigest"]=digest(z["nativeResult"])
mutations=[lambda x:x[observed].update(label=1-x[observed]["label"]),lambda x:x[unobserved].update(observed=True,label=1),lambda x:x[0].update(authority="FORMAL_SOURCE"),lambda x:x[1].update(runId=x[0]["runId"]),lambda x:x[1].update(episodeId=x[0]["episodeId"]),lambda x:x[0]["visible"].update(hidden=1),lambda x:x[0].update(action="OTHER"),lambda x:alter_native(x[observed]),lambda x:x[0].update(nativeResultDigest="0"*64),lambda x:x[0].update(dataVersion="wrong")]
n=0
for f in mutations:
    z=copy.deepcopy(e);f(z)
    try:project_events(z,w)
    except ValueError:n+=1
    else:raise AssertionError("invalid event accepted")
assert n==10
print(json.dumps({"feedbackNegativeTests":n}))
