"""Replay exact pinned assessment with a JSON scalar conversion only."""
import pathlib,hashlib,json,sys
import numpy as np
h=pathlib.Path(__file__).resolve().parent
p=json.loads((h/'adapt09-transfer-protocol.json').read_bytes())
source=h/'adapt09-transfer-assess.py'
assert hashlib.sha256(source.read_bytes()).hexdigest()==p['assessmentPins'][source.name]
code=source.read_text()
needle='print(json.dumps(o,indent=2))'
assert code.count(needle)==1
# Every other statement remains byte-identical; no changes to metrics or fit.
def scalar(v):
 if isinstance(v,np.integer):return int(v)
 if isinstance(v,np.bool_):return bool(v)
 raise TypeError(type(v).__name__)
ns={'__file__':str(source),'scalar':scalar}
exec(compile(code.replace(needle,'print(json.dumps(o,indent=2,default=scalar))'),str(source),'exec'),ns)
