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
