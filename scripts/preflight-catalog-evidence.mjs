const isRecord = value => typeof value === 'object' && value !== null && !Array.isArray(value);
const sha256 = /^[a-f0-9]{64}$/;

export function preflightCatalogEvidence(bundle) {
  const blockers = [];
  const verifiedFacts = [];
  const unresolved = [];
  if (!isRecord(bundle) || bundle.schemaVersion !== '0.1' || bundle.domainAppRef !== 'examples/native-domain-app/combined') {
    return { status: 'INCOMPLETE', analysisAllowed: false, blockers: ['unsupported_or_missing_schema_or_consumer'], verifiedFacts, unresolved };
  }
  if (typeof bundle.packagePin !== 'string' || !/^git:[a-f0-9]{40}$/.test(bundle.packagePin)) {
    blockers.push('exact_package_pin_missing_or_invalid');
  } else verifiedFacts.push('consumer_package_exact_revision_pinned');
  const assets = Array.isArray(bundle.assets) ? bundle.assets : [];
  const workflowAsset = assets.find(item => item.assetKind === 'Workflow' && item.assetRef === 'workflow:catalog-reasoning');
  if (!workflowAsset || workflowAsset.revision !== bundle.packagePin) blockers.push('workflow_asset_not_bound_to_package_pin');
  const promptAssets = assets.filter(item => item.assetKind === 'Prompt');
  if (promptAssets.some(item => item.revision !== bundle.packagePin || !sha256.test(item.digest ?? ''))) blockers.push('prompt_asset_pin_or_digest_invalid');
  const schemaAssets = assets.filter(item => item.assetKind === 'ToolSchema' || item.assetKind === 'OutputSchema');
  if (schemaAssets.length === 0 || schemaAssets.some(item => !sha256.test(item.digest ?? ''))) blockers.push('tool_or_output_schema_digest_missing');
  const functionAssets = assets.filter(item => item.assetKind === 'Function');
  if (functionAssets.some(item => item.revision !== bundle.packagePin)) blockers.push('function_asset_not_bound_to_package_pin');
  const ruleAssets = assets.filter(item => item.assetKind === 'Rule');
  if (ruleAssets.some(item => typeof item.revision !== 'string' || item.revision.length === 0)) blockers.push('rule_asset_revision_missing');
  const unpinnedProfiles = assets.filter(item => item.assetKind === 'ModelProfile' && !item.revision && !item.digest);
  if (unpinnedProfiles.length > 0) {
    unresolved.push('effective_model_profile_configuration_revision_or_digest_not_exposed');
    if (!bundle.completeness?.limitations?.some(item => item.includes('ModelProfile identity'))) {
      blockers.push('model_profile_pin_limitation_not_disclosed');
    }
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
    const prompt = assets.find(asset => asset.assetKind === 'Prompt' && asset.assetRef === 'prompt:' + item.requestKey);
    if (!prompt || prompt.revision !== bundle.packagePin || prompt.digest !== item.promptDigest) {
      blockers.push('prompt_asset_not_bound_to_invocation');
    }
    const outputSchema = assets.find(asset => asset.assetKind === 'OutputSchema' && asset.assetRef === 'output-schema:' + item.requestKey);
    if (!outputSchema || outputSchema.digest !== item.outputSchemaDigest) {
      blockers.push('output_schema_asset_not_bound_to_invocation');
    }
    if (Array.isArray(item.toolNames) && item.toolNames.length > 0) {
      const toolSchema = assets.find(asset => asset.assetKind === 'ToolSchema' && asset.assetRef === 'tool-schema:' + item.requestKey);
      if (!toolSchema || toolSchema.digest !== item.toolSchemaDigest) {
        blockers.push('tool_schema_asset_not_bound_to_invocation');
      }
      for (const toolName of item.toolNames) {
        const fn = assets.find(asset => asset.assetKind === 'Function' && asset.assetRef === 'function:' + toolName);
        if (!fn || fn.revision !== bundle.packagePin) blockers.push('function_asset_not_bound_to_model_tool');
      }
    }
    if (item.profileId && !assets.some(asset => asset.assetKind === 'ModelProfile' && asset.assetRef === 'model-profile:' + item.profileId)) {
      blockers.push('model_profile_asset_identity_missing');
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
  for (const item of decisions) {
    if (typeof item.executionRef !== 'string' || !item.executionRef ||
        item.executionRef !== item.decisionRef) blockers.push('tool_execution_identity_missing_or_unbound');
    if (!bundle.evidenceItems?.some(evidence => evidence.evidenceRef === item.executionRef)) {
      blockers.push('tool_execution_evidence_ref_missing');
    }
  }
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
    analysisScope: 'This Consumer fixture only; effective ModelProfile configuration is unpinned, so no model-specific causal claim; no production-model quality or generic SDK capability claim.',
  };
}
