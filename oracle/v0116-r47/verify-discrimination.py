"""Independent structural projection and mutation checks. No future SDK execution."""
import json,pathlib,hashlib,copy,collections
P=pathlib.Path(__file__).parent
PUB=P.parents[1]/'validation'/'v0116-r47'
if not PUB.exists():PUB=P.parents[1].parent/'repo'/'validation'/'v0116-r47'
# On the isolated author worktree the corrected public sibling is supplied via explicit argument.
import sys
if len(sys.argv)>1:PUB=pathlib.Path(sys.argv[1])
def load(p):return json.loads(p.read_text())
def sha(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
# Independent mandatory target map (not derived from fixture labels or the generator).
M={
'O62-03':dict(zip('wrong-pin codec-version changed-instance-input forged-slot unknown-actor-stage forged-edit old-graph-revision unregistered-child skip-required'.split(),'definition_pin codec_version child_input slot_proof actor_stage edit_proof graph_revision child_definition required_child'.split())),
'O64-02':dict(zip('foreign-user foreign-app foreign-session foreign-task wrong-field foreign-domain wrong-domain-pin wrong-codec wrong-codec-version'.split(),'user app session task field domain domain_pin codec codec_version'.split())),
'O67-04':dict(zip('wrong-source unauthenticated wrong-decision wrong-correlation foreign-run foreign-scope stale-revision stale-control conflicting-event-digest expired paused cancelled wrong-immutable-publication-token mutable-run-revision-as-token foreign-publication-ack unauthorized-publication-ack'.split(),'source authenticated decision correlation run scope run_revision control_revision event_digest trusted_time control_state control_state publication_token publication_token scope authorized'.split())),
'O69-02':dict(zip('former-owner-live lease-timeout pid-only stale-epoch stale-control wrong-owner'.split(),'former_alive death_evidence death_evidence epoch control_revision owner'.split())),
'O61-03':dict(zip('stale-ack foreign-result-ack invalid-result-revision unauthorized-result-ack foreign-result-read'.split(),'result_revision scope result_revision authorized scope'.split())),
'O68-06':dict(zip('stale-result-ack foreign-result-ack invalid-result-revision unauthorized-result-ack repeat-current-result-ack'.split(),'result_revision scope result_revision authorized none'.split())),
'O67-03':{k:'none' for k in ['lost-publication-ack','mutated-run-revision','duplicate-current-publication-ack']}}
for op in ['pendingWait','listPendingWaits','listDue','list']:
 M['O67-04']['foreign-'+op]='scope';M['O67-04']['unauthorized-'+op]='authorized'
 if op!='pendingWait':M['O67-04']['foreign-cursor-'+op]='cursor_scope'
def invalid(side):
 r=side['request'];a=side['reference'];st=side['state']
 assert r.keys()==a.keys()
 # Independently recompute actual mismatched preconditions; don't count labels, deltas or asserted validity.
 bad={k for k in r if r[k]!=a[k]}
 p=side['projection']
 assert p['request_digest']==sha(r)
 assert p['canonical_locator_digest']==sha({k:r[k] for k in ['scope','memory_id','field','domain','domain_pin','codec','codec_version','record_revision'] if k in r})
 assert p['native_payload_digest']==sha({'codec':r.get('codec'),'version':r.get('codec_version'),'business':st['business_inputs_sha256']})
 assert p['event_payload_digest']==sha(st['event_payload'])
 assert p['scope_context']=={k:r[k] for k in ['user','app','session','task','scope'] if k in r}
 assert st['current_control_revision']==a.get('control_revision',st['current_control_revision'])
 if 'event_digest' in r:
  assert r['event_digest']==sha(st['event_payload'])
  if st['event_consumed']:
   assert a['event_digest']==st['stored_event_digest']
   assert st['current_run_revision']==a['run_revision']+1
  else:assert st['current_run_revision']==a['run_revision']
 if 'trusted_time' in r:
  assert r['trusted_time']==st['trusted_now_ms']
  assert st['trusted_now_ms']<st['run_deadline_ms']
  assert ('trusted_time' in bad)==(st['trusted_now_ms']>st['event_expires_ms'])
 if 'control_state' in r:assert r['control_state']==st['current_control_state']
 if 'child_input' in r:
  assert r['child_input']==sha(st['native_child_input'])
  assert a['child_input']==st['committed_child_input_digest']
 if 'domain' in r and r['domain']!=a['domain']:
  d=st['alternate_registered_domain'];assert d=={'domain':r['domain'],'pin':r['domain_pin'],'codec':r['codec'],'codec_version':r['codec_version']}
 if 'native_memory_ref' in st:
  mr=st['native_memory_ref'];assert mr['scope']==st['native_memory_scope'] and mr['domainId']==r['domain'] and mr['domainPin']==r['domain_pin'] and mr['codecId']==r['codec'] and mr['codecVersion']==r['codec_version'] and mr['id']==r['memory_id'] and mr['fieldKey']==r['field']
  assert st['actual_caller_context']=={k:r[k] for k in ['user','app','session','task']}
 if 'native_wait_event' in st:
  e=st['native_wait_event']
  assert e=={'waitId':r['wait_id'],'eventId':r['event_id'],'expectedRevision':r['run_revision'],'expectedControlRevision':r['control_revision'],'correlation':r['correlation'],'sourceId':r['source'],'decisionKey':r['decision'],'payload':st['event_payload']}
 if 'former_alive' in r:
  assert r['former_alive']==st['former_alive'] and r['death_evidence']==st['death_evidence']
  assert ('former_alive' in bad)==st['former_alive']
  assert ('death_evidence' in bad)==(st['death_evidence'] in ['lease-timeout-only','pid-only'])
  assert st['death_evidence']=='actual-live-process-and-held-lock' if st['former_alive'] else st['death_evidence']!='actual-live-process-and-held-lock'
 if 'publication_token' in r:assert a['publication_token']==st['publication_token'] and a['publication_token']!=st['current_run_revision']
 if 'result_revision' in r:assert a['result_revision']==st['result_revision'] and st['result_terminal']
 if 'cursor_scope' in r:assert r['cursor_scope']==st['cursor_scope']
 return bad
def verify_variant(case,v,expected,f):
 d=v['discrimination'];ax=expected
 assert d['axis']==ax
 a,b=d['valid_control'],d['negative']
 assert a['state']['business_inputs_sha256']==b['state']['business_inputs_sha256']==sha(f['business']['inputs'])
 assert invalid(a)==set()
 assert invalid(b)==({ax} if ax!='none' else set())
 # Prohibit changed authority/reference fields except explicitly justified causal or derived change.
 refchanges={k for k in a['reference'] if a['reference'][k]!=b['reference'][k]}
 allowed={'domain_pin'} if ax=='domain' else {'run_revision','control_revision'} if d['stage'] in ('pause','cancel') else {'death_evidence'} if d['stage']=='live-process' else set()
 assert refchanges==allowed
 # State-level whitelist prevents a coherent but unrelated second fault from being hidden behind derived fields.
 allowed_state=set()
 if ax=='scope':allowed_state={'actual_caller_scope'}
 if ax=='codec_version':allowed_state={'alternate_supported_codec_version'}|({'native_memory_ref'} if case=='O64-02' else set())
 if ax=='child_input':allowed_state={'native_child_input'}
 if ax=='slot_proof':allowed_state={'slot_proof_attempt'}
 if ax=='edit_proof':allowed_state={'edit_proof_attempt'}
 if ax in ['user','app','session','task']:allowed_state={'actual_caller_context','actual_caller_scope','independent_membership_grants','scope_membership'}
 if ax=='field':allowed_state={'alternate_registered_field','native_memory_ref'}
 if ax=='domain':allowed_state={'alternate_registered_domain','native_memory_ref'}
 if ax=='domain_pin':allowed_state={'native_memory_ref'}
 if ax=='codec':allowed_state={'alternate_registered_codec','native_memory_ref'}
 if case=='O67-04':
  allowed_state.update({'source':{'actual_authenticated_source','alternate_registered_source','native_wait_event'},'decision':{'native_wait_event'},'correlation':{'native_wait_event'},'run':{'alternate_existing_run'},'run_revision':{'native_wait_event'},'control_revision':{'native_wait_event'},'event_digest':{'event_payload','native_wait_event'},'trusted_time':{'trusted_now_ms'},'control_state':{'current_control_revision','current_control_state','current_run_revision','native_wait_event'},'cursor_scope':{'cursor_scope','native_list_arguments'}}.get(ax,set()))
 if case=='O69-02':
  allowed_state.update({'former_alive':{'death_evidence','former_alive','native_owner_attempt'},'death_evidence':{'death_evidence','native_owner_attempt'},'epoch':{'native_owner_attempt','stale_native_context_plan'},'control_revision':{'native_owner_attempt','stale_native_context_plan'},'owner':{'native_owner_attempt','stale_native_context_plan'}}.get(ax,set()))
 ast,bst=a['state'],b['state']
 assert {k for k in set(ast)|set(bst) if ast.get(k)!=bst.get(k)}==allowed_state
 if case=='O64-02':
  for side in [a,b]:
   st=side['state'];r=side['request'];ref=side['reference']
   assert st['independent_membership_grants']=={k:r[k]==ref[k] for k in ['user','app','session','task']}
   assert st['native_memory_scope']['id']==ref[st['native_memory_scope']['kind']]
 if case=='O67-04' and set(d['operations'])&{'list','listDue','listPendingWaits'}:
  for side in [a,b]:
   assert side['state']['cursor_present']==(d['stage']=='cursor')
   assert side['state']['native_list_arguments']['cursor_binding']==(side['request']['cursor_scope'] if d['stage']=='cursor' else None)
 assert set(d['operations'])==set(d['method_bindings']) and d['causal_steps'] and d['expected']['control']
 if ax!='none':
  assert set(v['delta'])=={ax} and v['delta'][ax]==b['request'][ax]
  assert d['expected']['forbidden_deltas']==dict.fromkeys(['admissions','dispatches','mutations','consumptions','advances'],0)
 else:assert not v['delta'] and d['expected']['repeat']
 assert d['non_target_validity'] and len(d['causal_steps'])>=3
 if case=='O67-04':
  if 'acknowledgeWaitPublication' in d['operations']:
   assert a['state']['publication_marker']==b['state']['publication_marker']=='pending'
   assert a['state']['publication_token']==b['state']['publication_token']
   if v['variant']=='mutable-run-revision-as-token':assert b['request']['publication_token']==b['state']['current_run_revision']!=b['state']['publication_token']
  if set(d['operations'])&{'pendingWait','listPendingWaits','listDue','list'}:
   disc=d['expected']['disclosure'];assert disc['response_bytes_observed'] and all(disc[k]==0 for k in ['foreign_values','foreign_identifiers','foreign_existence','foreign_cursor_metadata'])
   if 'listDue' in d['operations']:assert a['state']['due_at_ms']<=a['state']['trusted_now_ms']
 if case=='O67-03':
  assert a['request']['publication_token']==a['state']['publication_token']!=a['state']['current_run_revision']
  if v['variant']=='mutated-run-revision':assert a['state']['current_run_revision']>f['common']['run_revision'] and a['state']['current_control_revision']>f['common']['control_revision']
 if ax=='child_input':
  x,y=a['state']['native_child_input'],b['state']['native_child_input'];assert x.keys()==y.keys() and sum(x[k]!=y[k] for k in x)==1
  assert a['request']['child_key']==b['request']['child_key']
 if ax=='event_digest':
  x,y=a['state']['event_payload']['value'],b['state']['event_payload']['value'];assert x.keys()==y.keys() and sum(x[k]!=y[k] for k in x)==1
 if ax=='trusted_time':assert a['state']['event_expires_ms']<b['state']['trusted_now_ms']<a['state']['run_deadline_ms']
def verify(fixtures,cases,req):
 C={c['id']:c for c in cases};counts=collections.Counter();n=0
 for f in fixtures:
  c=C[f['case']];vs={x['variant']:x for x in f['perturbations']}
  assert set(vs)==set(c['required_variants']) and f['expected_predicates']==c['predicates']
  expected=M.get(c['id'],{})
  assert set(expected)==set(c.get('variant_contracts',{}))
  observed={k for k,v in vs.items() if 'discrimination' in v};assert observed==set(expected)
  for k,ax in expected.items():
   v=vs[k];assert v['discrimination']['operations']==c['variant_contracts'][k]['operations']
   verify_variant(c['id'],v,ax,f);n+=1
  want=c.get('member_witnesses',[]);actual=f.get('member_witnesses',[])
  assert len(want)==len(actual)
  for w,a in zip(want,actual):
   assert all(a[k]==w[k] for k in w) and a['fixture_id']==f['id'] and a['domain']==f['domain'] and a['status']=='NOT_RUN'
   assert a['business_input_sha256']==sha(f['business']['inputs']) and a['expected_business_sha256']==sha(f['business']['expected'])
   assert w in req[w['member_id']]['witnesses'] and set(a['variants'])<=set(vs)
   counts[w['member_id']]+=1
 for case in M:
  expected_domains=set(C[case]['domains']);assert {f['domain'] for f in fixtures if f['case']==case}==expected_domains
 assert set(counts)==set(req) and min(counts.values())>=4
 return n,sum(counts.values())
def main():
 fs=load(P/'fixtures.json');cs=load(PUB/'cases.json');req=load(PUB/'member-requirements.json')
 n,w=verify(fs,cs,req)
 # Independently introduce a second failed authorization precondition for EVERY concrete target negative.
 coupled=0
 for fixture in fs:
  for original in fixture['perturbations']:
   if 'discrimination' not in original or original['discrimination']['axis']=='none':continue
   bad=copy.deepcopy(original);d=bad['discrimination'];b=d['negative']
   other='authenticated' if d['axis']=='authorized' else 'authorized'
   b['request'][other]=False;b['projection']['request_digest']=sha(b['request'])
   assert len(invalid(b))==2
   try:verify_variant(fixture['case'],bad,d['axis'],fixture)
   except AssertionError:coupled+=1
   else:raise AssertionError('coupled negative escaped '+fixture['case'])
 # Distinct concrete target effects, excluding labels, in every actual domain fixture.
 for fixture in fs:
  fingerprints=[]
  for v in fixture['perturbations']:
   if 'discrimination' not in v:continue
   d=v['discrimination']
   if d['axis']=='none':continue
   fingerprints.append(sha({'axis':d['axis'],'stage':d['stage'],'operations':d['operations'],'target':v['delta']}))
  assert len(fingerprints)==len(set(fingerprints))
 # Negative checker inputs are scratch copies; use actual recomputed projection, not a broken digest alone.
 for k in range(6):
  f=copy.deepcopy(fs);target=next(x for x in f if x['case']=='O67-04' and x['domain']=='catalog')
  v=next(x for x in target['perturbations'] if x['variant']=='stale-revision')
  if k==0:
   b=v['discrimination']['negative'];b['request']['control_revision']-=1;b['projection']['request_digest']=sha(b['request']);b['state']['native_wait_event']['expectedControlRevision']=b['request']['control_revision']
  elif k==1:
   b=v['discrimination']['valid_control'];b['request']['run_revision']-=1;b['projection']['request_digest']=sha(b['request']);b['state']['native_wait_event']['expectedRevision']=b['request']['run_revision']
  elif k==2:target['perturbations'].remove(v)
  elif k==3:target['member_witnesses'].pop()
  elif k==4:next(x for x in target['perturbations'] if x['variant']=='foreign-listDue')['discrimination']['expected']['disclosure']['response_bytes_observed']=False
  else:next(x for x in target['perturbations'] if x['variant']=='foreign-publication-ack')['discrimination']['negative']['state']['publication_marker']='acknowledged'
  try:verify(f,cs,req)
  except (AssertionError,KeyError):pass
  else:raise AssertionError('negative checker accepted '+str(k))
 print(json.dumps({'result':'PASS_INDEPENDENT_FIXTURE_PROJECTION_ONLY','discriminability_instances':n,'member_witness_instances':w,'negative_checker_inputs_rejected':6,'coupled_axis_mutations_rejected':coupled,'product_oracles':'NOT_RUN'},sort_keys=True))
if __name__=='__main__':main()
