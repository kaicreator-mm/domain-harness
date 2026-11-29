"""R44/R38 native method signature and applicable guard table, no runtime API invention."""
SCOPES={'user','app','session','task'}
REF_AXES={'field','domain','domain_pin','codec','codec_version'}
MEMORY_METHODS={
 'read':('WorkflowMemoryElement.read',['key','ref']),
 'query':('WorkflowMemoryElement.query',['key','request']),
 'metadata':('WorkflowMemoryElement.metadata',['ref']),
 'queryMetadata':('WorkflowMemoryElement.queryMetadata',['key','request']),
 'handoff':('WorkflowMemoryElement.handoff',['ref','target']),
 'dependent-recall':('compactMemoryContext',['root','memory','projection','maxBytes'])
}
TARGETS=dict(zip('foreign-user foreign-app foreign-session foreign-task wrong-field foreign-domain wrong-domain-pin wrong-codec wrong-codec-version'.split(),'user app session task field domain domain_pin codec codec_version'.split()))
def memory_route(method,axis):
 op,args=MEMORY_METHODS[method]
 if method in ('query','queryMetadata') and axis in ('domain_pin','codec','codec_version'):
  return 'registered-domain-bind-before-query','ClientWorkflowStoreElement.memory',['domain']
 if method=='dependent-recall':
  if axis in SCOPES:return 'selected-projection-current-authority-revalidation',op,args
  return 'derived-source-guard-before-selected-recall','WorkflowMemoryElement.capture',['key','scope','candidate']
 if method in ('query','queryMetadata'):
  if axis=='domain':return 'alternate-registered-domain-lookup',op,args
  if axis=='field':return 'alternate-registered-field-lookup',op,args
 return ('current-trusted-scope-guard' if axis in SCOPES else 'direct-native-argument'),op,args
# The only legal exact shape of MemoryQuery and MemoryRef. query/queryMetadata never take a ref.
REF_FIELDS={'id','revision','scope','fieldKey','domainId','domainPin','codecId','codecVersion','location'}
QUERY_FIELDS={'scope','limit','maxExamined','cursor'}
# Other already accepted R50 discriminator families: explicit actual signatures / stage boundaries.
NATIVE={
 'acknowledgeResult':('DurableWorkflowElement.acknowledgeResult',['runId','resultRevision']),
 'readResult':('DurableWorkflowElement.readResult',['runId']),
 'acknowledgeWaitPublication':('ClientWorkflowStoreElement.acknowledgeWaitPublication',['runId','waitId','publicationRevision']),
 'pendingWait':('ClientWorkflowStoreElement.pendingWait',['runId','waitId']),
 'listPendingWaits':('ClientWorkflowStoreElement.listPendingWaits',['runId','limit','cursor?']),
 'listDue':('ClientWorkflowStoreElement.listDue',['limit','cursor?']),
 'list':('ClientWorkflowStoreElement.list',['limit','cursor?']),
 'resolveWait':('DurableWorkflowElement.resolveWait',['runId','event']),
 'takeover':('DurableWorkflowElement.resume',['runId','expectedRevision']),
 'resume':('DurableWorkflowElement.resume',['runId','expectedRevision']),
 'control':('ClientWorkflowStoreElement.control',['runId','expectedControlRevision','action']),
 'dispatch':('executeDurableOperation',['root','operationSlot','input','adapter']),
 'declare':('DurableRebindManifest.declare',['build']),
 'ClientWorkflowStoreElement.bind':('ClientWorkflowStoreElement.bind',['definition']),
 'checkpoint/rebind':('DurableWorkflowElement.resume',['runId','expectedRevision']),
 # R50 shorthand registry.child for runtime child occurrence negatives is not a registration denial.
 # Actual registry.child registration is a distinct R53 direct-stage variant.
 'registry.child':('DurableExecutionContext.child',['slot','instanceKey','input']),
 'DurableExecutionContext.child':('DurableExecutionContext.child',['slot','instanceKey','input']),
 'actor':('DurableExecutionContext.actor',['slot','instanceKey','stage','input']),
 'region':('DurableExecutionContext.region',['slot','instanceKey','input']),
 # slot proof/codec rebind is observed at native rehydrate/resume guard, not registry.slot registration.
 'slot':('DurableWorkflowElement.resume',['runId','expectedRevision'])
}

