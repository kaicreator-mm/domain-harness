# Component Skills

先根据真实任务选择组件，只加载相关叶 Skill。签名/权限以实际安装版本为准；不可用组件应显式安装或选择替代。

| 组件 | 用途 | Skill |
| --- | --- | --- |
| CliDecisionAdapter | 可信本地命令的类型化模型适配 | [读取](cli-decision-adapter/SKILL.md) |
| CliKnnRegressor | 通过实际 sklearn 外部进程做回归 | [读取](cli-knn-regressor/SKILL.md) |
| EmbeddingElement | 实际 HTTPS 文本向量 | [读取](embedding-element/SKILL.md) |
| EmbeddingRankElement | 用真实向量对文本候选排序 | [读取](embedding-rank-element/SKILL.md) |
| HttpEmbeddingDecisionAdapter | 非对话 embedding 候选决策 | [读取](http-embedding-decision-adapter/SKILL.md) |
| SpecializedModelElement | 精确资产与受控 native DM1 推理 | [读取](specialized-model-element/SKILL.md) |
| SpecializedModelRole | 将专项预测映射为类型化业务辅助角色 | [读取](specialized-model-role/SKILL.md) |
| adaptiveInputDigest | 冻结自适应输入的规范化摘要 | [读取](adaptive-input-digest/SKILL.md) |
| adaptiveRouteRef | 固定完整候选路线身份 | [读取](adaptive-route-ref/SKILL.md) |
| cosineSimilarity | 有限数值向量余弦相似度 | [读取](cosine-similarity/SKILL.md) |
| createCartPolicyModelElement | 加载返回候选或弃权的 CART 策略 | [读取](create-cart-policy-model-element/SKILL.md) |
| createDecisionTreeModelElement | 加载数值树专项模型 | [读取](create-decision-tree-model-element/SKILL.md) |
| createDeepSetsModelElement | 加载 DeepSets 集合模型 | [读取](create-deep-sets-model-element/SKILL.md) |
| createEvaluationRole | 将专项模型用于辅助评价 | [读取](create-evaluation-role/SKILL.md) |
| createGBDTModelElement | 加载梯度提升树数值模型 | [读取](create-gbdt-model-element/SKILL.md) |
| createGNNModelElement | 加载图关系候选评分模型 | [读取](create-gnn-model-element/SKILL.md) |
| createGRUModelElement | 加载 GRU 时序专项模型 | [读取](create-gru-model-element/SKILL.md) |
| createLinearModelElement | 加载线性或 logistic 轻量专项模型 | [读取](create-linear-model-element/SKILL.md) |
| createMLPModelElement | 加载稠密 MLP 表格模型 | [读取](create-mlp-model-element/SKILL.md) |
| createOperatorRole | 专项预测作为算子结果 | [读取](create-operator-role/SKILL.md) |
| createPolicyRole | 专项预测映射有限合法决策 | [读取](create-policy-role/SKILL.md) |
| createRandomForestModelElement | 加载随机森林数值模型 | [读取](create-random-forest-model-element/SKILL.md) |
| createSetMLPModelElement | 加载集合逐候选 MLP 评分 | [读取](create-set-mlp-model-element/SKILL.md) |
| createSimulationRole | 专项模型作为辅助动态模拟 | [读取](create-simulation-role/SKILL.md) |
| createStateEstimationRole | 专项模型作为状态估计 | [读取](create-state-estimation-role/SKILL.md) |
| createTCNModelElement | 加载时序卷积专项模型 | [读取](create-tcn-model-element/SKILL.md) |
| executeAdaptivePlan | 实际执行已固定的自适应路线 | [读取](execute-adaptive-plan/SKILL.md) |
| pinAdaptiveDerivation | 固定由实际反馈触发的外部派生请求 | [读取](pin-adaptive-derivation/SKILL.md) |
| pinAdaptiveFeedback | 固定真实运行的反馈回执 | [读取](pin-adaptive-feedback/SKILL.md) |
| pinAdaptiveManifest | 固定适用候选及校准证据 | [读取](pin-adaptive-manifest/SKILL.md) |
| pinAdaptivePlan | 固定输入及有界路线 | [读取](pin-adaptive-plan/SKILL.md) |
| pinAdaptiveProfile | 固定领域自适应合同 | [读取](pin-adaptive-profile/SKILL.md) |
| rankVectors | 有限精确余弦排序 | [读取](rank-vectors/SKILL.md) |
| relationalRuntimeSha256 | 获得实际编译关系模型运行时身份 | [读取](relational-runtime-sha256/SKILL.md) |
| selectAdaptivePlan | 从完整校准路线选择有界方案 | [读取](select-adaptive-plan/SKILL.md) |
| tabularRuntimeSha256 | 获得实际编译表格模型运行时身份 | [读取](tabular-runtime-sha256/SKILL.md) |
| temporalRuntimeSha256 | 获得实际编译时序运行时身份 | [读取](temporal-runtime-sha256/SKILL.md) |
