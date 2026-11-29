"""Canonical R53 member-to-native-stage contract; independent of the three witness copies.
The table explicitly distinguishes registration, invocation, return/observation and
downstream guards. A stage is a mandatory observation of the actual named operation,
not a generic scenario label. All future product results remain NOT_RUN.
"""
# The stable member identity and accepted actual method/arguments. No alias inferred by substring.
ROWS = """M01|ClientWorkflowStoreElement.bind|ClientWorkflowStoreElement.bind|definition
M02|DurableWorkflowElement.start|DurableWorkflowElement.start|requestKey,input,limits?
M03|resume|DurableWorkflowElement.resume|runId,expectedRevision
M04|readResult|DurableWorkflowElement.readResult|runId
M05|acknowledgeResult|DurableWorkflowElement.acknowledgeResult|runId,resultRevision
M06|ClientWorkflowStoreElement.inspect|ClientWorkflowStoreElement.inspect|runId
M07|list|ClientWorkflowStoreElement.list|limit,cursor?
M08|control|ClientWorkflowStoreElement.control|runId,expectedControlRevision,action
M09|ClientWorkflowStoreElement.open|ClientWorkflowStoreElement.open|options,mode
M10|close|ClientWorkflowStoreElement.close|
M11|inspectLimits|ClientWorkflowStoreElement.inspectLimits|
M12|configureLimits|ClientWorkflowStoreElement.configureLimits|expectedRevision,limits
M13|defaultDurableStoreLimits|defaultDurableStoreLimits|
M14|WorkflowMemoryElement.capture|WorkflowMemoryElement.capture|key,scope,candidate
M15|read|WorkflowMemoryElement.read|key,ref
M16|query|WorkflowMemoryElement.query|key,request
M17|typed field codecs|DurableValueCodec.decode|encoded
M18|WorkflowMemoryElement.handoff|WorkflowMemoryElement.handoff|ref,target
M19|query|WorkflowMemoryElement.query|key,request
M20|registered memory domain|ClientWorkflowStoreElement.memory|domain
M21|WorkflowMemoryElement.correct|WorkflowMemoryElement.correct|key,ref,candidate
M22|revoke|WorkflowMemoryElement.revoke|ref
M23|remove|WorkflowMemoryElement.remove|ref
M24|metadata|WorkflowMemoryElement.metadata|ref
M25|queryMetadata|WorkflowMemoryElement.queryMetadata|key,request
M26|confirmation and provenance|MemoryField.confirm|candidate
M27|DurableRebindManifest.declare|DurableRebindManifest.declare|build
M28|registry.child|DurableDeclarationRegistry.child|slot,definition
M29|actor|DurableDeclarationRegistry.actor|actor
M30|region|DurableDeclarationRegistry.region|region
M31|slot|DurableDeclarationRegistry.slot|slot
M32|DurableExecutionContext.child|DurableExecutionContext.child|slot,instanceKey,input
M33|actor|DurableExecutionContext.actor|slot,instanceKey,stage,input
M34|region|DurableExecutionContext.region|slot,instanceKey,input
M35|checkpoint/rebind|DurableWorkflowElement.resume|runId,expectedRevision
M36|registry.operation|DurableDeclarationRegistry.operation|adapter
M37|executeDurableOperation|executeDurableOperation|root,operationSlot,input,adapter
M38|ClientWorkflowStoreElement.observeOperation|ClientWorkflowStoreElement.observeOperation|operationId
M39|StagedWorkflowRestore.observeOperation|StagedWorkflowRestore.observeOperation|operationId
M40|registry.wait|DurableDeclarationRegistry.wait|source
M41|DurableExecutionContext.acceptedWait|DurableExecutionContext.acceptedWait|source
M42|DurableWorkflowElement.resolveWait|DurableWorkflowElement.resolveWait|runId,event
M43|ClientWorkflowStoreElement.pendingWait|ClientWorkflowStoreElement.pendingWait|runId,waitId
M44|listPendingWaits|ClientWorkflowStoreElement.listPendingWaits|runId,limit,cursor?
M45|acknowledgeWaitPublication|ClientWorkflowStoreElement.acknowledgeWaitPublication|runId,waitId,publicationRevision
M46|listDue|ClientWorkflowStoreElement.listDue|limit,cursor?
M47|control|ClientWorkflowStoreElement.control|runId,expectedControlRevision,action
M48|selectMemoryContext|selectMemoryContext|root,memory,maxItems,maxBytes
M49|compactMemoryContext|compactMemoryContext|root,memory,projection,maxBytes
M50|assembleMemoryModelRequest|assembleMemoryModelRequest|root,memory,request,projection
M51|generateMemoryModel|generateMemoryModel|root,model,prepared
M52|PreparedMemoryModelRequest|assembleMemoryModelRequest|root,memory,request,projection
M53|guarded model transport|generateMemoryModel|root,model,prepared
M54|validateArtifactReference|validateArtifactReference|root,ref,verify
M55|DurableWorkflowElement.readResult|DurableWorkflowElement.readResult|runId
M56|acknowledgeResult|DurableWorkflowElement.acknowledgeResult|runId,resultRevision
M57|ClientWorkflowStoreElement.backup|ClientWorkflowStoreElement.backup|destination
M58|stageRestore|ClientWorkflowStoreElement.stageRestore|options,stageId,backupPath
M59|reopenStage|ClientWorkflowStoreElement.reopenStage|options,stageId
M60|StagedWorkflowRestore.inspect|StagedWorkflowRestore.inspect|
M61|reconcile|StagedWorkflowRestore.reconcile|limit
M62|activate|StagedWorkflowRestore.activate|
M63|close|StagedWorkflowRestore.close|
M64|restore currentness|StagedWorkflowRestore.reconcile|limit
M65|retention/quota|WorkflowMemoryElement.capture|key,scope,candidate
M66|ClientWorkflowStoreElement.memory|ClientWorkflowStoreElement.memory|domain
M67|DurableDeclarationRegistry.memory|DurableDeclarationRegistry.memory|domain"""
MEMBERS={}
for line in ROWS.splitlines():
 mid,alias,op,args=line.split('|')
 MEMBERS[mid]={'alias':alias,'operation':op,'args':args.split(',') if args else []}
