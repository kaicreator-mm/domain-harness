import pathlib,json,importlib.util,unittest,copy,collections
H=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('contract',H/'adapt06-claim-contract.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def read(n):return json.loads((H/n).read_bytes())
class Tests(unittest.TestCase):
 def setUp(self):self.reg=m.registry()
 def test_registry(self):
  self.assertEqual(len(self.reg),10)
  for k,v in self.reg.items():self.assertEqual(m.key(v),k)
 def test_train_contract(self):
  rows=read('adapt05-native-train.json')['rows'];self.assertEqual(len(rows),240)
  for r in rows:
   a=r['request'];b=m.compile_request(a,self.reg)
   self.assertEqual(json.loads(a['messages'][1]['content']),json.loads(b['messages'][1]['content']))
 def test_fresh_contract_static_only(self):
  rows=read('adapt05-eval-atomic-visible.json')['rows'];self.assertEqual(len(rows),1850)
  for r in rows:
   a=json.loads(r['request']['messages'][1]['content']);b=json.loads(m.compile_request(r['request'],self.reg)['messages'][1]['content'])
   c=a.pop('claim');d=b.pop('claim');self.assertEqual(a,b);self.assertEqual(d,self.reg[c['claimKey']])
 def test_paired_new_controls(self):
  rows=read('adapt06-visible.json')['rows'];g=collections.defaultdict(dict)
  for r in rows:g[r['coordinate']][r['format']]=r['request']
  self.assertEqual(len(g),128)
  for v in g.values():self.assertEqual(m.compile_request(v['raw'],self.reg),m.compile_request(v['described'],self.reg))
 def test_reject_wrong_identity(self):
  for x in [{'claimKey':'MANDATORY:A','claim':{'kind':'MANDATORY','id':'B'}},{'claimKey':'NONE','claim':{'kind':'NONE','id':'NONE'}},{'claimKey':'UNKNOWN','claim':{'kind':'UNKNOWN'}},dict(self.reg['NONE'],meaning='invented')]:
   with self.assertRaises(ValueError):m.normalize(x,self.reg)
 def test_no_mutation(self):
  a=read('adapt06-visible.json')['rows'][1]['request'];b=copy.deepcopy(a);m.compile_request(a,self.reg);self.assertEqual(a,b)
if __name__=='__main__':unittest.main(verbosity=2)
