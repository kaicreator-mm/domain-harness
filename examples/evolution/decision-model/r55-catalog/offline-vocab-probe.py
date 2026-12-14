import json, pathlib, hashlib, os, subprocess, sys, tempfile, time
from native_execution import Registry, verify, read, idle, sha, TOOLCHAIN
root=pathlib.Path.cwd()
cfg=read(root/'native-execution-profiles.json');portfolio=read(root/'model-profiles.json')
reg=Registry(cfg,portfolio);asset=verify(reg,['minicpm5-2b'])['minicpm5-2b']
p=reg.resolve('minicpm5-2b');assert p['bos']==0 and p['autoBos'] is False
runtime=pathlib.Path(asset['server']).parents[2];src=runtime/('llama.cpp-'+asset['identity']['runtimeCommit']);bin=runtime/'build-sm70/bin'
# Verify headers used by the probe against the exact frozen archive, not merely working-tree filenames.
import tarfile
with tempfile.TemporaryDirectory(prefix='dh-r55-vocab-') as td:
 t=pathlib.Path(td)
 with tarfile.open(runtime/'source.tar.gz') as ar:
  # exact archive is verified by verify(); extract only source headers, not executable scripts
  members=[m for m in ar.getmembers() if m.isfile() and m.name.endswith(('.h','.hpp','.inc','.inl'))]
  for m in members:
   q=t/m.name
   assert q.resolve().is_relative_to(t.resolve())
   q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(ar.extractfile(m).read())
 s=t/src.name
 if not (s/'include/llama.h').exists():
  hits=list(t.rglob('include/llama.h'));assert len(hits)==1;s=hits[0].parent.parent
 before=idle()
 env={k:v for k,v in os.environ.items() if not k.startswith('LLAMA_ARG_')}
 env.update(CUDA_VISIBLE_DEVICES='',LD_LIBRARY_PATH=str(bin)+':'+str(TOOLCHAIN/'lib')+':'+str(TOOLCHAIN/'lib64'))
 exe=t/'vocab-probe';cmd=['g++','-std=c++17','-O0',str(root/'offline-vocab-probe.cpp'),'-I'+str(s/'include'),'-I'+str(s/'common'),'-I'+str(s/'ggml/include'),'-I'+str(s/'vendor'),'-I'+str(s/'src'),'-L'+str(bin),'-lllama-common','-lllama','-lggml','-lggml-base','-Wl,-rpath,'+str(bin),'-o',str(exe)]
 subprocess.run(cmd,check=True,env=env,timeout=90)
 ldd=subprocess.check_output(['ldd',str(exe)],env=env,text=True)
 assert 'not found' not in ldd
 for lib in ['libllama.so','libllama-common.so']:
  assert str(bin)+'/'+lib in ldd,ldd
 start=time.monotonic()
 req=read(root/'offline-vocab-probe-inputs.json')
 r=subprocess.run([str(exe),asset['model']],input=json.dumps(req,ensure_ascii=False),text=True,capture_output=True,env=env,timeout=60)
 if r.returncode:print(r.stderr,file=sys.stderr);r.check_returncode()
 out=json.loads(r.stdout);assert out['status']=='ACTUAL_OFFLINE_VOCAB_TEMPLATE_PASS' and len(out['rows'])==len(req)
 end=idle();assert sha(pathlib.Path(asset['model']))==asset['identity']['modelSHA256']
 print(json.dumps({'schema':'dh-r55-offline-vocab-probe/v1','status':out['status'],'identity':asset['identity'],'gpuLoads':0,'generationCalls':0,'serverEndpointParity':False,'modelQualification':'NOT_QUALIFIED','heldout':'NOT_READ','inputSHA256':sha(root/'offline-vocab-probe-inputs.json'),'probeSHA256':sha(root/'offline-vocab-probe.cpp'),'executableSHA256':sha(exe),'initial':before,'final':end,'wallSeconds':time.monotonic()-start,'probe':out},ensure_ascii=False,indent=2))
