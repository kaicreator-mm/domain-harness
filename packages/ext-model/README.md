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
