# Workflow 与预算

API: WorkflowElement XStateWorkflowElement StandardWorkflowSession NativeWorkflowContext routeWorkflowOutcome runRecognitionHandling createWorkflowSlot WorkflowSlot WorkflowSlotReader WorkflowSlotWriter bindWorkflowFunction bindWorkflowRegion WorkflowFunctionBinding WorkflowCapability WorkflowRegionDefinition WorkflowRegionProposal WorkflowNodeProposal WorkflowSlotBinding WorkflowRegionLimits WorkflowRegionView WorkflowEdit runWorkflowRegion TypedDecisionElement TypedDecisionAdapter TypedDecisionProjection TypedDecisionRequest TypedDecisionResult ModelElement ModelProfile ModelToolDescription ModelToolCall ModelToolResult ModelTurn ModelRequest
`WorkflowElement#run` 是抽象契约，不直接 new；`XStateWorkflowElement.constructor` 接收真实 XState logic 与同步 mapper，`XStateWorkflowElement#run` 只从 done 映射，拒绝错误异步 mapper，error/stopped 不冒充成功；不是持久恢复或通用超时。业务自行等待并管理 actor 输入。当前 npm SDK 内置经校验的 XState 5.33.2-dh.1 声明兼容包（仅 StateSchema 两处可选属性和版本标识不同，原生运行时不变）。仅使用 SDK 不需额外依赖；应用直接 import xstate 创建 actor 时，必须显式使用 SDK vendor/ 内同一 companion tgz（复制到应用自己的 vendor 目录，以相对 file 依赖安装），不要依靠传递依赖提升或混用未验证版本。保留 strict、exactOptionalPropertyTypes=true、skipLibCheck=false，不要求消费者修改 node_modules。
`StandardWorkflowSession.constructor` 接收 maxCalls/maxSteps/maxDepth，`StandardWorkflowSession#run` 创建一次根，业务不得自行构造 NativeWorkflowContext（虽然声明有构造器）。借用 `NativeWorkflowContext#depth`、`NativeWorkflowContext#remaining` 只读当前余额；快照非预留。根启动 1 step；`NativeWorkflowContext#invoke` 包装普通值；`NativeWorkflowContext#invokeOutcome` 传播真正 WorkflowOutcome，均预留 1call/1step。不要把外层 COMPLETE 当内部文件/业务成功。 `NativeWorkflowContext#child` 共享根且受祖先深度；`NativeWorkflowContext#leaf` 预留 start/run/end，清理后交付；计费与执行使用同一已接纳回调快照；业务仍负责正确 Hook 内容。等待所有调用，不保存借用 context。 `routeWorkflowOutcome` 显式六分支；`WorkflowRoutes#COMPLETE` 等为调用者路由回调。
`runRecognitionHandling` 固定识别/处理，成功最小 2calls/5steps/1depth；复杂流程直接使用同一根，不重建 Session。ASK/WAIT/UNKNOWN/FAILED 不是 COMPLETE。例：[实际预算](../examples/workflow.mts)。

[完整能力及成员目录](../capabilities.md)。

### 受控根任务（0.11.5）

`new StandardWorkflowSession(limits, control)` 使用同一根调用、步骤和受控资源账本。受控 `run(action, completion)` 必须显式给出完成策略；已有无 control 的单参数 run 仍有效。根任务进入前预留完成验证及 scope 观察额度；普通 `invoke/invokeOutcome/leaf/child/work` 执行前检查资源、当前可信事实、作用域和取消。子任务不重置根额度。业务 Function 保持原生类型，不要求模型。

`completion.requiredKnowledge` 声明最终目标所需证据，`observe` 使用已预留的 `WorkflowTerminalContext#read` 取得实际当前证据；`validate` 同步验证候选值与实际当前目标。普通准入先关闭，已接纳本地工作必须结算。观察回调接收 open/candidate；candidate 不是成功事实；`session.dispositions()` 给出本次运行有限的最终 scope 裁定，和返回 Outcome 对照。关键 Evidence 交付失败、事实变化或取消不能返回旧的 COMPLETE。未声明业务知识时仍需真正验证目标。不要将模型建议当作授权或实际副作用。使用下文已交付的受控节点、区域与模型接口。

