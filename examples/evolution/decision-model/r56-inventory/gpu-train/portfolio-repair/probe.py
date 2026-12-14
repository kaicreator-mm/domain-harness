import pathlib,sys,json,contextlib,fcntl,subprocess,time,os,socket,signal,re,itertools,hashlib,collections
P=pathlib.Path;root=P(__file__).resolve().parent;base=P.home()/'.cache/domain-harness/v01110'
sys.path.insert(0,str(base/'r55-gemma-pilot64-gemma-4-12b-05'))
from native_execution import Registry,audit,health,read,require,TOOLCHAIN,sha,idle,headroom,stop,post,save
sys.path.insert(0,str(root.parent/'repair-transfer'))
from metrics import FIELDS,score,parse_text
def main():
 model,out=sys.argv[1],P(sys.argv[2]);require(model in ('gemma-4-12b','minicpm5-15b-a2.5b'),'MODEL')
 prior=base/'r56-runtime-requalification02/actual';require(sha(prior/'audit.json')=='9e546391307d981e6127582ffee1eda36f5fe6a0bc43aa516f7fbfe14bfd52b8' and sha(prior/'receipt.json')=='e2d01845ecf3168f7650bd6881686a6ea415f50c4f584f0e594c4fd7be1d3b6a','WITNESS_PIN')
 au=read(prior/'audit.json');require(read(prior/'receipt.json')['status']=='SCOPED_2B_HISTORICAL_WITNESS_PASS','WITNESS')
 regdir=base/'r55-gemma-pilot64-gemma-4-12b-05'
 for n,h in [('native_execution.py','3ad2cca90fc37b1b17ad61e2dbd903e752efc1011dfc523111a52bcf2e820f8e'),('m154_runtime.py','f4c1fd52c8eafe22b562751f1ac252347979162489039589a75218a85d368d19'),('model-profiles.json','0d09e552967ad327cd9f604abb02b8dd833c8cc9dd5b4c663cdcc30f158c69d4'),('native-execution-profiles.json','5c7d8bfe6a34070bce3dd5a6edabeb855c4c7b3eab259005fbd64bab0ddd18c9')]:require(sha(regdir/n)==h,'PROFILE_PIN')
 reg=Registry(read(regdir/'native-execution-profiles.json'),read(regdir/'model-profiles.json'));p=reg.resolve(model);ident=p['identity'];rt=base/reg.runtime['relativeDir'];server=rt/reg.runtime['server'];mp=base/p['path'];link=rt/'linkage-01.json'
 env={k:v for k,v in os.environ.items() if not k.startswith('LLAMA_ARG_')};env.update(CUDA_VISIBLE_DEVICES='0',LD_LIBRARY_PATH=str(TOOLCHAIN/'lib')+':'+str(TOOLCHAIN/'lib64'))
 def check():
    require(mp.stat().st_size==ident['bytes'] and sha(mp)==ident['modelSHA256'] and sha(server)==ident['serverSHA256'] and sha(link)==ident['linkageReceiptSHA256'] and sha(rt/'source.tar.gz')==reg.runtime['archiveSHA256'] and sha(rt/'build-01.json')==reg.runtime['buildSHA256'],'ASSETS')
    require(sha(P('/lib64/ld-linux-x86-64.so.2'))==au['loaderSHA256'],'LOADER')
    z=subprocess.check_output(['ldd','-r',str(server)],env=env,text=True,timeout=25);require('not found' not in z and 'undefined symbol' not in z,'RELOC')
    paths=set(re.findall(r'=>\s+(/\S+)\s+\(',z));require(paths==set(au['serverLibraries']) and all(sha(P(k))==v for k,v in au['serverLibraries'].items()),'AUDITED_LINKAGE')
 check()
 w=base/'r56-portfolio-witness01'/model/'receipt.json'
 wp={'gemma-4-12b':'e8bbda9d93d323a1c9545a808a7684899f46ca6f699ad958022e52e68405290b','minicpm5-15b-a2.5b':'1a3942d09b704f3228b3ad3b69eac497996939c20711e7ac002426e0cb5fb9ac'}
 require(sha(w)==wp[model] and read(w)['exact']==8,'CHAT_WITNESS')
 src=root.parent/'repair-transfer/train.jsonl';require(sha(src)=='79f64451db215899b55c889c1fb7e927337937ab23147ed4f255b1359b68e48d','SOURCE')
 rows=[json.loads(l) for l in src.read_text().splitlines()]
 sp=base/'r56-gpu-train-f0cb1ebdf5e2/sample-efficiency/summary.json';require(sha(sp)=='0152f8c3dde8e4ea4f6fa971cc39b00951f40923d6cb38e01bd4b33196a15cfc','SPLIT')
 split=read(sp);tg=set(split['trainGroups']);hg=set(split['heldGroups']);require(len(hg)==63 and tg.isdisjoint(hg),'GROUPS')
 # All 126 existing held rows; no examples or labels in request.
 cases=[r for r in rows if r['group'] in hg];require(len(cases)==126,'ROWS')
 system='Classify the requested repair quote intake information, not actual repairs or quote approval. Return JSON with focus (a list from tenant_scope, service_identity, quote_amount, inspection_status, rule_source, rule_validity), or ask=true and empty focus if the requested information is unclear. Never infer actual facts, approve a quote, or authorize a repair.'
 # Exact legal state enumeration; no reference-derived constraints.
 states=[{'ask':True,'focus':[]}]+[{'ask':False,'focus':[f for f,v in zip(FIELDS,b) if v]} for b in itertools.product((0,1),repeat=6) if any(b)]
 grammar='root ::= '+ ' | '.join(json.dumps(json.dumps(v,separators=(',',':'))) for v in states)
 save(out/'protocol.json',{'scope':'TRAIN_SOURCE_GROUP_HOLDOUT_NOT_INDEPENDENT','sourceSHA256':sha(src),'splitSHA256':sha(sp),'witnessSHA256':sha(w),'ids':[r['id'] for r in cases],'system':system,'grammar':grammar,'temperature':0,'seed':154,'max_tokens':96})
 def interrupt(*_):raise TimeoutError('BOUNDED_STOP')
 for s in (signal.SIGTERM,signal.SIGINT,signal.SIGALRM):signal.signal(s,interrupt)
 with contextlib.ExitStack() as es:
    for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
        f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
    initial=idle();t=time.monotonic()
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    cmd=[str(server),'-m',str(mp),'--host','127.0.0.1','--port',str(port),'--alias',model,'--no-ui','--device','CUDA0','--split-mode','none','--gpu-layers','all','--fit','off','--load-mode','none','--lazy-mode','off','--override-tensor',r'^token_embd\.weight$=CUDA0','--no-host','--ctx-size','4096','--parallel','1','--cache-type-k','f16','--cache-type-v','f16','--flash-attn','off','--no-context-shift','--reasoning','off','--threads','4','--log-verbosity','4']
    save(out/'args.json',cmd);proc=mon=None;results=[];signal.alarm(870)
    try:
        with (out/'gpu.csv').open('w') as gf,(out/'server.log').open('wb') as lf:
            mon=subprocess.Popen(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits','-lms','100'],stdout=gf,stderr=subprocess.DEVNULL)
            proc=subprocess.Popen(cmd,stdout=lf,stderr=subprocess.STDOUT,env=env);health(proc,port);res=audit((out/'server.log').read_text(errors='replace'),p,4096,1)
            for c in cases:
                q={'messages':[{'role':'system','content':system},{'role':'user','content':c['question']}],'temperature':0,'seed':154,'max_tokens':96,'stream':False,'chat_template_kwargs':{'enable_thinking':False},'grammar':grammar}
                start=time.monotonic();z=post(port,'/v1/chat/completions',q);sec=time.monotonic()-start
                v=z['choices'][0];pred=parse_text(v['message']['content'])
                require(type(z['usage']['prompt_tokens']) is int and 0<z['usage']['prompt_tokens']<=4096 and type(z['usage']['completion_tokens']) is int and 0<z['usage']['completion_tokens']<=96,'TOKEN_BUDGET')
                results.append({'id':c['id'],'prediction':pred,'response':z,'seconds':sec})
                save(out/'actual.json',results)
                if len(results)%16==0:print(model,'rows',len(results),flush=True)
    finally:
        signal.alarm(0)
        if proc:stop(proc)
        if mon:stop(mon)
    final=idle();wall=time.monotonic()-t
 peak=max(int(x) for x in (out/'gpu.csv').read_text().splitlines() if x.strip().isdigit());require(len(results)==126 and headroom(initial,peak)>=1024 and final['usedMiB']==0 and wall<=900,'RESOURCE')
 check()
 metrics=score(cases,{r['id']:r['prediction'] for r in results})
 save(out/'receipt.json',{'status':'SCOPED_REPAIR_CHAT_RESEARCH_COMPLETE','model':model,'rows':126,'metrics':metrics,'wallSeconds':wall,'peakMiB':peak,'final':final,'residency':res,'modelIdentity':ident,'sourceSHA256':sha(src),'splitSHA256':sha(sp),'actualSHA256':sha(out/'actual.json'),'protocolSHA256':sha(out/'protocol.json')})
 print(model,metrics['counts'],wall,peak,flush=True)
if __name__=='__main__':main()
