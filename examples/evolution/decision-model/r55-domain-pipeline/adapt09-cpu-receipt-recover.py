"""Reconstruct only the shadowed capture field after verifying frozen scorer replay."""
import pathlib,json,hashlib,sys,subprocess
h=pathlib.Path(__file__).resolve().parent;d=pathlib.Path(sys.argv[1])
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
p=read(h/'adapt09-cpu-protocol.json')
for n,z in p['pins'].items():assert sha(h/n)==z,n
r=read(d/'receipt.json')
assert r['status']=='CPU_CAPTURE_COMPLETE' and r['rows']==72 and r['gpuVisible']==''
assert r['protocolSHA256']==sha(h/'adapt09-cpu-protocol.json') and r['modelAfter']==p['modelSHA256']
for n,z in r['files'].items():assert sha(d/n)==z,n
old=read(d/'result.json')
# Replay exact original scorer. No inference or weight changes.
replay=json.loads(subprocess.check_output([sys.executable,str(h/'adapt09-cpu-assess.py'),str(d)]))
assert replay==old,'SCORING_REPLAY_DIFFERENCE'
assert old['capture'] in read(h/'adapt09-cpu-reference.json')['rows']
out=dict(old);out['capture']=r
assert {k:v for k,v in out.items() if k!='capture'}=={k:v for k,v in old.items() if k!='capture'}
print(json.dumps(out,indent=2))
