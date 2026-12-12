import json,pathlib,tempfile,threading,time,unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from staged_transport import StageExchange
def request():
 return {"messages":[{"role":"user","content":"technical fixture"}],"temperature":0,"seed":154,"max_tokens":8,"stream":False,"chat_template_kwargs":{"enable_thinking":False}}
class Stub(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_POST(self):
  s=self.server;body=json.loads(self.rfile.read(int(self.headers["Content-Length"])));s.routes.append(self.path)
  if self.path=="/apply-template":z={"prompt":"test"}
  elif self.path=="/tokenize":
   bare=[s.bos,3] if not s.auto else [3]
   z={"tokens":([s.bos]+bare if body["add_special"] and s.auto else bare)}
   if s.mode=="bos" and body["add_special"]:z={"tokens":[s.bos,s.bos,3]}
  else:
   if s.mode=="timeout":time.sleep(.35)
   z={"choices":[{"message":{"role":"assistant","content":"{}"},"finish_reason":"stop"}],"usage":{"prompt_tokens":2,"completion_tokens":2,"total_tokens":4}}
   if s.mode=="usage":z["usage"]["prompt_tokens"]=3
   if s.mode=="total":z["usage"]["total_tokens"]=8
  raw=b'{"duplicate":1,"duplicate":2}' if s.mode=="duplicate" and self.path=="/v1/chat/completions" else json.dumps(z).encode()
  try:self.send_response(200);self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
  except (BrokenPipeError,ConnectionResetError):pass
class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.tmp.name)/"exchange";self.s=ThreadingHTTPServer(("127.0.0.1",0),Stub);self.s.routes=[];self.s.bos=2;self.s.auto=True;self.s.mode="ok";self.t=threading.Thread(target=self.s.serve_forever,daemon=True);self.t.start()
 def tearDown(self):self.s.shutdown();self.s.server_close();self.t.join();self.tmp.cleanup()
 def make(self,context=32,wall=2):return StageExchange(self.s.server_port,{"bos":self.s.bos,"autoBos":self.s.auto},context,self.root,8,wall)
 def rec(self,stage="PROPOSE"):return json.loads((self.root/stage/"receipt.json").read_bytes())
 def test_two_ordered_http_stages(self):
  x=self.make();x.exchange("PROPOSE",request());x.exchange("DRAFT",request());self.assertEqual(x.generation_attempts,2);self.assertEqual(len(self.s.routes),8);self.assertEqual(self.rec("DRAFT")["status"],"TRANSPORT_RESPONSE_ACCEPTED")
  with self.assertRaisesRegex(ValueError,"STAGE_ORDER"):x.exchange("DRAFT",request())
 def test_explicit_bos(self):
  self.s.auto=False;self.s.bos=0;x=self.make();x.exchange("PROPOSE",request());self.assertEqual(self.rec()["promptTokens"],2)
 def test_bad_bos_pre_generation(self):
  self.s.mode="bos";x=self.make()
  with self.assertRaisesRegex(ValueError,"BOS"):x.exchange("PROPOSE",request())
  self.assertEqual(x.generation_attempts,0);self.assertNotIn("/v1/chat/completions",self.s.routes)
 def test_context_pre_generation(self):
  x=self.make(context=8)
  with self.assertRaisesRegex(ValueError,"CONTEXT_BUDGET"):x.exchange("PROPOSE",request())
  self.assertFalse(self.rec()["generationAttempted"])
 def test_usage_raw_retained_and_no_retry(self):
  self.s.mode="usage";x=self.make()
  with self.assertRaisesRegex(ValueError,"TOKENS"):x.exchange("PROPOSE",request())
  self.assertTrue((self.root/"PROPOSE/response.raw").is_file());self.assertTrue(self.rec()["generationAttempted"])
  with self.assertRaisesRegex(ValueError,"TERMINAL"):x.exchange("DRAFT",request())
  self.assertEqual(x.generation_attempts,1)
 def test_total_usage(self):
  self.s.mode="total";x=self.make()
  with self.assertRaisesRegex(ValueError,"TOTAL_TOKENS"):x.exchange("PROPOSE",request())
 def test_duplicate_raw_envelope(self):
  self.s.mode="duplicate";x=self.make()
  with self.assertRaisesRegex(ValueError,"DUPLICATE_ENVELOPE_KEY"):x.exchange("PROPOSE",request())
  self.assertEqual((self.root/"PROPOSE/response.raw").read_bytes(),b'{"duplicate":1,"duplicate":2}')
 def test_http_timeout_preserves_attempt(self):
  self.s.mode="timeout";x=self.make(wall=.15)
  with self.assertRaises((TimeoutError,ValueError)):x.exchange("PROPOSE",request())
  self.assertEqual(self.rec()["status"],"TRANSPORT_REJECTED");self.assertTrue(self.rec()["generationAttempted"]);self.assertTrue((self.root/"PROPOSE/attempt.json").exists());self.assertEqual(x.generation_attempts,1)
 def test_request_policy_pre_http(self):
  x=self.make();r=request();r["stream"]=True
  with self.assertRaisesRegex(ValueError,"REQUEST_POLICY"):x.exchange("PROPOSE",r)
  self.assertEqual(self.s.routes,[])
 def test_draft_first(self):
  x=self.make()
  with self.assertRaisesRegex(ValueError,"STAGE_ORDER"):x.exchange("DRAFT",request())
  self.assertEqual(self.s.routes,[])
if __name__=="__main__":unittest.main(verbosity=2)
