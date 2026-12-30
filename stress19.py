import sys
sys.path.insert(0,"python")
import asyncio,sys,os,time,collections,json
from tests.cli.helpers import _run_concurrent
from domain_harness.cli._element import _Execution as X
stats=collections.Counter()
def observe(name):
 old=getattr(X,name)
 def wrap(self,*args):
  p=self.proc
  events.append([round((time.monotonic()-t)*1000,2),p.pid,self.args[-2],name,p.returncode,self.size,*args])
  return old(self,*args)
 setattr(X,name,wrap)
for name in ('_setup','stop','_on_grace_timeout','finish'):observe(name)
async def main():
 global t,events
 for i in range(int(sys.argv[1])):
  events=[];t=time.monotonic()
  rs=await asyncio.gather(*(_run_concurrent(dict(timeoutMs=5000,maxOutputBytes=5)) for j in range(int(sys.argv[2]))))
  for r in rs:
   k=tuple(str(x.get('value',x.get('reason'))) for x in r)
   stats[k]+=1
   if k!=('abc','CLI_OUTPUT_LIMIT','abc') and stats[k]<3:print(json.dumps([i,k,[e for e in events if e[3]=="_on_grace_timeout" or (e[3]=="finish" and e[-1] not in (None,"CLI_OUTPUT_LIMIT"))]]),flush=True)
  print(i,stats,round(time.monotonic()-t,2),0,flush=True)
asyncio.run(main())
