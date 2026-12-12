import json,sys,time,signal
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
port=int(sys.argv[1]);mode=sys.argv[2]
if mode=="ignore-term":signal.signal(signal.SIGTERM,signal.SIG_IGN)
if mode=="no-ready":time.sleep(60);sys.exit()
class Stub(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def send(self,z,trickle=False):
  raw=json.dumps(z).encode();self.send_response(200);self.send_header("Content-Length",str(len(raw)));self.end_headers()
  try:
   if trickle:
    for b in raw:self.wfile.write(bytes([b]));self.wfile.flush();time.sleep(.04)
   else:self.wfile.write(raw)
  except (BrokenPipeError,ConnectionResetError):pass
 def do_GET(self):self.send({"status":"ok"})
 def do_POST(self):
  body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
  if self.path=="/apply-template":self.send({"prompt":"fixture"})
  elif self.path=="/tokenize":self.send({"tokens":[2,3] if body["add_special"] else [3]})
  else:self.send({"choices":[{"message":{"role":"assistant","content":"{}"},"finish_reason":"stop"}],"usage":{"prompt_tokens":2,"completion_tokens":2,"total_tokens":4}},mode=="trickle")
ThreadingHTTPServer(("127.0.0.1",port),Stub).serve_forever()
