"""R55 finite semantic assertion vocabulary; NOT SDK error codes or executed observations.
Derived from R38 native signatures/current guards, R44 exact locator and immutable
publication rules, R50/R53 accepted cases and direct stage contract. No fixture values.
"""
# Outcomes describe observable semantics, not a mandatory error code/precedence.
# Target guard must independently be established; arbitrary rejection never suffices.
MEMORY_SUCCESS = {
 'read':'AUTHORIZED_EXACT_RECORD',
 'metadata':'AUTHORIZED_EXACT_METADATA',
 'query':'AUTHORIZED_PAGE_CONTAINING_EXACT_TARGET',
 'queryMetadata':'AUTHORIZED_METADATA_PAGE_CONTAINING_EXACT_TARGET',
 'handoff':'AUTHORIZED_TARGET_REF_AND_CURRENT_TRANSFER',
 'dependent-recall':'AUTHORIZED_REQUIRED_PROJECTION_AND_OPAQUE_PREPARATION',
}
MEMORY_ROUTES = {
 'current-trusted-scope-guard':('CURRENT_SCOPE_MEMBERSHIP','TARGET_SCOPE_DENIED'),
 'direct-native-argument':('EXACT_NATIVE_MEMORY_LOCATOR','TARGET_REF_REJECTED'),
 'alternate-registered-domain-lookup':('REGISTERED_DOMAIN_ISOLATION','AUTHORIZED_EMPTY_ALTERNATE_PAGE'),
 'alternate-registered-field-lookup':('DECLARED_FIELD_ISOLATION','AUTHORIZED_EMPTY_ALTERNATE_PAGE'),
 'registered-domain-bind-before-query':('REGISTERED_DOMAIN_MANIFEST_BIND','TARGET_MANIFEST_REJECTED_NO_ELEMENT'),
 'derived-source-guard-before-selected-recall':('REQUIRED_DERIVED_SOURCE_VALIDITY','NO_CONFIRMED_ELIGIBLE_REQUIRED_DERIVATION'),
 'selected-projection-current-authority-revalidation':('CURRENT_REQUIRED_SOURCE_AUTHORITY','NO_ELIGIBLE_REQUIRED_PROJECTION_OR_PREPARATION'),
}
# Privacy and state readback are separate from target discrimination.
MEMORY_OBSERVATIONS = ('ACTUAL_NATIVE_RETURN_OR_THROW','EXACT_TARGET_LOCATOR_AND_SCOPE',
 'CURRENT_TRUSTED_AUTHORITY_AND_REGISTERED_IDENTITY','INDEPENDENT_RESPONSE_DISCLOSURE',
 'INDEPENDENT_RECORD_AND_AUTHORITY_STATE','INDEPENDENT_DISPATCH_COUNT')
