import sys
sys.path.insert(0,"python")
import asyncio,sys,os,time,collections,json
from tests.cli.helpers import _run_concurrent
from domain_harness.cli._element import _Execution as X
import _winapi
from tests.cli import helpers
if "detach" in sys.argv:
 import subprocess
 subprocess.CREATE_NO_WINDOW=subprocess.DETACHED_PROCESS
if "fast" in sys.argv:
 helpers.PY_SCRIPTS["both"]='import os,sys;os.write(1,sys.argv[1].encode());os.write(2,sys.argv[2].encode());os._exit(int(sys.argv[3]))'
if "fast" in sys.argv:
 orig=helpers.py_argv
 helpers.py_argv=lambda *args: ["-I","-S",*orig(*args)]
stats=collections.Counter()
def inspect(p):
 raw=getattr(p._transport,"_proc",None)
 if raw is None:return "no_handle"
 try:return [_winapi.WaitForSingleObject(int(raw._handle),0),_winapi.GetExitCodeProcess(int(raw._handle)),raw.returncode]
 except Exception as e:return repr(e)
def observe(name):
 old=getattr(X,name)
 def wrap(self,*args):
  p=self.proc
  events.append([round((time.monotonic()-t)*1000,2),p.pid,self.args[-2],name,p.returncode,self.size,inspect(p),*args])
  return old(self,*args)
 setattr(X,name,wrap)
for name in ('_setup','stop','terminate','_on_grace_timeout','finish'):observe(name)
async def main():
 global t,events
 for i in range(int(sys.argv[1])):
  events=[];t=time.monotonic()
  rs=await asyncio.gather(*(_run_concurrent(dict(timeoutMs=5000,maxOutputBytes=5)) for j in range(int(sys.argv[2]))))
  if i==0:print([e for e in events if e[2]=='xyz'][:4])
  for r in rs:
   k=tuple(str(x.get('value',x.get('reason'))) for x in r)
   stats[k]+=1
   if k!=('abc','CLI_OUTPUT_LIMIT','abc') and stats[k]<3:print(json.dumps([i,k,[e for e in events if e[1]==next((a[1] for a in events if a[3]=="finish" and a[-1]=="CLI_REAP_TIMEOUT"),-1)]]),flush=True)
  print(i,stats,round(time.monotonic()-t,2),0,flush=True)
asyncio.run(main())
