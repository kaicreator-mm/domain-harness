"""Build a read-only historical evidence index from an exact Git revision."""
import argparse, subprocess, json, hashlib, re, pathlib
BASE='examples/evolution/decision-model/'
DAG='docs/product/DomainHarness_v0.11.10_TASK_DAG.json'
VERSIONS={'R4':['r4Inheritance','r4NodeMapping','r4Activation','r4IndependentReviewDelta'],'R5':['rolePolicy','implementationPrinciples','r5ActivationHistory','r5P1DeltaChecks'],'R5.1':['r5_1DM1'],'R5.2':['r5_2Execution'],'R5.3':['r5_3DomainFirst'],'R5.4':['r5_4DM2'],'R5.5':['r5_5DM2']}
def git(*args):return subprocess.check_output(['git',*args])
def read(head,path):return git('show',head+':'+path)
def sha(b):return hashlib.sha256(b).hexdigest()
def build(head):
 head=git('rev-parse',head).decode().strip();tree=git('rev-parse',head+'^{tree}').decode().strip()
 paths=git('ls-tree','-r','--name-only',head).decode().splitlines()
 docpaths=[p for p in paths if (p.startswith(BASE) and p.endswith('.md') and (re.search(r'EXPERIENCE|METHOD|TEMPLATE|RESEARCH|ARCHITECTURE|PRIORITY|README',p,re.I))) or (p.startswith('docs/product/DomainHarness_v0.11.10_') and p.endswith('.md'))]
 docs=[]
 for p in sorted(docpaths):
  b=read(head,p);lines=b.decode().splitlines();starts=[i for i,l in enumerate(lines) if re.match(r'^#{1,6} +',l)]
  sections=[]
  for j,i in enumerate(starts):
   e=starts[j+1] if j+1<len(starts) else len(lines)
   sections.append({'heading':lines[i].lstrip('# ').strip(),'lineStart':i+1,'lineEnd':e,'sha256':sha('\n'.join(lines[i:e]).encode())})
  docs.append({'path':p,'sha256':sha(b),'sections':sections})
 b=read(head,DAG);d=json.loads(b);steps=[]
 def add(version,path,value):
  steps.append({'version':version,'pointer':'/'+ '/'.join(str(k).replace('~','~0').replace('/','~1') for k in path),'sha256':sha(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()),'recordKind':'SOURCE_RECORD_NOT_NEW_ACCEPTANCE','status':str(value.get('status',value.get('state','UNSPECIFIED'))) if isinstance(value,dict) else 'VALUE'})
 for version,keys in VERSIONS.items():
  for k in keys:
   for name,value in d[k].items():add(version,[k,name],value)
 for v in ('r5_4DM2','r5_5DM2'):
  version='R5.4' if v=='r5_4DM2' else 'R5.5'
  for k,x in d[v]['executionEvidence'].items():
   add(version,[v,'executionEvidence',k],x)
   if k=='domains':
    for domain,fields in x.items():
     for name,value in fields.items():add(version,[v,'executionEvidence',k,domain,name],value)
   elif k=='geminiB001':
    for name,value in x.items():add(version,[v,'executionEvidence',k,name],value)
 # Earlier experiments and all exact receipt files: index, not infer outcomes.
 assets=[]
 for p in sorted(paths):
  if p.startswith(BASE) and p.endswith('.json') and re.search(r'(receipt|terminal|disposition|assessment|evidence|result|registry|method|profile|protocol|experience)',pathlib.PurePosixPath(p).name,re.I):
   b=read(head,p);assets.append({'path':p,'sha256':sha(b)})
 return {'schema':'dh-cross-version-experience-index/v1','sourceHead':head,'sourceTree':tree,'sourceDag':{'path':DAG,'sha256':sha(b0:=read(head,DAG))},'scope':'Historical source inventory only; no new execution, review or qualification. Pointers and section ranges refer to sourceHead, not mutable current files.','versions':list(VERSIONS),'documents':docs,'steps':steps,'assets':assets}
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--head',required=True);a.add_argument('--out',required=True);args=a.parse_args()
 x=build(args.head);pathlib.Path(args.out).write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n')
 print(json.dumps({'head':x['sourceHead'],'documents':len(x['documents']),'sections':sum(len(d['sections']) for d in x['documents']),'steps':len(x['steps']),'assets':len(x['assets'])}))
