# Ext Model
- @kaicreator/dh-ext-model, Node >=22.12, static root.
- CliDecisionAdapter(command:NativeDecisionCommand) implements TypedDecisionAdapter.
- 用 TypedDecisionElement.decide 在受控 Workflow 内执行；业务验证、模型身份及采用资格由宿主负责。
- 仅可信命令，无 shell 执行用户输入；取消和远端结算边界见 README.md。

- CliKnnRegressor(python,version,timeoutMs?)：predict(input,signal?) -> bounded numeric predictions; actual sklearn optional external runtime, no SDK or npm dependency. Business validates measurements and consumes predictions only under its own policy.

- HttpEmbeddingDecisionAdapter(profile,observe?)：实际 HTTPS embeddings 非对话推理、固定候选相似度和弃权策略；配置版本不等于供应商权重；不提供业务授权。

- EmbeddingElement(profile:EmbeddingProfile).embed(texts,signal?): independent HTTPS text vectors, at most 64 strings per call, dimensions <=2048, actual response/usage; no implicit retries.
- cosineSimilarity(a,b): numeric vector similarity, not probability.

- rankVectors(query,candidates,limit): exact bounded cosine ranks, stable ties. EmbeddingRankElement(embedding).rank(query,candidates,limit,signal?): single batch of up to 63 candidates through actual EmbeddingElement, returns actual provider response identity and ranks; not cross-encoder reranking or calibrated probabilities.


- DM1 bounded execution: reuse TypedDecisionElement and the native child/node loop. Finite candidate may represent a typed direct result or a pre-bound legal node/arguments; feed accepted node observations to the next decision. Host independently validates result, authority, freshness and shared budgets; abstention is not COMPLETE.
- Pin full model capability revision per run; compatible, authorized replacement applies to future runs only. Architecture and operator/policy/state/dynamics/evaluator role are separate; no required per-combination class, no training or domain weights in the SDK. Model evaluation cannot replace hard verification.

- SpecializedModelElement<I,O>(config).infer(root,request,current): open typed DM1 model backend; exact artifact/runtime pins, bounded bytes and declared work, native managed Workflow budget/settlement, explicit prediction or abstain. Trusted backend must bound compute and honor cancellation; business validates results separately.

- Tabular DM1: createLinearModelElement (linear/logistic), createDecisionTreeModelElement, createRandomForestModelElement, createGBDTModelElement, createMLPModelElement, createCartPolicyModelElement; tabularRuntimeSha256 binds the actual compiled runtime. Supply exact model bytes, identity, featureWidth and limits. Numeric output semantics are recipe-specific; legacy action projection/rescaling/native optimization belongs to host role composition. CART returns a legal candidate or abstain.

- Relational DM1: createSetMLPModelElement, createDeepSetsModelElement, createGNNModelElement, relationalRuntimeSha256. Bounded eligible candidate scores, learned mean aggregation or graph message passing. Host validates selection, graph meaning and objective-specific score direction.

- Temporal DM1: createGRUModelElement, createTCNModelElement, temporalRuntimeSha256. At most 64 normalized signal/load observations and optional valid prefix length; raw binary-risk prediction, not authoritative fact. Native shared work and artifact/runtime identity bounds.

- SpecializedModelRole and createOperatorRole, createPolicyRole, createStateEstimationRole, createSimulationRole, createEvaluationRole compose the pinned model with bounded trusted interpretation and independent host admissibility checks; reuse native work budget, currentness and evidence. Policy proposes only, state estimate is not fact, simulation is not observation, evaluator is not hard guard. Host binds legal nodes and consumes actual feedback; abstain becomes UNKNOWN.

- R3 adaptive contracts: pinAdaptiveProfile, pinAdaptiveManifest, pinAdaptivePlan, pinAdaptiveFeedback, pinAdaptiveDerivation. Pin immutable bounded data, exact model and projection identities, compatible assessment/population/coverage, aggregate primary+fallback budget, actual execution trace and separated training/calibration/evaluation/future families. Exploratory candidates cannot enter scoped plans; authority/evidence refs need trusted host verification. Only abstain or pre-effect unavailability can admit explicitly budgeted fallback. These functions validate descriptors, not actual execution, training, qualification or authorization.

- R3 adaptive composition: adaptiveInputDigest, adaptiveRouteRef, selectAdaptivePlan, executeAdaptivePlan. Whole-route comparable calibration and deterministic budget-aware selection including DM0; bounded serial typed composition through existing NativeWorkflowContext with trusted host bindings, currentness, authority and terminal guard. Fallback only for admitted abstain/pre-effect unavailable; no failure masking. Separate outcome and actual execution trace; evidence enabled; no automatic adoption.

<!-- DH_R4_COMPONENT_SKILL_INDEX -->
## 组件级 Skill（0.11.11）

[按组件选择使用指南](skills/README.md) · [机器可读索引](skills/index.json)。优先加载任务所需叶文件；不一次加载全部 Skill。每个叶包含真实获取、调用、边界、实际声明、成员和示例来源。
