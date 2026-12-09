"""Single local model load. Controller and server share V100 host, not SSH HTTP forwarding."""
import pathlib,subprocess,sys,json,select,time,hashlib,os
h=pathlib.Path(__file__).resolve().parent;os.chdir(h)
p=json.loads((h/'adapt04-eval-protocol.json').read_bytes());assert not (h/'start.json').exists()
for n,v in p['pins'].items():assert hashlib.sha256((h/n).read_bytes()).hexdigest()==v,n
arm=sys.argv[1];model='gemma-4-12b';profile=next(x for x in p['models'] if x['id']==model)
port=39339
proc=subprocess.Popen([sys.executable,'-u','adapt04-eval-gpu-lease.py',str(h),str(port),'adapt04-eval-protocol.json',model,arm],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
ready=None;rc=None;err=None
try:
 deadline=time.monotonic()+120
 while time.monotonic()<deadline:
  readable,_,_=select.select([proc.stdout],[],[],1)
  if readable:
   line=proc.stdout.readline();print(line.rstrip(),flush=True)
   if line.startswith('READY '):ready=json.loads(line[6:]);break
   if not line:break
  elif proc.poll() is not None:break
 assert ready and ready['protocolSHA256']==hashlib.sha256((h/'adapt04-eval-protocol.json').read_bytes()).hexdigest()
 assert ready['identity']==profile['identity']
 rc=subprocess.run([sys.executable,'-u','adapt04-eval-controller.py',str(port),str(h/'eval-actual.jsonl'),model,arm],timeout=220).returncode
except Exception as e:err=type(e).__name__+': '+str(e);print(err,flush=True)
finally:
 if proc.poll() is None:
  try:proc.stdin.write('STOP\n');proc.stdin.flush();proc.stdin.close()
  except BrokenPipeError:pass
  try:proc.wait(timeout=30)
  except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=15)
 for line in proc.stdout:print(line.rstrip(),flush=True)
 g=json.loads((h/'gpu-receipt.json').read_bytes()) if (h/'gpu-receipt.json').exists() else None
 r={'controllerExit':rc,'leaseExit':proc.returncode,'error':err,'receipt':g}
 (h/'local-run-receipt.json').write_text(json.dumps(r,indent=2)+'\n')
 print(json.dumps({k:v for k,v in r.items() if k!='receipt'}),flush=True)
sys.exit(0 if rc==0 and proc.returncode==0 and err is None else 1)
