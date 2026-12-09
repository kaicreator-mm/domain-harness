"""Research resolver. Only the trusted caller may supply verified_digest; never extract facts from text."""
import hashlib,json
def digest(o):return hashlib.sha256(json.dumps(o,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def resolve(request,registry,record=None,verified_digest=None):
 def delegate(reason):return {'route':'DM2','relevance':None,'reason':reason}
 if not isinstance(record,dict) or not isinstance(verified_digest,str):return delegate('NO_VERIFIED_BINDING')
 try:
  if digest(record)!=verified_digest:return delegate('BINDING_INTEGRITY')
  if set(record)!={'schema','scope','taskSHA256','spanSHA256','complete','bindings'} or record['schema']!='dh-synthetic-referent-facts/v1' or record['scope']!='catalog':return delegate('BINDING_SCOPE')
  x=json.loads(request['messages'][1]['content']);claim=x['claim'];entity=claim['id'];pred=claim['kind']
  if x['domain']!='catalog' or entity not in ('A','B') or pred not in ('MANDATORY','REIMBURSEMENT','CURRENT_AUTHORIZATION') or registry.get(pred+':'+entity)!=claim:return delegate('CLAIM_SCOPE')
  if record['taskSHA256']!=digest(x['task']) or record['spanSHA256']!=digest(x['span']):return delegate('SOURCE_MISMATCH')
  if record['complete'] is not True or not isinstance(record['bindings'],list):return delegate('INCOMPLETE')
  matches=[]
  for b in record['bindings']:
   if set(b)!={'predicate','entities','resolution'} or b['predicate'] not in ('MANDATORY','REIMBURSEMENT','CURRENT_AUTHORIZATION','LAYOUT') or b['resolution'] not in ('EXACT','UNRESOLVED') or not isinstance(b['entities'],list) or not b['entities'] or len(set(b['entities']))!=len(b['entities']) or not set(b['entities'])<=set('AB'):return delegate('MALFORMED_BINDING')
   if b['predicate']==pred and entity in b['entities']:matches.append(b['resolution'])
  relevance='RELATED' if 'EXACT' in matches else 'UNKNOWN' if 'UNRESOLVED' in matches else 'UNRELATED'
  return {'route':'DM0','relevance':relevance,'reason':'VERIFIED_COMPLETE_BINDING'}
 except (KeyError,TypeError,ValueError,IndexError,AttributeError):return delegate('MALFORMED_INPUT')
