import unittest,importlib.util,pathlib,math
s=importlib.util.spec_from_file_location('obj',pathlib.Path(__file__).with_name('adapt05-atomic-objective.py'));o=importlib.util.module_from_spec(s);s.loader.exec_module(o)
class Tests(unittest.TestCase):
 def test_uniform(self):
  r=o.objective([0]*4,'O');self.assertAlmostEqual(r['loss'],math.log(4));self.assertEqual(r['gradient'],[.25,-.75,.25,.25])
 def test_weight(self):
  a=o.objective([1,2,3,4],'S');b=o.objective([1,2,3,4],'S',10);self.assertAlmostEqual(b['loss'],10*a['loss']);self.assertEqual(b['gradient'],[10*x for x in a['gradient']])
 def test_gradient(self):
  x=[-.5,.7,1.2,-1.];cost=[3.,0.,1.,.5]
  for w,lam in [(1.,0.),(3.8,.7)]:
   a=o.objective(x,'O',w,cost,lam)
   for i,g in enumerate(a['gradient']):
    p=x.copy();q=x.copy();p[i]+=1e-5;q[i]-=1e-5
    n=(o.objective(p,'O',w,cost,lam)['loss']-o.objective(q,'O',w,cost,lam)['loss'])/2e-5
    self.assertAlmostEqual(n,g,places=7)
   self.assertAlmostEqual(sum(a['gradient']),0.)
 def test_shift(self):
  self.assertAlmostEqual(o.objective([1,2,3,4],'U')['loss'],o.objective([1001,1002,1003,1004],'U')['loss'])
 def test_bad(self):
  for args in [([1,2,3],'S'),([1,2,3,4],'X'),([1,2,3,4],'O',0),([1,2,3,4],'O',1,None,.2),([1,2,3,4],'O',1,[0,1,0,0],.2)]:
   with self.assertRaises(ValueError):o.objective(*args)
 def test_map(self):
  self.assertEqual(o.full_vocab_contract({'S':72,'O':68,'I':62,'U':74},100),[72,68,62,74])
  with self.assertRaises(ValueError):o.full_vocab_contract({'S':72,'O':72,'I':62,'U':74},100)
if __name__=='__main__':unittest.main(verbosity=2)