固定原生节点使用 `NativeWorkflowContext#node`，绑定 `WorkflowNode` 与 `WorkflowNodeOptions`。类型化输入/输出不经 JSON；声明所需知识，取得实际 raw observations，以同一根及局部当前性策略验证，执行 before/run/after/cleanup/project。前置失败不调用业务 Function；实际执行后的 post、清理及观察保留实际效果和 receipt。候选不是正式接纳，最终裁定由 Session 提供；不得将 stale/UNKNOWN 当作成功。节点自身使用借用尝试作用域，不新建根预算。动态区域、Model、XState 和 Interaction 使用同一根。

受控 XState 使用 `XStateWorkflowElement#runIn`，输入工厂接收 SDK 创建的实际借用作用域；actor 内的受控节点必须使用该 scope，不创建第二根任务。`WorkflowActorOptions` 声明同步 project 和 maxProjections（包含真实终态），执行前完整预留借用、输入和投影额度。超出投影上限、实际终态不可用或投影失效不能返回 COMPLETE；退出先关闭普通准入、等待已接纳的本地工作。旧 run(input) 行为不变。

不需要或无法使用模型时，领域可调用 `NativeWorkflowContext#recordModelDecision` 记录 not-needed / unavailable 及有限原因，消费同根 step/work/event 额度，不初始化 Provider，不生成虚构模型用量，也不改变业务授权或目标验证。

类型化 Slot 使用 createWorkflowSlot 创建真实 token，名称相同不代表 token 相同；守卫必须同步。原生 bigint、Date 和领域对象不转换 JSON。读取器及写入器仅在受控回调期间借用；输出暂存不等于已接纳结果，区域执行入口完成后才由 SDK 接线提供，不自行构造或保留租约。

Function/Region 通过 bindWorkflowFunction / bindWorkflowRegion 分配能力身份，声明全部输入输出 token；输入装配与输出编码复用受控节点的完整预接纳，输出仅在实际 post、证据与当前性裁定后可使用。能力绑定本身不执行；动态区域使用 runWorkflowRegion 在受控根内借用作用域，按当前有效结构执行；模型来源提案须为当前 plan 回调内 SDK 已接纳的 JSON，且显式访问集合为当前允许能力与 Slot 的子集；失败不自动重试。

子区域可使用独立可信事实范围；父级只接收声明的原生结果，私有证据由 SDK 保留为内部当前性证明，不增加父级知识键或可读 Slot。重新调用已失效的子区域须绑定和区域都明确 pure-read-only，且实际受控后代没有已提交/未知或未接纳的执行效果。实际副作用收据仍保留；不自动重试。

R40 模型运行边界仅包含实际调用次数、显式重试及每次输出上限；不支持累计 token 预留或商业计费控制。旧的非 undefined 累计预留字段在准入拒绝，不静默忽略。R50 普通动态节点保留 16 次 frame 检查，已知子域证明由节点完整准入预付有限校验。

子区域工厂前与父节点原子预付子入口，包含一个子活动占位和三个作用域记录；未知子事实策略用既有 maxItems4096 合同上界预留，不增加额度维度。工厂返回实际局部上限后只扣子局部入口实际额度，已预付的根/祖先额度不重复扣减或退款。

ModelElement.constructor 接收可信固定 ModelProfile，generate(root, request) 执行单轮非流式实际 HTTP；显式协议、端点、工具/结构化能力、每次输出上限、超时和字节限制，认证回调仅在接纳后运行。工具候选必须由领域验证并实际执行，下一轮通过 SDK 已接纳的 ModelTurn 和完整关联的 tool-results 续接。无自动执行、重试或计费。模型来源区域采用同一结构和类型接纳；模型可提出嵌套 initial，但嵌套能力必须属于实际投影集合和子工厂的真实委托；未取得子域视图前仅允许 literal 和本层前序别名，不能引用父级或私有 context。子域真实类型和业务接纳不被跳过。可信领域负责实际安全投影及业务授权，SDK 不推断任意外部代码复制后的来源。R62/R63/R65 已实际验证 DeepSeek 两协议及领域 Tool 续接；这是有限 profile/witness 证据，不代表任意 Provider、模型或未来提案必然可用。完整产品资格另行验证。

子域实际结算生成的未知来源证明在首次父域使用前一次性预付剩余有限校验；区域完成阶段已知证明在 complete 前随同阶段接纳，最终 currentness 保留；额度不足不发布候选，不重复副作用。

