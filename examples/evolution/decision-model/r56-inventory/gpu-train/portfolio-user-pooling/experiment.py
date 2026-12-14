"""Serial native GGUF capture and actual fit of frozen-body decision heads.
Same archived panel, no generated tokens or new generalization qualification."""
import pathlib,sys,json,contextlib,fcntl,subprocess,time,os,re,signal
P=pathlib.Path;root=P(__file__).resolve().parent;base=P.home()/'.cache/domain-harness/v01110'
regdir=base/'r55-gemma-pilot64-gemma-4-12b-05'
sys.path.insert(0,str(regdir))
from native_execution import Registry,audit,read,require,TOOLCHAIN,sha,idle,headroom,stop,save
import numpy as np
def main():
    out=P(sys.argv[1]);t=time.monotonic()
    for n,h in [('native_execution.py','3ad2cca90fc37b1b17ad61e2dbd903e752efc1011dfc523111a52bcf2e820f8e'),('m154_runtime.py','f4c1fd52c8eafe22b562751f1ac252347979162489039589a75218a85d368d19'),('model-profiles.json','0d09e552967ad327cd9f604abb02b8dd833c8cc9dd5b4c663cdcc30f158c69d4'),('native-execution-profiles.json','5c7d8bfe6a34070bce3dd5a6edabeb855c4c7b3eab259005fbd64bab0ddd18c9')]:require(sha(regdir/n)==h,'PROFILE_PIN')
    reg=Registry(read(regdir/'native-execution-profiles.json'),read(regdir/'model-profiles.json'));rt=base/reg.runtime['relativeDir'];lib=rt/'build-sm70/bin';src=rt/'llama.cpp-e18d1b21505423004e48b85403e3c699407e97c1'
    prior=base/'r56-runtime-requalification02/actual';require(sha(prior/'audit.json')=='9e546391307d981e6127582ffee1eda36f5fe6a0bc43aa516f7fbfe14bfd52b8','AUDIT_PIN');au=read(prior/'audit.json')
    require(sha(rt/'source.tar.gz')==reg.runtime['archiveSHA256'] and sha(rt/'build-01.json')==reg.runtime['buildSHA256'] and sha(P('/lib64/ld-linux-x86-64.so.2'))==au['loaderSHA256'],'RUNTIME')
    env={k:v for k,v in os.environ.items() if not k.startswith('LLAMA_ARG_')};env.update(CUDA_VISIBLE_DEVICES='0',LD_LIBRARY_PATH=str(lib)+':'+str(TOOLCHAIN/'lib')+':'+str(TOOLCHAIN/'lib64'))
    require(sha(lib/'llama-server')==reg.resolve('minicpm5-2b')['identity']['serverSHA256'] and sha(rt/'linkage-01.json')==reg.resolve('minicpm5-2b')['identity']['linkageReceiptSHA256'],'RUNTIME_ID')
    z=subprocess.check_output(['ldd','-r',str(lib/'llama-server')],env=env,text=True,timeout=25);require('not found' not in z and 'undefined symbol' not in z,'RELOC')
    paths=set(re.findall(r'=>\s+(/\S+)\s+\(',z));require(paths==set(au['serverLibraries']) and all(sha(P(k))==v for k,v in au['serverLibraries'].items()),'AUDITED_LINKAGE')
    binary=out/'capture';cmd=['g++','-std=c++17','-O2','-I'+str(src/'include'),'-I'+str(src/'ggml/include'),str(root/'capture.cpp'),'-L'+str(lib),'-Wl,-rpath,'+str(lib),'-lllama','-lggml','-lggml-base','-o',str(binary)]
    with (out/'build.log').open('w') as f:subprocess.run(cmd,env=env,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=45)
    z=subprocess.check_output(['ldd','-r',str(binary)],env=env,text=True,timeout=25);require('not found' not in z and 'undefined symbol' not in z,'CAPTURE_LINK')
    used=set(re.findall(r'=>\s+(/\S+)\s+\(',z));require(used<=paths and all(sha(P(k))==au['serverLibraries'][k] for k in used),'CAPTURE_LIBS')
    data=base/'r56-education-typed-route01';pins={'fit.json':'0c5f3b8425b150704153fc0b5300fbecd9ee0c4d85822a4313887a44a76358bb','cal.json':'dcc16d65567d92428271aa00a696bd9443b45410f181d6f37ca0a0de0d7349ef','dev.json':'1275b8647d57c3f314ddcb46a7d30026a643dc6928037098791537ea297f7931','dev-scenarios.json':'fb6f67d6b506dc05dc1b70ab47816b268b2b6816b6f2e16e02754a5ee65223e1'}
    for n,v in pins.items():require(sha(data/n)==v,'DATA_PIN')
    fit,cal,dev=[read(data/(n+'.json')) for n in ('fit','cal','dev')];sc=read(data/'dev-scenarios.json');rr=fit+cal+dev
    require([len(fit),len(cal),len(dev),len(sc)]==[70,28,56,168],'ROWS')
    prompt=out/'prompts.txt';prompt.write_text(''.join(r['text']+'\n' for r in rr))
    require(len(prompt.read_text().splitlines())==154,'PROMPTS')
    y=np.array([r['label'] for r in fit]);targets=np.eye(7,dtype=np.float32)[y]
    def score(p):
        route=[s['types'].index(int(p[s['row']])) if int(p[s['row']]) in s['types'] else 2 for s in sc]
        return {'goalExact':sum(int(a)==r['label'] for a,r in zip(p,dev)),'routeExact':sum(v==s['label'] for v,s in zip(route,sc)),'falseSpecific':sum(s['label']==2 and v!=2 for v,s in zip(route,sc))}
    summary={}
    for name in ('minicpm5-2b','gemma-4-12b','minicpm5-15b-a2.5b'):
        p=reg.resolve(name);ident=p['identity'];mp=base/p['path'];d=out/name;d.mkdir()
        require(mp.stat().st_size==ident['bytes'] and sha(mp)==ident['modelSHA256'],'MODEL_PIN')
        with contextlib.ExitStack() as es:
            for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
                f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            initial=idle();st=time.monotonic();proc=mon=None
            try:
                with (d/'gpu.csv').open('w') as gf,(d/'native.log').open('wb') as lf:
                    mon=subprocess.Popen(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits','-lms','100'],stdout=gf,stderr=subprocess.DEVNULL)
                    proc=subprocess.Popen([str(binary),str(mp),str(prompt),str(d/'hidden.bin'),str(d/'meta.tsv'),str(p['bos'])],env=env,stdout=lf,stderr=subprocess.STDOUT)
                    require(proc.wait(timeout=180)==0,'CAPTURE_EXIT')
            finally:
                if proc:stop(proc)
                if mon:stop(mon)
            final=idle();wall=time.monotonic()-st
            peak=max(int(x) for x in (d/'gpu.csv').read_text().splitlines() if x.strip().isdigit())
            require(headroom(initial,peak)>=1024 and final['usedMiB']==0,'RESOURCE')
            residency=audit((d/'native.log').read_text(errors='replace'),p,4096,1)
        meta=np.loadtxt(d/'meta.tsv',skiprows=1);require(meta.shape==(154,3) and len(set(meta[:,0]))==1,'META')
        dim=int(meta[0,0]);x=np.fromfile(d/'hidden.bin',dtype='<f4').reshape(154,2,dim);require(np.isfinite(x).all() and np.all(meta[:,2]>0),'FEATURES')
        x=x/np.maximum(np.linalg.norm(x,axis=2,keepdims=True),1e-12)
        features={'last':x[:,0,:],'mean':x[:,1,:],'concat':x.reshape(154,2*dim)/np.sqrt(2.)}
        def fit_ridge(x):
            a=x[:70]-x[:70].mean(0);w=a.T@np.linalg.solve(a@a.T+.01*np.eye(70,dtype=np.float32),targets-targets.mean(0));b=targets.mean(0)-x[:70].mean(0)@w
            return w.astype(np.float32),b.astype(np.float32)
        weights={};cal_correct={};outcomes={}
        for mode,x in features.items():
            w,b=fit_ridge(x);weights[mode]=(w,b)
            cal_correct[mode]=int(((x[70:98]@w+b).argmax(1)==np.array([r['label'] for r in cal])).sum())
        selected=max(('last','mean','concat'),key=lambda q:cal_correct[q])
        x=features[selected];w,b=[v.copy() for v in weights[selected]];wr=w.copy()
        rng=np.random.default_rng(56052)
        for _ in range(60):
            idx=rng.permutation(70)[:14];z=x[idx]@w+b;z-=z.max(1,keepdims=True);pr=np.exp(z);pr/=pr.sum(1,keepdims=True);pr-=targets[idx];pr/=len(idx)
            gw=x[idx].T@pr;gb=pr.sum(0);norm=np.sqrt((gw**2).sum()+(gb**2).sum());scale=min(1.,1./max(float(norm),1e-12));w-=.15*scale*gw;b-=.15*scale*gb
        require(np.isfinite(w).all() and float(np.linalg.norm(w-wr))>0,'UPDATE')
        archive={k+'W':v[0] for k,v in weights.items()};archive.update({k+'B':v[1] for k,v in weights.items()});archive.update(trainedW=w,trainedB=b)
        np.savez(d/'head.npz',**archive)
        for mode,x0 in features.items():
            w0,b0=weights[mode];outcomes[mode]=score((x0[98:]@w0+b0).argmax(1))
        outcomes['trained_selected']=score((x[98:]@w+b).argmax(1))
        summary[name]={'dimension':dim,'rows':154,'captureSeconds':wall,'peakMiB':peak,'residency':residency,'ridgeFits':3,'optimizerUpdates':60,'selected':selected,'calCorrect':cal_correct,'trainedCalCorrect':int(((x[70:98]@w+b).argmax(1)==np.array([r['label'] for r in cal])).sum()),'replay':outcomes,'hiddenSHA':sha(d/'hidden.bin'),'headSHA':sha(d/'head.npz'),'modelSHA':ident['modelSHA256'],'baseAfter':sha(mp)}
        require(summary[name]['baseAfter']==ident['modelSHA256'],'BASE_DRIFT')
        save(out/'partial.json',summary);print(name,json.dumps(summary[name]),flush=True)
    save(out/'summary.json',{'scope':'MATCHED_ARCHIVED_GGUF_USER_ONLY_POOLING','models':summary,'ridgeFits':9,'optimizerUpdates':180,'seconds':time.monotonic()-t,'noBackboneUpdates':True,'noNewQualityQualification':True})
if __name__=='__main__':main()
