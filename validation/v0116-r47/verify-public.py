"""Public structure and mandatory member/variant checks, not actual SDK qualification."""
import pathlib,json,hashlib,collections,copy
P=pathlib.Path(__file__).parent
def read(n):return json.loads((P/n).read_text())
def check(c,w,r,requirements):
 ids={x['id'] for x in c};assert len(ids)==len(c) and len(c)>=66
 C={x['id']:x for x in c}
 assert len(w['units'])==29 and len(w['parent_exits'])==7
 assert len(r)==len(requirements) and len(r)>=67
 for k in ['primary_ac','family','C','S','AE','CAP','units']:
  for name,refs in w[k].items():
   assert refs and len(refs)==len(set(refs))
   assert set(refs)=={x['id'] for x in c if name in ([x[k]] if isinstance(x[k],str) else x[k])}
 for name,parent in w['parent_exits'].items():
  assert set(parent['cases'])=={x['id'] for x in c if any(u.startswith(name) for u in x['units'])}
 assert {'T04a','T04b','T04d'}<=set(C['O67-04']['units'])
 assert {'wrong-immutable-publication-token','mutable-run-revision-as-token','foreign-publication-ack','unauthorized-publication-ack'}<=set(C['O67-04']['required_variants'])
 for op in ['pendingWait','listPendingWaits','listDue','list']:
  for kind in ['foreign','unauthorized']+(['foreign-cursor'] if op!='pendingWait' else []):
   s=C['O67-04']['variant_contracts'][kind+'-'+op];assert s['operations']==[op] and s['valid_control_required'] and 'cursor' in s['observable']
 assert {'publication_marker_unchanged','immutable_token_unchanged','foreign_disclosures','foreign_cursor_disclosures','authorized_discovery_controls','authorized_ack_control','cursor_scope_denials'}<=C['O67-04']['predicates'].keys()
 assert {x['member_id'] for x in r}==set(requirements)
 observed=[]
 for x in r:
  req=requirements[x['member_id']]
  assert x['cap']==req['cap'] and x['member']==req['operation'] and x['qualification']=='NOT_RUN' and x['require_actual_same_implementation']
  assert x['usage_A']!=x['usage_B']
  ws=[x['positive_witness'],x['adversarial_witness']]+x.get('additional_witnesses',[])
  assert ws==req['witnesses']
  for typ in ['positive','adversarial']:
   a=x[typ+'_cases'];assert a and len(a)==len(set(a)) and set(a)<=ids
   primary=x['primary_'+typ+'_case'];assert primary in a and x[typ+'_witness']['case']==primary and x[typ+'_witness']['polarity']==typ
  for m in ws:
   assert m['case'] in x[m['polarity']+'_cases'] and m['operation']==x['member'] and m['member_id']==x['member_id']
   case=C[m['case']];assert x['cap'] in case['CAP']
   assert m['variants'] and len(m['variants'])==len(set(m['variants'])) and set(m['variants'])<=set(case['required_variants'])
   assert m['observable'] and m in case['member_witnesses']
   observed.append((m['case'],m['member_id'],m['polarity'],tuple(m['variants'])))
 assert len(observed)==len(set(observed))
 assert set(observed)=={(x['id'],m['member_id'],m['polarity'],tuple(m['variants'])) for x in c for m in x.get('member_witnesses',[])}
 for x in c:
  assert x['status']=='NOT_RUN' and len(x['required_variants'])==len(set(x['required_variants']))
  for v,s in x.get('variant_contracts',{}).items():
   assert v in x['required_variants'] and s['operations'] and s['axis'] and s['observable']
 for n in ['M05','M56']:
  a=requirements[n]['witnesses'][1];assert a['case']=='O61-03' and {'stale-ack','foreign-result-ack','invalid-result-revision','unauthorized-result-ack'}<=set(a['variants'])
 return len(observed)
def main():
 c,w,r,q=[read(n) for n in ['cases.json','crosswalk.json','reuse-members.json','member-requirements.json']]
 n=check(c,w,r,q)
 # Negative scratch mutations: lost primary, wrong variant, missing member reverse binding, wrong operation, missing wait observables.
 for kind in range(5):
  cc,ww,rr=copy.deepcopy((c,w,r))
  if kind==0:rr[4]['adversarial_cases'].remove(rr[4]['primary_adversarial_case'])
  elif kind==1:rr[4]['adversarial_witness']['variants']=['same-request']
  elif kind==2:next(x for x in cc if x['id']=='O61-03')['member_witnesses'].pop()
  elif kind==3:rr[43]['positive_witness']['operation']='listDue'
  else:next(x for x in cc if x['id']=='O67-04')['predicates'].pop('foreign_disclosures')
  try:check(cc,ww,rr,q)
  except (AssertionError,KeyError):pass
  else:raise AssertionError('negative checker failed '+str(kind))
 assert hashlib.sha256((P/'public-contract-manifest.json').read_bytes()).hexdigest()=='e840381a81615a6674383f42865e1e64163fe3c587b4f0a05025cb1e086d8cc6'
 print(json.dumps({'result':'PASS_PUBLIC_STRUCTURE_AND_MANDATORY_WITNESSES_ONLY','cases':len(c),'units':len(w['units']),'parents':len(w['parent_exits']),'members':len(r),'member_witnesses':n,'negative_checker_inputs_rejected':5,'coverage_counts':{k:len(w[k]) for k in ['primary_ac','family','C','S','AE','CAP']},'classifications':dict(collections.Counter(x['classification'] for x in c)),'product_oracles':'NOT_RUN'},sort_keys=True))
if __name__=='__main__':main()
