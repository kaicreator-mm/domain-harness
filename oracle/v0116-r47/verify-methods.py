"""Independent actual-signature/receiver/authority projection checks of sealed fixture data.
Never executes future product or turns a symbolic native materialization into a runtime witness.
"""
import json,pathlib,runpy,copy,collections,hashlib,sys
P=pathlib.Path(__file__).parent;PUB=pathlib.Path(sys.argv[1]) if len(sys.argv)>1 else P.parents[1]/'validation'/'v0116-r47'
M=runpy.run_path(str(PUB/'method-signatures.py'));CAN=runpy.run_path(str(PUB/'member-stage-contract.py'))
SEM=runpy.run_path(str(P/'semantic-checker.py'))
def load(p):return json.loads(p.read_text())
def sha(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def diff(a,b,p=()):
 if type(a)!=type(b):return {p}
 if isinstance(a,dict):
  return set().union(*(diff(a[k],b[k],p+(k,)) if k in a and k in b else {p+(k,)} for k in set(a)|set(b)))
 if isinstance(a,list):
  if len(a)!=len(b):return {p}
  return set().union(*(diff(x,y,p+(i,)) for i,(x,y) in enumerate(zip(a,b))))
 return set() if a==b else {p}
def trace(d,phase,event,op):
 return [x for x in d['causal_trace'] if (x['phase'],x['event'],x['operation'])==(phase,event,op)]
def exact_args(args,signature):
 required={k for k in signature if not k.endswith('?')};allowed={k.rstrip('?') for k in signature}
 assert required<=args.keys()<=allowed
def check_ref(r):assert set(r)==M['REF_FIELDS'] and set(r['scope'])=={'kind','id'} and r['location']=={'kind':'shared'}
def check_query(q):assert set(q)<=M['QUERY_FIELDS'] and {'scope','limit','maxExamined'}<=q.keys() and 0<q['limit']<=q['maxExamined']
def verify_memory(f,v,method,z):
 disc=v['discrimination'];axis=M['TARGETS'][v['variant']];route,op,signature=M['memory_route'](method,axis)
 original=disc['valid_control'];alternate=disc['negative'];r=original['request'];ar=alternate['request'];st=original['state'];ref=st['native_memory_ref'];nr=alternate['state']['native_memory_ref'];q=st['native_query']
 assert z['route']==route and z['actual_operation']==op and z['signature']==signature and z['target_axis']==axis and z['requested_operation']==M['MEMORY_METHODS'][method][0]
 x,y=z['control'],z['negative']
 for side in [x,y]:
  assert set(side)=={'args','receiver','authority'} and side['receiver']['binding'] and side['receiver']['native_kind']
  exact_args(side['args'],signature)
  auth=side['authority'];assert set(auth)=={'caller','authenticated','current_scope_grants','requested_scope','handoff_target_authorized','trusted_source','trusted_source_revision','current_record_revision','current_ref','actual_registry','native_root'}
  assert auth['authenticated'] is True and auth['handoff_target_authorized'] is True
  assert auth['requested_scope']==ref['scope'] and auth['current_ref']==ref and auth['trusted_source']==r['source'] and auth['trusted_source_revision']==r['source_revision'] and auth['current_record_revision']==r['record_revision'] and auth['native_root']==f['common']['run_key']
  assert set(auth['caller'])==M['SCOPES'] and set(auth['current_scope_grants'])==M['SCOPES']
  # Independently check actual registered domain/field manifest and current receiver identity.
  reg=auth['actual_registry'];assert r['domain'] in reg
  dom=reg[r['domain']];assert dom['native_kind']=='MemoryDomain' and dom['id']==r['domain'] and dom['pin']==r['domain_pin'] and dom['fields'][r['field']]['codec']=={'id':r['codec'],'version':r['codec_version']}
  assert len(reg)==2
  for id,d in reg.items():
   assert id==d['id'] and d['native_kind']=='MemoryDomain' and d['binding'] and d['pin'] and d['fields']
  if side['receiver']['native_kind']=='WorkflowMemoryElement':
   dd=side['receiver']['domain'];assert dd==reg[dd['id']]
  for k,a in side['args'].items():
   if k=='ref':check_ref(a)
   if k=='request' and method in ('query','queryMetadata'):check_query(a)
  # For query API exact signature is key and request, never extra ref or domain argument.
  if op in ('WorkflowMemoryElement.query','WorkflowMemoryElement.queryMetadata'):
   assert set(side['args'])=={'key','request'} and side['args']['request']==q
   assert side['args']['key'] in side['receiver']['domain']['fields']
 assert x['authority']['actual_registry']==y['authority']['actual_registry']
 assert x['authority']['caller']=={k:r[k] for k in M['SCOPES']}
 assert all(x['authority']['current_scope_grants'].values())
 changes=diff(x,y)
 # Projection is computed from actual receiver, actual named arguments and trusted native guard state.
 # This whitelist and shape is independently specified, not selected by the authored fixture.
 target=set()
 expected_actual=op
 scope=axis in M['SCOPES']
 if scope:
  assert y['authority']['current_scope_grants']=={k:k!=axis for k in M['SCOPES']}
  target.add(('authority','current_scope_grants',axis))
  if route=='selected-projection-current-authority-revalidation':
   assert y['authority']['caller']==x['authority']['caller']
   assert x['args']==y['args'] and x['args']['projection']['native_kind']=='actual-issued-ContextProjection' and x['args']['projection']['source_ref']==ref and x['args']['projection']['required']==[ref]
   assert x['args']['root']['binding']==f['common']['run_key'] and x['args']['memory']['domain']==x['authority']['actual_registry'][r['domain']]
   assert len(trace(z,'both','acquire-issued-projection','selectMemoryContext'))==1
   t=trace(z,'negative','commit-targeted-membership-revocation','TrustedHostPolicy.authorize')
   assert len(t)==1 and t[0]['axis']==axis and t[0]['before'] is True and t[0]['after'] is False
   assert len(trace(z,'baseline','invoke-with-actual-compacted-projection','assembleMemoryModelRequest'))==1
   assert len(trace(z,'negative','required-if-compaction-returns','assembleMemoryModelRequest'))==1
  else:
   assert y['authority']['caller']=={k:ar[k] for k in M['SCOPES']}
   target.add(('authority','caller',axis))
   assert x['args']==y['args']
 else:
  assert y['authority']['caller']==x['authority']['caller'] and y['authority']['current_scope_grants']==x['authority']['current_scope_grants']
  if route=='registered-domain-bind-before-query':
   assert x['receiver']==y['receiver'] and x['receiver']['native_kind']=='ClientWorkflowStoreElement'
   assert x['args']['domain']==x['authority']['actual_registry'][r['domain']]
   if axis=='domain_pin':path=('args','domain','pin');assert y['args']['domain']['pin']==ar[axis]
   elif axis=='codec':path=('args','domain','fields',r['field'],'codec','id');assert y['args']['domain']['fields'][r['field']]['codec']['id']==ar[axis]
   else:path=('args','domain','fields',r['field'],'codec','version');assert y['args']['domain']['fields'][r['field']]['codec']['version']==ar[axis]
   target.add(path)
   reqop=M['MEMORY_METHODS'][method][0]
   t=trace(z,'baseline','invoke',reqop);assert len(t)==1 and t[0]['args']=={'key':r['field'],'request':q}
   assert len(trace(z,'negative','must-not-invoke',reqop))==1
  elif route=='alternate-registered-domain-lookup':
   assert x['args']==y['args'] and y['receiver']['domain']['id']==ar['domain'] and y['receiver']['domain']['pin']==ar['domain_pin']
   assert y['receiver']['domain']['fields']==x['receiver']['domain']['fields']
   target={('receiver','binding'),('receiver','domain','binding'),('receiver','domain','id'),('receiver','domain','pin')}
   assert len(trace(z,'both','bind-two-real-registered-domains','ClientWorkflowStoreElement.memory'))==1
  elif route=='alternate-registered-field-lookup':
   assert x['args']['key']==r['field'] and y['args']['key']==ar['field'] and x['receiver']==y['receiver']
   assert x['receiver']['domain']['fields'][r['field']]==y['receiver']['domain']['fields'][ar['field']]
   target={('args','key')}
   assert len(trace(z,'both','bind-actual-domain-with-both-fields','ClientWorkflowStoreElement.memory'))==1
  else:
   # Read, metadata and handoff use actual MemoryRef, including fieldKey.
   # For recall, actual derived capture's candidate.sources[0] binds the exact source; the
   # original required projection is obtained only from real select/compact/assembly.
   if route=='derived-source-guard-before-selected-recall':
    xr=x['args']['candidate']['sources'][0];yr=y['args']['candidate']['sources'][0]
    assert x['args']['candidate']['origin']==y['args']['candidate']['origin']=='derived'
    assert x['args']['candidate']['provenance']==y['args']['candidate']['provenance']
    assert x['args']['candidate']['value']==y['args']['candidate']['value'] and x['args']['key']==y['args']['key'] and x['args']['key'] in x['receiver']['domain']['fields']
    prefix=('args','candidate','sources',0)
    for op2,event in [('selectMemoryContext','select-required-derived-ref'),('compactMemoryContext','invoke'),('assembleMemoryModelRequest','invoke-with-actual-compacted-projection')]:
     assert len(trace(z,'baseline',event,op2))==1
    for op2,event in [('selectMemoryContext','required-if-candidate-returned'),('compactMemoryContext','required-if-projection-returned'),('assembleMemoryModelRequest','required-if-projection-returned')]:
     assert len(trace(z,'negative',event,op2))==1
   else:
    xr=x['args']['ref'];yr=y['args']['ref'];prefix=('args','ref')
    if method=='read':assert x['args']['key']==y['args']['key']==r['field']
    if method=='handoff':assert x['args']['target']==y['args']['target'] and x['authority']['handoff_target_authorized']
   check_ref(xr);check_ref(yr);assert xr==ref and yr==nr
   fields={'field':'fieldKey','domain':'domainId','domain_pin':'domainPin','codec':'codecId','codec_version':'codecVersion'}
   target={prefix+(fields[axis],)}
   if axis=='domain':target.add(prefix+('domainPin',))
 assert changes and changes==target,(method,axis,changes,target)
 # These are concrete future trace obligations, not producer booleans or generic relabeling.
 assert len(trace(z,'baseline','invoke',expected_actual))==1 and len(trace(z,'negative','invoke',expected_actual))==1
 for t in z['causal_trace']:assert t['expected'] and t['phase'] in ('both','baseline','negative')
 assert set(z['expected']['no_disclosure'])=={'target_value','target_identifier','target_existence','target_metadata','foreign_cursor','transferred_authority'}
 assert set(z['expected']['no_effect'])=={'unauthorized_admission','unauthorized_mutation','dispatch','consumption','advance'}
 assert z['expected']['control'] and z['expected']['negative'] and 'BLOCKED' in z['adapter_failure']
 SEM['check_memory'](f,v,method,z)
 return changes

def verify_other(f,v,alias,z):
 d=v['discrimination'];a=d['axis'];case=f['case'];route,op,sig=M['other_route'](case,alias,a)
 assert (z['route'],z['actual_operation'],z['signature'],z['target_axis'])==(route,op,sig,a)
 x,y=z['control'],z['negative'];c=f['common']
 for side,old in [(x,d['valid_control']),(y,d['negative'])]:
  assert set(side)=={'receiver','args','guard'}
  assert side['receiver']['native_kind']=='actual-native-receiver' and side['receiver']['binding']==f['id']+'/'+op.split('.')[0]
  exact_args(side['args'],sig)
  r,st,ref=old['request'],old['state'],old['reference'];args,guard=side['args'],side['guard']
  # Independent argument extraction follows the actual declared signature.
  direct={'runId':r.get('run',c['run_key']),'expectedRevision':r.get('run_revision',c['run_revision']),
   'expectedControlRevision':r.get('control_revision',c['control_revision']),'action':'pause',
   'resultRevision':r.get('result_revision',c['record_revision']+20),'publicationRevision':r.get('publication_token',c['publication_revision']),
   'waitId':r.get('wait_id',c['wait_id']),'event':st.get('native_wait_event'),'limit':1,
   'instanceKey':r.get('child_key',c['child_keys'][0]),'stage':r.get('actor_stage','registered-stage-'+f['id']),
   'input':st.get('native_child_input',f['business']['inputs']),'operationSlot':'operation-slot-'+f['id']}
  for k in set(direct)&args.keys():assert args[k]==direct[k]
  if 'event' in args:
   assert set(args['event'])=={'waitId','eventId','expectedRevision','expectedControlRevision','correlation','sourceId','decisionKey','payload'}
  if 'definition' in args:assert args['definition']['pin']==r.get('definition_pin',st['registered_definition']) and args['definition']['native_kind']=='actual-native-definition'
  if 'slot' in args:assert args['slot']['binding']==r.get('child_definition',st['registered_child']) and args['slot']['native_kind']=='actual-native-slot'
  if 'cursor' in args:assert d['stage']=='cursor' and args['cursor']['native_kind']=='actual-issued-cursor' and args['cursor']['scope']==r['cursor_scope']
  elif 'cursor?' in sig:assert d['stage']!='cursor'
  for k,val in {'scope':r.get('scope',c['scope']),'authenticated':r.get('authenticated',True),'authorized':r.get('authorized',True),'registered_root':c['run_key'],'current_run_revision':st['current_run_revision'],'current_control_revision':st['current_control_revision']}.items():assert guard[k]==val
  if 'root' in args:
   assert args['root']['native_kind']=='actual-issued-NativeWorkflowContext' and args['root']['binding']==c['run_key']
   if route=='retained-native-context-admission-guard':
    assert args['root']['epoch']==r['epoch'] and args['root']['controlRevision']==r['control_revision'] and args['root']['owner']==r['owner']
    assert guard['current_epoch']==ref['epoch'] and guard['current_owner']==ref['owner']
  for k in guard:
   if k.startswith('attempted_native_'):assert guard[k]==r[k.removeprefix('attempted_native_')]
   if k.startswith('accepted_native_'):assert guard[k]==ref[k.removeprefix('accepted_native_')]
  if a=='source':assert guard['authenticated_source']==r['source']
  if a=='trusted_time':assert guard['trusted_now_ms']==st['trusted_now_ms'] and guard['event_expires_ms']==st['event_expires_ms'] and guard['root_deadline_ms']==st['run_deadline_ms'] and guard['trusted_now_ms']<guard['root_deadline_ms']
  if a=='control_state':assert guard['control_phase']==st['current_control_state'] and args['event']['expectedRevision']==guard['current_run_revision'] and args['event']['expectedControlRevision']==guard['current_control_revision']
  if a=='event_digest':assert guard['previous_consumed_digest']==st['stored_event_digest']
  if route=='actual-former-owner-proof-before-resume':assert guard['former_owner_alive']==st['former_alive'] and guard['former_owner_evidence']==st['death_evidence']
 # Derive target location by native signature, independent of the authored method fields.
 changes=diff(x,y);prefix=None;allowed=set()
 if a=='none':
  assert not changes
 elif a in ('scope','authenticated','authorized'):allowed={('guard',a)}
 elif a in ('publication_token','result_revision'):
  allowed={('args','publicationRevision' if a=='publication_token' else 'resultRevision')}
 elif a=='cursor_scope':allowed={('args','cursor','scope')}
 elif a=='run':allowed={('args','runId')}
 elif a=='source':allowed={('args','event','sourceId'),('guard','authenticated_source')}
 elif a in ('decision','correlation'):allowed={('args','event','decisionKey' if a=='decision' else 'correlation')}
 elif a=='run_revision':allowed={('args','event','expectedRevision')}
 elif a=='control_revision':
  if case=='O67-04':allowed={('args','event','expectedControlRevision')}
  elif route=='retained-native-context-admission-guard':allowed={('args','root','controlRevision')}
  else:allowed={('args','expectedControlRevision')}
 elif a=='control_state':
  allowed={('args','event','expectedControlRevision'),('args','event','expectedRevision'),('guard','control_phase'),('guard','current_control_revision'),('guard','current_run_revision')}
 elif a=='trusted_time':allowed={('guard','trusted_now_ms')}
 elif a=='event_digest':prefix=('args','event','payload')
 elif a=='former_alive':allowed={('guard','former_owner_alive'),('guard','former_owner_evidence')}
 elif a=='death_evidence':allowed={('guard','former_owner_evidence')}
 elif a in ('epoch','owner'):allowed={('args','root',a)}
 elif case=='O62-03':
  if op=='ClientWorkflowStoreElement.bind':allowed={('args','definition','pin')}
  elif op=='DurableExecutionContext.child' and a=='child_definition':allowed={('args','slot','binding')}
  elif op=='DurableExecutionContext.child' and a=='child_input':prefix=('args','input')
  elif op=='DurableExecutionContext.actor':allowed={('args','stage')}
  else:allowed={('guard','attempted_native_'+a)}
 else:raise AssertionError((case,a,op))
 if prefix:
  assert len(changes)==1 and all(k[:len(prefix)]==prefix for k in changes)
 elif a!='none':assert changes==allowed and changes
 if a=='none':
  stages=[('both','actual-prior-publication-or-terminal-ack',op),('baseline','actual-current-or-repeated-ack',op),('positive-repeat','actual-marker-and-no-effect-readback',op)]
 else:
  stages=[('both','actual-valid-native-setup',op),('baseline','actual-valid-call',op)]
  if route not in ['actual-invocation','native-actor-stage','native-child-occurrence-not-registration']:stages.append(('negative',route,op))
  stages += [('negative','actual-target-call-or-guard',op),('negative','independent-state-and-effect-readback',op)]
 assert [(t['phase'],t['stage'],t['operation']) for t in z['trace']]==stages
 assert z['actual_causal_steps']==d['causal_steps'] and len(z['actual_causal_steps'])>=3
 assert {k:q for k,q in z['expected'].items() if k not in ('control','negative','repeat')}=={k:q for k,q in d['expected'].items() if k not in ('control','negative','repeat')}
 assert z['status']=='NOT_RUN' and 'BLOCKED' in z['adapter_failure']
 SEM['check_other'](f,v,alias,z)
 return changes

def check_direct_stage(f,v,stage,r,s):
 assert r['operation']==s['operation'] and r['signature']==s['signature'] and r['polarity']==s['polarity'] and r['stage']==stage and r['variant']==v['variant']
 assert r['fixture_id']==f['id'] and r['domain']==f['domain'] and r['status']=='NOT_RUN'
 assert r['business_input_sha256']==sha(f['business']['inputs']) and r['expected_business_sha256']==sha(f['business']['expected'])
 assert r['receiver']['binding'] and r['receiver']['source_fixture']==f['id']
 exact_args(r['args'],s['signature'])
 assert r['independent_observables']==s['observables'] and r['evidence']==s['evidence'] and len(r['causal_steps'])>=3
 if 'projection_ref' in r:
  b=r['projection_ref'];z=v['method_discriminators' if b['kind']=='memory' else 'native_method_discriminators'][b['alias']]
  assert z['actual_operation']==r['operation'] and z['signature']==r['signature']
  assert b['side']==('negative' if r['polarity']=='adversarial' else 'control')
  side=z[b['side']]
  assert r['args']==side['args'] and r['native_projection_sha256']==sha(side)
  assert {k:val for k,val in r['receiver'].items() if k!='source_fixture'}==side['receiver']
 elif 'direct_new' not in v:
  n=r['native_materialization']
  assert n['fixture_id']==f['id'] and n['variant']==v['variant'] and n['operation']==r['operation'] and n['variant_delta']==v['delta'] and n['direct_expected']==r['independent_observables'] and n['required_native_arguments']==r['signature']
 if 'direct_new' in v:
  n=v['direct_new'];a,b=n['control'],n['negative'];changes=diff(a,b);assert changes and n['status']=='NOT_RUN'
  assert r['causal_steps']==n['causal_steps']
  axes={'resume-stale-revision':'expectedRevision','close-after-store-fault':'fault','inspect-limits-unauthorized':'authorized','default-copy-mutation':'attemptMutation','handoff-revoked-membership':'targetGrant','revoke-foreign':'scope','remove-protected-ref':'requiredReference','declare-conflicting-pin':'sourcePin','register-child-conflict':'sourcePin','register-actor-conflict':'sourcePin','register-region-conflict':'sourcePin','register-slot-conflict':'codecVersion','register-adapter-conflict':'sourcePin','register-wait-source-conflict':'sourcePin','accepted-wait-wrong-source':'sourceId','accepted-wait-stale-context':'expectedControlRevision','control-stale-revision':'expectedControlRevision','control-unauthorized':'authorized','control-terminal':'runPhase','stage-identity-conflict':'snapshotRecipe','close-pending-stage':'stagePhase','register-memory-domain-conflict':'sourcePin'}
  name=v['variant'];assert changes=={(axes[name],)}
  pair=r['direct_native_pair'];x,y=pair['control'],pair['negative']
  assert pair['target']==name and pair['actual_operation']==r['operation'] and pair['signature']==r['signature'] and pair['status']=='NOT_RUN'
  assert pair['causal_steps']==n['causal_steps'] and pair['expected_direct']==r['independent_observables']
  assert pair['stage_trace']==M['NEW_STAGE_PROTOCOLS'][name]
  for side in [x,y]:
   exact_args(side['args'],r['signature']);assert side['receiver']['binding'] and side['guard']['authenticated'] is True
  assert r['args']==y['args'] and {k:v for k,v in r['receiver'].items() if k!='source_fixture'}==y['receiver']
  dd=diff(x,y);assert dd
  if name.startswith('register-') or name=='declare-conflicting-pin':
   field='codecVersion' if name=='register-slot-conflict' else 'pin'
   expect={('args',k,field) for k in x['args'] if isinstance(x['args'][k],dict) and field in x['args'][k]}
   assert dd==expect and expect
  elif name=='accepted-wait-wrong-source':
   assert dd=={('args','source','binding'),('args','source','pin')}
   for side in [x,y]:
    src=side['args']['source'];assert side['guard']['registered_sources'][src['binding']]=={k:src[k] for k in ['pin','codecId','codecVersion']}
   assert x['args']['source']['binding']==x['guard']['consumed_source_id']!=y['args']['source']['binding']
  elif name=='accepted-wait-stale-context':
   assert dd=={('guard','issued_context_control_revision')} and x['receiver']['native_kind']=='actual-issued-DurableExecutionContext'
   assert x['guard']['issued_context_control_revision']==x['guard']['current_control_revision']>y['guard']['issued_context_control_revision']
  elif name in ('resume-stale-revision','control-stale-revision'):
   assert dd=={('args',axes[name])}
  elif name=='control-terminal':assert dd=={('guard','run_phase')}
  elif name=='stage-identity-conflict':assert dd=={('args','backupPath'),('guard','snapshotRecipe')}
  else:assert dd=={('guard',axes[name])}
  # Independently verify concrete target for newly added direct wait/control stages.
  c=f['common'];name=v['variant']
  if name=='register-wait-source-conflict':
   assert changes=={('sourcePin',)} and a['sourceId']==b['sourceId']==c['source'] and r['args']['source']['pin']==b['sourcePin']
  if name=='accepted-wait-wrong-source':
   assert changes=={('sourceId',)} and a['sourceId']==c['source'] and b['sourceId']==c['foreign_source'] and r['args']['source']['binding']==b['sourceId']
  if name=='accepted-wait-stale-context':
   assert changes=={('expectedControlRevision',)} and a['sourceId']==b['sourceId'] and b['expectedControlRevision']<a['expectedControlRevision']
  if name=='control-stale-revision':
   assert changes=={('expectedControlRevision',)} and r['args']['expectedControlRevision']==b['expectedControlRevision']<a['expectedControlRevision']
  if name=='control-unauthorized':
   assert changes=={('authorized',)} and a['authorized'] and not b['authorized'] and r['args']['expectedControlRevision']==a['expectedControlRevision']
  if name=='control-terminal':
   assert changes=={('runPhase',)} and a['runPhase']=='PAUSED' and b['runPhase']=='SUCCEEDED' and r['args']['action']=='resume'
  if name=='resume-stale-revision':
   assert changes=={('expectedRevision',)} and r['args']['expectedRevision']==b['expectedRevision']<a['expectedRevision']
 if 'direct_new' in v:SEM['check_direct'](f,v,r)
 assert 'BLOCKED' in r['adapter_failure']
def expect_fail(fn):
 try:fn()
 except (AssertionError,KeyError,TypeError,IndexError):return
 raise AssertionError('scratch negative escaped')

def semantic_mutations(fixtures,cases):
 """Finite R54 scratch regression, all applicable pairs, both domains.
 Recompute semantic plans for invalid actual inputs: do not count a stale
 expected digest as the reason for rejection. No SDK invocation."""
 counts=collections.Counter()
 def reject(label,fn):
  expect_fail(fn);counts[label]+=1
 for f in fixtures:
  for v in f['perturbations']:
   for method,z in v.get('method_discriminators',{}).items():
    counts['memory_valid_pairs']+=1
    verify_memory(f,v,method,z)
    i=next(i for i,t in enumerate(z['causal_trace']) if t['phase']=='negative' and t['event']=='invoke' and t['operation']==z['actual_operation'])
    j=next(i for i,t in enumerate(z['causal_trace']) if t['phase']=='baseline' and t['event']=='invoke' and t['operation']==z['actual_operation'])
    # Explicit R54 originals (not hashes alone).
    q=copy.deepcopy(z);q['expected']['negative']='unrelated quota denial, target guard not evaluated'
    reject('R54_unrelated_negative_memory',lambda:verify_memory(f,v,method,q))
    q=copy.deepcopy(z);q['causal_trace'][i]['expected']='reinvoke identical valid control and accept unrelated rejection'
    reject('R54_identical_control_memory',lambda:verify_memory(f,v,method,q))
    q=copy.deepcopy(z);q['expected']['negative']['disposition']='UNRELATED_QUOTA_DENIAL'
    q['expected']['negative']['target_guard']='QUOTA'
    q['causal_trace'][i]['expected'].update(disposition='UNRELATED_QUOTA_DENIAL',target_guard='QUOTA')
    reject('memory_coherent_outcome_trace',lambda:verify_memory(f,v,method,q))
    q=copy.deepcopy(z);q['causal_trace'][i]['expected']['input']=copy.deepcopy(q['causal_trace'][j]['expected']['input'])
    reject('memory_identical_step_projection',lambda:verify_memory(f,v,method,q))
    q['expected']['negative']['input']=copy.deepcopy(q['expected']['control']['input'])
    reject('memory_coherent_identical_projection',lambda:verify_memory(f,v,method,q))
    q=copy.deepcopy(z);q['causal_trace'][i]['expected']['target_guard']='UNRELATED_GUARD'
    reject('memory_wrong_guard',lambda:verify_memory(f,v,method,q))
    q=copy.deepcopy(z);q['causal_trace'][i]['expected']['required_observations'].remove('EXACT_TARGET_LOCATOR_AND_SCOPE')
    reject('memory_missing_target_observation',lambda:verify_memory(f,v,method,q))
    q=copy.deepcopy(z);q['expected']['control']['disposition']='UNRELATED_DENIAL'
    reject('memory_invalid_control_expectation',lambda:verify_memory(f,v,method,q))
    # Independent precondition recomputation without looking at stored expectations.
    for side in ('control','negative'):
     q=copy.deepcopy(z);q[side]['authority']['authenticated']=False
     reject('memory_actual_auth_invalid',lambda:SEM['memory_plan'](f,v,method,q))
     q=copy.deepcopy(z);q[side]['authority']['current_record_revision']-=1
     reject('memory_actual_currentness_invalid',lambda:SEM['memory_plan'](f,v,method,q))
     axis=next(k for k in sorted(M['SCOPES']) if k!=z['target_axis'])
     q=copy.deepcopy(z);q[side]['authority']['current_scope_grants'][axis]=False
     reject('memory_actual_nontarget_membership_invalid',lambda:SEM['memory_plan'](f,v,method,q))
    q=copy.deepcopy(z)
    for side in ('control','negative'):q[side]['authority']['authenticated']=False
    reject('memory_both_sides_invalid',lambda:SEM['memory_plan'](f,v,method,q))
    w=copy.deepcopy(v)
    for name in ('valid_control','negative'):
     a=w['discrimination'][name];a['request']['authenticated']=a['reference']['authenticated']=False;a['projection']['request_digest']=sha(a['request'])
    reject('memory_coherent_both_invalid',lambda:SEM['memory_plan'](f,w,method,q))
   for alias,z in v.get('native_method_discriminators',{}).items():
    counts['other_valid_pairs']+=1
    verify_other(f,v,alias,z)
    axis=z['target_axis'];positive=axis=='none';ek='repeat' if positive else 'negative'
    i=next(i for i,t in enumerate(z['trace']) if t['phase']=='positive-repeat') if positive else next(i for i,t in enumerate(z['trace']) if t['stage']=='actual-target-call-or-guard')
    j=next(i for i,t in enumerate(z['trace']) if t['phase']=='baseline')
    q=copy.deepcopy(z);q['expected'][ek]='unrelated quota denial, target guard not evaluated'
    reject('other_unrelated_outcome',lambda:verify_other(f,v,alias,q))
    q=copy.deepcopy(z);q['trace'][i]['semantic_assertion']['target_guard']='UNRELATED_GUARD'
    reject('other_wrong_guard',lambda:verify_other(f,v,alias,q))
    q=copy.deepcopy(z);q['trace'][i]['semantic_assertion']['required_observations'].remove('EXACT_TARGET_GUARD_AND_CURRENT_STATE')
    reject('other_missing_target_observation',lambda:verify_other(f,v,alias,q))
    q=copy.deepcopy(z);q['expected']['control']['disposition']='UNRELATED_DENIAL'
    reject('other_invalid_control_expectation',lambda:verify_other(f,v,alias,q))
    q=copy.deepcopy(z);q['expected'][ek]['disposition']='UNRELATED_QUOTA_DENIAL';q['expected'][ek]['target_guard']='QUOTA'
    q['trace'][i]['semantic_assertion'].update(disposition='UNRELATED_QUOTA_DENIAL',target_guard='QUOTA')
    reject('other_coherent_outcome_trace',lambda:verify_other(f,v,alias,q))
    # Positive repeats legitimately reuse the same native input; never demand a fake negative.
    if not positive:
     q=copy.deepcopy(z);q['trace'][i]['semantic_assertion']['input']=copy.deepcopy(q['trace'][j]['semantic_assertion']['input'])
     reject('other_identical_step_projection',lambda:verify_other(f,v,alias,q))
     q['expected'][ek]['input']=copy.deepcopy(q['expected']['control']['input'])
     reject('other_coherent_identical_projection',lambda:verify_other(f,v,alias,q))
    else:
     q=copy.deepcopy(z);q['trace'][i]['semantic_assertion']['allowed_effects']='NEW_ADMISSION_OR_ADVANCE'
     reject('other_positive_repeat_effect',lambda:verify_other(f,v,alias,q))
    for side in ('control','negative'):
     field='authenticated' if axis=='authorized' else 'authorized'
     q=copy.deepcopy(z);q[side]['guard'][field]=False
     reject('other_actual_nontarget_permission_invalid',lambda:SEM['other_plan'](f,v,alias,q))
     q=copy.deepcopy(z);q[side]['guard']['current_control_revision']-=1
     reject('other_actual_currentness_invalid',lambda:SEM['other_plan'](f,v,alias,q))
    q=copy.deepcopy(z)
    for side in ('control','negative'):q[side]['guard']['authorized']=False
    reject('other_both_sides_invalid',lambda:SEM['other_plan'](f,v,alias,q))
    q=copy.deepcopy(z);w=copy.deepcopy(v);field='authenticated' if axis=='authorized' else 'authorized'
    for side,name in [('control','valid_control'),('negative','negative')]:
     q[side]['guard'][field]=False;a=w['discrimination'][name];a['request'][field]=a['reference'][field]=False;a['projection']['request_digest']=sha(a['request'])
    reject('other_coherent_both_invalid',lambda:SEM['other_plan'](f,w,alias,q))
   for stage,r in v.get('direct_stage_records',{}).items():
    if 'direct_native_pair' not in r:continue
    counts['direct_valid_pairs']+=1
    canonical=cases[f['case']]['direct_stages'][v['variant']][stage]
    check_direct_stage(f,v,stage,r,canonical)
    pair=r['direct_native_pair'];axis,guard,success,negative,ci,ni=SEM['S']['DIRECT'][v['variant']]
    def mutate():return copy.deepcopy(r)
    def check(q):check_direct_stage(f,v,stage,q,canonical)
    q=mutate();q['direct_native_pair']['semantic_assertions']['expected']['negative']='unrelated quota denial, target guard not evaluated'
    reject('direct_unrelated_outcome',lambda:check(q))
    q=mutate();a=q['direct_native_pair']['semantic_assertions'];a['expected']['negative']['disposition']='UNRELATED_QUOTA_DENIAL';a['expected']['negative']['target_guard']='QUOTA';a['steps'][ni].update(disposition='UNRELATED_QUOTA_DENIAL',target_guard='QUOTA')
    reject('direct_coherent_outcome_trace',lambda:check(q))
    q=mutate();a=q['direct_native_pair']['semantic_assertions'];a['steps'][ni]['input']=copy.deepcopy(a['steps'][ci]['input'])
    reject('direct_identical_step_projection',lambda:check(q))
    a['expected']['negative']['input']=copy.deepcopy(a['expected']['control']['input'])
    reject('direct_coherent_identical_projection',lambda:check(q))
    q=mutate();q['direct_native_pair']['semantic_assertions']['steps'][ni]['target_guard']='UNRELATED_GUARD'
    reject('direct_wrong_guard',lambda:check(q))
    q=mutate();q['direct_native_pair']['semantic_assertions']['steps'][ni]['required_observations'].remove('EXACT_TARGET_GUARD_OR_CAUSAL_TRANSITION')
    reject('direct_missing_target_observation',lambda:check(q))
    q=mutate();q['direct_native_pair']['semantic_assertions']['expected']['control']['disposition']='UNRELATED_DENIAL'
    reject('direct_invalid_control_expectation',lambda:check(q))
    # Actual invalid permissions/currentness, checked before plan comparison.
    for side in ('control','negative'):
     q=mutate();field='authenticated' if axis=='authorized' else 'authorized';q['direct_native_pair'][side]['guard'][field]=False
     reject('direct_actual_nontarget_permission_invalid',lambda:SEM['direct_plan'](f,v,q))
     q=mutate();q['direct_native_pair'][side]['guard']['current_root']='unrelated-root'
     reject('direct_actual_current_identity_invalid',lambda:SEM['direct_plan'](f,v,q))
     if 'current_control_revision' in pair[side]['guard']:
      q=mutate();q['direct_native_pair'][side]['guard']['current_control_revision']-=1
      reject('direct_actual_revision_invalid',lambda:SEM['direct_plan'](f,v,q))
     if 'current_run_revision' in pair[side]['guard']:
      q=mutate();q['direct_native_pair'][side]['guard']['current_run_revision']-=1
      reject('direct_actual_revision_invalid',lambda:SEM['direct_plan'](f,v,q))
    q=mutate()
    for side in ('control','negative'):q['direct_native_pair'][side]['guard']['authorized']=False
    reject('direct_both_sides_invalid',lambda:SEM['direct_plan'](f,v,q))
    if v['variant']=='control-stale-revision':
     # Exact R54 both-side-unauthorized control examples, one per domain.
     reject('R54_both_unauthorized_control',lambda:check(q))
    # Mutate both actual and abstract permission/current identity coherently.
    q=mutate();w=copy.deepcopy(v)
    for side in ('control','negative'):
     q['direct_native_pair'][side]['guard']['authorized']=False;w['direct_new'][side]['authorized']=False
    reject('direct_coherent_both_unauthorized',lambda:SEM['direct_plan'](f,w,q))
 assert counts['memory_valid_pairs']==108 and counts['other_valid_pairs']==142 and counts['direct_valid_pairs']==44
 assert counts['R54_unrelated_negative_memory']==counts['R54_identical_control_memory']==108 and counts['R54_both_unauthorized_control']==2
 return dict(sorted(counts.items()))

def run():
 fixtures=load(P/'fixtures.json');cases={c['id']:c for c in load(PUB/'cases.json')}
 counts=collections.Counter();stages=0;stage_mut=0;method_mut=0;causal_mut=0;new=0;new_pair_mut=0;new_causal=0;other=0;other_mut=0;other_causal=0
 for f in fixtures:
  for v in f['perturbations']:
   cid=f['case'];key=v['variant'];c=cases[cid]
   if cid=='O64-02' and key in M['TARGETS']:
    assert set(v['method_discriminators'])==set(M['MEMORY_METHODS'])
    for method,z in v['method_discriminators'].items():
     try:changes=verify_memory(f,v,method,z);check_trace_complete(f,v,method,z)
     except Exception as e:raise AssertionError((cid,f['domain'],key,method,str(e))) from e
     counts[(f['domain'],key,method)]+=1
     # Each concrete method: equal control/negative; missing target binding by restoring one
     # changed native path; fake arg; missing receiver; unrelated auth invalidity.
     for kind in range(5):
      t=copy.deepcopy(z)
      if kind==0:t['negative']=copy.deepcopy(t['control'])
      elif kind==1:
       path=sorted(changes,key=str)[0];a=t['control'];b=t['negative']
       for k in path[:-1]:a=a[k];b=b[k]
       b[path[-1]]=copy.deepcopy(a[path[-1]])
      elif kind==2:t['negative']['args']['fakeRef']={'id':'unbound'}
      elif kind==3:t['negative'].pop('receiver')
      else:t['negative']['authority']['authenticated']=False
      expect_fail(lambda:verify_memory(f,v,method,t));method_mut+=1
     for path in changes:
      t=copy.deepcopy(z);a=t['control'];b=t['negative']
      for k in path[:-1]:a=a[k];b=b[k]
      b[path[-1]]=copy.deepcopy(a[path[-1]])
      expect_fail(lambda:verify_memory(f,v,method,t));method_mut+=1
     # Remove or relabel the real direct invocation and every relevant causal transition.
     for idx,step in enumerate(z['causal_trace']):
      if step['event']=='invoke' and step['operation']!=z['actual_operation'] and step['phase']=='baseline' and z['route']!='registered-domain-bind-before-query':continue
      t=copy.deepcopy(z);t['causal_trace'].pop(idx)
      # Direct native invoke and guarded transition steps all checked by exact route-specific semantics below.
      if step['phase']=='both' and step['event']=='bind-actual-native-domain':
       # Generic direct setup is also mandatory even when the actual projection is already distinct.
       assert len([s for s in t['causal_trace'] if s['event']=='bind-actual-native-domain'])==0
      expect_fail(lambda:check_trace_complete(f,v,method,t));causal_mut+=1
   if cid!='O64-02' and 'discrimination' in v:
    assert set(v['native_method_discriminators'])==set(v['discrimination']['operations'])
    for alias,z in v['native_method_discriminators'].items():
     try:changes=verify_other(f,v,alias,z)
     except Exception as e:raise AssertionError((cid,f['domain'],key,alias,str(e))) from e
     other+=1
     for kind in range(4 if changes else 3):
      t=copy.deepcopy(z)
      if kind==0:t['negative']['receiver']={}
      elif kind==1:t['negative']['args']['fakeRef']={}
      elif kind==2:t['negative']['guard']['authenticated']=not t['negative']['guard']['authenticated']
      else:t['negative']=copy.deepcopy(t['control'])
      expect_fail(lambda:verify_other(f,v,alias,t));other_mut+=1
     # Independently remove each concrete native target binding, including derived paths.
     for path in changes:
      t=copy.deepcopy(z);aa=t['control'];bb=t['negative']
      for k in path[:-1]:aa=aa[k];bb=bb[k]
      bb[path[-1]]=copy.deepcopy(aa[path[-1]])
      expect_fail(lambda:verify_other(f,v,alias,t));other_mut+=1
     for idx in range(len(z['trace'])):
      t=copy.deepcopy(z);t['trace'].pop(idx)
      expect_fail(lambda:verify_other(f,v,alias,t));other_causal+=1
   expected=c.get('direct_stages',{}).get(key,{})
   actual=v.get('direct_stage_records',{})
   assert set(expected)==set(actual)
   if 'direct_new' in v:new+=1
   for stage,s in expected.items():
    r=actual[stage];check_direct_stage(f,v,stage,r,s);stages+=1
    if 'direct_native_pair' in r:
     for kind in range(3):
      t=copy.deepcopy(r)
      if kind==0:t['direct_native_pair']['negative']=copy.deepcopy(t['direct_native_pair']['control'])
      elif kind==1:t['direct_native_pair']['negative']['args']['fakeRef']={}
      else:t['direct_native_pair']['negative']['guard']['authenticated']=False
      expect_fail(lambda:check_direct_stage(f,v,stage,t,s));new_pair_mut+=1
     for idx in range(len(r['direct_native_pair']['stage_trace'])):
      t=copy.deepcopy(r);t['direct_native_pair']['stage_trace'].pop(idx)
      expect_fail(lambda:check_direct_stage(f,v,stage,t,s));new_causal+=1
    for kind in range(3):
     t=copy.deepcopy(r)
     if kind==0:t['operation']='unrelated.native.operation'
     elif kind==1:t['receiver']={}
     else:t['independent_observables']=['unrelated downstream effect']
     expect_fail(lambda:check_direct_stage(f,v,stage,t,s));stage_mut+=1
 assert set(counts)=={(d,k,m) for d in ['catalog','repair'] for k in M['TARGETS'] for m in M['MEMORY_METHODS']} and all(n==1 for n in counts.values())
 semantic=semantic_mutations(fixtures,cases)
 print(json.dumps({'semantic_assertion_checks':semantic,'result':'PASS_NATIVE_METHOD_AND_DIRECT_STAGE_FIXTURE_CHECKS_ONLY','memory_method_instances':len(counts),'method_mutations_rejected':method_mut,'causal_step_mutations_rejected':causal_mut,'direct_stage_instances':stages,'direct_stage_mutations_rejected':stage_mut,'new_direct_variant_instances':new,'new_direct_pair_mutations_rejected':new_pair_mut,'new_direct_causal_mutations_rejected':new_causal,'other_native_method_instances':other,'other_method_mutations_rejected':other_mut,'other_causal_step_mutations_rejected':other_causal,'product_oracles':'NOT_RUN'},sort_keys=True))
def check_trace_complete(f,v,method,z):
 verify_memory(f,v,method,z)
 route=z['route'];steps=z['causal_trace']
 # Independent exact causal event/operation sequence, not a label or author-provided list.
 op=z['actual_operation'];req=z['requested_operation']
 direct=[('both','bind-actual-native-domain','ClientWorkflowStoreElement.memory'),('baseline','invoke',op),('negative','invoke',op)]
 table={
 'registered-domain-bind-before-query':[('baseline','invoke',op),('baseline','invoke',req),('negative','invoke',op),('negative','must-not-invoke',req)],
 'alternate-registered-domain-lookup':[('both','bind-two-real-registered-domains','ClientWorkflowStoreElement.memory'),('baseline','invoke',op),('negative','invoke',op)],
 'alternate-registered-field-lookup':[('both','bind-actual-domain-with-both-fields','ClientWorkflowStoreElement.memory'),('baseline','invoke',op),('negative','invoke',op)],
 'selected-projection-current-authority-revalidation':[('both','acquire-issued-projection','selectMemoryContext'),('baseline','invoke',op),('baseline','invoke-with-actual-compacted-projection','assembleMemoryModelRequest'),('negative','commit-targeted-membership-revocation','TrustedHostPolicy.authorize'),('negative','invoke',op),('negative','required-if-compaction-returns','assembleMemoryModelRequest')],
 'derived-source-guard-before-selected-recall':[('both','bind-native-domain-with-derived-field','ClientWorkflowStoreElement.memory'),('baseline','invoke',op),('baseline','select-required-derived-ref','selectMemoryContext'),('baseline','invoke','compactMemoryContext'),('baseline','invoke-with-actual-compacted-projection','assembleMemoryModelRequest'),('negative','invoke',op),('negative','required-if-candidate-returned','selectMemoryContext'),('negative','required-if-projection-returned','compactMemoryContext'),('negative','required-if-projection-returned','assembleMemoryModelRequest')]}
 assert [(t['phase'],t['event'],t['operation']) for t in steps]==table.get(route,direct)
if __name__=='__main__':run()
