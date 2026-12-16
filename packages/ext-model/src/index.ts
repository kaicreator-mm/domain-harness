import {CliElement} from '@kaicreator/domain-harness';
import type {TypedDecisionAdapter,TypedDecisionProjection,TypedDecisionResult} from '@kaicreator/domain-harness';

/** 宿主明确固定本地可信命令及真实模型身份；命令通过 stdin 接收语义投影。 */
export interface NativeDecisionCommand {
  readonly executable:string;readonly args:readonly string[];
  readonly id:string;readonly revision:string;
  readonly limits:TypedDecisionAdapter['limits'];
}
/** 复用 SDK CLI 的取消、限额及进程结算；不提供自动重试或模型质量授权。 */
export class CliDecisionAdapter implements TypedDecisionAdapter {
  readonly id:string;readonly revision:string;
  readonly limits:TypedDecisionAdapter['limits'];
  readonly #cli:CliElement;
  readonly #executable:string;
  readonly #args:readonly string[];
  constructor(command:NativeDecisionCommand){
    this.id=command.id;this.revision=command.revision;this.limits=Object.freeze({...command.limits});
    this.#executable=command.executable;this.#args=Object.freeze([...command.args]);
    this.#cli=new CliElement(this.limits.timeoutMs,this.limits.responseBytes);
  }
  async infer(projection:TypedDecisionProjection,signal:AbortSignal):Promise<TypedDecisionResult>{
    const raw=await this.#cli.run(this.#executable,this.#args,{stdin:JSON.stringify(projection),signal,maxInputBytes:this.limits.requestBytes});
    const value:unknown=JSON.parse(raw);
    if(!value||typeof value!=='object'||Array.isArray(value))throw Error('NATIVE_DECISION_RESPONSE');
    const v=value as Record<string,unknown>;
    if(v.kind==='abstain'&&Object.keys(v).length===1)return {kind:'abstain'};
    if(v.kind==='choice'&&typeof v.candidateId==='string'&&Object.keys(v).length===2&&projection.candidates.some(c=>c.id===v.candidateId))
      return {kind:'choice',candidateId:v.candidateId};
    throw Error('NATIVE_DECISION_RESPONSE');
  }
}
export {CliKnnRegressor} from './regression.js';
export type {KnnRegressionInput,KnnRegressionResult} from './regression.js';
export {HttpEmbeddingDecisionAdapter,EmbeddingElement,cosineSimilarity} from './embedding-decision.js';
export type {EmbeddingProfile,EmbeddingResult,EmbeddingDecisionProfile,EmbeddingDecisionObservation} from './embedding-decision.js';

export {rankVectors,EmbeddingRankElement} from './ranking.js';
export type {VectorCandidate,SimilarityRank,TextCandidate,TextRankingResult} from './ranking.js';

export {SpecializedModelElement} from './specialized/inference.js';
export type {SpecializedModelIdentity,SpecializedModelLimits,SpecializedPrediction,SpecializedInferenceRequest,SpecializedModelBackend,SpecializedModelConfiguration} from './specialized/inference.js';

export {createLinearModelElement,createDecisionTreeModelElement,createRandomForestModelElement,createGBDTModelElement,createMLPModelElement,createCartPolicyModelElement,tabularRuntimeSha256} from './specialized/tabular/index.js';
export type {TabularArchitecture,TabularModelConfig,CartPolicyInput} from './specialized/tabular/index.js';

export {createSetMLPModelElement,createDeepSetsModelElement,createGNNModelElement,relationalRuntimeSha256} from './specialized/relational/index.js';
export type {RelationalModelConfig,SetRankingInput,GraphRankingInput,CandidateScores} from './specialized/relational/index.js';

export {createGRUModelElement,createTCNModelElement,temporalRuntimeSha256} from './specialized/temporal/index.js';
export type {TemporalModelConfig,TemporalRiskInput} from './specialized/temporal/index.js';

export {SpecializedModelRole,createOperatorRole,createPolicyRole,createStateEstimationRole,createSimulationRole,createEvaluationRole} from './specialized/roles/index.js';
export type {ModelRoleKind,RoleAuthority,ModelRoleResult,ModelRoleContract} from './specialized/roles/index.js';

export {pinAdaptiveProfile,pinAdaptiveManifest,pinAdaptivePlan,pinAdaptiveFeedback,pinAdaptiveDerivation} from './adaptive/contracts/index.js';
export type {AdaptiveBudget,AdaptiveProjection,AdaptiveAssessment,AdaptiveDomainProfile,AdaptiveCalibration,AdaptiveCandidate,AdaptivePin,AdaptiveManifest,AdaptiveStep,AdaptivePlan,AdaptiveFeedback,AdaptiveFeedbackReceipt,AdaptiveDerivationRequest} from './adaptive/contracts/index.js';

export {adaptiveInputDigest,adaptiveRouteRef,selectAdaptivePlan,executeAdaptivePlan} from './adaptive/composition/index.js';
export type {AdaptiveRouteOffer,AdaptiveSelectionRequest,AdaptiveSelection,AdaptiveRuntimeRequest,AdaptiveRuntimeBinding,AdaptiveProjectionBinding,AdaptiveExecutionHost,AdaptiveExecutionTrace,AdaptiveExecutionResult} from './adaptive/composition/index.js';