Function/Region 每个已接纳尝试均保存独立义务证据，即使没有输出 Slot；区域按真实来源 scope/revision/validity 检查、重验证和最终接纳，失效仅按明确只读且实际无副作用的规则重执行。节点自身知识不必复制成区域必需知识。模型成功终止必须有实际文本块或合法工具调用，缺失/null 文本且无工具不得接纳；显式空文本与工具专用响应保留区别。

后续节点尝试必须维持实际已接纳的前序义务（包括零输出授权节点和私有子域证明）。区域固化有界义务校验计划，在节点及其实际后代的 frame 当前性检查中复用；既有 work 预留包含新增校验成本。前置条件或 enter 交付期间过期则禁止业务调用；已合法进入调用后发生失效，保留实际效果与收据但不接纳过期结果。

实际兼容 Provider 若默认启用思考模式，可在可信 ModelProfile 显式设置 `thinking: "disabled"`，两协议发送有限 `thinking.type=disabled`。未设置不改变原请求，Provider 不支持时按实际失败处理；不接纳非空推理块，不转发或记录思考内容。DeepSeek Flash profile 声明 jsonSchema=false/toolsWithJsonSchema=false，普通 JSON 输出由可信领域进一步精确验证，不能视为严格 Provider Schema。
兼容非流式 OpenAI 工具调用中的可选 index 必须等于实际数组位置；规范化续接只保留 id/type/function，拒绝错位或不支持的附加数据。

区域接受等价 skip 时，`session.dispositions()` 提供逐逻辑 occurrence 的 definitive skip（attempt 缺省、entered=false、post/effect/acceptance 不适用），candidateSeq 与区域 edit 候选相关；无实际调用或输出，不可当作已执行的 Function。必须由合法等价证据和显式重绑维持后继义务。
入门：[受控类型化区域的实际示例](../examples/managed-region.mts)。完整受控设计见 [LIFE-20..22](../../../../../docs/specs/domain-harness/lifecycle-workflow.md)；普通无模型和模型路径使用同一根，业务负责真实目标、输入覆盖、授权及结果校验。

## v0.11.6 T01 客户端持久基础（实施阶段）

API: ClientWorkflowStoreElement DurableWorkflowElement DurableRebindManifest defaultDurableStoreLimits StoreOptions DurableWorkflowDefinition DefinitionPin DurableValueCodec RunView RunPage

- `ClientWorkflowStoreElement.open` 显式创建新客户端存储或重开已知存储；不得在重开失败时静默重建。Host 负责真实当前授权和连续性，SQLite 不是外部业务权威。
- `DurableRebindManifest.declare` 只接纳可信同步声明；生成期固定定义 Pin、注册声明和 Codec 清单，禁止由模型自行构造运行权限。
- `ClientWorkflowStoreElement#bind` 绑定受信定义；`DurableWorkflowElement#start` 在基础阶段仅建立原子根 Run 与初始状态，返回 CREATED。重复同身份请求返回原 Run；不同输入、定义或有效策略冲突拒绝。
- `ClientWorkflowStoreElement#inspect` 和 `ClientWorkflowStoreElement#list` 受当前授权限制；游标为本连接的不透明令牌，不是任务访问权。配置变更、重开或新分页可能使旧游标失效。
- `ClientWorkflowStoreElement#configureLimits` 必须由受信 Host 明确独占维护并比较当前修订。默认值不是部署硬上限，已有 Run 的初始策略不重写。
- T01 公开入口不执行持久 continuation；T03 受限根执行见下节。等待和结果确认尚未交付。相关类型合同不意味着后续运行能力已交付。普通 StandardWorkflowSession 保持原先的原生执行语义。

### T01 直接编写 Package 时的定义 Pin（生成期，不是 Runtime 权限）

生成器或直接编写 Package 的作者负责对实际 Package 工件及语义版本做固定身份绑定。以下为当前 v1 规范化数据合同；不调用 SDK 私有路径，也不要求 domain-forge 才能编写定义。它不负责证明任意函数的业务正确性，不把 LLM 生成的摘要当成可信授权。

