import subprocess,sys,json,pathlib,socket,select,time,os,hashlib,shlex
b=pathlib.Path(sys.argv[1]);rundir=pathlib.Path(sys.argv[2]);head=sys.argv[3];modelId=sys.argv[4]
ssh=['ssh','-o','BatchMode=yes','-o','ConnectTimeout=10','-o','ServerAliveInterval=5','-o','ServerAliveCountMax=3','-p','22022','cc@localhost']
remote='/home/cc/.cache/domain-harness/v01110/r55-residual01-model-diagnostic-'+modelId+'-01'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
files={'residual01-model-diagnostic-gpu-lease.py':b/'residual01-model-diagnostic-gpu-lease.py','residual01-model-diagnostic-protocol.json':b/'residual01-model-diagnostic-protocol.json'}
for name in ['native_execution.py','native-execution-profiles.json','model-profiles.json','m154_runtime.py','m154_mc03.py']:files[name]=b.parent/'model-processing'/name
# Stage exact byte copies; create new persistent attempt directory, never reuse previous run.
subprocess.run(ssh+['mkdir '+shlex.quote(remote)],check=True,timeout=15)
for name,p in files.items():
 subprocess.run(ssh+['cat > '+shlex.quote(remote+'/'+name)],input=p.read_bytes(),check=True,timeout=30)
expected={name:sha(p) for name,p in files.items()}
actual=subprocess.check_output(ssh+['cd '+remote+'; sha256sum '+ ' '.join(shlex.quote(x) for x in files)],text=True,timeout=30)
assert dict((n,h) for h,n in (x.split() for x in actual.splitlines()))==expected
with socket.socket() as s:s.bind(('127.0.0.1',0));local=s.getsockname()[1]
remote_port=39337
cmd=['ssh','-o','BatchMode=yes','-o','ConnectTimeout=10','-o','ServerAliveInterval=5','-o','ServerAliveCountMax=3','-o','ExitOnForwardFailure=yes','-p','22022','-L',f'127.0.0.1:{local}:127.0.0.1:{remote_port}','cc@localhost',f'cd {remote}; PYTHONDONTWRITEBYTECODE=1 python3 -u residual01-model-diagnostic-gpu-lease.py {remote} {remote_port} residual01-model-diagnostic-protocol.json {modelId}']
err=(rundir/'ssh-stderr.log').open('wb')
proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,text=False,bufsize=0)
ready=None;err_reason=None;controller_exit=None;lines=[]
try:
 deadline=time.monotonic()+245
 while time.monotonic()<deadline:
  rs,_,_=select.select([proc.stdout],[],[],1)
  if not rs:
   if proc.poll() is not None:break
   continue
  line=proc.stdout.readline().decode(errors='replace')
  if not line:break
  lines.append(line);print(line.rstrip(),flush=True)
  if line.startswith('READY '):ready=json.loads(line[6:]);break
 assert ready is not None,'NO_READY'
 assert ready['protocolSHA256']==sha(files['residual01-model-diagnostic-protocol.json'])
 assert ready['identity']==next(x['identity'] for x in json.loads(files['residual01-model-diagnostic-protocol.json'].read_text())['models'] if x['id']==modelId)
 (rundir/'gpu-ready.json').write_text(json.dumps(ready,indent=2)+'\n')
 result=subprocess.run(['node',str(b/'residual01-model-diagnostic-controller.mjs'),str(local),str(rundir/'residual01-model-diagnostic-actual.jsonl'),head,modelId],timeout=260)
 controller_exit=result.returncode
except Exception as e:err_reason=type(e).__name__+': '+str(e);print(err_reason,flush=True)
finally:
 if proc.poll() is None:
  try:proc.stdin.write(b'STOP\n');proc.stdin.flush();proc.stdin.close()
  except (BrokenPipeError,OSError):pass
  try:proc.wait(timeout=40)
  except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
 for line in proc.stdout.read().decode(errors='replace').splitlines():lines.append(line+'\n');print(line,flush=True)
 err.close()
 (rundir/'gpu-control.log').write_text(''.join(lines))
for n in ['gpu-receipt.json','admission.json','start.json','args.json','gpu.csv','server.log']:
 try:
  data=subprocess.check_output(ssh+['cat '+shlex.quote(remote+'/'+n)],timeout=20);(rundir/n).write_bytes(data)
 except Exception as e: print('READBACK',n,str(e),flush=True)
receipt=json.loads((rundir/'gpu-receipt.json').read_text()) if (rundir/'gpu-receipt.json').exists() else None
if receipt:
 for n in ['admission.json','start.json','args.json','gpu.csv','server.log']:
  if n in receipt['files']:assert sha(rundir/n)==receipt['files'][n]
result={'controllerExit':controller_exit,'leaseExit':proc.returncode,'error':err_reason,'remoteAttempt':remote,'stagedSHA256':expected,'receipt':receipt,'journalExists':(rundir/'residual01-model-diagnostic-actual.jsonl').is_file()}
(rundir/'orchestration-receipt.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k!='receipt'}),flush=True)
sys.exit(0 if controller_exit==0 and proc.returncode==0 and not err_reason and receipt else 1)
