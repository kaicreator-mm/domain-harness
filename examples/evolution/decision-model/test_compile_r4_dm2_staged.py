import copy,json,pathlib,sys,unittest
from compile_r4_dm2_staged import compile_row,canonical
ROWS=json.loads(pathlib.Path(sys.argv.pop(1)).read_bytes())
class StageTest(unittest.TestCase):
 def test_counts(self):
  stages=[s["stage"] for r in ROWS for s in compile_row(r)]
  self.assertEqual(stages.count("PROPOSE"),64)
  self.assertEqual(stages.count("ADVISE"),56)
 def test_pre_isolation(self):
  for r in ROWS:
   pre=json.loads(compile_row(r)[0]["prompt"])
   self.assertEqual(pre["task"],r["input"])
   self.assertEqual(set(pre),{"stage","task","eligibleTool"})
 def test_changed_tool_returns(self):
  from collections import defaultdict
  groups=defaultdict(list)
  for r in ROWS:groups[r["family"]].append(r)
  found=0
  for group in groups.values():
   a,b=group
   if a["input"]==b["input"] and a["continuation"]!=b["continuation"]:
    x,y=compile_row(a),compile_row(b)
    self.assertEqual(x[0]["prompt"],y[0]["prompt"])
    self.assertNotEqual(x[1]["prompt"],y[1]["prompt"]);found+=1
  self.assertGreater(found,0)
 def test_invalid_binding(self):
  r=copy.deepcopy(next(r for r in ROWS if r["continuation"]))
  r["allowedCallSets"][0][0]["args"]["quantity"]+=1
  with self.assertRaises(ValueError):compile_row(r)
 def test_bad_result_digest(self):
  r=copy.deepcopy(next(r for r in ROWS if r["continuation"]))
  r["continuation"][0]["resultDigest"]="0"*64
  with self.assertRaises(ValueError):compile_row(r)
 def test_unsupported_reference_amount(self):
  r=copy.deepcopy(next(r for r in ROWS if r["target"]["terminal"]=="COMPLETE"))
  next(q for q in r["target"]["claims"]["quotes"].values() if q["status"]=="COMPLETE")["totalCents"]+=1
  with self.assertRaises(ValueError):compile_row(r)
 def test_reject_does_not_include_price(self):
  for r in ROWS:
   for s in compile_row(r)[1:]:
    for f in json.loads(s["prompt"])["observedQuoteFacts"].values():
     if f["status"]=="REJECT":self.assertNotIn("totalCents",f);self.assertNotIn("remainingCents",f)
if __name__=="__main__":unittest.main()