1. Canonical JSON：对象按 JS 字符串键的 UTF-16 字典序递归排序，数组保留顺序，字符串/有限数字/布尔/null 使用 JSON.stringify 标量表示。拒绝非 JSON 值、负零、访问器、代理、稀疏数组、循环、危险键（__proto__、prototype、constructor）。哈希均为小写 SHA256 hex，输入 UTF-8；下述域前缀之后是一个 U+0000 字符，不是反斜线文本。
2. Manifest 摘要：域前缀 `dh-rebind-manifest-v1`，值为数组，每项 `{kind,key,descriptor}`，按 JSON.stringify([kind,key]) 的 UTF-16 字典序排序。无声明时值为 []。每个 codec 数据描述为 {id,version}。wait: key=id，descriptor={id,pin,codec}；memory: key=id，descriptor={id,pin,fields}；fields 为按 field key 排序的 {key,codec,scopes,maxEntries,retentionMs} 数组，scopes 排序。
3. child/actor/region 的公共 descriptor={key,pin,input,output}，input/output 为 codec 描述。child 加 childManifest=子定义 codecManifestDigest，先计算子定义；actor 加已排序 stages；region 加 regionId、goal、replay、knowledgeMaxItems（knowledge.maxItems）、hasClarify（clarify 是否存在）、constraints、limits、layout、required（requiredKnowledge）、optional（optionalKnowledge）、capabilities（按 id 排序的 {id,kind}）、slots（按字段名排序的 {name,id}）。slot: descriptor={key,slotId,codec}；operation: key=JSON.stringify([providerId,adapterId])，descriptor={providerId,adapterId,adapterPin,input,descriptor,output,replay}，其中三个 codec 值均为 codec 描述。普通结构或摘要不能替代原生 Slot/Capability 的实际签发身份。
4. 定义 codecManifestDigest：域前缀 `dh-definition-codec-manifest-v1`，数据对象包含 definitionId、version、packageId、packageDigest、schemaVersion、codecId、codecVersion（不包含 codecManifestDigest 本身）、manifest（步骤 2 摘要）、input/state/output（三个 codec 描述）、memory（同上 fields 规则）、continuations（排序后的 continuation 名）、limits（原生 maxCalls/maxSteps/maxDepth）、durableLimits（显式声明的覆盖项或 {}）、completion={goal,required:requiredKnowledge,terminalReads,hasObserver:observe 是否存在}。仅绑定声明，不把部署期解析后的资源配置写入定义摘要。可信 Package 工件摘要必须由作者的真实工件来源确定；测试用占位摘要不是生产工件证明。
5. DefinitionPin 全量对象的摘要域前缀为 `dh-definition-pin-v1`。SDK 运行时重算并核验，表名由该摘要派生。受信 Host 需在自身连续性边界管理实际 storeId、namespace、规范路径、generation、manifestDigest、policyRevision、policyDigest；不得用回滚数据库自身的内容证明没有回滚。配置摘要域前缀为 `dh-store-policy-v1`，值是完整有效的数值配置对象。

当前创建/查询基础的正例为两种明确领域定义（库存补货数量、设备巡检日期），实际执行及恢复仍由后续实施完成。生成期合同只产生数据和静态定义，SDK 才负责运行期真实身份、权限与存储核验。

T01 存储限额的当前实施：逻辑载荷以明确列的 UTF-8 字节数/原始 BLOB 长度计量，不等于 SQLite 文件大小或 JS 堆。创建、定义注册、Run 所有权更新在同一短事务内更新计数；元数据中的固定管理计数器不计入载荷本身。物理预留读取实际页几何和主库/WAL/SHM/回滚日志文件族，固定写入前及提交前均检查，空间不充足拒绝增长。应用授权下调资源配置不会清除旧状态；提高额度需要当前可信独占维护。该保守预留不是 OS 硬配额或精确的 SQLite 写放大上限；备份、恢复暂存、完整容量/故障资格及时间界限验证在后续实施完成。

原生根准入：持久创建和普通 ManagedRuntime 使用同一根预付计划（完成读取、调用、步骤、work、事件、活动占位），不足时在初始化之前拒绝。T01 初始持久账本绑定原生分配的 rootId、精确 native 资源描述和预付计划；取得内部所有权时重验完整初始账本、当前定义与时钟，拒绝替换或增加原额度。T01 不发放持久执行票据、不消耗实际持久余额，也不重建可运行 Session；T03 接入同一原生根的实际账本与恢复后才能执行。

## 共享持久 Memory 管理（0.11.6 实施候选）

API: ClientWorkflowStoreElement WorkflowMemoryElement MemoryDomain MemoryCandidate MemoryRef MemoryRecord MemoryMetadata MemoryQuery MemoryPage