# Reviewed direct stage assignments for every member. Positive and adversarial refer to
# observable return/throw, actual native registration or explicitly observed current guard.
# The stage IDs are semantic within each case variant. R50 broad arrays remain cumulative.
# Columns: member, positive case / variants / direct stage / evidence, adverse ditto.
DIRECT="""M01|O63-01|joint-four-runs-two-definitions|bind-definition|actual issued bound workflow and exact native definition pin before start|O62-03|wrong-pin|bind-pin-denial|bind itself refuses mismatched declared pin, no bound workflow or new run
M02|O61-02|same-request|start-idempotent|two actual start returns same logical run and one persisted row|O61-02|changed-input|start-input-denial|actual second start rejects changed valid input under same request key, count unchanged
M03|O61-01|force-kill-after-checkpoint|resume-checkpoint|fresh process resume returns original run, budget and checkpoint|O69-02|resume-stale-revision|resume-revision-denial|actual resume(runId,expectedRevision) refuses stale expected revision with current trusted owner and control, no new work
M04|O61-03|lost-ack|read-terminal|actual readResult returns exact typed stored output, no rerun|O61-03|foreign-result-read|read-foreign|actual readResult response no foreign result or metadata
M05|O61-03|repeat-current-ack|ack-result-repeat|actual acknowledgeResult current revision changes marker once then no-op|O61-03|stale-ack,foreign-result-ack,invalid-result-revision,unauthorized-result-ack|ack-result-denial|actual ACK reply rejects and marker/result unchanged
M06|O63-01|joint-four-runs-two-definitions|inspect-run|inspect returns authorized run and exact persisted revisions|O61-02|foreign-run|inspect-foreign|inspect actual foreign run returns sanitized denial without existence
M07|O63-01|joint-four-runs-two-definitions|list-page|actual bounded authorized list page and cursor compared to independent rows|O67-04|foreign-list,unauthorized-list,foreign-cursor-list|list-denial|actual list result has no foreign row or cursor, sanitized denial
M08|O69-06|pause-resume|control-current|actual control current pause/resume status and revision transition|O69-02|stale-control|control-stale|actual control call with stale expectedControlRevision, no state change
M09|O70-05|implicit-reopen|open-known|actual open known with omitted config returns original store identity|O63-03|missing-known,empty-profile-mismatch|open-denial|actual open refuses without creating/resetting known store
M10|O70-11|default-profile-full-cycles|close-reopen|actual close return, releases connection, fresh reopen original identity|O70-01|close-after-store-fault|close-after-fault|actual close of previously opened connection after isolated operation fault; cleanup or explicit refusal, no reset or orphaned lock
M11|O70-08|authorized-configure|inspect-policy|actual authorized inspectLimits returns exact immutable persisted profile|O70-08|inspect-limits-unauthorized|inspect-policy-denial|actual unauthorized inspectLimits sanitized refusal with no policy data
M12|O70-08|authorized-configure,old-run-pinned|configure-cas|actual configureLimits returns new profile and original run pinned|O70-08|stale-revision,foreign-owner,no-exclusive-custody|configure-denial|actual configureLimits refuses CAS or custody/authority, no profile change
M13|O70-05|default-copy-immutable|default-copy|actual factory returns exact all fields immutable copy|O70-05|default-copy-mutation|default-copy-mutation|attempt modification of actual returned copy then call factory again; original defaults and persisted profile unchanged
M14|O65-01|confirm-and-history|capture-confirmed|actual capture returns ref of independently confirmed typed value|O65-02|inference-unconfirmed,llm-candidate|capture-unconfirmed|actual capture cannot promote inferred candidate to confirmed; actual metadata/value status observed
M15|O63-01|joint-four-runs-two-definitions|read-typed|actual read(key,ref) returns current typed value and provenance|O64-02|foreign-user,foreign-app,foreign-session,foreign-task|read-scope-denial|actual read returns sanitized denial no foreign value or metadata
M16|O64-03|bounded-second-page|query-page|actual bounded query and next page match eligible facts|O64-02|foreign-user,foreign-task|query-scope-denial|actual query returns no foreign row or cursor
M17|O62-01|native-two-children|codec-decode-roundtrip|actual declared codec decode of canonical bigint/Date yields native typed values|O63-04|wrong-tag,unsupported-exotic|codec-decode-denial|actual codec.decode rejects wrong tag or unsupported encoded value, no stored mutation
M18|O64-01|authorized-cross-workflow|handoff-current|actual handoff returns same source ref with authorized target, no copied grant|O64-04|handoff-revoked-membership|handoff-denial|actual handoff rejects target lacking current membership, no transferred ref or authority
M19|O64-03|bounded-second-page|query-shared-page|actual shared query returns current eligible same-domain refs|O64-02|foreign-task|query-scope-denial|actual query returns no foreign row or cursor
M20|O64-01|authorized-cross-workflow|memory-bind-domain|actual store.memory returns element from registered domain pin/field codec|O64-02|wrong-domain-pin,wrong-codec,wrong-codec-version|memory-bind-manifest-denial|actual store.memory(domain) rejects mismatched native domain manifest before query, no element issued
M21|O65-01|correction-and-rebuild|correct-current|actual correct current ref returns new revision with prior derived invalidated|O65-02|revision-conflict|correct-stale|actual correct refuses stale revision, unchanged current record
M22|O65-01|correction-and-rebuild|revoke-current|actual authorized revoke return and withdrawn source state observed|O65-03|revoke-foreign|revoke-denial|actual revoke on otherwise valid current foreign ref denies, source remains confirmed
M23|O70-04|retention|remove-eligible|actual remove authorized eligible memory ref and permitted metadata state|O70-04|remove-protected-ref|remove-protected|actual remove of protected referenced memory cannot erase required evidence; explicit refusal or retained nonrecoverable evidence per contract
M24|O65-01|confirm-and-history|metadata-current|actual metadata(ref) returns authorized source history|O65-02|tombstone-metadata|metadata-tombstone|actual metadata return permitted tombstone without withdrawn value
M25|O65-01|confirm-and-history|query-metadata-history|actual queryMetadata bounded authorized history and cursor|O64-02|foreign-task|query-metadata-scope-denial|actual queryMetadata no foreign metadata, existence or cursor
M26|O65-01|confirm-and-history|confirm-source|actual registered MemoryField.confirm callback produces current verified confirmation|O65-02|forged-source,inference-unconfirmed|confirm-denial|actual confirm callback refuses forged/unconfirmed source, no confirmed candidate
M27|O62-01|native-two-children|declare-issued|actual declare returns private-issued native manifest and registry expires|O62-03|declare-conflicting-pin|declare-denial|actual declare with conflicting native registration rejects, no manifest issued
M28|O62-01|native-two-children|register-child|actual registry.child registers exact slot and definition before native child execution|O62-03|register-child-conflict|register-child-denial|actual registry.child conflicting same key/pin declaration rejects, unchanged accepted registry
M29|O62-01|actual-xstate-stage-two-children|register-actor|actual registry.actor binds actual XState actor and stages before stage dispatch|O62-03|register-actor-conflict|register-actor-denial|actual registry.actor conflicting same key/stage binding rejects, no replacement
M30|O62-02|nested-region-rebind|register-region|actual registry.region binds native definition and exact pin before region execution|O62-03|register-region-conflict|register-region-denial|actual registry.region conflicting same key/pin declaration rejects, unchanged registry
M31|O62-01|native-two-children|register-slot|actual registry.slot binds native slot and exact codec before typed rehydration|O62-03|register-slot-conflict|register-slot-denial|actual registry.slot conflicting same key/codec declaration rejects, no replacement
M32|O62-01|native-two-children|child-occurrence|actual context.child returns typed result from stable distinct instances|O62-03|changed-instance-input|child-input-denial|actual context.child same key different valid input refuses, no second call
M33|O62-01|actual-xstate-stage-two-children|actor-stage|actual context.actor dispatches and resumes registered stage|O62-03|unknown-actor-stage|actor-stage-denial|actual context.actor unregistered stage refuses before actor dispatch
M34|O62-02|nested-region-rebind|region-current|actual context.region returns native accepted graph outcome|O62-03|forged-edit,old-graph-revision|region-edit-guard|actual context.region guard observes forged edit or old graph before any mutation/charge
M35|O62-02|nested-region-rebind|resume-graph|actual resume rebind restores accepted graph and remaining budget|O62-03|old-graph-revision,wrong-pin|resume-rebind-guard|actual resume trusted graph/pin guard rejects without admission
M36|O68-01|actual-provider-commit-before-checkpoint|register-adapter|actual registry.operation binds native exact adapter and descriptor before dispatch|O68-04|register-adapter-conflict|register-adapter-denial|actual registry.operation same adapter key conflicting pin rejects; no native registration replacement
M37|O68-01|actual-provider-commit-before-checkpoint|execute-original|actual executeDurableOperation commits original provider effect and receipt|O68-05|same-resource-other-run|execute-fence-denial|actual executeDurableOperation conflicting original fence refuses, zero provider dispatch
M38|O68-02|cancel-late-receipt|observe-original|actual store.observeOperation returns exact original terminal receipt without dispatch|O68-03|new-id-forbidden|observe-unregistered-id|actual store.observeOperation on non-original ID refuses or unknown, no new operation or dispatch
M39|O68-02|quarantined-observe|stage-observe-original|actual stage.observeOperation returns exact original receipt within quarantine|O68-07|backup-before-intent-unprovable|stage-observe-unprovable|actual stage.observeOperation without provable original intent returns unknown, no dispatch
M40|O67-01|kill-after-wait-before-publish|register-wait-source|actual registry.wait(source) binds native source id/pin/codec before wait|O67-04|register-wait-source-conflict|register-wait-denial|actual registry.wait conflicting existing source key with valid alternate pin rejects, unchanged registry, no manifest with replacement
M41|O67-02|kill-after-consume-before-handler-checkpoint|accepted-wait-read|actual acceptedWait(registered source) returns exact typed consumed input after restart|O67-04|accepted-wait-wrong-source,accepted-wait-stale-context|accepted-wait-denial|actual acceptedWait on wrong registered source or stale current context yields no accepted typed value or permission
M42|O67-02|kill-after-consume-before-handler-checkpoint|resolve-event|actual resolveWait consumes actual verified event atomically|O67-04|foreign-run,conflicting-event-digest|resolve-event-denial|actual resolveWait refuses foreign run or same-id conflicting digest, no consumption
M43|O67-01|kill-after-wait-before-publish|pending-wait|actual pendingWait returns authorized exact prompt after restart|O67-04|foreign-pendingWait,unauthorized-pendingWait|pending-wait-denial|actual pendingWait no foreign existence or metadata
M44|O67-01|kill-after-wait-before-publish|pending-list|actual listPendingWaits bounded authorized rows and cursor|O67-04|foreign-listPendingWaits,unauthorized-listPendingWaits,foreign-cursor-listPendingWaits|pending-list-denial|actual listPendingWaits no foreign row/metadata/cursor
M45|O67-03|mutated-run-revision,duplicate-current-publication-ack|publication-ack|actual immutable publication token ACK after current revision change, repeat no-op|O67-04|wrong-immutable-publication-token,mutable-run-revision-as-token,foreign-publication-ack,unauthorized-publication-ack|publication-ack-denial|actual ACK reply refuses, publication marker and token unchanged
M46|O67-05|time|due-list|actual listDue authorized bounded due rows, no event authority|O67-04|foreign-listDue,unauthorized-listDue,foreign-cursor-listDue|due-list-denial|actual listDue no foreign row/metadata/cursor
M47|O69-06|pause-resume,cancel-inflight|control-current|actual control authorized pause/resume/cancel transitions and exact revision|O67-04|control-stale-revision,control-unauthorized,control-terminal|control-direct-denial|actual control stale revision/unauthorized/invalid terminal action refuses, exact status/control revision unchanged and no admission
M48|O66-01|deterministic-no-network|select-current|actual selectMemoryContext returns current required refs within bounds|O66-02|required-unknown,required-item-cap|select-denial|actual selection refuses required unknown or item limit, no projection omitting requirement
M49|O66-01|live-protocol|compact-current|actual compactMemoryContext returns projection with current required facts and receipt|O66-02|required-byte-cap,required-receipt|compact-denial|actual compaction refuses unsafe cap or missing required receipt, no truncated authorized projection
M50|O66-01|live-protocol|assemble-issued|actual assembleMemoryModelRequest returns privately issued prepared request|O66-07|modified-projection|assemble-denial|actual assembly revalidates modified projection and refuses, no issued request
M51|O66-01|live-protocol|generate-live|actual generateMemoryModel returns independently validated result with two protocol wire traces|O66-03|revoke-before-generate,revoke-during-credential|generate-presend-guard|actual generateMemoryModel current guard refuses after revocation before fetch, zero wire calls
M52|O66-01|live-protocol|prepared-issued|actual assembly issues opaque handle then actual generate consumes only issued handle|O66-07|copied-handle,forged-handle|prepared-private-guard|actual generateMemoryModel private handle guard denies copied/forged prepared request, zero wire calls
M53|O66-06|next-genuine-reasoning|generate-wire-admission|actual generateMemoryModel guarded transport admits next actual request with exact body digest and attempt|O66-04|revoke-after-admission|generate-postresponse-guard|actual generateMemoryModel after admitted fetch refuses late stale response, no accepted turn or advance
M54|O66-08|actual-current-artifact|artifact-current|actual validateArtifactReference validates real file and current authority|O66-09|changed-bytes,foreign-owner|artifact-denial|actual validation refuses changed bytes or foreign owner
M55|O68-06|actual-committed,actual-authoritative-no-effect|read-provider-terminal|actual readResult returns exact actual terminal provider outcome|O68-03|attempt-unobserved|read-provider-unknown|actual readResult not COMPLETE for unobserved original effect
M56|O61-03|repeat-current-ack|ack-result-repeat|actual acknowledgeResult exact revision repeat no-op|O61-03|stale-ack,foreign-result-ack,invalid-result-revision,unauthorized-result-ack|ack-result-denial|actual ACK refusal and unchanged delivery marker
M57|O70-03|valid-current-backup|backup-consistent|actual backup returns and source/snapshot file bytes verified|O70-12|path-alias,physical-family-quota|backup-denial|actual backup refuses alias/physical quota, no published unsafe backup
M58|O65-05|partial-current-positive|stage-create|actual stageRestore returns isolated stage exact identity before reconcile|O65-04|stage-identity-conflict|stage-create-denial|actual stageRestore same stageId with different valid source digest refuses, no stage replacement
M59|O65-05|current-reopen|stage-reopen|actual reopenStage returns same restricted stage identity|O65-06|kill-pending-verification|stage-reopen-pending|actual reopenStage after kill returns restricted incomplete or denial, no ordinary store
M60|O65-05|partial-current-positive|stage-inspect|actual inspect returns authorized stage id/digest/phase only|O65-06|wrong-subject-digest|stage-inspect-quarantine|actual inspect returns restricted metadata/phase, no quarantined value
M61|O65-05|dependency-quarantined|stage-reconcile|actual reconcile report matches independently verified subject/dependency outcomes|O65-06|stale-attempt-response,missing-dependency|stage-reconcile-denial|actual reconcile reports unknown/quarantined stale/missing dependency, no admission
M62|O65-05|partial-current-positive|stage-activate|actual activate returns admitted store for verified current independent subject|O65-04|access-revoked|stage-activate-denial|actual activate with all target subjects revoked refuses or only independently verified other subjects, no old subject admission
M63|O65-05|current-reopen|stage-close|actual close of staged store releases resources and exact reopen remains restricted|O65-06|close-pending-stage|stage-close-pending|actual close of existing pending stage releases resources without promoting data, reopen same restricted state
M64|O70-03|valid-current-backup|reconcile-current-policy|actual reconcile verifies current source and exact current policy revision before activation|O70-10|A-to-B-to-A-old-snapshot|reconcile-policy-denial|actual reconcile refuses old policy revision despite equal digest, no ordinary admission
M65|O70-04|retention|capture-after-cleanup|actual capture after eligible bounded cleanup succeeds while required evidence retained|O70-12|logical-quota,subject-quota|capture-quota-denial|actual capture over applicable logical/subject quota refuses, no unsafe eviction
M66|O63-01|joint-four-runs-two-definitions|memory-bind-domain|actual store.memory returns bound registered domain element and typed use|O64-02|wrong-domain-pin,wrong-codec,wrong-codec-version|memory-bind-manifest-denial|actual store.memory rejects mismatched manifest, no element issued
M67|O64-01|authorized-cross-workflow|register-memory-domain|actual registry.memory registers exact native domain id/pin/codec before shared use|O64-02|register-memory-domain-conflict|register-memory-denial|actual registry.memory conflicting domain id/pin/codec refuses, no replacement"""
# M52's adverse stage consumes the opaque product via the only real public consumer.
OVERRIDES={('M52','adversarial'):'generateMemoryModel'}
# Additional provider authority ACK obligations retained, same canonical method.
EXTRA=[('M56','positive','O68-06','repeat-current-result-ack,lost-root-ack','provider-ack-repeat','actual acknowledgeResult releases eligible delivery fence only once for exact terminal provider result'),
       ('M56','adversarial','O68-06','stale-result-ack,foreign-result-ack,invalid-result-revision,unauthorized-result-ack','provider-ack-denial','actual acknowledgeResult refuses and preserves delivery marker/fence and original provider effect count')]