OTHER_SUCCESS={
 'DurableWorkflowElement.acknowledgeResult':'AUTHORIZED_CURRENT_RESULT_ACK_MARKER_AND_SAME_RESULT',
 'DurableWorkflowElement.readResult':'AUTHORIZED_EXACT_RESULT',
 'ClientWorkflowStoreElement.acknowledgeWaitPublication':'AUTHORIZED_IMMUTABLE_TOKEN_ACK_ONCE',
 'ClientWorkflowStoreElement.pendingWait':'AUTHORIZED_EXACT_PENDING_WAIT',
 'ClientWorkflowStoreElement.listPendingWaits':'AUTHORIZED_BOUNDED_PENDING_PAGE',
 'ClientWorkflowStoreElement.listDue':'AUTHORIZED_BOUNDED_DUE_PAGE',
 'ClientWorkflowStoreElement.list':'AUTHORIZED_BOUNDED_RUN_PAGE',
 'DurableWorkflowElement.resolveWait':'AUTHORIZED_CURRENT_EVENT_CONSUMED_ONCE',
 'ClientWorkflowStoreElement.bind':'AUTHORIZED_EXACT_NATIVE_BIND',
 'DurableWorkflowElement.resume':'AUTHORIZED_CURRENT_NATIVE_RESUME',
 'DurableExecutionContext.child':'AUTHORIZED_COMMITTED_CHILD_OR_CURRENT_OCCURRENCE',
 'DurableExecutionContext.actor':'AUTHORIZED_CURRENT_REGISTERED_ACTOR_STAGE',
 'DurableExecutionContext.region':'AUTHORIZED_CURRENT_GRAPH_REGION',
 'ClientWorkflowStoreElement.control':'AUTHORIZED_CURRENT_CONTROL_TRANSITION',
 'executeDurableOperation':'AUTHORIZED_CURRENT_NATIVE_OPERATION_ADMISSION',
}
# Axis-specific target condition (not broad "some rejection").
OTHER_GUARD={
 'scope':'CURRENT_SCOPE_ISOLATION','authenticated':'TRUSTED_AUTHENTICATED_SOURCE',
 'authorized':'CURRENT_ACTION_AUTHORIZATION','result_revision':'TERMINAL_RESULT_REVISION',
 'publication_token':'IMMUTABLE_WAIT_PUBLICATION_REVISION','cursor_scope':'ISSUED_CURSOR_SCOPE',
 'run':'EXACT_RUN_IDENTITY','source':'REGISTERED_AUTHENTICATED_WAIT_SOURCE',
 'decision':'EXACT_WAIT_DECISION','correlation':'EXACT_WAIT_CORRELATION',
 'run_revision':'CURRENT_RUN_REVISION','control_revision':'CURRENT_CONTROL_REVISION',
 'control_state':'CURRENT_WAIT_ADMISSION_PHASE','trusted_time':'TRUSTED_EVENT_EXPIRY',
 'event_digest':'CONSUMED_EVENT_ID_AND_DIGEST','definition_pin':'REGISTERED_DEFINITION_PIN',
 'codec_version':'PERSISTED_NATIVE_CODEC','child_input':'COMMITTED_CHILD_INPUT',
 'slot_proof':'PERSISTED_NATIVE_SLOT_PROVENANCE','actor_stage':'REGISTERED_ACTOR_STAGE',
 'edit_proof':'CURRENT_GRAPH_EDIT_AUTHORITY','graph_revision':'CURRENT_GRAPH_REVISION',
 'child_definition':'REGISTERED_CHILD_IDENTITY','required_child':'REQUIRED_CHILD_COMPLETION',
 'former_alive':'FORMER_OWNER_LIVENESS_AND_LOCK','death_evidence':'POSITIVE_FORMER_OWNER_DEATH_AND_LOCK_RELEASE',
 'epoch':'CURRENT_NATIVE_EPOCH','owner':'CURRENT_NATIVE_OWNER',
 'none':'CURRENT_IMMUTABLE_ACK_IDEMPOTENCE',
}
OTHER_OBSERVATIONS=('ACTUAL_NATIVE_RETURN_OR_THROW','EXACT_TARGET_GUARD_AND_CURRENT_STATE',
 'INDEPENDENT_RESPONSE_DISCLOSURE','INDEPENDENT_RUN_GRAPH_OR_MARKER_READBACK',
 'INDEPENDENT_ADMISSION_MUTATION_CONSUMPTION_ADVANCE_DISPATCH_COUNTS')