组合阶段注册真实领域声明，再通过 `ClientWorkflowStoreElement#memory` 获取句柄；调用 `WorkflowMemoryElement#capture`、`WorkflowMemoryElement#read`、`WorkflowMemoryElement#query`、`WorkflowMemoryElement#correct`、`WorkflowMemoryElement#metadata`、`WorkflowMemoryElement#queryMetadata`、`WorkflowMemoryElement#revoke`、`WorkflowMemoryElement#remove` 和 `WorkflowMemoryElement#handoff`。共享 task/app/user/session 使用当前授权与真实字段确认；元数据不包含业务值，交接不转移权限。task 的逻辑 owner 与收件方成员资格由受信 Host 当前授权核验，不将 task ID 当作 Run ID。当前支持同作用域内已注册领域/字段的有界多来源派生图；每个源使用自己的 Codec 和确认规则，目标确认规则必须明确接受来源。内部未执行 Run 本地支持同 Run 同字段及明确注册、授权的共享来源依赖；当前绑定的未执行 Run 支持精确混合反向闭包，无法完整验证或超限则保守隔离。任意跨作用域共享派生、持久执行上下文和完整恢复治理尚未接入。不可把候选接口当成正式版本验收。


## T03 受限根执行和安全恢复（0.11.6 实施候选）

- start 仍仅创建 Run。resume(runId, expectedRevision) 使用实际原生 Session 执行登记根 continuation；安全 checkpoint 原子结算并保存下一状态，继续时重新读取当前 revision、受信 owner 和剩余预算，不重放未确认执行。
- readResult(runId) 仅读取授权的同定义 Run；没有已验证业务结果时不得合成 outcome。成功终态要求实际原生完成验证、根结算及结果/检查点封存。
- 当前根/顺序多级 Child、直接 Actor、纯只读 Function 动态 Region 与类型化 Slot 已有主路径封存恢复；活动时间使用配置 activeSliceMs（默认 1000ms）与剩余总时间的较小值。任意未封存执行恢复、wait 尚未完成。不是最终 T03 验收。

API: executeDurableOperation OperationAdapter OperationRef OperationReadback OperationObservation

`executeDurableOperation(root, operationSlot, input, adapter)` 仅在实际持久根 continuation 中借用，Adapter 必须是该定义清单注册的真实对象。调用前持久化原始操作 ID、输入摘要、资源命名空间/冲突键、类型化非秘密 readback descriptor 及围栏；不持有远程事务，业务权威仍在 Provider。dispatch 结果不能证明外部成功；原始 readback 前扣持久观察次数并使用同一根资源额度，分类必须绑定真实原始 ID 和权威回执。已封存 checkpoint 的恢复可读回同一操作，不重复 dispatch；UNKNOWN 不意味着未提交。当前仅接纳根成功/权威读回的主路径，观察专用 API 及 ACK 已接入；未确定操作保留围栏。不得持久化 bearer token 或可重复使用的批准权限。

API: validateArtifactReference ArtifactReference

`validateArtifactReference(root, ref, verify)` 仅在实际持久根中借用。引用绑定当前 app owner、run/occurrence、资源类型、版本和可选摘要；verify 由可信领域进行实际外部当前性检查，成功后保存规范化引用。恢复后每次实际使用重新验证，不将旧引用作为权限；不保存文件内容和凭据。当前仅根作用域，不代表完整 T05 Artifact 失效治理或 T06 恢复资格。

`ClientWorkflowStoreElement#observeOperation` 只读回已有原始操作，使用已登记原始描述符与当前授权，独立扣减观察次数；不接纳 Run 或 dispatch。`DurableWorkflowElement#acknowledgeResult` 匹配精确已发布业务终态结果版本及当前 settle/read 权限，原子确认交付与已验证操作围栏；重复确认不推进业务。显式 REJECT/FAILED 仅在真实静默、当前授权及外部事实已结清后发布 REJECTED/FAILED；未知操作保留恢复资格及围栏，不伪造终态。当前 staged restore 不开放。

