"""Serial native GGUF capture and actual fit of frozen-body decision heads.
Same archived panel, no generated tokens or new generalization qualification."""
import pathlib,sys,json,contextlib,fcntl,subprocess,time,os,re,signal
P=pathlib.Path;root=P(__file__).resolve().parent;base=P.home()/'.cache/domain-harness/v01110'
regdir=base/'r55-gemma-pilot64-gemma-4-12b-05'
sys.path.insert(0,str(regdir))
from native_execution import Registry,audit,read,require,TOOLCHAIN,sha,idle,headroom,stop,save
import numpy as np
from panel import rows,score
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
    data=base/'r56-education-typed-route01';require(sha(data/'fit.json')=='0c5f3b8425b150704153fc0b5300fbecd9ee0c4d85822a4313887a44a76358bb','FIT_PIN')
    fit=read(data/'fit.json');cal,dev=rows('cal'),rows('dev');rr=fit+cal+dev
    require([len(fit),len(cal),len(dev)]==[70,28,56],'ROWS')
    sets=[{r['text'] for r in x} for x in (fit,cal,dev)];require(not(sets[0]&sets[1] or sets[0]&sets[2] or sets[1]&sets[2]),'SPLIT')
    for n,v in [('fit',fit),('cal',cal),('dev',dev)]:save(out/(n+'.json'),v)
    save(out/'contract.json',{'routeMinExact':152,'routeRows':168,'maxFalseSpecific':0,'selectOnCalOnly':True})
    prompt=out/'prompts.txt';prompt.write_text(''.join(r['text']+'\n' for r in rr));require(len(prompt.read_text().splitlines())==154,'PROMPTS')
    y=np.array([r['label'] for r in fit]);targets=np.eye(7,dtype=np.float32)[y]
    def prediction(z,margin):
        p=z.argmax(1);v=np.sort(z,axis=1);return np.where((p!=6)&(v[:,-1]-v[:,-2]<margin),6,p)
    def cal_pick(z):
        grid=[(v,score(cal,prediction(z,v))) for v in (0.,.05,.1,.25,.5,1.,2.)]
        return min(grid,key=lambda q:(q[1]['falseSpecific'],-q[1]['routeExact'],q[0]))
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
        dim=int(meta[0,0]);x=np.fromfile(d/'hidden.bin',dtype='<f4').reshape(154,5,dim);require(np.isfinite(x).all() and np.all(meta[:,2]>0),'FEATURES')
        x=x/np.maximum(np.linalg.norm(x,axis=2,keepdims=True),1e-12)
        modes=('quarter','half','threeQuarter','penultimate','finalNorm');features={k:x[:,i,:] for i,k in enumerate(modes)}
        def ridge(x):
            a=x[:70]-x[:70].mean(0);w=a.T@np.linalg.solve(a@a.T+.01*np.eye(70,dtype=np.float32),targets-targets.mean(0));b=targets.mean(0)-x[:70].mean(0)@w
            return w.astype(np.float32),b.astype(np.float32)
        weights={k:ridge(v) for k,v in features.items()};gates={k:cal_pick(features[k][70:98]@w+b) for k,(w,b) in weights.items()}
        selected=min(modes,key=lambda k:(gates[k][1]['falseSpecific'],-gates[k][1]['routeExact']))
        xx=features[selected];w,b=[v.copy() for v in weights[selected]];wr=w.copy()
        rng=np.random.default_rng(56053);batches=[a for _ in range(12) for a in np.split(rng.permutation(70),5)]
        def grad(z,idx):
            z=z-z.max(1,keepdims=True);q=np.exp(z);q/=q.sum(1,keepdims=True);q-=targets[idx];return q/len(idx)
        def update(ps,gs,lr):
            norm=float(np.sqrt(sum(float((g*g).sum()) for g in gs)));require(np.isfinite(norm),'GRAD')
            for p,g in zip(ps,gs):p-=lr*min(1.,1./max(norm,1e-12))*g
        for idx in batches:
            g=grad(xx[idx]@w+b,idx);update((w,b),(xx[idx].T@g,g.sum(0)),.15)
        require(float(np.linalg.norm(w-wr))>0,'UPDATE')
        rng=np.random.default_rng(56054);a=(rng.standard_normal((dim,64))*.05).astype(np.float32);ab=np.zeros(64,dtype=np.float32);v=np.zeros((64,7),dtype=np.float32);vb=np.zeros(7,dtype=np.float32)
        # Residual MLP learns corrections to the identical ridge initialization.
        rw,rb=weights[selected]
        for idx in batches:
            h=xx[idx]@a+ab;u=np.maximum(h,0);g=grad(xx[idx]@rw+rb+u@v+vb,idx);du=(g@v.T)*(h>0)
            update((a,ab,v,vb),(xx[idx].T@du,du.sum(0),u.T@g,g.sum(0)),.15)
        require(np.isfinite(v).all() and float(np.linalg.norm(v))>0,'MLP_UPDATE')
        archive={k+'W':v0[0] for k,v0 in weights.items()};archive.update({k+'B':v0[1] for k,v0 in weights.items()});archive.update(linearW=w,linearB=b,mlpA=a,mlpAB=ab,mlpV=v,mlpVB=vb);np.savez(d/'head.npz',**archive)
        logits={'selected_ridge':xx@rw+rb,'final_ridge':features['finalNorm']@weights['finalNorm'][0]+weights['finalNorm'][1],'linear':xx@w+b,'residual_mlp':xx@rw+rb+np.maximum(xx@a+ab,0)@v+vb}
        choices={k:cal_pick(z[70:98]) for k,z in logits.items()}
        arm=min(logits,key=lambda k:(choices[k][1]['falseSpecific'],-choices[k][1]['routeExact']))
        outcomes={k:{'raw':score(dev,prediction(z[98:],0.)),'cal':score(dev,prediction(z[98:],choices[k][0]))} for k,z in logits.items()}
        pass_gate=outcomes[arm]['cal']['routeExact']>=152 and outcomes[arm]['cal']['falseSpecific']==0
        summary[name]={'dimension':dim,'rows':154,'captureSeconds':wall,'peakMiB':peak,'residency':residency,'ridgeFits':5,'optimizerUpdates':120,'selectedLayer':selected,'layerCal':gates,'selectedArm':arm,'armCal':choices,'freshEvaluation':outcomes,'selectedPass':pass_gate,'hiddenSHA':sha(d/'hidden.bin'),'headSHA':sha(d/'head.npz'),'modelSHA':ident['modelSHA256'],'baseAfter':sha(mp)}
        require(summary[name]['baseAfter']==ident['modelSHA256'],'BASE_DRIFT')
        save(out/'partial.json',summary);print(name,json.dumps(summary[name]),flush=True)
    save(out/'summary.json',{'scope':'FRESH_TYPED_GOAL_INTERMEDIATE_GGUF_READOUT','models':summary,'ridgeFits':15,'optimizerUpdates':360,'seconds':time.monotonic()-t,'noBackboneUpdates':True,'syntheticResearchOnly':True})
if __name__=='__main__':main()
