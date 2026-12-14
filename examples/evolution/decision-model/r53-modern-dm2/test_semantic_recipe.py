import unittest,torch
from semantic_recipe import alternatives,selection,variable_spans,branch_objective,centered_change,train_gate,cal_gate
from recipe_admission import decide,REQUIRED
class TestRecipe(unittest.TestCase):
 def test_alternatives(self):
  for schema,gold,n in [({"status":["WAIT","ASK"],"priority":["LOW","HIGH","MEDIUM"]},{"status":"WAIT","priority":"LOW"},4),({"category":["SOFT","HARD"],"disposition":["REVIEW","REPORT"],"relation":["DIRECT","INDIRECT"]},{"category":"SOFT","disposition":"REVIEW","relation":"DIRECT"},4)]:
   a=alternatives(gold,schema);self.assertEqual(len(a),n);self.assertEqual(a[0],gold);self.assertTrue(all(sum(v[k]!=gold[k] for k in gold)==1 for v in a[1:]))
 def test_spans_prefix(self):
  self.assertEqual(variable_spans([[1,2,9],[1,2,3,9]]),[[2],[2,3]])
 def test_no_shared_boundary(self):
  with self.assertRaises(ValueError):variable_spans([[1,2],[1,3]])
 def test_generic_layout(self):
  m={"target":{"x":"a","y":"c"},"branches":[{"id":"0","value":{"x":"a","y":"c"},"gold":True},{"id":"1","value":{"x":"b","y":"c"},"gold":False},{"id":"2","value":{"x":"a","y":"d"},"gold":False}]}
  g,s=selection(m,{"0":[1,2,3,4,5,9],"1":[1,7,3,4,5,9],"2":[1,2,3,8,5,9]});self.assertEqual(g,{"x":["0","1"],"y":["0","2"]});self.assertEqual(s["0"]["spans"],{"x":[1,2],"y":[3,4]});self.assertEqual(s["1"]["keep"],[1,2]);self.assertEqual(s["1"]["spans"],{"x":[0,1]})
 def test_gradient(self):
  t=torch.tensor([[1.,0.,-1.]],requires_grad=True);s={"x":torch.stack([t[0,0],t[0,1]])};branch_objective(s).backward();self.assertLess(t.grad[0,0],0);self.assertGreater(t.grad[0,1],0)
 def test_centered(self):
  a={"rows":[{"id":"x","fields":{"f":{"scores":[1.,2.]}}}]};b={"rows":[{"id":"x","fields":{"f":{"scores":[4.,5.]}}}]};self.assertEqual(centered_change(a,b),{"rms":0.,"max":0.})
 def test_gate(self):
  a={"loss":1.,"goldCE":1.,"correct":3,"joint":2,"paired":1};b={**a,"loss":.5};self.assertTrue(train_gate(a,b));self.assertTrue(cal_gate(a,b));self.assertFalse(train_gate(a,{**b,"joint":1}));self.assertFalse(cal_gate(a,{**b,"goldCE":1.03}))
 def test_admission(self):
  s={k:"evidence" for k in REQUIRED};self.assertFalse(decide({})["train"]);self.assertEqual(decide({**s,"residualStatus":"DETERMINISTIC_COMPLETE"})["status"],"NO_MODEL_REQUIRED");self.assertFalse(decide({**s,"residualStatus":"RESIDUAL_ADMITTED"})["train"]);x={**s,"residualStatus":"RESIDUAL_ADMITTED","referenceStatus":"INDEPENDENT_SEALED","heldout":"NOT_READ","productionAdoption":False};self.assertTrue(decide(x)["train"]);self.assertFalse(decide({**x,"heldout":"READ"})["train"])
if __name__=="__main__":unittest.main(verbosity=2)
