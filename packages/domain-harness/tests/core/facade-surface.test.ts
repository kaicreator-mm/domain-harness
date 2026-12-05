import assert from 'node:assert/strict';
import test from 'node:test';
import * as sdk from '@kaicreator/domain-harness';

/** 公共 API 必须按权威名称逐一锁定，不能从被测模块生成预期名单。 */
const expected = [
  'KernelLifecycle',
  'WorkflowElement',
  'XStateWorkflowElement',
  'BoundedQueryElement',
  'BoundedExpressionElement',
  'CliElement',
  'HttpElement',
  'WorkflowEndpointElement',
  'ExternalWorkflowElement',
  'httpWorkflowTransport',
  'SQLiteDatabaseElement',
  'SQLiteDatabaseError',
  'VectorQueryElement',
  'GraphQueryElement',
  'JsonReader',
  'YamlReader',
  'readJson',
  'readYaml',
  'writeJson',
  'writeYaml',
  'NativeWorkflowContext',
  'StandardWorkflowSession',
  'routeWorkflowOutcome',
  'runRecognitionHandling',
  'InteractionElement',
  'resolveEvidence',
  'invalidateEvidence',
  'selectNextDecision',
  'prepareCandidates',
  'ClarificationElement',
  'runInteractiveRecognitionHandling',
  'createWorkflowSlot',
  'bindWorkflowFunction',
  'bindWorkflowRegion',
  'runWorkflowRegion',
  'executeDurableOperation',
  'validateArtifactReference',
  // 0.11.6 T05: R176 公开候选增量，待累计独立再资格。
  'selectMemoryContext',
  'compactMemoryContext',
  'validateMemoryArtifact',
  'assembleMemoryModelRequest',
  'generateMemoryModel',
  'ModelElement',
  'TypedDecisionElement',
  // 0.11.6 T01: 已实现并通过实际测试的持久基础入口。
  'ClientWorkflowStoreElement',
  'DurableWorkflowElement',
  'WorkflowMemoryElement',
  'DurableRebindManifest',
  'defaultDurableStoreLimits',
].sort();

test('原生 SDK Root 只导出明确批准的 Standard/KDP API', () => {
  assert.deepEqual(Object.keys(sdk).sort(), expected);
  for(const old of ['boot','buildApp','BuildRefusal','bootstrap',
    'activateSelectedKdpHostInit','PackageSystem','FunctionRef']) {
    assert.equal(old in sdk,false,old+' must not be a runtime API');
  }
});
