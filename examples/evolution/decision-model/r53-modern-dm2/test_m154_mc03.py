import unittest, json, pathlib, tempfile, copy
import m154_mc03 as m
class Test(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.rows=m.read_panel(m.HERE/"m153-dev-inputs.json")
 def reply(self,text,finish="stop"):
  return {"response":{"choices":[{"message":{"content":text},"finish_reason":finish}],"usage":{"completion_tokens":20,"prompt_tokens":120}}}
 def test_paired_visibility(self):
  a,b=self.rows[:2]
  self.assertEqual(m.messages(a,"D1"),m.messages(b,"D1"))
  self.assertEqual(m.messages(a,"D2"),m.messages(b,"D2"))
  s=m.canon(m.messages(a,"D1"));self.assertNotIn(a["id"],s);self.assertNotIn(a["family"],s);self.assertNotIn("observedVerifiedFacts",s)
 def test_route_only_knowledge(self):
  a=self.rows[0];d1=m.messages(a,"D1");d2=m.messages(a,"D2")
  self.assertEqual(d1[1],d2[1]);self.assertEqual(d2[0]["content"],d1[0]["content"]+"\n"+m.GUIDANCE)
 def test_invalid_proposal_no_host(self):
  for s in ['{}','{"action":"ASK","focus":"clarifyCriterion","requestIds":[]}','{"action":"PROPOSE","focus":"feasibility","requestIds":["A","A"]}','{"action":"PROPOSE","focus":"feasibility","requestIds":["A","Z"]}','{"action":"PROPOSE","focus":"feasibility","requestIds":["A"]}','{"action":"PROPOSE","focus":"feasibility","requestIds":["A","B"],"budget":99}','{"action":"PROPOSE","action":"PROPOSE","focus":"feasibility","requestIds":["A","B"]}']:
   with self.subTest(s=s):
    x=m.run_case(self.rows[0],"D1",lambda *a:self.reply(s),lambda *a:self.fail("host called"),{})
    self.assertEqual(x["status"],"PROPOSAL_INVALID");self.assertEqual(x["modelCalls"],1)
 def test_no_fallback_paired(self):
  cache={};calls=[]
  def call(*a):calls.append(1);return self.reply("{}")
  for r in self.rows[:2]:self.assertEqual(m.run_case(r,"D1",call,lambda *a:self.fail("host called"),cache)["status"],"PROPOSAL_INVALID")
  self.assertEqual(len(calls),1)
 def test_actual_fact_binding_plumbing(self):
  calls=[];p='{"action":"PROPOSE","focus":"feasibility","requestIds":["B","A"]}'
  facts={"A":{"status":"REJECT","reasonCode":"BOOK_OVER_BUDGET"},"B":{"status":"COMPLETE","totalCents":11,"remainingCents":1}}
  def call(msg,cap,schema):
   calls.append(msg)
   return self.reply(p if schema else "A is not currently eligible. Verify the applicable approval.")
  def host(row,proposal):
   self.assertEqual(proposal["requestIds"],["B","A"])
   return {"status":"OBSERVED","calls":2,"effects":0,"receipts":[{},{}],"nativeFacts":{"facts":facts}}
  r=m.run_case(self.rows[0],"D1",call,host,{})
  self.assertEqual(r["status"],"SEMANTIC_REVIEW_REQUIRED");self.assertEqual(r["modelCalls"],2)
  self.assertIn(m.canon(facts),calls[1][1]["content"]);self.assertNotIn("observedVerifiedFacts",calls[0][1]["content"])
 def test_numbers_not_semantic_pass(self):
  p='{"action":"PROPOSE","focus":"feasibility","requestIds":["A","B"]}'
  h={"status":"OBSERVED","calls":2,"effects":0,"receipts":[{},{}],"nativeFacts":{"facts":{"A":{},"B":{}}}}
  r=m.run_case(self.rows[0],"D1",lambda msg,cap,schema:self.reply(p if schema else "Spend $100."),lambda *a:h,{})
  self.assertEqual(r["status"],"SCREEN_FAIL_NUMBER")
 def test_truncated(self):
  with self.assertRaises(ValueError):m.unpack(self.reply("x","length")["response"],128)
 def test_gate_blocks_execution(self):
  with tempfile.TemporaryDirectory() as d:
   path=pathlib.Path(d)/"out"
   with self.assertRaises(ValueError):m.evaluate(1,"invalid",m.HERE/"m153-dev-inputs.json",path,{"status":"BUILD_PASS_STATIC_ONLY"})
   self.assertFalse(path.exists())
 def test_input_pin(self):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/"input.json";p.write_text("[]")
   with self.assertRaises(ValueError):m.read_panel(p)
if __name__=="__main__":unittest.main(verbosity=2)