`DurableWorkflowDefinition` 的 `operationRecovery` 字段 可显式声明单次根外部操作的原始 continuation、Slot 和独立恢复 continuation；定义摘要包含声明。外部 intent 与当前 checkpoint 摘要、原始操作 ID/descriptor 摘要在同一事务封存。先独立 observe 确认外部事实，再由真实所有权、剩余预算、当前授权和原始封存证明接纳专用恢复 handler；仅允许通过同一 Slot、同一输入、已注册 Adapter 原始读回，禁止新 dispatch 或子作用域调度，实际成功读回才允许 checkpoint 或业务完成。未声明的中断仍拒绝，当前每个恢复阶段仅单操作、且闭包中的 Child/Actor/Region 均已接受（恢复 continuation 内不开放任何子/Actor/Region 调度；已接受结果保持原行、原预约，不重放）；已安全封存的前序操作须保持已权威结算、待交付及有效围栏，后续不同 Slot 可独立恢复，不重放前序操作。直接 Child、登记 Actor 阶段与纯函数 Region 在前任 owner 被 Host 证明停止后，若该 epoch 唯一在途 occurrence 可安全重入，则在同一实例身份下以原输入重新进入同一原生引擎，局部与祖先余额沿用不重授。精确条件：根自身没有任何本地 Memory（`memory_revision` 为 0，即便已被检查点封印也不可）；待接续子实例没有未封印本地 Memory 且没有外部操作；没有嵌套在途后代；同一 epoch 内没有已完成的固定 node 预约。声明式布局 Region 从持久初始投影重启纯引擎，不保留中断前已完成的图节点。Actor/Region 仅可由根 continuation 调度。同一恢复阶段再次未封存中断及 staged restore 未开放。

持久等待（T04a 实施候选）：`{kind:'wait'}` 步在同一事务落盘等待行、检查点封印与 `WAITING`，先持久化再发布；`pendingWait`/`listPendingWaits` 为有界授权视图，`acknowledgeWaitPublication` 按精确发布修订幂等确认，`listDue` 到期页只是观察。`resolveWait` 事务外由登记 `WaitSource` 验证发送者，事务内复核后原子写入事件并置 consumed；重复精确摘要只观察，冲突摘要/外来来源/错修订拒绝，过期 `WAIT_EXPIRED`，来源 UNKNOWN 不消费；消费原子推进 Run 和局部修订，事件引用新修订，保留原等待检查点封印，显式 `resume` 以 `acceptedWait` 重水化的同一输入继续，下一次封印标记已并入。发布前或消费后 handler 检查点前进程死亡均可重入且不重放；暂停/取消拒绝消费；活动中协作停止、完整终态结算与离线重连属后续 T04b–d。

`ClientWorkflowStoreElement#control(runId, expectedControlRevision, action)`（T04b 实施候选）当前接纳静默根的 pause/resume/cancel；控制修订独立 CAS，不修改既有执行检查点修订。暂停期间拒绝等待消费与执行；恢复控制不执行业务，待发布等待沿用 waitId，仅重新绑定控制修订，原发布修订及确认状态保持不变。静默且外部事实已结算时取消，关闭待消费等待；可信绝对期限到期时发布 TIMED_OUT，不伪造业务结果。活动取消先持久登记停止意图，保持活动阶段并通过现有 reason 返回 STOP_CANCEL_REQUESTED（显式期限到期为 STOP_TIMEOUT_REQUESTED）；同连接复用原生 AbortSignal，其他连接依靠持久准入/结算边界拒绝后续工作。真实根与子预约结算后才发布 CANCELLED/TIMED_OUT，拒绝迟到业务成功，未知外部事实保留原始围栏，仍可独立观察。活动暂停先登记 STOP_PAUSE_REQUESTED，阻止新持久准入，不中断已入场工作；实际根检查点封存后进入 PAUSED，已完成的有效业务终态可胜出，无安全封印和有效结果则为 UNKNOWN，不准盲目恢复。恢复沿用原账本及检查点。不承诺任意代码栈恢复或跨进程即时中断。 根取消或超时并真实结清所有预约后，尚未接受结果的子 Run 查询继承根终止阶段和不可交付状态；保留原始子行、修订与预约供审计，已接受子结果不变，不赋予独立子控制或伪造业务结果。 原 owner 不再运行且遗留取消/超时预约时，显式 resume 在同 Host、不同 owner、可信原所有者停止证明、当前授权及精确 revision 下复用原账本保守结算；不重执行业务，不退回历史累计消耗，不抹除未知外部事实与围栏。未取得证明或结算权限时拒绝推进。中断的暂停仍不承诺无安全封印恢复。

