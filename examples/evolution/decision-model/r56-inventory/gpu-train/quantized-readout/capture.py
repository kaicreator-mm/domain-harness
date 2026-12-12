"""Bounded native last-token embedding capability and representation comparison."""
import pathlib,sys,json,contextlib,fcntl,subprocess,time,os,socket,math,signal,re
P=pathlib.Path
base=P.home()/'.cache/domain-harness/v01110'
sys.path.insert(0,str(base/'r55-gemma-pilot64-gemma-4-12b-05'))
from native_execution import Registry,verify,audit,health,read,require,TOOLCHAIN,sha,idle,headroom,stop,post,save
def main():
 model,out=sys.argv[1],P(sys.argv[2])
 require(model in ('minicpm5-2b','gemma-4-12b','minicpm5-15b-a2.5b'),'MODEL')
 root=P(__file__).resolve().parent.parent
 src=root/'repair-transfer/train.jsonl';require(sha(src)=='79f64451db215899b55c889c1fb7e927337937ab23147ed4f255b1359b68e48d','SOURCE')
 rows=[json.loads(l) for l in src.read_text().splitlines()];require(len(rows)==514,'ROWS')
 regdir=base/'r55-gemma-pilot64-gemma-4-12b-05'
 for name,h in [('native_execution.py','3ad2cca90fc37b1b17ad61e2dbd903e752efc1011dfc523111a52bcf2e820f8e'),('m154_runtime.py','f4c1fd52c8eafe22b562751f1ac252347979162489039589a75218a85d368d19'),('model-profiles.json','0d09e552967ad327cd9f604abb02b8dd833c8cc9dd5b4c663cdcc30f158c69d4'),('native-execution-profiles.json','5c7d8bfe6a34070bce3dd5a6edabeb855c4c7b3eab259005fbd64bab0ddd18c9')]:
    require(sha(regdir/name)==h,'REGISTRY_PIN')
 reg=Registry(read(regdir/'native-execution-profiles.json'),read(regdir/'model-profiles.json'));p=reg.resolve(model);a=verify(reg,[model])[model]
 def interrupt(*args):raise TimeoutError('BOUNDED_STOP')
 for sig in (signal.SIGTERM,signal.SIGINT,signal.SIGALRM):signal.signal(sig,interrupt)
 with contextlib.ExitStack() as es:
    for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
        f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
    initial=idle();start=time.monotonic()
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    cmd=[a['server'],'-m',a['model'],'--host','127.0.0.1','--port',str(port),'--alias',model,'--no-ui','--device','CUDA0','--split-mode','none','--gpu-layers','all','--fit','off','--load-mode','none','--lazy-mode','off','--override-tensor',r'^token_embd\.weight$=CUDA0','--no-host','--ctx-size','4096','--parallel','1','--cache-type-k','f16','--cache-type-v','f16','--flash-attn','off','--no-context-shift','--reasoning','off','--threads','4','--log-verbosity','4','--embedding','--pooling','last']
    save(out/'args.json',cmd);env={k:v for k,v in os.environ.items() if not k.startswith('LLAMA_ARG_')};env.update(CUDA_VISIBLE_DEVICES='0',LD_LIBRARY_PATH=str(TOOLCHAIN/'lib')+':'+str(TOOLCHAIN/'lib64'))
    proc=mon=None;vectors=[];dim=None;t=0.;signal.alarm(850)
    try:
      with (out/'gpu.csv').open('w') as gf,(out/'server.log').open('wb') as lf:
        mon=subprocess.Popen(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits','-lms','100'],stdout=gf,stderr=subprocess.DEVNULL)
        proc=subprocess.Popen(cmd,stdout=lf,stderr=subprocess.STDOUT,env=env)
        health(proc,port);res=audit((out/'server.log').read_text(errors='replace'),p,4096,1)
        def vector(q):
            z=post(port,'/v1/embeddings',{'model':model,'input':q,'encoding_format':'float'})
            require(len(z['data'])==1,'EMBEDDING_COUNT');v=z['data'][0]['embedding']
            require(isinstance(v,list) and 128<=len(v)<=16384 and all(type(x) in (int,float) and math.isfinite(x) for x in v),'VECTOR')
            require(.99<=math.sqrt(sum(x*x for x in v))<=1.01,'L2_NORMALIZATION');return v
        for i,r in enumerate(rows):
            t0=time.monotonic();v=vector(r['question']);t+=time.monotonic()-t0
            if dim is None:dim=len(v)
            require(len(v)==dim,'DIMENSION')
            vectors.append({'id':r['id'],'embedding':v})
            if (i+1)%64==0:print(model,'captured',i+1,flush=True)
        require(len(vectors)==514,'COUNT')
    finally:
      signal.alarm(0)
      if proc:stop(proc)
      if mon:stop(mon)
    final=idle();samples=[int(x) for x in (out/'gpu.csv').read_text().splitlines() if x.strip().isdigit()]
    peak=max(samples,default=0);require(len(samples)>5 and headroom(initial,peak)>=1024 and time.monotonic()-start<=900,'RESOURCE')
    require(sha(P(a['model']))==p['identity']['modelSHA256'],'MODEL_DRIFT')
    fp=out/'features.json';save(fp,vectors)
    save(out/'receipt.json',{'model':model,'modelIdentity':p['identity'],'scope':'RAW_QUESTION_LAST_POOL_NORMALIZED_RESEARCH','rows':514,'dimension':dim,'sourceSHA256':sha(src),'featureSHA256':sha(fp),'inferenceSeconds':t,'peakMiB':peak,'residency':res,'final':final})
    print(model,'COMPLETE',dim,t,peak,flush=True)
if __name__=='__main__':main()
