import copy,json,pathlib,unittest
from native_execution import Registry,admit,audit,token_contract,validate_response,inside,HERE
class Contract(unittest.TestCase):
 def setUp(self):
  self.cfg=json.loads((HERE/"native-execution-profiles.json").read_bytes());self.port=json.loads((HERE/"model-profiles.json").read_bytes());self.d=json.loads((HERE/"execution-correction-dispatch.json").read_bytes());self.r=Registry(self.cfg,self.port);self.pending=copy.deepcopy(self.d);self.pending["status"]="PENDING_FRESH_GPU_READMISSION_CPU_TEST_ONLY";self.d["status"]="CONTROLLER_CURRENT_BOUNDED_TECHNICAL_DISPATCH"
 def test_real_profiles(self):self.assertEqual(len(self.r.profiles),3);admit(self.d,self.r,self.cfg,self.port)
 def test_pending_dispatch(self):
  with self.assertRaisesRegex(ValueError,"DISPATCH"):admit(self.pending,self.r,self.cfg,self.port)
 def test_unknown(self):
  with self.assertRaisesRegex(ValueError,"UNKNOWN_MODEL"):self.r.resolve("unknown")
 def test_pin(self):
  x=copy.deepcopy(self.d);x["configSHA256"]="x"
  with self.assertRaisesRegex(ValueError,"DISPATCH_PIN"):admit(x,self.r,self.cfg,self.port)
 def test_business(self):
  x=copy.deepcopy(self.d);x["mode"]="BUSINESS"
  with self.assertRaisesRegex(ValueError,"DISPATCH"):admit(x,self.r,self.cfg,self.port)
 def test_request(self):
  x=copy.deepcopy(self.d);x["request"]["messages"][0]["content"]="changed"
  with self.assertRaisesRegex(ValueError,"NEUTRAL_REQUEST"):admit(x,self.r,self.cfg,self.port)
 def test_budget(self):
  x=copy.deepcopy(self.d);x["budget"]["generationCalls"]+=1
  with self.assertRaisesRegex(ValueError,"BUDGET"):admit(x,self.r,self.cfg,self.port)
 def test_bos(self):
  token_contract([2,3],[3],2,True);token_contract([0,3],[0,3],0,False)
  with self.assertRaisesRegex(ValueError,"BOS"):token_contract([2,2,3],[2,3],2,True)
 def test_explicit_bos(self):
  with self.assertRaisesRegex(ValueError,"BOS"):token_contract([0,3],[3],0,False)
  with self.assertRaisesRegex(ValueError,"BOS"):token_contract([0,3],[0,3],0,True)
 def test_response(self):
  x={"usage":{"prompt_tokens":2,"completion_tokens":1},"choices":[{"message":{"content":"ok"}}]};validate_response(x,[0,3],64,4096);x["usage"]["prompt_tokens"]=3
  with self.assertRaisesRegex(ValueError,"TOKENS"):validate_response(x,[0,3],64,4096)
 def test_trace(self):
  p=self.cfg["profiles"][0];s=f'offloaded {p["layers"]}/{p["layers"]} layers to GPU\nCUDA0 model buffer size = 2000 MiB\nCUDA0 KV buffer size = 100 MiB\nCUDA0 compute buffer size = 100 MiB\nllama_context: n_ctx = 4096\nllama_context: n_seq_max = 1'
  audit(s,p,4096,1)
  with self.assertRaisesRegex(ValueError,"HOST_WEIGHTS"):audit(s+"\nCPU model buffer size = 1 MiB",p,4096,1)
 def test_path(self):
  with self.assertRaisesRegex(ValueError,"PATH_ESCAPE"):inside(pathlib.Path("/tmp"),"../etc")
if __name__=="__main__":unittest.main(verbosity=2)