离线与重连（T04c）：本地确定性 continuation 可在远程服务不可用时独立执行。Host 通过既有待办页发现外部任务，按原始关联身份发布并确认；查询本身不授权调度。远程来源无法验证时保留 WAITING/UNKNOWN 与原等待身份，不消费未证实事件；重连后由登记来源对原始权威事实重新验证，或通过既有 observeOperation 只读原始操作，不盲目提交。验证成功后显式 resume，已接受事件不重放。SDK 不管理网络连通性、后台重试、多端同步。

## 当前 Memory 与按需模型（T05 候选）

API: selectMemoryContext compactMemoryContext validateMemoryArtifact assembleMemoryModelRequest generateMemoryModel MemorySelection ContextProjection PreparedMemoryModelRequest

只在真实持久 continuation 中选择明确必需和有序可选 MemoryRef。必需事实缺失、撤权、过期或超限拒绝；可选项省略时 complete=false。业务确定性处理不需要模型；必要时组装不透明请求并调用已有 ModelElement。句柄不授予额外权限；模型结果仍须领域验证。compactMemoryContext 重新读取引用而非压缩旧文本；validateMemoryArtifact 委托实际权威核验并检查所选记忆仍当前。使用现有执行限额，不建立发送状态/计费账本。见 SDK README 的调用片段；外部协议与完整实际领域验收仍未完成。


## 宿主正常存储接入（R178 候选）

生成期 `DurableRebindManifest.definitionDigest` 复用现有摘要，宿主在首次创建后通过 `ClientWorkflowStoreElement#inspectIdentity` 获取实际当前身份并自行可信保存；不以当前文件读回冒充连续性证明。实际公开 SDK 示例见 [durable-context.mts](../examples/durable-context.mts)。无需私有模块导入、另一个执行器或新配置层。

## 客户端容量（T06 候选）

显式 remove/revoke 或失效记录不再占用字段 maxEntries；墓碑仍占全局记录和字节额度。未撤销的到期记录不自动回收。maxRuns 统计全部保留运行而非并发，已确认交付也不删除去重身份；用现有授权 configureLimits 调整，并由宿主负责可信身份与长期存储生命周期。无需新增清理调度器、备份平台或迁移引擎。


## 可选执行流证据（0.11.7）

- 已有应用不需要迁移。需要采集时在受控 Session 的 control 增加 `executionFlow: { maxRecords: ... }`（正整数，不超过既有 maxEvents），执行后读取 `session.executionFlow()`。disabled/incomplete/complete 仅表示采集状态，不等于业务成功。容量耗尽停止可选采集，不改变强制证据或业务结果。
- 自动记录受管 scope/node、模型尝试、候选及已提交动态结构、反馈及其事实版本；初始结构加实际提交 delta 可重建结构，literal 只保留类型标记，不复制值。
- 在实际决策、工具提议/实际执行、反馈及验证边界，可选调用 `root.recordDecision(...)`，填写经应用批准的稳定版本、事实、结果、适用性、请求/发生引用及原因，验证依据明确区分 authority-readback/app-assertion/model-assessment/unknown。实际工具记录在真实调用返回之后；不是模型自行声称成功。缺失引用不得假设已验证、可复用或有权限。应用提供的引用属于应用声明；SDK 不自动读业务数据或验证所有声明。
- 区域计划结果可选带 decisionSeq，关联同一作用域和事实版本的已采集决策；候选与实际提交不同，实际提交只在原有提交边界记录。SDK 不默认持久化、上传、计费或进化，不要求收集完整 prompt/上下文/工具 payload。

类型决策：TypedDecisionElement 使用可信非对话适配器，单次推理，候选与当前事实由业务提供；不发送版本引用或运行身份给模型。适配器必须响应取消并实际结算，不伪造 token；结果只接纳候选或 abstain，实际业务验证与授权仍由应用负责。

## 外部 Workflow 交互
API: WorkflowIdentity WorkflowCall WorkflowReply WorkflowTransport WorkflowEndpointOptions WorkflowEndpointElement ExternalWorkflowElement httpWorkflowTransport
进程内继续使用 NativeWorkflowContext.child；跨进程与远程使用同一个 SDK 调用合同与独立子任务预算。业务声明合同/版本/包指纹、可信端点、授权、当前性和结果验证。HttpElement + httpWorkflowTransport 支持 HTTP，Ext Network 的 ipcWorkflowTransport 支持本机 IPC，SDK 不依赖 Ext。外部失败或不确定结果为 UNKNOWN，不自动重试、共享远端账本或保证远端取消。WAIT/ASK 不提供分布式恢复服务。只在可信宿主边界使用。
