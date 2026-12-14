"""Build isolated DM2 prefix from verified local installed package files.
No network or pip/conda solver. Never hard-link or modify source packages.
Run with the source Python, once, targeting a fresh prefix on V100.
"""
import importlib.metadata as md
import json, os, pathlib, shutil, subprocess, sys, sysconfig, time
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
P=pathlib.Path
home=P.home()
src=home/'miniconda3/envs/voxcpm'
dst=home/'.cache/domain-harness/venvs/dm2-cu121'
roots=['torch','transformers','numpy','jinja2','sentencepiece','protobuf','pip','setuptools','wheel']
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
need(P(sys.prefix)==src and sys.version_info[:3]==(3,10,20),'SOURCE_PYTHON')
need(not dst.exists(),'TARGET_EXISTS')
sp=src/'lib/python3.10/site-packages'
need(P(md.distribution('torch').locate_file(''))==sp,'SOURCE_TORCH')
selected={};todo=list(roots)
while todo:
    n=canonicalize_name(todo.pop())
    if n in selected:continue
    d=md.distribution(n);need(P(d.locate_file(''))==sp,'FOREIGN_PACKAGE:'+n)
    need(bool(d.files),'MISSING_RECORD:'+n)
    selected[n]=d
    for raw in d.requires or ():
        r=Requirement(raw)
        if r.marker and not r.marker.evaluate({'extra':''}):continue
        need(not r.specifier or r.specifier.contains(md.version(r.name),prereleases=True),'SOURCE_DEPENDENCY:'+raw)
        todo.append(r.name)
print('DEPENDENCY_CLOSURE',len(selected),flush=True)
dst.mkdir(mode=0o700,parents=True)
(dst/'bin').mkdir()
(dst/'lib').mkdir()
def receipt(name,obj):
    (dst/name).write_text(json.dumps(obj,indent=2)+'\n')
receipt('bootstrap-state.json',{'status':'BUILDING','source':str(src),'roots':roots})
# Python and all its local runtime libraries; no foreign site-packages.
shutil.copy2(src/'bin/python3.10',dst/'bin/python3.10')
for name in ('python','python3'):(dst/'bin'/name).symlink_to('python3.10')
subprocess.run(['rsync','-a','--copy-unsafe-links','--exclude=/python3.10/site-packages/','--exclude=__pycache__/',str(src/'lib')+'/',str(dst/'lib')+'/'],check=True)
for n in ('include','ssl','share'):
    if (src/n).is_dir():
        subprocess.run(['rsync','-a','--copy-unsafe-links','--exclude=__pycache__/',str(src/n)+'/',str(dst/n)+'/'],check=True)
# Prefix discovery is based on the new executable and local stdlib.
newpy=dst/'bin/python'
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','LD_LIBRARY_PATH','CONDA_PREFIX','CONDA_DEFAULT_ENV','VIRTUAL_ENV')}
env.update(PYTHONNOUSERSITE='1',PIP_NO_INDEX='1',PIP_DISABLE_PIP_VERSION_CHECK='1')
subprocess.run([str(newpy),'-I','-c','import sys,ssl,pathlib; assert pathlib.Path(sys.prefix)==pathlib.Path(sys.argv[1]); print(sys.version,ssl.OPENSSL_VERSION,sys.prefix) ',str(dst)],env=env,check=True)
target=dst/'lib/python3.10/site-packages';target.mkdir(parents=True,exist_ok=True)
copied=set();skip=[]
for name,d in sorted(selected.items()):
    count=0
    for record in d.files:
        rel=P(str(record))
        # Installed console scripts outside site-packages are recreated below.
        if rel.is_absolute() or '..' in rel.parts:
            skip.append([name,str(rel)]);continue
        if '__pycache__' in rel.parts or rel.suffix in ('.pyc','.pyo'):continue
        original=sp/rel
        need(original.is_file(),'MISSING_PACKAGE_FILE:'+str(original))
        need(original.resolve().is_relative_to(sp.resolve()),'FOREIGN_PACKAGE_LINK:'+str(original))
        targetfile=target/rel
        targetfile.parent.mkdir(parents=True,exist_ok=True)
        if rel in copied:
            need(targetfile.is_file(),'SHARED_RECORD:'+str(rel));continue
        need(not targetfile.exists(),'UNEXPECTED_COLLISION:'+str(rel))
        shutil.copy2(original,targetfile,follow_symlinks=True)
        copied.add(rel);count+=1
    print('COPIED',name,d.version,count,flush=True)
# Recreate pip console wrappers. Other tools can use python -m.
for name in ('pip','pip3','pip3.10'):
    f=dst/'bin'/name
    f.write_text('#!'+str(newpy)+'\nfrom pip._internal.cli.main import main\nraise SystemExit(main())\n')
    f.chmod(0o755)
# Do not allow an externally sourced .pth or symlink to escape the prefix.
for p in target.glob('*.pth'):
    for line in p.read_text().splitlines():
        if not line.strip() or line.startswith('#'):continue
        if line.startswith('import '):
            need(p.name=='distutils-precedence.pth','UNEXPECTED_EXECUTABLE_PTH:'+p.name)
        else:
            need((target/line).resolve().is_relative_to(dst),'EXTERNAL_PTH:'+str(p))
for p in dst.rglob('*'):
    if p.is_symlink():
        need(p.resolve().is_relative_to(dst),'EXTERNAL_SYMLINK:'+str(p))
lock='\n'.join(f'{n}=={d.version}' for n,d in sorted(selected.items()))+'\n'
(dst/'requirements.lock').write_text(lock)
receipt('bootstrap-provenance.json',{'sourcePython':str(src/'bin/python3.10'),'method':'independent file copies from installed local package payloads; no downloads; no hard links','roots':roots,'packages':{n:d.version for n,d in sorted(selected.items())},'copiedFiles':len(copied),'excludedExternalRecordEntries':skip,'python':'3.10.20','cuda':'12.1','sourceCondaRuntime':'copied exact installed runtime; not conda-managed at target'})
subprocess.run([str(newpy),'-I','-m','pip','check'],env=env,check=True)
subprocess.run([str(newpy),'-I','-c','import sys, pathlib, torch, transformers, numpy, safetensors, huggingface_hub; p=pathlib.Path(sys.prefix); assert p==pathlib.Path(sys.argv[1]); assert all(pathlib.Path(x.__file__).resolve().is_relative_to(p) for x in [torch,transformers,numpy,safetensors,huggingface_hub]); assert torch.__version__=="2.5.1+cu121" and torch.version.cuda=="12.1"; print("CORE_IMPORTS_OK",torch.__version__,transformers.__version__,torch.version.cuda); print(sys.path)',str(dst)],env=env,check=True)
receipt('bootstrap-state.json',{'status':'CPU_ENV_READY','packages':len(selected),'copiedFiles':len(copied),'networkDownloads':0})
print('CPU_ENV_READY',flush=True)
