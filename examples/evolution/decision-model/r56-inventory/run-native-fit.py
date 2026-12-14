"""One bounded Inventory output-head LoRA fit on the V100 host.

Requires an independently scoped, admitted train/dev pack. No download, data
construction, Catalog scorer, calibration/prospective/independent inputs, or retry.
CPU fit between two separately held GPU capture leases. Research CE/token metrics,
not free-generation/business quality or deployment qualification.
"""
import os, sys, json, hashlib, pathlib, csv, subprocess, time, re, signal
from collections import Counter
HOME=pathlib.Path.home()
V=HOME/'.cache/domain-harness/v01110'
LEGACY=V/'r54-cpm2-a07-down/bundle-02'
R=V/'m154-minicpm5-runtime'
SOURCE=R/'llama.cpp-e18d1b21505423004e48b85403e3c699407e97c1'
sys.path.insert(0,str(LEGACY))
sys.path.insert(0,str(SOURCE/'gguf-py'))
os.environ['OPENBLAS_NUM_THREADS']='2'
os.environ['OMP_NUM_THREADS']='2'
D,N,RANK=2048,130560,4
MODEL_SHA='ec2d5801640099e97d8d7e8003ad4d81f336e757811f03a26173dddf386602fd'
def require(ok,reason):
    if not ok: raise ValueError(reason)
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def save(p,x):
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def validate(pack):
    require(pack.get('schema')=='dh-r56-inventory-native-fit-pack/v1' and pack.get('scope')=='inventory-intent' and pack.get('modelSHA256')==MODEL_SHA,'PACK_SCOPE')
    require(pack.get('admission')=='RESEARCH_FIT_APPROVED' and pack.get('rights')=='RESEARCH_TRAIN_ALLOWED' and pack.get('lineage')=='GROUP_SPLIT_VERIFIED','ADMISSION')
    require(isinstance(pack.get('authorityReceipt'),str) and bool(re.fullmatch(r'#1857/[0-9]+',pack['authorityReceipt'])),'AUTHORITY_RECEIPT')
    rows=pack.get('rows')
    require(isinstance(rows,list) and 2<=len(rows)<=32,'ROW_LIMIT')
    seen=set(); groups={}; texts=set(); digest=re.compile(r'[0-9a-f]{64}')
    for r in rows:
        require(set(r)=={'id','family','templateGroup','translationGroup','split','messages','sourceDigest','annotationDigest'},'ROW_FIELDS')
        require(isinstance(r['id'],str) and re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',r['id']) and r['id'] not in seen,'ID')
        seen.add(r['id'])
        require(r['split'] in ('train','dev'),'SPLIT')
        require(all(isinstance(r[k],str) and digest.fullmatch(r[k]) for k in ('sourceDigest','annotationDigest')),'SOURCE_DIGEST')
        for key in ('family','templateGroup','translationGroup'):
            require(isinstance(r[key],str) and r[key].strip(),'GROUP')
            g=(key,r[key]);require(g not in groups or groups[g]==r['split'],'CROSS_SPLIT');groups[g]=r['split']
        m=r['messages'];require(isinstance(m,list) and len(m)==3 and [z.get('role') for z in m]==['system','user','assistant'],'MESSAGES')
        require(all(set(z)=={'role','content'} and isinstance(z['content'],str) and 0<len(z['content'])<=3000 and not any(t in z['content'] for t in ('<|','<s>','</s>')) for z in m),'VISIBLE_PROJECTION')
        visible=' '.join(m[1]['content'].casefold().split());require(visible not in texts,'DUPLICATE_QUESTION');texts.add(visible)
        t=json.loads(m[2]['content'])
        allowed={'availability','partial_quantity','shortfall','reservation_authority','stock_evidence','policy_evidence'}
        require(isinstance(t,dict) and set(t)=={'ask','focus'} and type(t['ask']) is bool and isinstance(t['focus'],list),'TARGET')
        require(all(isinstance(x,str) and x in allowed for x in t['focus']) and len(set(t['focus']))==len(t['focus']) and ((t['ask'] and not t['focus']) or (not t['ask'] and bool(t['focus']))),'TARGET_FOCUS')
    require({r['split'] for r in rows}=={'train','dev'},'PAIR_SPLITS')
    return rows
def self_test():
    h='a'*64
    r={'id':'a','family':'a','templateGroup':'a','translationGroup':'a','split':'train','messages':[{'role':'system','content':'Classify inventory intent.'},{'role':'user','content':'Can you check stock?'},{'role':'assistant','content':'{"ask":false,"focus":["stock_evidence"]}'}],'sourceDigest':h,'annotationDigest':h}
    s={**r,'id':'b','family':'b','templateGroup':'b','translationGroup':'b','split':'dev','messages':[r['messages'][0],{'role':'user','content':'Can I receive part?'},{'role':'assistant','content':'{"ask":false,"focus":["partial_quantity"]}'}]}
    p={'schema':'dh-r56-inventory-native-fit-pack/v1','scope':'inventory-intent','modelSHA256':MODEL_SHA,'admission':'RESEARCH_FIT_APPROVED','rights':'RESEARCH_TRAIN_ALLOWED','lineage':'GROUP_SPLIT_VERIFIED','authorityReceipt':'#1857/1','rows':[r,s]}
    require(len(validate(p))==2,'SELF_TEST')
    for bad in [{**p,'admission':'HOLD'},{**p,'rows':[r,{**s,'templateGroup':'a'}]},{**p,'rows':[r,{**s,'split':'independent'}]},{**p,'rows':[r,{**s,'messages':r['messages']}]}]:
        try:validate(bad)
        except ValueError:pass
        else:raise RuntimeError('negative control accepted')
    print('PACK_CONTRACT_SELF_TEST=PASS 1 positive 4 negative; no GPU/model')
def main():
    if sys.argv[1:]==['--self-test']:self_test();return 0
    require(len(sys.argv)==4,'ARGS: pack.json exact_sha256 new_output_dir')
    packfile=pathlib.Path(sys.argv[1]).resolve();expected=sys.argv[2];out=pathlib.Path(sys.argv[3]).resolve()
    require(re.fullmatch(r'[0-9a-f]{64}',expected) and sha(packfile)==expected,'PACK_DIGEST')
    rows=validate(json.loads(packfile.read_bytes()))
    # No GPU allocation before pack validation.
    import numpy as np
    import gguf
    import r54_native_2b as rt
    pins=rt.assets()
    out.mkdir(parents=True,exist_ok=False)
    save(out/'start.json',{'packSHA256':expected,'rows':len(rows),'caps':{'updates':12,'nativePasses':2,'gpuSecondsPerPass':120,'targets':768},'pins':pins})
    def adapter(path,A,B):
        w=gguf.GGUFWriter(path,'llama');w.add_type('adapter');w.add_string('adapter.type','lora');w.add_float32('adapter.lora.alpha',float(RANK))
        w.add_tensor('output.weight.lora_a',A);w.add_tensor('output.weight.lora_b',B);w.write_header_to_file();w.write_kv_data_to_file();w.write_tensors_to_file();w.close()
    def ce(z,y):
        a=z-z.max(1,keepdims=True);return float(np.mean(np.log(np.exp(a).sum(1))-a[np.arange(len(y)),y]))
    env={k:v for k,v in os.environ.items() if not k.startswith('LLAMA_ARG_')}
    env.update(CUDA_VISIBLE_DEVICES='0',LD_LIBRARY_PATH=str(rt.SERVER.parent)+':'+str(rt.TOOLCHAIN/'lib')+':'+str(rt.TOOLCHAIN/'lib64'))
    src=pathlib.Path(__file__).with_name('native-head-capture.cpp'); binary=out/'capture'
    # The exact existing MiniCPM template is inherited; C++ validates actual native token-prefix and EOG.
    manifest=[]
    for r in rows:
        m=r['messages'];p='<s><|im_start|>user\n'+m[0]['content']+'\n\n'+m[1]['content']+'<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n'
        a=out/(r['id']+'.prompt');b=out/(r['id']+'.full');a.write_text(p);b.write_text(p+m[2]['content']+'<|im_end|>')
        manifest.extend([r['id'],str(a),str(b)])
    (out/'manifest.txt').write_text('\n'.join(manifest)+'\n')
    cmd=['g++','-std=c++17','-O2','-I'+str(SOURCE/'include'),'-I'+str(SOURCE/'ggml/include'),str(src),'-L'+str(rt.SERVER.parent),'-Wl,-rpath,'+str(rt.SERVER.parent),'-lllama','-lggml','-lggml-base','-o',str(binary)]
    with (out/'build.log').open('wb') as log:subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=60,env=env)
    rng=np.random.default_rng(56);A=(rng.standard_normal((RANK,D))*.01).astype(np.float32);B=np.zeros((N,RANK),np.float32);A0=A.copy()
    adapter(out/'zero.gguf',A,B)
    passes=[]
    def capture(name,adapter_path,scale):
        t=time.monotonic()
        with rt.lease() as initial:
            with (out/(name+'.gpu.csv')).open('w') as gpu,(out/(name+'.log')).open('wb') as log:
                mon=subprocess.Popen(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits','-lms','100'],stdout=gpu,stderr=subprocess.DEVNULL)
                proc=None
                try:
                    proc=subprocess.Popen([str(binary),str(rt.MODEL),str(out/'manifest.txt'),str(out/(name+'.bin')),str(out/(name+'.tsv')),str(out/(name+'-tokens.tsv')),str(adapter_path),str(scale)],stdout=log,stderr=subprocess.STDOUT,env=env)
                    require(proc.wait(timeout=115)==0,'CAPTURE_EXIT_'+name)
                finally:
                    if proc is not None:rt.stop(proc)
                    rt.stop(mon)
            final=rt.idle()
        samples=[int(x) for x in (out/(name+'.gpu.csv')).read_text().splitlines() if x.strip().isdigit()]
        require(bool(samples) and max(samples)<=15360,'GPU_HEADROOM')
        require(time.monotonic()-t<=120,'GPU_WALL')
        text=(out/(name+'.log')).read_text(errors='replace');require(re.search(r'offloaded\s+43/43\s+layers to GPU',text),'GPU_RESIDENCY')
        passes.append({'name':name,'gpuWallSeconds':time.monotonic()-t,'peakMiB':max(samples),'initial':initial,'final':final})
        with (out/(name+'.tsv')).open() as f: meta=list(csv.DictReader(f,delimiter='\t'))
        require(0<len(meta)<=768 and all(int(x['dim'])==D and int(x['vocab'])==N for x in meta),'CAPTURE_SHAPE')
        a=np.fromfile(out/(name+'.bin'),dtype='<f4');require(a.size==len(meta)*(D+N) and np.isfinite(a).all(),'CAPTURE_BYTES')
        a=a.reshape(len(meta),D+N)
        return meta,a[:,:D].copy(),a[:,D:].copy()
    try:
        meta,H,Z=capture('base',out/'zero.gguf',0)
        by={r['id']:r for r in rows};require(set(x['row'] for x in meta)==set(by),'CASE_COVERAGE')
        Y=np.array([int(x['target']) for x in meta]);require(np.all((0<=Y)&(Y<N)),'TARGET_RANGE')
        tr=np.array([i for i,x in enumerate(meta) if by[x['row']]['split']=='train']);dv=np.array([i for i,x in enumerate(meta) if by[x['row']]['split']=='dev'])
        require(len(tr)>0 and len(dv)>0,'SPLIT_COVERAGE')
        # CPU only, full-vocabulary assistant-token CE. Do not optimize dev.
        h,z,y=H[tr],Z[tr],Y[tr];curve=[ce(z,y)];fitStart=time.monotonic()
        for _ in range(12):
            require(time.monotonic()-fitStart<180,'CPU_FIT_WALL')
            U=h@A.T;L=z+U@B.T;P=np.exp(L-L.max(1,keepdims=True));P/=P.sum(1,keepdims=True);P[np.arange(len(y)),y]-=1;P/=len(y)
            gB=P.T@U;gA=(P@B).T@h
            require(np.isfinite(gA).all() and np.isfinite(gB).all(),'GRADIENT')
            A-=.01*gA/max(1,float(np.linalg.norm(gA)));B-=.15*gB/max(1,float(np.linalg.norm(gB)))
            curve.append(ce(z+(h@A.T)@B.T,y))
        require(time.monotonic()-fitStart<=180,'CPU_FIT_WALL')
        require(np.linalg.norm(A-A0)>0 and np.linalg.norm(B)>0,'NO_PARAMETER_UPDATE')
        adapter(out/'adapter.gguf',A,B)
        save(out/'fit.json',{'updates':12,'parameters':int(A.size+B.size),'trainTokens':len(tr),'devTokens':len(dv),'trainCECurve':curve,'cpuFitWallSeconds':time.monotonic()-fitStart,'adapterSHA256':sha(out/'adapter.gguf')})
        meta2,H2,Z2=capture('reload',out/'adapter.gguf',1)
        require(meta==meta2 and sha(out/'base-tokens.tsv')==sha(out/'reload-tokens.tsv'),'NATIVE_TOKEN_DRIFT')
        pred=Z+(H@A.T)@B.T
        err=float(np.max(np.abs(Z2-pred)));delta=float(np.max(np.abs(pred-Z)))
        require(float(np.max(np.abs(H-H2)))<.02 and delta>.001 and err<max(.08,.02*delta),'NATIVE_RELOAD_PARITY')
        def metrics(ix):
            return {'tokens':len(ix),'baseCE':ce(Z[ix],Y[ix]),'adaptedCE':ce(Z2[ix],Y[ix]),'baseTeacherForcedTop1':float(np.mean(Z[ix].argmax(1)==Y[ix])),'adaptedTeacherForcedTop1':float(np.mean(Z2[ix].argmax(1)==Y[ix]))}
        require(sha(rt.MODEL)==MODEL_SHA,'BASE_MUTATION')
        save(out/'receipt.json',{'status':'ACTUAL_SCOPED_HEAD_FIT_RELOAD_COMPLETE','packSHA256':expected,'train':metrics(tr),'dev':metrics(dv),'reloadErrorMax':err,'predictedDeltaMax':delta,'passes':passes,'adapterSHA256':sha(out/'adapter.gguf'),'qualification':'NOT_QUALIFIED','businessGeneration':'NOT_RUN','independentTest':'NOT_READ'})
        return 0
    except BaseException as e:
        save(out/'receipt.json',{'status':'HOLD_FAILED_ATTEMPT_NO_RETRY','error':type(e).__name__+': '+str(e),'passes':passes,'fitReceiptExists':(out/'fit.json').exists(),'qualification':'NOT_QUALIFIED'})
        raise
if __name__=='__main__':sys.exit(main())
