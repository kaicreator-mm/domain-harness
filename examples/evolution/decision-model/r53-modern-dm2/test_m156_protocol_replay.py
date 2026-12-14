"""Local HTTP protocol + historical-host replay integration test; NEVER actual model evidence."""
import contextlib,copy,http.server,io,json,pathlib,tempfile,threading,unittest
from unittest.mock import patch
import m154_mc03 as mc
import m155_audit as audit
class Test(unittest.TestCase):
 def test_end_to_end_mock(self):
  panel=mc.HERE/"m153-dev-inputs.json";rows=mc.read_panel(panel)
  historical={r["id"]:r for r in audit.read(mc.HERE/"m153-d0-actual-rows.json")}
  refs=audit.ref_panel(mc.HERE/"m153-dev-references.json",rows)
  requests=[];replay_calls=[]
  class Handler(http.server.BaseHTTPRequestHandler):
   def do_POST(self):
    if self.path!="/v1/chat/completions":
     self.send_error(404);return
    body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
    requests.append(body)
    proposal="response_format" in body
    # Deliberately generic advice: no semantic score can be inferred.
    content=json.dumps({"action":"PROPOSE","focus":"feasibility","requestIds":["A","B"]}) if proposal else "Consider the observed preview and verify the applicable authority."
    response={"choices":[{"message":{"content":content},"finish_reason":"stop"}],"usage":{"prompt_tokens":120,"completion_tokens":20}}
    data=json.dumps(response).encode();self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
   def log_message(self,*args):pass
  def replay(node,row,proposal):
   assert node=="MOCK_NO_NODE_EXECUTION"
   x=copy.deepcopy(historical[row["id"]]);h=x["host"];assert proposal==x["proposal"]
   replay_calls.append(row["id"])
   for r in h["receipts"]:
    # Never pass historical run IDs off as fresh tool execution.
    r["runId"]=f"MOCK-REPLAY-{len(replay_calls)}-{r['requestId']}"
    r["scopeId"]="MOCK-SCOPE"
    h["links"][r["requestId"]].update(runId=r["runId"],scopeId=r["scopeId"])
   h["nativeFacts"]={"facts":x["native"]["facts"],"explanation":x["native"]["authoritativeText"]}
   return h
  server=http.server.HTTPServer(("127.0.0.1",0),Handler)
  thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   with tempfile.TemporaryDirectory(prefix="dh-m156-MOCK-ONLY-") as d:
    out=pathlib.Path(d)/"synthetic";tech={"status":"TECH_PASS","modelSha256":mc.MODEL_SHA,"runtimeCommit":mc.UPSTREAM,"fullGpuWeights":True,"context":4096,"parallel":1,"reloadPass":True,"headroomMiB":1024}
    with patch.object(mc,"host",side_effect=replay),contextlib.redirect_stdout(io.StringIO()):
     rec=mc.evaluate(server.server_address[1],"MOCK_NO_NODE_EXECUTION",panel,out,tech)
    run={**tech,"status":"ACTUAL_DEV_COMPLETE_PENDING_SEMANTIC_REVIEW","cleanUnload":True,"evaluation":rec}
    result=audit.model_audit(rows,refs,out/"actual-rows.json",run)
    self.assertEqual(len(requests),24);self.assertEqual(len(replay_calls),16)
    self.assertEqual(rec["actualNativeCalls"],32);self.assertEqual(result["counts"],{"PENDING":16})
    self.assertEqual(result["qualification"],"NOT_EVALUATED")
    for req in requests:
     self.assertEqual(req["temperature"],0);self.assertEqual(req["seed"],154)
     self.assertNotIn("expectedSemantic",mc.canon(req))
    # Check a corrupted observed-fact request fails even if outer row hash is recomputed.
    path=out/"actual-rows.json";bad=audit.read(path);bad[0]["adviceReply"]["requestSha256"]="0"*64
    run["evaluation"]["rowsSha256"]=mc.atomic(path,bad)
    with self.assertRaisesRegex(ValueError,"ACTUAL_FACT_CONSUMPTION_REQUEST"):audit.model_audit(rows,refs,path,run)
  finally:
   server.shutdown();server.server_close();thread.join(timeout=3)
if __name__=="__main__":unittest.main(verbosity=2)
