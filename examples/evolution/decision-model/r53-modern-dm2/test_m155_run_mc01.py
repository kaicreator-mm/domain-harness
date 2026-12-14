import unittest, tempfile,pathlib,json
from unittest.mock import patch
import m155_run_mc01 as m
class Test(unittest.TestCase):
 def test_first(self):
  with patch.object(m.rt,"validate",return_value=0) as f:
   self.assertEqual(m.run("a","b",[],"out",1,300),0);f.assert_called_once_with("a","b","out",1,300)
 def test_retry(self):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/"r.json";p.write_text(json.dumps({"schema":"dh-m154-mc01-technical/v1","status":"TECH_NOT_PASS_REVIEW_BUDGET","attempt":1,"gpuWallSeconds":100}))
   with patch.object(m.rt,"validate",return_value=0):
    self.assertEqual(m.run("a","b",[p],"o",2,3500),0)
    with self.assertRaises(ValueError):m.run("a","b",[p],"o",2,3501)
   p.write_text(json.dumps({"schema":"dh-m154-mc01-technical/v1","status":"TECH_PASS","attempt":1,"gpuWallSeconds":100}))
   with self.assertRaises(ValueError):m.run("a","b",[p],"o",2,300)
if __name__=="__main__":unittest.main(verbosity=2)
