"""Negative contract checks against the immutable historical reproduction input."""
import unittest,sys,json,tempfile,pathlib,copy,shutil
from recipe_contract import validate_config,load_panel,verify_panels,sha
root=pathlib.Path(sys.argv.pop(1));base=json.loads((root/"config.json").read_text());source=root/"input"
class ContractTest(unittest.TestCase):
 def test_actual_reproduction_config(self):
  a,b=verify_panels(source,base);self.assertEqual((len(a),len(b)),(12,6))
 def reject(self,patch,reason):
  c=copy.deepcopy(base);patch(c)
  with self.assertRaisesRegex(ValueError,reason):validate_config(c)
 def test_bad_modes(self):
  self.reject(lambda c:c.update(mode="UNKNOWN"),"MODE")
  self.reject(lambda c:c.update(mode="TRAIN",scope={}),"SCOPE_NOT_ADMITTED")
  self.reject(lambda c:c.update(historicalReplay=False),"HISTORICAL_REPLAY_PIN")
 def test_budget(self):
  self.reject(lambda c:c.update(steps=4),"STEPS");self.reject(lambda c:c.update(aStep=float("nan")),"STEP_BUDGET");self.reject(lambda c:c.update(backtracking=[1,.5,.75]),"BACKTRACK");self.reject(lambda c:c.update(pairSize=7),"COUNT")
 def test_family_overlap(self):
  self.reject(lambda c:c["splitPins"]["cal"].update(families=c["splitPins"]["train"]["families"]),"FAMILY_OVERLAP")
 def test_schema(self):
  self.reject(lambda c:c["fields"].update(actionIntent=["A","A"]),"FIELDS")
 def mutate_panel(self,mutation,reason,repin=True):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/"train.json";c=copy.deepcopy(base);rows=json.loads((source/"train.json").read_text());mutation(rows);p.write_text(json.dumps(rows))
   if repin:c["splitPins"]["train"]["inputSHA256"]=sha(p)
   with self.assertRaisesRegex(ValueError,reason):load_panel(p,"train",c)
 def test_input_hash(self):
  self.mutate_panel(lambda r:r[0].update(sourceReceipt="0"*64),"INPUT_PIN",False)
 def test_duplicate_id(self):
  self.mutate_panel(lambda r:r[1].update(id=r[0]["id"]),"ROW_ID")
 def test_pair_cross_family(self):
  self.mutate_panel(lambda r:r[-1].update(pair=r[0]["pair"]),"PAIR_CROSSES_FAMILY")
 def test_source_and_target(self):
  self.mutate_panel(lambda r:r[0].update(effects=1),"SOURCE")
  self.mutate_panel(lambda r:r[0]["target"].update(actionIntent="NOT_ALLOWED"),"TARGET")
 def test_dev_forbidden(self):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d);(p/"dev.json").write_text("[]")
   with self.assertRaisesRegex(ValueError,"DEV_PRESENT"):verify_panels(p,base)
 def test_meta_drift(self):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)
   for n in ("train.json","cal.json","train-meta.json","cal-meta.json","capture"):shutil.copyfile(source/n,p/n)
   m=json.loads((p/"train-meta.json").read_text());m[0]["branches"].pop();(p/"train-meta.json").write_text(json.dumps(m))
   with self.assertRaisesRegex(ValueError,"META_PIN"):verify_panels(p,base)
if __name__=="__main__":unittest.main(verbosity=2)
