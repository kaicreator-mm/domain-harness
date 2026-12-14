import unittest,json,copy,pathlib
import m155_audit as a
import m154_mc03 as mc
class Test(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.rows=mc.read_panel(mc.HERE/"m153-dev-inputs.json")
  cls.refs=a.ref_panel(mc.HERE/"m153-dev-references.json",cls.rows)
  cls.actual=a.read(mc.HERE/"m153-d0-actual-rows.json")
 def test_real_historical(self):
  x=a.d0_audit(self.rows,self.refs,mc.HERE/"m153-d0-actual-rows.json",a.read(mc.HERE/"m153-d0-receipt.json"))
  self.assertEqual(x["uniqueActualRuns"],16)
 def test_actual_binding_mutations(self):
  for k in ("requestDigest","resultDigest","runId"):
   h=copy.deepcopy(self.actual[0]["host"]);h["receipts"][1][k]=h["receipts"][0][k]
   with self.subTest(k=k),self.assertRaises(ValueError):a.bind_actual(self.rows[0],self.actual[0]["proposal"],h,set())
 def test_post_drift(self):
  h=copy.deepcopy(self.actual[0]["host"]);h["post"]["observedQuoteFacts"]["A"]["totalCents"]+=1
  with self.assertRaises(ValueError):a.bind_actual(self.rows[0],self.actual[0]["proposal"],h,set())
 def test_pair_request_hash(self):
  self.assertEqual(a.request_hash(mc.messages(self.rows[0],"D1"),128,mc.SCHEMA),a.request_hash(mc.messages(self.rows[1],"D1"),128,mc.SCHEMA))
  self.assertNotEqual(a.request_hash(mc.messages(self.rows[0],"D1"),128,mc.SCHEMA),a.request_hash(mc.messages(self.rows[0],"D2"),128,mc.SCHEMA))
 def test_permuted_proposal(self):
  p=copy.deepcopy(self.actual[0]["proposal"]);p["requestIds"].reverse()
  self.assertTrue(a.proposal_equal(p,self.actual[0]["proposal"]))
if __name__=="__main__":unittest.main(verbosity=2)
