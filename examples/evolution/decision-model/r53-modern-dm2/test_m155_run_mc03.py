import unittest
import m155_run_mc03 as m
class Test(unittest.TestCase):
 def baseline(self):
  p={"modelSha256":"model","runtimeCommit":"runtime","serverSha256":"binary","acquisitionReceiptSha256":"acq","buildReceiptSha256":"build","sourceArchiveSha256":"src"}
  t={**p,"schema":"dh-m154-mc01-technical/v1","status":"TECH_PASS","fullGpuWeights":True,"reloadPass":True,"context":4096,"parallel":1,"headroomMiB":1024,"attempt":1,"gpuWallSeconds":150}
  return t,p
 def test_exact(self):
  t,p=self.baseline();self.assertEqual(m.admit(t,p,[t],2,3450),150)
 def test_budget(self):
  for prior,attempt,remaining in [([],2,3000),([{"attempt":2,"gpuWallSeconds":1}],2,3000),([{"attempt":1,"gpuWallSeconds":float("nan")}],2,3000),([{"attempt":1,"gpuWallSeconds":700}],2,3000),([{"attempt":1,"gpuWallSeconds":-1}],2,3000),([],4,100)]:
   with self.subTest(prior=prior),self.assertRaises(ValueError):m.budget(prior,attempt,remaining)
 def test_cumulative(self):
  t,p=self.baseline();t["attempt"]=2
  self.assertEqual(m.admit(t,p,[{"attempt":1,"gpuWallSeconds":300},t],3,3150),450)
 def test_bad_gate(self):
  for k,v in [("status","BUILD_PASS_STATIC_ONLY"),("serverSha256","wrong"),("headroomMiB",1023),("fullGpuWeights",False),("reloadPass",False),("context",2048),("parallel",2)]:
   t,p=self.baseline();t[k]=v
   with self.subTest(k=k),self.assertRaises(ValueError):m.admit(t,p,[t],2,100)
 def test_latest(self):
  t,p=self.baseline()
  with self.assertRaises(ValueError):m.admit(t,p,[{**t,"status":"TECH_FAIL"}],2,100)
if __name__=="__main__":unittest.main(verbosity=2)
