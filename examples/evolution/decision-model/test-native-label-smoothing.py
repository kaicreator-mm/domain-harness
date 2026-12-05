"""Check actual pinned upstream target construction; no model or GPU use."""
import math
from laya.train import target_from_expected
q={"type":"choice","crit":["A","B","Unclear"],"keys":["a","b","abstain"]}
# to_internal is the native path; avoid guessing the internal layout.
from laya.train import to_internal
q=to_internal("choice",{"type":"choice","instructions":"Choose an eligible action or abstain.","criteria":{"a":"A","b":"B","abstain":"Unclear"}})
hard=target_from_expected(q,"a",label_smoothing=0.0)
soft=target_from_expected(q,"a",label_smoothing=0.1)
assert len(hard)==len(soft)==3 and math.isclose(sum(soft),1.0)
assert hard.count(1.0)==1 and hard.count(0.0)==2
for a,b in zip(hard,soft):assert math.isclose(b,0.9*a+0.1/3,rel_tol=1e-7,abs_tol=1e-7)
print("ACTUAL_NATIVE_LABEL_SMOOTHING_TARGET_PASS",hard,soft)