def other_route(case,alias,axis):
 op,args=NATIVE[alias]
 route='actual-invocation'
 if case=='O62-03':
  if alias=='declare':
   op,args='ClientWorkflowStoreElement.bind',['definition']
   route='native-manifest-bind-guard'
  elif alias in ('checkpoint/rebind','slot'):
   route='persisted-native-rebind-guard'
  elif alias=='registry.child':
   route='native-child-occurrence-not-registration'
  elif alias=='region':
   route='native-region-current-graph-guard'
  elif alias=='ClientWorkflowStoreElement.bind':
   route='native-manifest-bind-guard'
  elif alias=='actor':
   route='native-actor-stage'
 elif case=='O69-02':
  if alias=='takeover':route='actual-former-owner-proof-before-resume'
  elif alias=='control' and axis=='control_revision':route='actual-invocation'
  else:
   op,args='executeDurableOperation',['root','operationSlot','input','adapter']
   route='retained-native-context-admission-guard'
 elif case=='O67-04':
  if axis in ('control_state','trusted_time','event_digest','cursor_scope'):route='actual-staged-current-guard'
 elif case in ('O67-03','O68-06') and axis=='none':route='actual-positive-repeat-or-revision-transition'
 return route,op,args

# New directly observed member stages. Each sequence is required in addition to the
# concrete control/negative invocation and native guard; removing a step is a failure.
NEW_STAGE_PROTOCOLS={
 'resume-stale-revision':['admit-current-run','actual-resume-current-revision','reset-same-run','actual-resume-stale-revision','observe-root-no-new-admission'],
 'close-after-store-fault':['actual-open-known','actual-control-close-reopen','acquire-competing-real-lock','observe-bounded-store-fault','release-lock','actual-close-existing-connection','observe-cleanup-and-reopen'],
 'inspect-limits-unauthorized':['open-known-current-policy','actual-authorized-inspectLimits','revoke-read-grant-only','actual-unauthorized-inspectLimits','observe-sanitized-return-no-profile'],
 'default-copy-mutation':['actual-default-factory','independent-29-field-check','attempt-returned-copy-mutation','actual-default-factory-again','observe-persisted-and-default-unchanged'],
 'handoff-revoked-membership':['capture-current-source','actual-authorized-handoff','reset-and-revoke-target-membership','actual-handoff-same-ref-target','observe-no-ref-authority-transfer'],
 'revoke-foreign':['capture-current-source','actual-authorized-revoke','reset-authenticate-foreign-caller','actual-revoke-same-ref','observe-confirmed-source-unchanged'],
 'remove-protected-ref':['capture-removable-ref','actual-authorized-remove','reset-and-bind-required-dependency-or-fence','actual-remove-protected-ref','observe-required-evidence-preserved'],
 'accepted-wait-wrong-source':['register-two-real-native-sources','actual-resolveWait-original-source-consumed','actual-current-context-acceptedWait-original','reset-same-consumed-state','actual-acceptedWait-other-registered-source','observe-no-accepted-typed-input'],
 'accepted-wait-stale-context':['consume-real-event-retain-issued-context','actual-current-context-acceptedWait','commit-valid-control-transition','actual-stale-issued-context-acceptedWait-same-source','observe-no-accepted-typed-input'],
 'control-stale-revision':['prepare-authorized-live-run','actual-control-current-revision','reset-same-run','actual-control-stale-revision','observe-status-revision-and-admission-unchanged'],
 'control-unauthorized':['prepare-authorized-live-run','actual-control-current-revision','reset-revoke-control-grant-only','actual-control-current-revision-denied','observe-status-revision-and-admission-unchanged'],
 'control-terminal':['prepare-authorized-paused-run','actual-control-resume','prepare-real-terminal-run-current-revision','actual-control-terminal-resume','observe-terminal-no-new-admission'],
 'stage-identity-conflict':['create-two-real-consistent-snapshots','actual-stageRestore-original','actual-stageRestore-same-tuple','actual-stageRestore-same-id-other-snapshot','observe-no-stage-replacement'],
 'close-pending-stage':['actual-create-stage','actual-control-close-reopen','actual-pending-verification-barrier','actual-close-existing-stage-safe-point','observe-restricted-reopen-and-cleanup'],
}
for variant in ['declare-conflicting-pin','register-child-conflict','register-actor-conflict','register-region-conflict','register-slot-conflict','register-adapter-conflict','register-wait-source-conflict','register-memory-domain-conflict']:
 NEW_STAGE_PROTOCOLS[variant]=['register-actual-native-original-key','actual-valid-declaration-control','fresh-builder-register-original','actual-conflicting-native-registration','observe-registration-return-throw-and-no-conflicting-manifest']
