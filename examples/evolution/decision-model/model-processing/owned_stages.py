"""E66 controller-owned subprocess lifecycle kernel; no dispatch or lease authority."""
import contextlib,json,pathlib,signal,subprocess,threading,time,urllib.request
from native_execution import opener,require
from staged_transport import StageExchange
from m154_runtime import atomic as save

class WorkDeadline(TimeoutError):pass

@contextlib.contextmanager
def absolute_deadline(seconds):
 require(threading.current_thread() is threading.main_thread(),"MAIN_THREAD_REQUIRED")
 require(type(seconds) in (int,float) and 0<seconds<=120,"WORK_BUDGET")
 require(signal.getitimer(signal.ITIMER_REAL)==(0.0,0.0),"EXISTING_TIMER")
 previous=signal.getsignal(signal.SIGALRM)
 def expired(*_):raise WorkDeadline("ABSOLUTE_WORK_DEADLINE")
 signal.signal(signal.SIGALRM,expired)
 try:
  signal.setitimer(signal.ITIMER_REAL,seconds)
  yield
 finally:
  signal.setitimer(signal.ITIMER_REAL,0)
  signal.signal(signal.SIGALRM,previous)

def wait_ready(proc,port):
 while True:
  require(proc.poll() is None,"CHILD_EXIT_BEFORE_READY")
  try:
   with opener.open(f"http://127.0.0.1:{port}/health",timeout=.1) as r:
    if json.loads(r.read(4096)).get("status")=="ok":
     require(proc.poll() is None,"CHILD_EXIT_AFTER_READY");return
  except WorkDeadline:raise
  except (OSError,ValueError):pass
  time.sleep(.02)

def cleanup_owned(proc):
 if proc is None:return {"started":False,"reaped":True,"exitCode":None,"escalated":False}
 escalated=False
 if proc.poll() is None:
  proc.terminate()
  try:proc.wait(timeout=1)
  except subprocess.TimeoutExpired:
   escalated=True;proc.kill();proc.wait(timeout=1)
 return {"started":True,"reaped":proc.poll() is not None,"exitCode":proc.returncode,"escalated":escalated}

def run_owned_stages(argv,port,profile,context,out,max_tokens,stage_seconds,work_seconds,propose,prepare_draft):
 """Trusted controller must own argv, endpoint, assets, lease and guard.
 prepare_draft receives proposal response; return None to stop, or a guarded draft request.
 No actual model/SDK authorization is inferred from this function."""
 require(type(argv) is list and argv and all(type(x) is str and x for x in argv),"ARGV")
 require(type(port) is int and 0<port<65536,"PORT")
 require(callable(prepare_draft),"GUARD_CALLBACK")
 out=pathlib.Path(out);out.mkdir();started=time.monotonic();proc=None;exchange=None
 result={"status":"BLOCKED","error":None,"qualification":"NOT_QUALIFIED","authority":"NONE","stageResponses":0}
 try:
  with absolute_deadline(work_seconds):
   with (out/"child.log").open("wb") as log:
    proc=subprocess.Popen(argv,stdout=log,stderr=subprocess.STDOUT,shell=False)
    wait_ready(proc,port)
    exchange=StageExchange(port,profile,context,out/"stages",max_tokens,stage_seconds)
    response=exchange.exchange("PROPOSE",propose);result["stageResponses"]=1
    request=prepare_draft(response)
    if request is None:
     result["status"]="STOPPED_BY_CONTROLLER"
    else:
     require(proc.poll() is None,"CHILD_EXIT_BEFORE_DRAFT")
     exchange.exchange("DRAFT",request);result["stageResponses"]=2
     result["status"]="STAGES_TRANSPORT_COMPLETE"
 except Exception as e:
  result.update(status="BLOCKED",error=type(e).__name__+": "+str(e))
 finally:
  result["workWallSeconds"]=time.monotonic()-started
  result["generationAttempts"]=exchange.generation_attempts if exchange else 0
  clean_start=time.monotonic()
  try:result["cleanup"]=cleanup_owned(proc)
  except Exception as e:result.update(status="BLOCKED_CLEANUP",cleanup={"reaped":False,"error":str(e)})
  result["cleanupWallSeconds"]=time.monotonic()-clean_start
  save(out/"lifecycle.json",result)
 return result
