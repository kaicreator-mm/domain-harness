import hashlib,json
from pathlib import Path
p=Path('r5-dm1-br04b-mediated.mjs')
s=p.read_text();seal=json.loads(Path('P06-evaluation-seal.json').read_text());target=seal['sourceFiles'][p.name]['sha256']
# Try only the documented original timing-only replacement, no model or behavior changes.
assert s.count('Date.now()')==2 and s.count('shared process; Date.now millisecond resolution; not a comparative per-model resource measurement')==1
s=s.replace('Date.now()','performance.now()')
# The archived runtime used a changed limitation string; recover from public summary.
summary=json.loads(Path('P06-evaluation-summary.json').read_text())
r=next(x for x in summary['routes'] if x['kind']=='evidence-choice')
s=s.replace('shared process; Date.now millisecond resolution; not a comparative per-model resource measurement',r['resources']['limitations'])
d=hashlib.sha256(s.encode()).hexdigest();print(json.dumps({'reconstructedRunnerSHA256':d,'archivedRunnerSHA256':target,'exact':d==target}))
if d==target:p.write_text(s)
