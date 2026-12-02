const isRecord = value => typeof value === 'object' && value !== null && !Array.isArray(value);
const sha256 = /^[a-f0-9]{64}$/;

export function preflightCatalogEvidence(bundle) {
  const blockers = [];
  const verifiedFacts = [];
  const unresolved = [];
  if (!isRecord(bundle) || bundle.schemaVersion !== '0.1') {
    return { status: 'INCOMPLETE', analysisAllowed: false, blockers: ['unsupported_or_missing_schema'], verifiedFacts, unresolved };
  }
  if (bundle.execution?.snapshotStatus !== 'complete') blockers.push('execution_snapshot_not_complete');
  else verifiedFacts.push('execution_snapshot_complete');

  const invocations = Array.isArray(bundle.invocations) ? bundle.invocations : [];
  const invocationRefs = new Set();
  const requestIds = new Set();
  for (const item of invocations) {
    if (!isRecord(item) || typeof item.invocationRef !== 'string' || invocationRefs.has(item.invocationRef)) {
      blockers.push('invocation_reference_missing_or_duplicate');
      continue;
    }
    invocationRefs.add(item.invocationRef);
    if (typeof item.requestId !== 'string' || requestIds.has(item.requestId)) blockers.push('model_request_id_missing_or_duplicate');
    else requestIds.add(item.requestId);
    if (!sha256.test(item.requestDigest ?? '') || !sha256.test(item.promptDigest ?? '') ||
        !sha256.test(item.toolSchemaDigest ?? '') || !sha256.test(item.outputSchemaDigest ?? '')) {
      blockers.push('invocation_digest_invalid');
    }
    if (item.status !== 'COMPLETE' || !Array.isArray(item.observationRefs) || item.observationRefs.length === 0) {
      blockers.push('invocation_not_correlated_to_observation');
    }
    if (item.context?.semanticCompleteness !== 'UNKNOWN' || item.context?.omissionCoverage !== 'NOT_CAPTURED') {
      blockers.push('context_unknown_state_was_not_preserved');
    }
  }
  const contexts = Array.isArray(bundle.contextManifests) ? bundle.contextManifests : [];
  if (contexts.length !== invocations.length) blockers.push('context_manifest_invocation_cardinality_mismatch');
  for (const invocation of invocations) {
    const context = contexts.find(item => item.invocationRef === invocation.invocationRef);
    if (!context || context.semanticCompleteness !== 'UNKNOWN' || context.omissionCoverage !== 'NOT_CAPTURED') {
      blockers.push('context_manifest_missing_or_unknown_state_not_preserved');
    }
  }
  if (invocations.length > 0 && blockers.length === 0) verifiedFacts.push('model_invocations_have_unique_ids_and_verified_digests');

  const decisions = Array.isArray(bundle.toolExecutions) ? bundle.toolExecutions : [];
  const proposed = decisions.filter(item => item.phase === 'tool-proposed');
  const actual = decisions.filter(item => item.phase === 'tool-actual');
  if (proposed.length !== actual.length) blockers.push('tool_proposal_actual_cardinality_mismatch');
  for (const proposal of proposed) {
    if (!actual.some(execution => execution.toolRef === proposal.toolRef &&
      execution.requestRef === proposal.requestRef && execution.outcomeStatus === 'COMPLETE')) {
      blockers.push('tool_proposal_not_matched_to_actual_execution');
    }
  }
  if (actual.length > 0 && blockers.length === 0) verifiedFacts.push('model_tool_proposal_matched_to_actual_execution');

  const validations = (Array.isArray(bundle.evidenceItems) ? bundle.evidenceItems : [])
    .filter(item => item.truthClass === 'DOMAIN_VALIDATION' && item.sourceRef === 'catalog.verifyCurrent');
  if (bundle.businessOutcome?.planValidation !== 'PASSED' || validations.length !== 1) {
    blockers.push('catalog_current_validation_not_proven');
  } else verifiedFacts.push('catalog_current_plan_validation_passed');

  const outcome = bundle.businessOutcome ?? {};
  const reservation = outcome.reservationOutcome;
  const effect = outcome.effectOutcome;
  if (!['COMMITTED', 'DECLINED', 'STALE', 'REJECTED', 'UNCONFIRMED', 'NOT_REQUESTED'].includes(reservation)) {
    blockers.push('reservation_outcome_missing_or_invalid');
  } else {
    if (reservation === 'COMMITTED' && (!outcome.receiptRef || effect !== 'COMMITTED')) blockers.push('commit_without_matching_receipt_and_effect');
    if (['DECLINED', 'STALE'].includes(reservation) && (outcome.receiptRef || effect !== 'NONE')) blockers.push('pre_effect_terminal_state_inconsistent');
    if (reservation === 'UNCONFIRMED' && (outcome.receiptRef || effect === 'COMMITTED')) blockers.push('unconfirmed_state_claims_commit');
    if (reservation !== 'NOT_REQUESTED' && typeof outcome.reservationReasonCode !== 'string') blockers.push('reservation_reason_code_missing');
    if (reservation !== 'NOT_REQUESTED') verifiedFacts.push('reservation_outcome_classified_without_promoting_unknown_to_success');
  }

  const unknownEdges = (Array.isArray(bundle.lineage) ? bundle.lineage : []).filter(edge => edge.status === 'UNKNOWN');
  if (unknownEdges.length > 0) unresolved.push('some_parent_child_data_lineage_is_unknown');
  if (invocations.some(item => item.context?.semanticCompleteness === 'UNKNOWN')) unresolved.push('context_semantic_completeness_unknown');
  if (effect === 'UNKNOWN') unresolved.push('host_effect_finality_unconfirmed');
  if (reservation === 'UNCONFIRMED') unresolved.push('authority_readback_status_or_ref_not_exposed');
  if (bundle.completeness?.status !== 'PARTIAL' || !Array.isArray(bundle.completeness?.limitations) ||
      bundle.completeness.limitations.length === 0) blockers.push('limitations_not_explicit');

  return {
    status: blockers.length === 0 ? 'READY_SCOPED' : 'INCOMPLETE',
    analysisAllowed: blockers.length === 0,
    verifiedFacts,
    unresolved,
    blockers,
    outcomeSummary: {
      workflowStatus: outcome.workflowStatus,
      reasonCode: outcome.reasonCode,
      planValidation: outcome.planValidation,
      reservationOutcome: outcome.reservationOutcome,
      reservationReasonCode: outcome.reservationReasonCode,
      effectOutcome: outcome.effectOutcome,
      receiptPresent: Boolean(outcome.receiptRef),
      modelInvocationCount: invocations.length,
      toolProposalCount: proposed.length,
      toolExecutionCount: actual.length,
      unknownLineageCount: unknownEdges.length,
    },
    analysisScope: 'This Consumer fixture only; no production-model quality or generic SDK capability claim.',
  };
}
