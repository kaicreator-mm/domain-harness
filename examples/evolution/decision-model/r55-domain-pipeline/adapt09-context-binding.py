"""Scoped advisory canonicalization of explicitly declared text mappings, never trusted facts."""
import re,copy,json
def canonicalize(x):
 def fail(reason):return None,reason
 try:
  q=x['task']['question'];span=x['span']['text'];ids=[r['id'] for r in x['task']['requests']]
  if set(ids)!={'A','B'} or len(ids)!=2 or x['claim']['id'] not in ids:return fail('SCOPE')
  if not q.endswith('\n'+span):return fail('SPAN_BOUNDARY')
  header=q[:-len(span)-1]
  # Only these explicit grammar variants are supported. No heuristic trust or inference.
  a=re.fullmatch(r'Identity map: ([AB])=([A-Za-z]{3,20}); ([AB])=([A-Za-z]{3,20})\.',header)
  z=re.fullmatch(r'身份映射：([AB])=([\u3400-\u9fff]{2,6})；([AB])=([\u3400-\u9fff]{2,6})。',header)
  order=re.fullmatch(r'Entry order: ([AB]),([AB])\.',header)
  zo=re.fullmatch(r'条目顺序：([AB])、([AB])。',header)
  if a or z:
   i,n,j,m=(a or z).groups()
   if i==j or n.casefold()==m.casefold() or (z and (n in m or m in n)):return fail('CONFLICT')
   mapping={n:i,m:j}
   pattern=r'(?<![A-Za-z0-9_])(?:'+ '|'.join(map(re.escape,mapping))+r')(?![A-Za-z0-9_])' if a else '|'.join(map(re.escape,mapping))
   reason='EXPLICIT_ALIAS'
  elif order or zo:
   i,j=(order or zo).groups()
   if i==j:return fail('CONFLICT')
   mapping=dict(zip(('first entry','second entry') if order else ('第一条','第二条'),(i,j)))
   pattern=r'(?<![A-Za-z0-9_])(?:'+ '|'.join(map(re.escape,mapping))+r')(?![A-Za-z0-9_])' if order else '|'.join(map(re.escape,mapping))
   reason='EXPLICIT_ORDER'
  else:return fail('UNSUPPORTED_HEADER')
  out=copy.deepcopy(x);out['span']['text']=re.sub(pattern,lambda m:' '+mapping[m.group()]+' ',span)
  # Normalized view is advisory only. No claim, task identity or source mutation.
  return out,reason
 except (KeyError,TypeError,ValueError,AttributeError):return fail('MALFORMED')
