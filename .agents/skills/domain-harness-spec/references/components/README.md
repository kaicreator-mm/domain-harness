# Component Skills

先根据真实任务选择组件，只加载相关叶 Skill。签名/权限以实际安装版本为准；不可用组件应显式安装或选择替代。

| 组件 | 用途 | Skill |
| --- | --- | --- |
| KernelLifecycle | 启动静态 Core Package，按既定 Order 进入，逆序退出 | [读取](kernel-lifecycle/SKILL.md) |
| WorkflowElement | 声明应用自有可复用 Workflow 合同 | [读取](workflow-element/SKILL.md) |
| XStateWorkflowElement | 把真实 XState v5 actor logic 接入标准 Workflow | [读取](x-state-workflow-element/SKILL.md) |
| JsonReader | 复用 JSON 读取/序列化组件 | [读取](json-reader/SKILL.md) |
| YamlReader | 复用有界 YAML 文本转换 | [读取](yaml-reader/SKILL.md) |
| readJson | 一次性 JSON 文本解析 | [读取](read-json/SKILL.md) |
| readYaml | 一次性 YAML 文本解析 | [读取](read-yaml/SKILL.md) |
| writeJson | 纯 JSON 文本序列化 | [读取](write-json/SKILL.md) |
| writeYaml | 纯 YAML 文本序列化 | [读取](write-yaml/SKILL.md) |
| NativeWorkflowContext | 在实际根中组合子调用并共享预算 | [读取](native-workflow-context/SKILL.md) |
| StandardWorkflowSession | 创建一次原生根任务会话 | [读取](standard-workflow-session/SKILL.md) |
| routeWorkflowOutcome | 穷尽路由六类 Workflow 结果 | [读取](route-workflow-outcome/SKILL.md) |
| runRecognitionHandling | 同根的识别→处理两阶段 | [读取](run-recognition-handling/SKILL.md) |
| BoundedQueryElement | 有限集合的可信同步过滤 | [读取](bounded-query-element/SKILL.md) |
| SQLiteDatabaseElement | 本地真实关系库查询和事务 | [读取](sq-lite-database-element/SKILL.md) |
| SQLiteDatabaseError | 诊断脱敏 SQLite 错误 | [读取](sq-lite-database-error/SKILL.md) |
| VectorQueryElement | 内存有界向量 Top-K | [读取](vector-query-element/SKILL.md) |
| GraphQueryElement | 有向类型图有限 BFS | [读取](graph-query-element/SKILL.md) |
| BoundedExpressionElement | 有限纯 JSON 表达式计算 | [读取](bounded-expression-element/SKILL.md) |
| CliElement | 执行受信前台命令 | [读取](cli-element/SKILL.md) |
| HttpElement | 有界可信 HTTP 请求 | [读取](http-element/SKILL.md) |
| InteractionElement | 单个逻辑意图的交互状态 | [读取](interaction-element/SKILL.md) |
| resolveEvidence | 组织当前证据的已确定/冲突/缺失 | [读取](resolve-evidence/SKILL.md) |
| invalidateEvidence | 按变化及显式依赖失效证据 | [读取](invalidate-evidence/SKILL.md) |
| selectNextDecision | 依据当前证据选择必要决策 | [读取](select-next-decision/SKILL.md) |
| prepareCandidates | 准备可比较的有限领域候选 | [读取](prepare-candidates/SKILL.md) |
| ClarificationElement | 准备一次不可变澄清 | [读取](clarification-element/SKILL.md) |
| runInteractiveRecognitionHandling | 同根识别分析、澄清及处理 | [读取](run-interactive-recognition-handling/SKILL.md) |
| createWorkflowSlot | 创建不可伪造的类型化槽位能力 | [读取](create-workflow-slot/SKILL.md) |
| bindWorkflowFunction | 绑定真实原生函数与类型化槽 | [读取](bind-workflow-function/SKILL.md) |
| bindWorkflowRegion | 绑定可信子区域工厂 | [读取](bind-workflow-region/SKILL.md) |
| runWorkflowRegion | 执行有界原生可调整区域 | [读取](run-workflow-region/SKILL.md) |
| ModelElement | 受控单轮模型生成 | [读取](model-element/SKILL.md) |
| ClientWorkflowStoreElement | 打开本地受信持久 Workflow store | [读取](client-workflow-store-element/SKILL.md) |
| DurableWorkflowElement | 持久 Run 启动、恢复、等待与结果 | [读取](durable-workflow-element/SKILL.md) |
| WorkflowMemoryElement | 作用域内类型化记忆 | [读取](workflow-memory-element/SKILL.md) |
| DurableRebindManifest | 受信持久定义重新绑定清单 | [读取](durable-rebind-manifest/SKILL.md) |
| defaultDurableStoreLimits | 获取持久存储初始限制 | [读取](default-durable-store-limits/SKILL.md) |
| executeDurableOperation | 持久任务中的实际外部效果 | [读取](execute-durable-operation/SKILL.md) |
| validateArtifactReference | 使用前核验真实外部工件 | [读取](validate-artifact-reference/SKILL.md) |
| selectMemoryContext | 按显式选择获取有限记忆上下文 | [读取](select-memory-context/SKILL.md) |
| compactMemoryContext | 重新读取已签发引用压缩上下文 | [读取](compact-memory-context/SKILL.md) |
| validateMemoryArtifact | 核验记忆投影引用的外部工件 | [读取](validate-memory-artifact/SKILL.md) |
| assembleMemoryModelRequest | 由已验证当前记忆组装模型请求 | [读取](assemble-memory-model-request/SKILL.md) |
| generateMemoryModel | 执行由真实记忆准备的单轮模型 | [读取](generate-memory-model/SKILL.md) |
| TypedDecisionElement | 有界非对话类型化决策 | [读取](typed-decision-element/SKILL.md) |
| WorkflowEndpointElement | 可信宿主中的独立外部 Workflow 入口 | [读取](workflow-endpoint-element/SKILL.md) |
| ExternalWorkflowElement | 父任务调用独立外部 Workflow | [读取](external-workflow-element/SKILL.md) |
| httpWorkflowTransport | 使用 HttpElement 承载 WorkflowTransport | [读取](http-workflow-transport/SKILL.md) |
