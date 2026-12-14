"""Read-only runtime drift audit; cannot authorize a replacement pin or inference."""
import pathlib,json,hashlib,os,re,subprocess,sys
import r54_native_2b as r
h=pathlib.Path(__file__).resolve().parent
def cmd(args,env=None):
 p=subprocess.run(args,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=25)
 return {'returncode':p.returncode,'output':p.stdout}
link=r.R/'linkage-01.json'
assert r.sha(link)==r.LINK_SHA and r.sha(r.MODEL)==r.MODEL_SHA and r.sha(r.SERVER)==r.SERVER_SHA and r.sha(r.R/'source.tar.gz')==r.ARCHIVE_SHA
env={**os.environ,'LD_LIBRARY_PATH':str(r.TOOLCHAIN/'lib')+':'+str(r.TOOLCHAIN/'lib64'),'CUDA_VISIBLE_DEVICES':''}
l=json.loads(link.read_bytes())['librarySha256']
ld=cmd(['ldd',str(r.SERVER)],env)
assert ld['returncode']==0
paths=set(re.findall(r'=>\s+(/\S+)\s+\(',ld['output']))
actual={p:r.sha(pathlib.Path(p)) for p in sorted(paths)}
changed={p:{'expected':l[p],'actual':actual[p],'package':cmd(['dpkg-query','-S',p])} for p in sorted(paths&set(l)) if actual[p]!=l[p]}
scorer_env={**env,'LD_LIBRARY_PATH':str(r.SERVER.parent)+':'+env['LD_LIBRARY_PATH']}
scorer=cmd(['ldd',str(h/'scorer')],scorer_env)
sp=set(re.findall(r'=>\s+(/\S+)\s+\(',scorer['output']))
reloc={n:cmd(['ldd','-r',str(f)],e) for n,f,e in [('server',r.SERVER,env),('scorer',h/'scorer',scorer_env)]}
pkg=cmd(['dpkg-query','-W','-f=${Package} ${Version} ${Status}\n','libc6:amd64'])
verify=cmd(['dpkg','-V','libc6:amd64'])
hist=cmd(['bash','-c',"zgrep -hE ' (upgrade|install) libc6:amd64 ' /var/log/dpkg.log* 2>/dev/null | tail -8"])
loader=pathlib.Path('/lib64/ld-linux-x86-64.so.2')
o={'schema':'dh-r55-adapt09-linkage-drift-audit/v1','status':'RUNTIME_LINKAGE_DRIFT_BLOCKED','modelSHA256':r.MODEL_SHA,'serverSHA256':r.SERVER_SHA,'sourceArchiveSHA256':r.ARCHIVE_SHA,'historicalLinkageSHA256':r.LINK_SHA,'missingPaths':sorted(set(l)-paths),'extraPaths':sorted(paths-set(l)),'unchangedCount':len(paths&set(l))-len(changed),'changed':changed,'serverActualLibraryHashes':actual,'scorerActualLibraryHashes':{p:r.sha(pathlib.Path(p)) for p in sorted(sp)},'loaderSHA256':r.sha(loader),'package':pkg,'packageVerify':verify,'packageHistory':hist,'relocationChecks':{k:{'returncode':v['returncode'],'unresolved':[l for l in v['output'].splitlines() if 'undefined symbol' in l or 'not found' in l]} for k,v in reloc.items()},'gpu':cmd(['nvidia-smi','--query-gpu=memory.used,utilization.gpu','--format=csv,noheader']),'computeApps':cmd(['nvidia-smi','--query-compute-apps=pid','--format=csv,noheader']),'baseExists':(h/'base').exists(),'actualCaptureCalls':0,'headFits':0,'qualification':'NOT_QUALIFIED','limits':'Read-only linkage and package audit, not proof of ABI/semantic equivalence. No system changes, model calls or admission; no replacement pin authorized.'}
assert not o['baseExists']
print(json.dumps(o,indent=2))
