import importlib.util, pathlib, unittest
p=pathlib.Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('query',p/'query.py');q=importlib.util.module_from_spec(s);s.loader.exec_module(q)
class Tests(unittest.TestCase):
 def test_query(self):self.assertTrue(any(x['id']=='R55-09' for x in q.search('输入合同','R5.5')))
 def test_delta(self):
  self.assertTrue(any(r['id']=='R55-18' for r in q.search('条件监督','R5.5')))
  self.assertTrue(any(r['id']=='R55-19' for r in q.search('角色交换','R5.5')))
  self.assertTrue(any(r['id']=='R55-20' for r in q.search('多匹配','R5.5')))
  self.assertTrue(any(r['id']=='R55-22' for r in q.search('收据恢复','R5.5')))
  self.assertTrue(any(r['id']=='R55-23' for r in q.search('词汇捷径','R5.5')))
  self.assertTrue(any(r['id']=='R55-24' for r in q.search('强非LLM','R5.5')))
  self.assertTrue(any(r['id']=='R55-25' for r in q.search('上下文信息','R5.5')))
  self.assertTrue(any(r['id']=='R55-27' for r in q.search('风险覆盖','R5.5')))
  self.assertTrue(any(r['id']=='R55-28' for r in q.search('高置信误判','R5.5')))
  self.assertTrue(any(r['id']=='R55-29' for r in q.search('系统依赖漂移','R5.5')))
  self.assertTrue(any(r['id']=='R55-30' for r in q.search('精确历史见证','R5.5')))
  self.assertTrue(any(r['id']=='R55-31' for r in q.search('完整模型三态','R5.5')))
  self.assertTrue(any(r['id']=='R55-32' for r in q.search('显式上下文绑定','R5.5')))
  self.assertTrue(any(r['id']=='R55-33' for r in q.search('绑定命题互补','R5.5')))
  self.assertTrue(any(r['id']=='R55-34' for r in q.search('类别不均衡','R5.5')))
  self.assertTrue(any(r['id']=='R55-35' for r in q.search('跨家族失效','R5.5')))
  self.assertTrue(any(r['id']=='R55-36' for r in q.search('无标签校准','R5.5')))
  self.assertEqual(len([r for r in q.all_records() if r["version"] not in ("R5.6","R5.7")]),50)
 def test_r56_methodology(self):
  rows=q.all_records()
  r56=[r for r in rows if r['version']=='R5.6']
  self.assertEqual(len(r56),30)
  for term,expected in [('证据充分性','R56-15'),('类型化绑定','R56-17'),('物理裁剪','R56-23'),('冻结前缀','R56-11'),('辅助监督目标','R56-25'),('多来源适用性','R56-26'),('校准可行性','R56-27'),('概念定位','R56-28'),('精确切换','R56-29'),('工作流目标核验','R56-30')]:
   self.assertIn(expected,[r['id'] for r in q.search(term,'R5.6')])
  for r in r56:
   self.assertEqual(q.reuse(r,True)['authorization'],'NONE')
 def test_r57_methodology(self):
  rows=q.search("有限研究收敛","R5.7");self.assertEqual([r["id"] for r in rows],["R57-01"]);self.assertEqual(q.reuse(rows[0],True)["authorization"],"NONE")
 def test_r57_error_accounting(self):
  rows=q.search("历史错误分解","R5.7");self.assertEqual([r["id"] for r in rows],["R57-02"]);self.assertEqual(q.reuse(rows[0],True)["authorization"],"NONE")
 def test_r56_source_inventory(self):
  r=q.verify_r56_inventory(q.all_records())
  self.assertEqual((r['trackedSources'],r['issueComments'],r['curatedRecords']),(483,45,24))
  self.assertFalse(r['executionAuthorized'])
 def test_unknown(self):self.assertEqual(q.search('NO_SUCH_EXPERIENCE_9981'),[])
 def test_version(self):self.assertTrue(all(x['version']=='R5.5' for x in q.search('模型','R5.5')))
 def test_empty(self):
  with self.assertRaises(ValueError):q.search(' ')
 def test_no_authorization(self):
  for r in q.all_records():
   for a in (False,True):self.assertEqual(q.reuse(r,a)['authorization'],'NONE')
 def test_tamper(self):
  i=q.read('source-index.json');head=i['sourceHead'];p=i['sourceDag']['path'];d=q.json.loads(q.git_read(head,p))
  r=q.read('methodology-catalog.json')['records'][0]['evidenceRefs'][0].copy();r['sha256']='0'*64
  with self.assertRaises(ValueError):q.verify_ref(r,head,p,d)
 def test_source_mismatch(self):
  i=q.read('source-index.json');r=q.read('methodology-catalog.json')['records'][0]['evidenceRefs'][0]
  with self.assertRaises(ValueError):q.verify_ref(r,'0'*40,i['sourceDag']['path'],{})
if __name__=='__main__':unittest.main(verbosity=2)
