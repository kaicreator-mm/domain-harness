"""Canonical semantic claim contract for prospective atomic catalog requests.

Do not mutate any historical evaluation inputs or infer missing meanings from model output.
"""
import pathlib,json,hashlib,copy
H=pathlib.Path(__file__).resolve().parent
REGISTRY_SHA='1457ef39ec990b6fcdf10bd5d26743eb8f5a626e6daf90039d366f4b111b70f4'
def registry():
 f=H/'adapt04-sealed/train-supervision.json'
 assert hashlib.sha256(f.read_bytes()).hexdigest()==REGISTRY_SHA
 rows=json.loads(f.read_bytes())['rows'];reg={}
 for r in rows:
  for c in json.loads(r['messages'][1]['content'])['claims']:
   assert set(c)=={'id','kind','meaning'} and all(isinstance(v,str) and v for v in c.values())
   k=key(c)
   if k in reg and reg[k]!=c:raise ValueError('REGISTRY_DRIFT')
   reg[k]=c
 assert len(reg)==10
 return reg
def key(c):
 k=c['kind'];i=c['id']
 return k+':'+i if k in ('MANDATORY','REIMBURSEMENT','CURRENT_AUTHORIZATION') else k
def normalize(c,reg):
 if not isinstance(c,dict):raise ValueError('CLAIM_TYPE')
 if set(c)=={'id','kind','meaning'}:
  k=key(c)
  if reg.get(k)!=c:raise ValueError('UNKNOWN_OR_DRIFTED_DESCRIPTION')
 elif set(c)=={'claimKey','claim'}:
  k=c['claimKey'];v=c['claim']
  if not isinstance(k,str) or k not in reg or not isinstance(v,dict):raise ValueError('UNKNOWN_CLAIM')
  a=reg[k];expected={'kind':a['kind']}
  if ':' in k:expected['id']=a['id']
  if v!=expected:raise ValueError('RAW_CLAIM_BINDING')
 else:raise ValueError('CLAIM_SCHEMA')
 return copy.deepcopy(reg[k])
def compile_request(request,reg):
 """Only claim encoding is changed; identical system/task/span/decoding options."""
 out=copy.deepcopy(request);messages=out['messages']
 if len(messages)!=2 or messages[0]['role']!='system' or messages[1]['role']!='user':raise ValueError('MESSAGES')
 a=json.loads(messages[1]['content'])
 if set(a)!={'domain','task','span','claim'} or a['domain']!='catalog':raise ValueError('ATOMIC_SCOPE')
 a['claim']=normalize(a['claim'],reg)
 messages[1]['content']=json.dumps(a,ensure_ascii=False,separators=(',',':'))
 return out
