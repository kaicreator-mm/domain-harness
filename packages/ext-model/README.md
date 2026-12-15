# Ext Model

可选包，依赖 SDK 根公开 TypedDecisionAdapter、CliElement。宿主固定真实模型身份、版本、可信可执行文件及资源限制。stdin 仅传入 SDK 授权语义投影，stdout 仅接纳 choice / abstain JSON。不提供训练、隐式重试、分数校准、自动采用或业务授权。CLI 负责本地前台进程结算，远程命令需宿主另外证明远端生命周期；不能把 SSH 子进程退出当成远端计算已经停止。

Laya 真实可选 runner 与业务见 examples/qualification/typed-decision；模型环境、权重及 GPU 由宿主提供，不是 npm 依赖。

## Professional ML
`CliKnnRegressor(python, version, timeoutMs?)` consumes bounded finite numeric historical feature/target rows and query rows, calls bundled `python/knn.py` in an explicitly provided sklearn environment, and checks the returned implementation/version/shape. No Python or sklearn is installed by npm. The Business owns feature scale, measurement provenance, prediction validation and adoption. KNN builds an ephemeral index of supplied samples; no decision-model training or weight updates. See Workshop duration witness.

## Non-chat HTTP embeddings
`HttpEmbeddingDecisionAdapter(profile, observe?)` implements the existing SDK TypedDecisionAdapter with one bounded HTTPS embeddings request and a caller-owned semantic query projection. It accepts finite indexed vectors of the configured dimension, compares actual cosine similarity, and abstains below the fixed similarity/margin policy. No automatic resend, calibrated confidence, business authorization, or supplier-weight identity claim. The optional trusted observation receives projected texts, actual returned vectors, scores, a response digest and reported usage; only authorized business data may be retained. The actual Catalog witness uses an opt-in Zhipu embedding-3 configured profile.

## Independent embeddings
EmbeddingElement(profile).embed(texts,signal?) returns actual validated vectors, input and response identity plus reported usage. HttpEmbeddingDecisionAdapter composes it, preserving prior candidate/abstain rules. HTTPS only, bounded request/response, trusted credentials and endpoint; no provider weight or business accuracy qualification. Reuse for SDK vector retrieval, ranking and decision workflows.

- rankVectors(query,candidates,limit): exact bounded cosine ranks, stable ties. EmbeddingRankElement(embedding).rank(query,candidates,limit,signal?): single batch of up to 63 candidates through actual EmbeddingElement, returns actual provider response identity and ranks; not cross-encoder reranking or calibrated probabilities.


## Bounded domain model capabilities (DM1)

The same public adapter can serve a learned operator or a specialized workflow policy; architecture (tree, linear, MLP, GNN, etc.) is independent of role. A policy may choose a finite typed direct-result candidate, select a pre-bound legal node/arguments, or abstain. The host executes actual nodes in a native child scope and feeds accepted observations into the next inference, with explicit terminal verification and shared root limits. It must not expose arbitrary executable names, new authority or model-generated code. Use an immutable per-run capability revision (actual artifact/runtime identity, input/output projections and schemas, allowed node revisions and parameter/observation contracts, constraints, verification and caps); authorize compatible replacement only for later runs. Do not treat a model score as a verified fact or a model evaluation as sole hard-constraint proof.

Operator, workflow policy, state estimate, dynamics/simulation and evaluator are logical roles, not five required engines or model classes. State estimates are not authoritative facts, simulation is not observed outcome, and evaluators are not independent qualification. The domain host admits small specialized model assets (DM1 default total <=100M parameters for neural models, with architecture-specific accounting for non-neural models); this is not a runtime parameter-count gate. Task-fixed non-generative/encoder models are preferred; open-ended semantic reasoning and generation belong to other roles. Training, model weights and domain-specific validation are external to SDK/Ext. No new public API is needed for the finite-choice pattern.

## Specialized inference foundation

SpecializedModelElement<I,O> admits a host-trusted backend identified by architecture, schema, scope, recipe, revision, and SHA-256 of actual artifact/runtime bytes. Constructor checks explicit artifact/runtime byte limits before copying. infer(root,request,current) reserves declared backend workUnits plus JSON overhead using the existing managed Workflow work budget, checks bounded immutable JSON, validates typed input/output, and returns prediction or abstain with decision evidence. The backend is responsible for a conservative work bound, bounded model-specific shape/compute and cooperative settlement; this is not a sandbox for arbitrary plugins or preemption of synchronous native code. Untrusted backends must be isolated by the host. No new engine, automatic business acceptance or training. Historical, replacement and new assets have distinct identities; architecture identifiers are open.

## Tabular specialized Elements

The public named factories createLinearModelElement, createDecisionTreeModelElement, createRandomForestModelElement, createGBDTModelElement and createMLPModelElement construct bounded scalar operators over the shared SpecializedModelElement. createCartPolicyModelElement consumes three numeric features and a bounded offered-candidate mask. tabularRuntimeSha256 returns the digest of the actual compiled tabular runtime for the per-run identity. The host pins the exact artifact, model schema/recipe, ordered feature projection, and runtime. Historical registered linear/tree/forest, GBDT/ReLU MLP, older bias-first linear/logistic/boost/Tanh MLP and R4 H/D/w representations are supported without training. Historical tree fround comparison, objective-specific sigmoid, activation and weight orientation are preserved. Scalar outputs remain probabilities, raw costs, ranks or other scores as defined by the recipe; legacy policy rescaling and native optimizers are separate composition. Byte, dimension, tree topology and conservative declared inference-work bounds are checked; no domain qualification or arbitrary model file execution.

## Relational specialized Elements

createSetMLPModelElement and createDeepSetsModelElement accept at most 64 unique candidates with normalized quality, load and capacity. Pointwise MLP and learned Deep Sets mean pooling remain distinct. createGNNModelElement consumes at most 128 nodes and 8128 unique undirected non-self edges, with two learned message-passing layers. Only eligible candidates receive raw scores, which are not calibrated probabilities or authorization. relationalRuntimeSha256 identifies the compiled implementation; exact weights and scope-specific recipe semantics remain pinned. All use the native managed Workflow and conservative bounded-work contracts.

## Temporal specialized Elements

createGRUModelElement and createTCNModelElement preserve the historical GRU reset/update/new gates and three-layer dilated causal convolution respectively, with at most 64 normalized signal/load observations and optional valid prefix length. Masked suffix observations do not influence the result. The sigmoid risk output is a model estimate, not an authoritative fact. temporalRuntimeSha256 binds compiled runtime bytes; exact artifact, bounded compute and native Workflow scope remain pinned. No retraining or domain quality claim.

## DM1 role composition

SpecializedModelRole and the five named role factories compose any compatible SpecializedModelElement with a bounded trusted interpretation and independent host admissibility callback. Both role and model work use the same native managed Workflow ledger. Each result carries a role-specific authority tag: advisory result, proposal only, estimate not fact, hypothesis not observation, or assessment not hard guard. No autonomous node or arbitrary executable dispatch; the host binds legal actions, executes real native nodes, updates facts with accepted observations, and performs terminal verification. An abstention yields UNKNOWN, not successful business completion. Simulation may combine a learned forecast with an explicit deterministic state-transition law; it is not an observed future or a quality qualification. Role interpretation must be finite and trusted, not an untrusted sandbox.
