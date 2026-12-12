"""Scoped requalification of unchanged 2B GGUF historical scorer after OS update."""
import pathlib,json,hashlib,os,subprocess,re,time,contextlib,fcntl,signal,sys
P=pathlib.Path;here=P(__file__).resolve().parent
base=P.home()/'.cache/domain-harness/v01110';rt=base/'m154-minicpm5-runtime'
sys.path.insert(0,str(base/'r55-gemma-pilot64-gemma-4-12b-05'))
from native_execution import idle,stop,TOOLCHAIN,headroom
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
    for x in iter(lambda:f.read(1024*1024),b''):h.update(x)
 return h.hexdigest()
def need(x,msg):
 if not x:raise ValueError(msg)
def save(p,x):p.write_text(json.dumps(x,indent=2)+'\n')
def main():
 out=P(sys.argv[1]);out.mkdir()
 old=base/'r55-adapt08-shared-01';historical=json.loads((here/'historical-witness.json').read_bytes())
 need(historical['rows']==192 and historical['scope']=='BOUNDED_HISTORICAL_RUNTIME_REQUALIFICATION_ONLY','SCOPE')
 for n,h in historical['historicalPins'].items():need(sha(old/n)==h,'HISTORICAL_PIN:'+n)
 model=base/'tm02-dense-acquisition/minicpm5-2b/MiniCPM5-2B-Q4_K_M.gguf';server=rt/'build-sm70/bin/llama-server';link=rt/'linkage-01.json';scorer=old/'scorer'
 pins={model:'ec2d5801640099e97d8d7e8003ad4d81f336e757811f03a26173dddf386602fd',server:'b01c68df73e1d48b63e8f03c8ce161e47a256fff505ecf68909ba0be91a5f147',link:'e7bd050a6d486f2d325777ba2ce85356fbae6df624dee4f7917b9ea7a1ada75b'}
 for f,h in pins.items():need(sha(f)==h,'ASSET')
 env={k:v for k,v in os.environ.items() if not k.startswith('LLAMA_ARG_')};env.update(CUDA_VISIBLE_DEVICES='0',LD_LIBRARY_PATH=str(TOOLCHAIN/'lib')+':'+str(TOOLCHAIN/'lib64'))
 se={**env,'LD_LIBRARY_PATH':str(server.parent)+':'+env['LD_LIBRARY_PATH']}
 expected=json.loads(link.read_bytes())['librarySha256']
 def libs(exe,e):
    z=subprocess.run(['ldd','-r',str(exe)],env=e,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=25,check=True).stdout
    need('not found' not in z and 'undefined symbol' not in z,'RELOCATION')
    paths=set(re.findall(r'=>\s+(/\S+)\s+\(',z));return {k:sha(P(k)) for k in sorted(paths)}
 a=libs(server,env);b=libs(scorer,se)
 need(set(a)==set(expected),'PATH_DRIFT')
 changes={k:{'old':expected[k],'new':v} for k,v in a.items() if expected[k]!=v}
 names={'libm.so.6','libc.so.6','libdl.so.2','libpthread.so.0','librt.so.1'}
 need({P(k).name for k in changes}==names,'CHANGE_SCOPE')
 need(all(k in a and a[k]==v for k,v in b.items() if k in expected),'SCORER_LIBRARY')
 pkg=subprocess.check_output(['dpkg-query','-W','-f=${Version} ${Status}','libc6:amd64'],text=True)
 need(pkg=='2.43-2ubuntu2.8 install ok installed','PACKAGE')
 verify=subprocess.check_output(['dpkg','-V','libc6:amd64','libc-bin'],text=True);need(not verify.strip(),'PACKAGE_VERIFY')
 hist=subprocess.check_output(['grep','-E',' upgrade (libc6:amd64|libc-bin:amd64) 2.43-2ubuntu2.7 2.43-2ubuntu2.8','/var/log/dpkg.log'],text=True);need(len(hist.splitlines())==2,'PACKAGE_HISTORY')
 loader=P('/lib64/ld-linux-x86-64.so.2');audit={'status':'SCOPED_WITNESS_ENTRY','changed':changes,'serverLibraries':a,'scorerLibraries':b,'loaderSHA256':sha(loader),'package':pkg,'packageHistory':hist,'historicalLinkageSHA256':sha(link)}
 save(out/'audit.json',audit)
 meta=json.loads((old/'render/render-meta.json').read_bytes());lines=(old/'render/manifest.txt').read_text().splitlines();need(len(meta)==192 and len(lines)==384,'ROWS')
 for i,m in enumerate(meta):
    k,q=lines[2*i:2*i+2];need(k==m['captureId'] and sha(old/q)==m['promptSHA256'],'HISTORICAL_INPUT')
 def interrupt(*_):raise TimeoutError('BOUNDED_STOP')
 for sig in (signal.SIGTERM,signal.SIGINT,signal.SIGALRM):signal.signal(sig,interrupt)
 with contextlib.ExitStack() as es:
    for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
        f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
    initial=idle();t=time.monotonic();proc=mon=None;signal.alarm(110)
    try:
        with (out/'gpu.csv').open('w') as g,(out/'native.log').open('wb') as l:
            mon=subprocess.Popen(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits','-lms','100'],stdout=g,stderr=subprocess.DEVNULL)
            proc=subprocess.Popen([str(scorer),str(model),str(old/'render/manifest.txt'),str(out/'features.bin'),str(out/'scores.tsv')],cwd=old,env=se,stdout=l,stderr=subprocess.STDOUT)
            need(proc.wait(timeout=95)==0,'WITNESS_EXIT')
    finally:
        signal.alarm(0)
        if proc:stop(proc)
        if mon:stop(mon)
    final=idle();wall=time.monotonic()-t
 log=(out/'native.log').read_text(errors='replace')
 weights=re.findall(r'(\S+)\s+model buffer size\s*=\s*([\d.]+)\s*MiB',log)
 same={k:sha(out/k)==historical['historicalPins']['base/'+k] for k in ('features.bin','scores.tsv')}
 peak=max(int(x) for x in (out/'gpu.csv').read_text().splitlines() if x.strip().isdigit())
 need('SCORE_ROWS=192' in log and re.search(r'offloaded\s+43/43\s+layers to GPU',log) and weights and all(n=='CUDA0' or float(v)==0 for n,v in weights),'RESIDENCY')
 need(all(same.values()) and final['usedMiB']==0 and wall<=120 and headroom(initial,peak)>=1024,'EXACT_WITNESS')
 need(libs(server,env)==a and libs(scorer,se)==b and sha(loader)==audit['loaderSHA256'] and all(sha(f)==h for f,h in pins.items()),'POST_PIN')
 result={'status':'SCOPED_2B_HISTORICAL_WITNESS_PASS','rows':192,'byteExact':same,'peakMiB':peak,'wallSeconds':wall,'initial':initial,'final':final,'auditSHA256':sha(out/'audit.json'),'historicalProtocolSHA256':sha(here/'historical-witness.json'),'featuresSHA256':sha(out/'features.bin'),'scoresSHA256':sha(out/'scores.tsv'),'scope':'HISTORICAL_SCORER_ONLY_NO_NEW_MODEL_QUALIFICATION'}
 save(out/'receipt.json',result);print(json.dumps(result),flush=True)
if __name__=='__main__':main()