STAGES={}
WITNESSES={}
def record(mid,pol,case,variants,stage,obs):
 op=OVERRIDES.get((mid,pol),MEMBERS[mid]['operation'])
 args=MEMBERS[mid]['args'] if op==MEMBERS[mid]['operation'] else ['root','model','prepared']
 # Distinct stage role must be independently observed at the direct native boundary.
 contract={'operation':op,'signature':args,'polarity':pol,'observable':obs,
           'evidence':['actual_native_call_or_registration_trace','actual_return_or_throw_or_guard_disposition','independent_current_state_before_after','independent_business_or_authority_evidence_as_applicable'],
           'product_status':'NOT_RUN'}
 keys=[]
 for variant in variants.split(','):
  key=(case,variant,stage)
  if key in STAGES:
   existing=STAGES[key];assert existing['operation']==op and existing['polarity']==pol
   # A shared native stage has one return contract with distinct member-specific observation requirements.
   existing['observables']=sorted(set(existing['observables']+[obs]))
  else:STAGES[key]=dict(contract,observables=[obs])
  keys.append({'case':case,'variant':variant,'stage':stage})
 WITNESSES.setdefault(mid,[]).append({'case':case,'variants':variants.split(','),'polarity':pol,
   'operation':MEMBERS[mid]['alias'],'native_operation':op,'observable':obs,'stage_refs':keys,'member_id':mid})
for line in DIRECT.splitlines():
 mid,pc,pv,ps,po,ac,av,ast,ao=line.split('|')
 record(mid,'positive',pc,pv,ps,po);record(mid,'adversarial',ac,av,ast,ao)
for row in EXTRA:record(*row)
assert len(MEMBERS)==len(WITNESSES)==67