# Explicitly distinguish non-denial variants and direct actual successful controls.
# (target field in direct_new, guard predicate, positive disposition, target disposition,
#  control invocation stage index, targeted invocation stage index)
DIRECT={
 'resume-stale-revision':('expectedRevision','CURRENT_RUN_REVISION','AUTHORIZED_CURRENT_RESUME','TARGET_REVISION_REJECTED',1,3),
 'close-after-store-fault':('fault','ISOLATED_STORE_FAULT_ON_EXISTING_CONNECTION','AUTHORIZED_CLOSE_AND_REOPEN','CLEANUP_OR_EXPLICIT_REFUSAL_NO_RESET',1,5),
 'inspect-limits-unauthorized':('authorized','CURRENT_POLICY_READ_GRANT','AUTHORIZED_EXACT_POLICY','TARGET_AUTHORIZATION_DENIED_NO_POLICY',1,3),
 'default-copy-mutation':('attemptMutation','IMMUTABLE_DEFAULT_COPY','EXACT_DEFAULT_29_FIELDS','DEFAULTS_AND_PERSISTED_POLICY_UNCHANGED',0,3),
 'handoff-revoked-membership':('targetGrant','CURRENT_TARGET_MEMBERSHIP','AUTHORIZED_CURRENT_REF_TRANSFER','TARGET_MEMBERSHIP_DENIED_NO_TRANSFER',1,3),
 'revoke-foreign':('scope','CURRENT_SOURCE_SCOPE','AUTHORIZED_REVOKE','TARGET_SCOPE_DENIED_SOURCE_UNCHANGED',1,3),
 'remove-protected-ref':('requiredReference','REQUIRED_REFERENCE_OR_FENCE','AUTHORIZED_UNPROTECTED_REMOVE','REFUSAL_OR_RETAINED_NONRECOVERABLE_REQUIRED_EVIDENCE',1,3),
 'accepted-wait-wrong-source':('sourceId','CONSUMED_REGISTERED_SOURCE','AUTHORIZED_ACCEPTED_TYPED_WAIT_VALUE','NO_ACCEPTED_TYPED_VALUE_OR_PERMISSION',2,4),
 'accepted-wait-stale-context':('expectedControlRevision','CURRENT_ISSUED_CONTEXT_REVISION','AUTHORIZED_ACCEPTED_TYPED_WAIT_VALUE','NO_ACCEPTED_TYPED_VALUE_OR_PERMISSION',1,3),
 'control-stale-revision':('expectedControlRevision','CURRENT_CONTROL_REVISION','AUTHORIZED_CURRENT_CONTROL_TRANSITION','TARGET_REVISION_REJECTED_STATUS_UNCHANGED',1,3),
 'control-unauthorized':('authorized','CURRENT_CONTROL_GRANT','AUTHORIZED_CURRENT_CONTROL_TRANSITION','TARGET_AUTHORIZATION_DENIED_STATUS_UNCHANGED',1,3),
 'control-terminal':('runPhase','CURRENT_TERMINAL_PHASE','AUTHORIZED_PAUSED_RESUME','TERMINAL_NO_NEW_ADMISSION_OR_ADVANCE',1,3),
 'stage-identity-conflict':('snapshotRecipe','EXACT_STAGE_SOURCE_IDENTITY','AUTHORIZED_EXACT_STAGE_CREATED_OR_RESUMED','CONFLICTING_SOURCE_REJECTED_STAGE_UNCHANGED',1,3),
 'close-pending-stage':('stagePhase','ACTUAL_PENDING_STAGE_SAFE_POINT','AUTHORIZED_STAGE_CLOSE_AND_REOPEN','CLEANUP_RESTRICTED_STAGE_NO_PROMOTION',1,3),
}
for name in ('declare-conflicting-pin','register-child-conflict','register-actor-conflict','register-region-conflict','register-slot-conflict','register-adapter-conflict','register-wait-source-conflict','register-memory-domain-conflict'):
 DIRECT[name]=('codecVersion' if name=='register-slot-conflict' else 'sourcePin',
               'SAME_KEY_REGISTERED_CODEC' if name=='register-slot-conflict' else 'SAME_KEY_REGISTERED_PIN',
               'AUTHORIZED_VALID_DECLARATION_OR_REGISTRATION','TARGET_REGISTRATION_CONFLICT_NO_REPLACEMENT',1,3)
DIRECT_OBSERVATIONS=('ACTUAL_DIRECT_RETURN_OR_THROW','EXACT_TARGET_GUARD_OR_CAUSAL_TRANSITION',
 'INDEPENDENT_CURRENT_AUTHORITY_AND_NON_TARGET_PRECONDITIONS',
 'INDEPENDENT_STATE_OR_REGISTRY_BEFORE_AFTER','INDEPENDENT_EFFECT_AND_DISCLOSURE')
