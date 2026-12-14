"""R5.5 A09 exact single lease server for the bounded Catalog matched pilot.
No legacy E67 dispatch; no model downloads, fit, or server reuse."""
import sys,pathlib,json,os,signal,subprocess,socket,time,select,hashlib,contextlib,fcntl
from native_execution import Registry,verify,audit,health,read,require,TOOLCHAIN,sha,lease,idle,headroom,stop
here=pathlib.Path(__file__).parent
out=pathlib.Path(sys.argv[1]);port=int(sys.argv[2]);protocol=read(pathlib.Path(sys.argv[3]))
require(protocol['schema']=='dh-r55-adapt04-eval/v1' and protocol['status']=='FROZEN_ADAPT04_MATCHED_EVAL' and protocol['caps']['gpuSeconds']==300 and protocol['caps']['serverLoads']==1 and protocol['heldout']=='NOT_READ','PROTOCOL')
require(out.is_dir() and not (out/'start.json').exists(),'NO_RETRY')
cfg=read(here/'native-execution-profiles.json');portfolio=read(here/'model-profiles.json');reg=Registry(cfg,portfolio);modelId=sys.argv[4];require(modelId=='gemma-4-12b','MODEL');p=reg.resolve(modelId);selected=next(x for x in protocol['models'] if x['id']==modelId)
require(p['identity']==selected['identity'] and p['bos']==selected['bos'] and p['autoBos']==selected['autoBos'],'IDENTITY');assets=verify(reg,[modelId]);asset=assets[modelId]
arm=sys.argv[5];require(arm in ['base','adapted'],'ARM');adapter=pathlib.Path.home()/'.cache/domain-harness/v01110/r55-adapt04-fit-02/adapter.gguf';require(sha(adapter)==protocol['adapterSHA256'],'ADAPTER_PIN')
def save(name,obj):
 (out/name).write_text(json.dumps(obj,indent=2)+'\n')
def interrupt(*a):raise TimeoutError('LEASE_DEADLINE_OR_SIGNAL')
for sig in [signal.SIGTERM,signal.SIGINT,signal.SIGHUP,signal.SIGALRM]:signal.signal(sig,interrupt)
@contextlib.contextmanager
def queued_admission():
 # Normal exclusive acquisition of the same ordered locks; no overrides.
 # Admission wait is outside the model execution budget and bounded by alarm.
 started=time.monotonic()
 with contextlib.ExitStack() as stack:
  signal.alarm(protocol['admissionWaitSeconds'])
  try:
   for path in [pathlib.Path.home()/'.cache/v100-shared-lease/lease.lock',pathlib.Path.home()/'.cache/domain-harness/v100-smoke.lock']:
    f=stack.enter_context(path.open('a'))
    fcntl.flock(f,fcntl.LOCK_EX)
   initial=idle()
  finally:signal.alarm(0)
  save('admission.json',{'waitSeconds':time.monotonic()-started,'normalExclusiveAcquisition':True})
  yield initial
status='BLOCKED';err=None;consumed=0;wall=None;final=None;initial=None;peak=None;margin=None;residency=None
try:
 with queued_admission() as initial:
  start=time.monotonic();consumed=1
  save('start.json',{'protocolSHA256':sha(pathlib.Path(sys.argv[3])),'initial':initial,'identity':p['identity']})
  # Leave cleanup allowance inside lease cap.
  signal.alarm(270)
  cmd=[asset['server'],'-m',asset['model'],'--host','127.0.0.1','--port',str(port),'--alias',modelId,'--no-ui','--device','CUDA0','--split-mode','none','--gpu-layers','all','--fit','off','--load-mode','none','--lazy-mode','off','--override-tensor',r'^token_embd\.weight$=CUDA0','--no-host','--ctx-size','4096','--parallel','1','--cache-type-k','f16','--cache-type-v','f16','--flash-attn','off','--no-context-shift','--reasoning','off','--threads','4','--log-verbosity','4']
  if arm=='adapted':cmd+=['--lora-scaled',str(adapter)+':1']
  save('args.json',cmd)
  env={k:v for k,v in os.environ.items() if not k.startswith('LLAMA_ARG_')};env.update(CUDA_VISIBLE_DEVICES='0',LD_LIBRARY_PATH=str(TOOLCHAIN/'lib')+':'+str(TOOLCHAIN/'lib64'))
  with (out/'gpu.csv').open('w') as gf,(out/'server.log').open('wb') as lf:
   monitor=subprocess.Popen(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits','-lms','100'],stdout=gf,stderr=subprocess.DEVNULL);proc=None
   try:
    proc=subprocess.Popen(cmd,stdout=lf,stderr=subprocess.STDOUT,env=env);health(proc,port)
    log=(out/'server.log').read_text(errors='replace');residency=audit(log,p,4096,1);import re;require(set(re.findall(r'tokenizer\.ggml\.add_bos_token\s+bool\s*=\s*(true|false)',log))=={str(p['autoBos']).lower()},'BOS_METADATA')
    print('READY '+json.dumps({'identity':p['identity'],'residency':residency,'protocolSHA256':sha(pathlib.Path(sys.argv[3]))}),flush=True)
    # EOF, STOP, timeout or server death stops the lease. Never leaves server running on disconnect.
    while True:
     require(proc.poll() is None,'SERVER_EXIT')
     ready,_,_=select.select([sys.stdin],[],[],1)
     if ready:
      line=sys.stdin.readline();require(line.strip()=='STOP','CONTROLLER_DISCONNECTED');status='CONTROLLER_STOP';break
   finally:
    signal.alarm(0)
    if proc:stop(proc)
    stop(monitor)
  samples=[int(x) for x in (out/'gpu.csv').read_text().splitlines() if x.strip().isdigit()]
  peak=max(samples,default=0);margin=headroom(initial,peak);final=idle();wall=time.monotonic()-start
  require(len(samples)>5 and margin>=1024 and wall<=300,'RESOURCE_GATE')
except Exception as e:err=type(e).__name__+': '+str(e);status='BLOCKED'
finally:
 signal.alarm(0)
 after=sha(pathlib.Path(asset['model']))
 if after!=p['identity']['modelSHA256']:err='BASE_DRIFT';status='BLOCKED'
 save('gpu-receipt.json',{'status':status,'error':err,'attempts':consumed,'identity':p['identity'],'protocolSHA256':sha(pathlib.Path(sys.argv[3])),'gpuWallSeconds':wall,'peakMiB':peak,'headroomMiB':margin,'initial':initial,'final':final,'residency':residency,'baseAfter':after,'files':{q.name:sha(q) for q in out.iterdir() if q.is_file() and q.name!='gpu-receipt.json'},'arm':arm,'adapterAfter':sha(adapter),'fitUpdates':0,'qualification':'NOT_QUALIFIED'})
 print('STOPPED '+json.dumps({'status':status,'error':err,'gpuWallSeconds':wall,'peakMiB':peak,'headroomMiB':margin}),flush=True)
sys.exit(0 if status=='CONTROLLER_STOP' and not err else 1)
