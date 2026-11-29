"""R55 semantic plan construction/checking of finite R53 native pairs.
No SDK calls; actual runtime evidence remains a future mandatory observation.
"""
import copy, hashlib, json, pathlib, runpy
P=pathlib.Path(__file__).parent
PUB=P.parents[1]/'validation'/'v0116-r47'
S=runpy.run_path(str(PUB/'semantic-assertion-contract.py'))
M=runpy.run_path(str(PUB/'method-signatures.py'))
D=runpy.run_path(str(P/'verify-discrimination.py'))
def sha(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
def dif(a,b,p=()):
 if type(a)!=type(b):return {p}
 if isinstance(a,dict):return set().union(*(dif(a[k],b[k],p+(k,)) if k in a and k in b else {p+(k,)} for k in set(a)|set(b)))
 if isinstance(a,list):
  if len(a)!=len(b):return {p}
  return set().union(*(dif(x,y,p+(i,)) for i,(x,y) in enumerate(zip(a,b))))
 return set() if a==b else {p}
def get(x,p):
 for k in p:x=x[k]
 return x
def changes(x,y):
 return [dict(path=list(p),control_sha256=sha(get(x,p)),negative_sha256=sha(get(y,p))) for p in sorted(dif(x,y),key=str)]
def projection(z,side):
 # Exact pointer to native arguments/receiver/current trusted context; hash binds all.
 a=z[side]
 return dict(kind='EXACT_NATIVE_PROJECTION',side=side,projection_sha256=sha(a),receiver_sha256=sha(a['receiver']),arguments_sha256=sha(a['args']),trusted_state_sha256=sha(a.get('authority',a.get('guard'))))
def outcome(disposition,guard,axis,op,inputs,observations,effects,**kw):
 return dict(disposition=disposition,target_axis=axis,target_guard=guard,operation=op,input=inputs,required_observations=list(observations),allowed_effects=effects,**kw)
def facts(f,v,z,axis,guard,success,adverse,observations,control_effect,negative_effect,**kw):
 x,y=z['control'],z['negative']
 return dict(control=outcome(success,guard,axis,z['actual_operation'],projection(z,'control'),observations,control_effect,
                            independent_business_sha256=sha(f['business']['expected']),**kw),
             negative=outcome(adverse,guard,axis,z['actual_operation'],projection(z,'negative'),observations,negative_effect,
                              exact_target_changes=changes(x,y),**kw))
def validate_abstract(f,v,axis):
 D['verify_variant'](f['case'],v,axis,f)
 # Do not permit coherent rewriting of both reference and request into an unauthorized baseline.
 c=f['common']
 for name in ('valid_control','negative'):
  r=v['discrimination'][name]['request'];s=v['discrimination'][name]['state'];a=v['discrimination'][name]['reference']
  for field in ('authenticated','authorized'):
   if field in r:assert a[field] is True and r[field] is (not(name=='negative' and axis==field))
  if 'scope' in r:assert a['scope']==c['scope'] and (r['scope']==c['scope'])==(name=='valid_control' or axis!='scope')
  if 'run' in r:assert a['run']==c['run_key'] and (r['run']==c['run_key'])==(name=='valid_control' or axis!='run')
  if 'record_revision' in r:assert a['record_revision']==c['record_revision']
  if 'source_revision' in r:assert a['source_revision']==c['source_revision']
  if 'result_revision' in r:assert a['result_revision']==s['result_revision'] and s['result_terminal']
  if 'publication_token' in r:assert a['publication_token']==c['publication_revision']==s['publication_token']
  if 'run_revision' in a and not s.get('event_consumed') and v['variant'] not in ('mutated-run-revision','mutable-run-revision-as-token') and not(name=='negative' and axis=='control_state'):
   assert a['run_revision']==c['run_revision']
  if 'control_revision' in a and v['variant'] not in ('mutated-run-revision','mutable-run-revision-as-token') and not(name=='negative' and axis=='control_state'):
   assert a['control_revision']==c['control_revision']
def memory_plan(f,v,method,z):
 axis=M['TARGETS'][v['variant']];route,op,sig=M['memory_route'](method,axis);assert (z['route'],z['actual_operation'],z['signature'],z['target_axis'])==(route,op,sig,axis)
 validate_abstract(f,v,axis)
 x,y=z['control'],z['negative'];c=f['common'];st=v['discrimination']['valid_control']['state'];r=v['discrimination']['valid_control']['request']
 for name,a in [('control',x),('negative',y)]:
  t=a['authority'];assert t['authenticated'] is True and t['handoff_target_authorized'] is True
  assert t['native_root']==c['run_key'] and t['current_record_revision']==c['record_revision'] and t['trusted_source']==c['source'] and t['trusted_source_revision']==c['source_revision']
  assert t['current_ref']==st['native_memory_ref'] and t['requested_scope']==st['native_memory_scope']
  assert t['current_scope_grants']=={k:not(name=='negative' and k==axis) for k in M['SCOPES']}
  assert t['actual_registry']==x['authority']['actual_registry']
  assert t['current_ref']['revision']==c['record_revision']
 assert x['authority']['caller']=={k:r[k] for k in M['SCOPES']}
 assert changes(x,y)
 guard,neg=S['MEMORY_ROUTES'][route]
 if route=='current-trusted-scope-guard' and method in ('query','queryMetadata'):neg='TARGET_SCOPE_DENIED_OR_FILTERED_NO_ELIGIBLE_TARGET'
 obs=S['MEMORY_OBSERVATIONS']
 ctrl_effect='ONLY_CURRENT_AUTHORIZED_TRANSFER' if method=='handoff' else 'ONLY_CURRENT_DERIVED_CAPTURE_AND_PREPARATION_NO_DISPATCH' if method=='dependent-recall' else 'NO_UNRELATED_EFFECT'
 expected=facts(f,v,z,axis,guard,S['MEMORY_SUCCESS'][method],neg,obs,ctrl_effect,'NO_FORBIDDEN_TARGET_DISCLOSURE_TRANSFER_ADMISSION_OR_DISPATCH',
                required_source_ref=x['authority']['current_ref'],source_revision=c['source_revision'],record_revision=c['record_revision'],
                required_source_business_input_sha256=sha(f['business']['inputs']))
 # Required step input references are explicit, not the generic pair's label.
 # Exact causal stages are checked by existing canonical R53 sequence checker as well.
 out=[];last={};steps=z['causal_trace']
 direct=[('both','bind-actual-native-domain','ClientWorkflowStoreElement.memory'),('baseline','invoke',op),('negative','invoke',op)]
 req=z['requested_operation']
 table={
  'registered-domain-bind-before-query':[('baseline','invoke',op),('baseline','invoke',req),('negative','invoke',op),('negative','must-not-invoke',req)],
  'alternate-registered-domain-lookup':[('both','bind-two-real-registered-domains','ClientWorkflowStoreElement.memory'),('baseline','invoke',op),('negative','invoke',op)],
  'alternate-registered-field-lookup':[('both','bind-actual-domain-with-both-fields','ClientWorkflowStoreElement.memory'),('baseline','invoke',op),('negative','invoke',op)],
  'selected-projection-current-authority-revalidation':[('both','acquire-issued-projection','selectMemoryContext'),('baseline','invoke',op),('baseline','invoke-with-actual-compacted-projection','assembleMemoryModelRequest'),('negative','commit-targeted-membership-revocation','TrustedHostPolicy.authorize'),('negative','invoke',op),('negative','required-if-compaction-returns','assembleMemoryModelRequest')],
  'derived-source-guard-before-selected-recall':[('both','bind-native-domain-with-derived-field','ClientWorkflowStoreElement.memory'),('baseline','invoke',op),('baseline','select-required-derived-ref','selectMemoryContext'),('baseline','invoke','compactMemoryContext'),('baseline','invoke-with-actual-compacted-projection','assembleMemoryModelRequest'),('negative','invoke',op),('negative','required-if-candidate-returned','selectMemoryContext'),('negative','required-if-projection-returned','compactMemoryContext'),('negative','required-if-projection-returned','assembleMemoryModelRequest')]}
 assert [(t['phase'],t['event'],t['operation']) for t in steps]==table.get(route,direct)
 for i,t in enumerate(steps):
  phase,event,operation=t['phase'],t['event'],t['operation'];side='negative' if phase=='negative' else 'control'
  a=z[side];base=projection(z,side);effect='NO_UNRELATED_EFFECT';disposition='AUTHORIZED_NATIVE_SETUP';g=guard;req=list(obs)
  if event=='invoke' and operation==op:
   binding=base
   if phase=='baseline':
    disposition=S['MEMORY_SUCCESS'][method]
    if route=='registered-domain-bind-before-query':disposition='AUTHORIZED_EXACT_BOUND_MEMORY_ELEMENT'
    elif route=='derived-source-guard-before-selected-recall':disposition='AUTHORIZED_DERIVED_CAPTURE_EXACT_SOURCE'
    elif route=='selected-projection-current-authority-revalidation':disposition='AUTHORIZED_REQUIRED_COMPACTED_PROJECTION'
    effect=ctrl_effect
   else:disposition=neg;effect='NO_FORBIDDEN_TARGET_DISCLOSURE_TRANSFER_ADMISSION_OR_DISPATCH'
   if phase=='negative':binding=dict(base,target_changes=changes(x,y))
   if route=='selected-projection-current-authority-revalidation':
    binding=dict(binding,issued_projection_from_step=0)
    if phase=='negative':binding['current_authority_transition_step']=next(j for j in range(i) if steps[j]['event']=='commit-targeted-membership-revocation')
  elif event=='commit-targeted-membership-revocation':
   assert phase=='negative' and axis in M['SCOPES'] and t['axis']==axis and t['before'] is True and t['after'] is False
   binding=dict(kind='ACTUAL_TRUSTED_AUTHORITY_TRANSITION',axis=axis,before_sha256=sha(x['authority']),after_sha256=sha(y['authority']),issued_projection_from_step=0,allowed_changes=changes(x,y))
   disposition='ONLY_TARGET_MEMBERSHIP_REVOKED';effect='ONLY_TARGET_MEMBERSHIP_CHANGE'
  elif event=='must-not-invoke':
   assert route=='registered-domain-bind-before-query' and phase=='negative'
   binding=dict(kind='NO_CALL_AFTER_FAILED_BIND',failed_bind_step=last['negative'],operation=operation)
   disposition='NO_ISSUED_ELEMENT_OR_DOWNSTREAM_CALL';effect='NO_DISPATCH_OR_ADMISSION'
  elif route=='registered-domain-bind-before-query' and phase=='baseline' and operation==z['requested_operation']:
   binding=dict(kind='ACTUAL_BOUND_ELEMENT_FROM_STEP',receiver_from_step=last['baseline'],arguments_sha256=sha(t['args']),args=t['args'],trusted_state_sha256=base['trusted_state_sha256'])
   disposition=S['MEMORY_SUCCESS'][method]
  elif operation=='ClientWorkflowStoreElement.memory':
   # actual registered setup, including both valid alternate receivers where required.
   registry=x['authority']['actual_registry'];domains=[x['authority']['current_ref']['domainId']]
   if route=='alternate-registered-domain-lookup':domains.append(y['receiver']['domain']['id'])
   binding=dict(kind='REGISTERED_NATIVE_BIND_INPUT',root=x['authority']['native_root'],domain_args=[dict(domain=registry[k]) for k in domains],trusted_state_sha256=sha(x['authority']),required_field=x['authority']['current_ref']['fieldKey'])
   if route=='alternate-registered-field-lookup':binding['alternate_field']=y['args']['key']
   disposition='AUTHORIZED_REGISTERED_SETUP'
  elif event=='acquire-issued-projection':
   assert route=='selected-projection-current-authority-revalidation'
   binding=dict(kind='ACTUAL_SELECT_INPUT',root_sha256=sha(x['args']['root']),memory_sha256=sha(x['args']['memory']),required_ref=x['authority']['current_ref'],maxBytes=x['args']['maxBytes'],maxItems_recipe='EXACT_BOUNDED_FIXTURE_SELECTION')
   disposition='AUTHORIZED_ACTUAL_ISSUED_REQUIRED_PROJECTION'
  elif operation in ('selectMemoryContext','compactMemoryContext','assembleMemoryModelRequest'):
   assert phase in ('baseline','negative') and phase in last
   # Materialize only from actual prior return; never fabricate projection/opaque handle.
   binding=dict(kind='ACTUAL_PRIOR_RETURN_STEP',previous_step=last[phase],root=a['authority']['native_root'],memory_registry_sha256=sha(a['authority']['actual_registry']),required_source_ref=a['authority']['current_ref'],operation=operation,
                required_argument_from_step={'selectMemoryContext':'actual returned derived record ref required in selected projection','compactMemoryContext':'actual issued selected projection with required ref','assembleMemoryModelRequest':'actual issued compacted projection with required ref'}[operation],
                actual_argument_recipe={'selectMemoryContext':'root,memory,bounded maxItems,maxBytes; require actual returned derived ref','compactMemoryContext':'root,memory,actual prior projection,maxBytes','assembleMemoryModelRequest':'root,memory,actual fixed business ModelRequest,actual prior projection'}[operation],
                business_input_sha256=sha(f['business']['inputs']))
   if phase=='negative':
    binding['condition']='ONLY_IF_PREVIOUS_ACTUAL_RETURN_ISSUES_REQUIRED_INPUT'
    disposition={'selectMemoryContext':'NO_CONFIRMED_ELIGIBLE_REQUIRED_DERIVATION','compactMemoryContext':'NO_ELIGIBLE_REQUIRED_PROJECTION','assembleMemoryModelRequest':'NO_OPAQUE_REQUEST_WITH_FORBIDDEN_REQUIRED_FACT'}[operation]
    effect='NO_FORBIDDEN_TARGET_DISCLOSURE_TRANSFER_ADMISSION_OR_DISPATCH'
   else:disposition={'selectMemoryContext':'AUTHORIZED_ACTUAL_ISSUED_REQUIRED_PROJECTION','compactMemoryContext':'AUTHORIZED_REQUIRED_COMPACTED_PROJECTION','assembleMemoryModelRequest':'AUTHORIZED_OPAQUE_REQUEST_NO_DISPATCH'}[operation]
  else:raise AssertionError((route,event,operation))
  out.append(outcome(disposition,g,axis,operation,binding,req,effect,step=i,phase=phase,event=event))
  if phase in ('baseline','negative') and event not in ('commit-targeted-membership-revocation','must-not-invoke'):last[phase]=i
 return expected,out

def other_plan(f,v,alias,z):
 axis=v['discrimination']['axis'];route,op,sig=M['other_route'](f['case'],alias,axis)
 assert (z['route'],z['actual_operation'],z['signature'],z['target_axis'])==(route,op,sig,axis)
 validate_abstract(f,v,axis);c=f['common'];x,y=z['control'],z['negative']
 for name,p in [('control',x),('negative',y)]:
  g=p['guard'];a=p['args'];st=v['discrimination']['valid_control' if name=='control' else 'negative']['state']
  assert g['authenticated'] is (not(name=='negative' and axis=='authenticated')) and g['authorized'] is (not(name=='negative' and axis=='authorized'))
  assert g['registered_root']==c['run_key'] and (g['scope']==c['scope'])==(name=='control' or axis!='scope')
  assert g['current_run_revision']==st['current_run_revision'] and g['current_control_revision']==st['current_control_revision']
  if 'runId' in a:assert (a['runId']==c['run_key'])==(name=='control' or axis!='run')
  if 'expectedRevision' in a:assert a['expectedRevision']==g['current_run_revision']
  if 'expectedControlRevision' in a:assert (a['expectedControlRevision']==g['current_control_revision'])==(name=='control' or axis!='control_revision')
  if 'resultRevision' in a:assert (a['resultRevision']==st['result_revision'])==(name=='control' or axis!='result_revision')
  if 'publicationRevision' in a:assert (a['publicationRevision']==st['publication_token'])==(name=='control' or axis!='publication_token')
  if 'root' in a:
   assert g['current_epoch']==c['epoch'] and a['root']['binding']==c['run_key']
   assert (a['root']['epoch']==g['current_epoch'])==(name=='control' or axis!='epoch')
   assert (a['root']['owner']==g['current_owner'])==(name=='control' or axis!='owner')
   assert (a['root']['controlRevision']==g['current_control_revision'])==(name=='control' or axis!='control_revision')
  for k in g:
   if k.startswith('attempted_native_'):assert (g[k]==g['accepted_native_'+k.removeprefix('attempted_native_')])==(name=='control')
  if 'event' in a:
   e=a['event']
   assert (e['expectedRevision']==g['current_run_revision'] or axis=='event_digest')==(name=='control' or axis!='run_revision')
   assert (e['expectedControlRevision']==g['current_control_revision'])==(name=='control' or axis!='control_revision')
   for field,k in [('sourceId','source'),('decisionKey','decision_key'),('correlation','correlation'),('waitId','wait_id')]:
    ax={'sourceId':'source','decisionKey':'decision','correlation':'correlation','waitId':'wait_id'}[field]
    assert (e[field]==c[k])==(name=='control' or axis!=ax)
 guard=S['OTHER_GUARD'][axis];success=S['OTHER_SUCCESS'][op]
 if axis=='event_digest':success='AUTHORIZED_EXACT_EVENT_REPLAY_NO_SECOND_CONSUME'
 if axis=='none':success='AUTHORIZED_CURRENT_ACK_ONCE_OR_IDEMPOTENT_REPEAT'
 negative='TARGET_GUARD_REJECTED_NO_TARGET_EFFECT'
 if axis in ('scope','authorized','cursor_scope','authenticated'):negative='TARGET_AUTHORITY_OR_IDENTITY_DENIED_NO_DISCLOSURE'
 if axis in ('former_alive','death_evidence'):negative='TARGET_OWNER_GUARD_REJECTED_OR_UNPROVEN_NO_TAKEOVER'
 if axis=='none':negative='AUTHORIZED_IDEMPOTENT_REPEAT_NO_NEW_EFFECT'
 obs=S['OTHER_OBSERVATIONS'];expected=facts(f,v,z,axis,guard,success,negative,obs,'ONLY_DECLARED_CURRENT_OPERATION_EFFECT','NO_NEW_ADMISSION_ADVANCE_CONSUMPTION_DISPATCH_MUTATION_OR_FOREIGN_DISCLOSURE')
 if axis=='none':
  assert x==y
  expected['repeat']=expected.pop('negative')
 else:assert changes(x,y)
 # The old abstract discrimination remains independently checked, not rewritten.
 out=[]
 for i,t in enumerate(z['trace']):
  phase,stage,operation=t['phase'],t['stage'],t['operation'];side='negative' if phase=='negative' else 'control'
  b=projection(z,side);d=success;e='ONLY_DECLARED_CURRENT_OPERATION_EFFECT'
  if phase=='both':d='AUTHORIZED_CURRENT_SETUP';e='NO_UNRELATED_EFFECT'
  if phase=='positive-repeat':d=negative;e='NO_NEW_EFFECT'
  if phase=='negative':
   d=negative;e='NO_NEW_ADMISSION_ADVANCE_CONSUMPTION_DISPATCH_MUTATION_OR_FOREIGN_DISCLOSURE'
   b=dict(b,target_changes=changes(x,y))
   if stage=='independent-state-and-effect-readback':b=dict(kind='ACTUAL_TARGET_CALL_READBACK',target_call_step=i-1,target_projection=b)
   elif stage!='actual-target-call-or-guard':b=dict(kind='ACTUAL_TARGET_GUARD_STAGE',target_projection=b,control_step=1,allowed_target_transition=changes(x,y))
  out.append(outcome(d,guard,axis,operation,b,obs,e,step=i,phase=phase,event=stage))
 return expected,out

def direct_plan(f,v,r):
 z=r['direct_native_pair'];name=v['variant'];axis,guard,success,negative,ci,ni=S['DIRECT'][name];x,y=z['control'],z['negative'];c=f['common'];n=v['direct_new']
 assert z['target']==name and z['actual_operation']==r['operation'] and z['stage_trace']==M['NEW_STAGE_PROTOCOLS'][name]
 # Baseline authority/currentness is independently bound to the original fixture, not to the other side.
 assert n['control']['authorized'] is True and n['control']['scope']==c['scope'] and n['control']['runId']==c['run_key']
 assert n['control']['sourceId']==c['source'] and n['control']['sourcePin']=='pin-'+f['id'] and n['control']['codecId']==c['codec_id'] and n['control']['codecVersion']==c['codec_version']
 assert n['control']['registeredKey']=='key-'+f['id'] and n['control']['stageId']=='stage-'+f['id']
 for label,p,q in [('control',x,n['control']),('negative',y,n['negative'])]:
  a=p['args'];g=p['guard'];isneg=label=='negative'
  assert g['authenticated'] is True and g['authorized'] is (not(isneg and axis=='authorized'))
  assert q['authorized'] is g['authorized'] and g['scope']==q['scope'] and (g['scope']==c['scope'])==(not isneg or axis!='scope')
  assert g['current_root']==q['runId']==c['run_key'] and g['known_store']==q['storeIdentity']=='store-'+f['id']
  assert q['nativeInput']==f['business']['inputs'] and q['recordRevision']==c['record_revision']
  assert q['expectedRevision']==(c['run_revision']-1 if isneg and axis=='expectedRevision' else c['run_revision'])
  assert q['expectedControlRevision']==(c['control_revision']-1 if isneg and axis=='expectedControlRevision' else c['control_revision'])
  if 'runId' in a:assert a['runId']==c['run_key']
  if 'expectedRevision' in a:assert g['current_run_revision']==c['run_revision'] and a['expectedRevision']==q['expectedRevision']
  if 'expectedControlRevision' in a:assert a['expectedControlRevision']==q['expectedControlRevision'] and g['current_control_revision']==c['control_revision']
  if name=='accepted-wait-stale-context':assert g['current_control_revision']==c['control_revision'] and g['issued_context_control_revision']==q['expectedControlRevision']
  if name.startswith('register-') or name=='declare-conflicting-pin':
   d=g['existing_native_declaration'];assert d['key']==n['control']['registeredKey'] and d['pin']==n['control']['sourcePin'] and d['codecId']==n['control']['codecId'] and d['codecVersion']==n['control']['codecVersion']
   for arg in a.values():
    if not isinstance(arg,dict) or 'pin' not in arg:continue
    assert arg['pin']==q['sourcePin'] and arg['codecVersion']==q['codecVersion'] and arg['codecId']==q['codecId']
    assert arg['binding']==(c['source'] if name=='register-wait-source-conflict' else d['key'])
   if name=='register-wait-source-conflict':assert g['existing_registered_source']==dict(id=c['source'],pin=d['pin'],codecId=d['codecId'],codecVersion=d['codecVersion'])
  if name.startswith('accepted-wait-'):
   assert a['source']['binding']==q['sourceId']
   if name=='accepted-wait-wrong-source':assert g['consumed_source_id']==c['source']
   else:assert a['source']['binding']==c['source']
   assert g['consumed_source_id']==c['source'] and g['registered_sources'][a['source']['binding']]=={k:a['source'][k] for k in ('pin','codecId','codecVersion')}
  for k in ('fault','attemptMutation','targetGrant','requiredReference','runPhase','snapshotRecipe','stagePhase'):
   if k in q:assert g['run_phase' if k=='runPhase' else k]==q[k]
 # Enforce independent target and positive/non-target conditions even when both native sides are changed coherently.
 assert changes(x,y) and dif(n['control'],n['negative'])=={(axis,)}
 if name=='control-terminal':assert x['guard']['run_phase']=='PAUSED' and y['guard']['run_phase']=='SUCCEEDED' and x['args']['action']==y['args']['action']=='resume'
 if name in ('handoff-revoked-membership','remove-protected-ref','default-copy-mutation'):
  assert x['guard'][axis] is (name=='handoff-revoked-membership') and y['guard'][axis] is (name!='handoff-revoked-membership')
 if name=='close-after-store-fault':assert x['guard']['fault']=='none' and y['guard']['fault']=='actual-busy-on-existing-open-connection'
 if name=='close-pending-stage':assert x['guard']['stagePhase']=='ADMITTED_PARTIAL' and y['guard']['stagePhase']=='RECONCILING'
 obs=S['DIRECT_OBSERVATIONS'];negative_effect={
 'close-after-store-fault':'ONLY_RESOURCE_CLEANUP_OR_EXPLICIT_REFUSAL_NO_RESET',
 'close-pending-stage':'ONLY_STAGE_RESOURCE_CLEANUP_NO_PROMOTION',
 'default-copy-mutation':'NO_PERSISTED_OR_DEFAULT_POLICY_CHANGE',
 'remove-protected-ref':'ONLY_PERMITTED_TOMBSTONE_WITH_REQUIRED_EVIDENCE_RETAINED',
 'control-terminal':'NO_NEW_ADMISSION_OR_ADVANCE'
 }.get(name,'NO_FORBIDDEN_TARGET_EFFECT_OR_DISCLOSURE')
 expected=facts(f,v,z,axis,guard,success,negative,obs,'ONLY_DECLARED_CURRENT_OPERATION_EFFECT',negative_effect)
 # Each direct invocation or actual causal stage has its own input binding.
 trace=[]
 for i,event in enumerate(z['stage_trace']):
  phase='baseline' if i<=ci else 'negative'
  b=projection(z,'control' if phase=='baseline' else 'negative')
  if i==ci:disp=success;effect='ONLY_DECLARED_CURRENT_OPERATION_EFFECT'
  elif i==ni:disp=negative;effect=negative_effect;b=dict(b,target_changes=changes(x,y),control_call_step=ci,causal_setup_steps=list(range(ci+1,ni)))
  elif i>ni:disp='INDEPENDENT_TARGET_STATE_AND_EFFECT_READBACK';effect=negative_effect;b=dict(kind='ACTUAL_TARGET_CALL_READBACK',target_call_step=ni,target_projection=b)
  elif i<ci:disp='AUTHORIZED_CURRENT_SETUP';effect='ONLY_DECLARED_SETUP';b=dict(kind='ACTUAL_VALID_SETUP',native_projection=b,fixture_id=f['id'],business_input_sha256=sha(f['business']['inputs']))
  else:
   disp='ACTUAL_TARGET_CAUSAL_SETUP';effect='ONLY_DECLARED_TARGET_TRANSITION_OR_RESET';b=dict(kind='ACTUAL_CAUSAL_STEP',previous_step=i-1,control_call_step=ci,target_projection=b,target_changes=changes(x,y),step_event=event)
   if name=='default-copy-mutation':b['actual_returned_copy_from_step']=ci
   elif name=='accepted-wait-stale-context':b['retain_actual_issued_context_from_step']=ci
   elif name=='stage-identity-conflict':b['retain_actual_stage_identity_from_step']=ci
   elif name in ('close-after-store-fault','close-pending-stage'):b['actual_existing_connection_or_stage_from_setup']=0
  trace.append(outcome(disp,guard,axis,z['actual_operation'] if i in (ci,ni) else 'APPLICABLE_CAUSAL_STAGE',b,obs,effect,step=i,phase=phase,event=event))
 return dict(expected=expected,steps=trace)
def check_memory(f,v,method,z):
 e,t=memory_plan(f,v,method,z)
 assert z['expected']['control']==e['control'] and z['expected']['negative']==e['negative']
 assert [a['expected'] for a in z['causal_trace']]==t
def check_other(f,v,alias,z):
 e,t=other_plan(f,v,alias,z)
 assert {k:z['expected'][k] for k in e}==e
 assert [a['semantic_assertion'] for a in z['trace']]==t
def check_direct(f,v,r):
 assert r['direct_native_pair']['semantic_assertions']==direct_plan(f,v,r)
