# DomainHarness SDK

Embedded foundation for Domain Apps inside host applications, not a standalone execution or governance platform. Use native TypeScript composition by default; persistence and models are optional. The host/backend owns application identity, external business effects, scheduling and model billing. The installed canonical specification and Skill explain CORE-01A and QA-10; default consumers should not need to manage internal reservations or recovery proofs.

核心 SDK 提供通用能力与调用契约，不要求 Python、SciPy 或商业 LLM 凭据。CliElement 仅执行调用者显式选择的可信命令；ModelElement 使用调用者提供的端点与凭据，支持两种通用 wire 协议；车间 SolverElement/SciPy 属于应用示例。只有实际可复用的专业实现才进入可选独立扩展包，扩展单向消费核心公开入口，不是核心的必要依赖。详见 CORE-01A/QA-10。

Language-native Domain SDK for TypeScript and Node.js. Node >=22.12.0; one public package root, no legacy runtime or loader. This package uses version 0.11.10. Use the exact supplied SDK archive and SHA256; version text alone does not establish artifact identity or registry availability. Publication requires the project release authorization.

```sh
npm install --ignore-scripts ./sdk.tgz
```

```ts
import { JsonReader } from '@kaicreator/domain-harness';
const result = new JsonReader().read('{"name":"alpha"}');
if (result.kind === 'SUCCEEDED') console.log(result.value);
```

## 使用 Skill

安装后从 [skills/domain-harness-spec/SKILL.md](skills/domain-harness-spec/SKILL.md) 开始。让 Agent 读取该文件，再按需要读取其本地能力及成员目录、指南、示例和权威规范快照；npm install 不自动向任何 Agent 注册 Skill。公开代码从包根导入，Skill 是文件系统文档而不是 JS 子路径。完整目录由真实声明生成，不需访问私有仓库才能使用 SDK。示例的业务正确性、授权、资源及适用环境仍由应用负责。


### XState 直接消费

SDK-only 应用只安装本 SDK。需要直接 import xstate 构建原生 actor 的应用，须复制本包 `vendor/xstate-5.33.2-dh.1.tgz` 到自己的 `vendor/`，声明 `"xstate": "file:vendor/xstate-5.33.2-dh.1.tgz"`，再执行 npm 安装和锁定。该兼容工件只修正上游两处声明及版本标识，SDK 内置的 XState 与 companion 同字节；详细来源、许可、完整性和退出条件见 `vendor/README.md` 和 `vendor/xstate-provenance.json`。不依赖安装脚本或消费者修改依赖。当前实际安装验收使用 npm。

## Workflow-first domain reasoning

### Bounded learned domain execution (DM1)

A specialized non-generative model can implement a typed calculation or a bounded child-task policy. Use the existing public `TypedDecisionElement` and a trusted adapter for finite choices/abstention; a host may map an allowed choice to a typed direct result or to a pre-bound node and arguments. Use `StandardWorkflowSession`, `root.child` and `child.node` for actual execution, preserving the root budget, currentness, joined observations and settlement. Independently validate the child result and the root completion; a model choice is not authority, and abstention is not success. No additional workflow engine is required. The optional Ext Model package provides reusable transports; domain model artifacts, feature projections, compatibility/authorization, constraints and training remain outside core.

- 固定非模型：受控 `StandardWorkflowSession`、`root.node`、真实前置/后置与根目标验证。
- 动态：`createWorkflowSlot`、`bindWorkflowFunction`、`bindWorkflowRegion`、`runWorkflowRegion` 使用显式可信能力和类型化输入输出；模型不是前置要求。
- 可选模型：`ModelElement` 仅在同根有限调用内产生提案；领域负责安全投影、真正 Tool 执行、专业校验和授权。不是 Agent Runtime 或持久恢复。
- 先读 [Workflow 指南](skills/domain-harness-spec/references/capabilities/workflow.md) 和 [受控区域示例](skills/domain-harness-spec/references/examples/managed-region.mts)，完整根及成员目录见 [API](skills/domain-harness-spec/references/capabilities.md)。实际候选和最终裁定分离；不要把模型输出、传输 ACK 或 UNKNOWN 当成业务成功。

### v0.11.6 T01 客户端持久基础（实施分支）

已接入的基础入口为 `ClientWorkflowStoreElement`、`DurableWorkflowElement`、`DurableRebindManifest` 和 `defaultDurableStoreLimits`。可信应用显式选择 create-new 或 open-known、提供受信 Host 连续性/授权策略和生成期精确 Pin，不要求配置文件启动。应用级限额可以覆盖 SDK 默认值；Workflow 和 Run 不能扩大上层额度。配置修订需可信独占维护授权，旧 Run 的初始策略不得改写。

T01 的 start 仅创建并返回 CREATED，inspect/list 只返回当前授权的持久状态；创建、接纳、恢复与业务完成不是同一件事。T03 候选新增受限执行入口；等待、完整恢复及结果确认仍在后续工作包实施，不得根据类型或设计文档假定已经可用。普通 StandardWorkflowSession 行为不变。当前实施分支并非完整 0.11.6 产品验收或发布。

### v0.11.6 T02 共享 Memory 管理（实施候选）

通过受信 `DurableRebindManifest` 注册真实 `MemoryDomain`，使用 `ClientWorkflowStoreElement#memory` 获取 `WorkflowMemoryElement`。共享 task/app/user/session 作用域支持类型化 capture/read/query/correct、元数据、撤销/移除和引用交接；句柄不授予额外权限。task 的逻辑 owner 与收件方成员资格由受信 Host 当前授权核验；不将 task ID 当成 Run ID 或转移源权限。当前派生支持同作用域内真实注册领域和字段之间的有界多来源依赖图；目标字段确认规则须明确接受来源，不能将源值转为目标 Codec 后验证。内部未执行 Run 本地 Memory 支持同 Run 同字段和定义明确注册、授权的共享来源；混合来源撤销在当前绑定的未执行 Run 内按精确闭包原子失效，无法完整验证或超限则保守隔离。任意跨作用域共享派生和持久执行上下文接线、完整恢复防复活及真实工作流运行证据仍未完成。不得将共享管理候选当成完整 T02 验收。


### v0.11.6 T03 根执行及安全检查点（实施候选）

`DurableWorkflowElement#resume(runId, expectedRevision)` 推进已创建的根或经过实际静默并原子封存的根检查点，按受信 Host 当前 owner、权限、原始截止时间和剩余预算接纳；`readResult(runId)` 不触发执行，未完成仅返回 RunView，完成须核验真实业务完成、已结算预约、精确结果及检查点封存后返回类型化结果。当前主路径包括根/顺序多级 Child、直接 Actor、纯只读 Function 动态 Region 与类型化 Slot 的已封存完成闭包；每次活动时间上限使用配置 activeSliceMs（默认 1000ms）及剩余总时间的较小值。`executeDurableOperation(root, slot, input, adapter)` 接纳已登记可信 Adapter 的根外部操作，持久意图与跨资源冲突围栏先于 dispatch，原始权威 readback 与类型化回执核验后才返回结果；已封存根检查点重开时只读回、不重新 dispatch。显式 `operationRecovery: { submit: { slot: "reserve", resume: "recover" } }` 将单次根外部操作绑定专用恢复 handler，声明纳入定义 pin；原始意图与恢复证明原子保存。未完成时先权威 observe，再由受信 owner/当前授权及剩余预算接纳专用 handler，以原始输入调用同一 Slot 的 executeDurableOperation，仅读回持久原始描述符；必须取得实际结果才允许 checkpoint 或成功。当前每个恢复阶段仅接纳单操作、且闭包中的 Child/Actor/Region 均已接受的根恢复边界（恢复 continuation 内不开放任何子/Actor/Region 调度；闭包中已接受的结果保持原行、原预约与围栏，不重放）；既往安全阶段的已权威结算操作可保留原围栏、预算和回执，支持后续不同 Slot 的独立恢复，不自动重放任意中断代码。直接 Child、登记 Actor 阶段与纯函数 Region 在前任 owner 被 Host 证明停止后，若该 epoch 唯一在途 occurrence 可安全重入，则在同一实例身份下以原输入重新进入同一原生执行引擎，局部与祖先余额沿用而不重授。可安全重入的精确条件：根自身没有任何本地 Memory（`memory_revision` 为 0，即便已被检查点封印也不可）；待接续子实例没有未封印的本地 Memory 且没有外部操作；没有嵌套在途后代；同一 epoch 内没有已完成的固定 node 预约。声明式布局的 Region 从持久初始投影重启纯引擎，不保留中断前已完成的图节点；不反序列化 Actor 快照或运行时 proof。Actor/Region 仅可由根 continuation 调度。不支持任意嵌套副作用、wait、同一恢复阶段再次未封存中断或 staged restore；`validateArtifactReference` 对根作用域中的类型化外部资源引用每次实际使用前进行权威验证，并持久保存版本、摘要与身份；不会持久化访问凭据或文件内容。`ClientWorkflowStoreElement.observeOperation(id)` 仅按原始记录和当前注册 Adapter 权威读回，独立持久扣减观察次数，不授予执行；`acknowledgeResult(runId,resultRevision)` 精确匹配实际已发布业务终态结果和当前授权，原子更新交付状态与已验证操作围栏；重复 ACK 不重跑。显式业务 REJECT/FAILED 可在已静默且外部事实已结清时分别发布 REJECTED/FAILED 和类型化原因；运行时失败或未知外部事实不伪装成正式业务结果。未确定操作保持围栏。持久等待（T04a 实施候选）：continuation 返回 `{kind:'wait', next, state, wait}` 时，等待行、检查点封印与 `WAITING` 在同一事务落盘，之后才允许 Host 发布 prompt；`pendingWait(runId, waitId)` / `listPendingWaits(runId, limit, cursor?)` 返回当前授权下 pending 或已消费未并入的等待视图，`acknowledgeWaitPublication(runId, waitId, expectedRevision)` 按精确发布修订幂等确认，丢失确认时可重新发布同一 waitId；`ClientWorkflowStoreElement#listDue(limit, cursor?)` 的到期页只是观察而非回调或推进许可。`resolveWait(runId, event)` 先在事务外由登记 `WaitSource` 验证真实发送者，再在同一短事务内复核等待/Run/控制修订/有效期/当前权限，原子写入事件身份、输入摘要、已验证载荷与来源证明并置 consumed；重复精确摘要只做观察，冲突摘要、外来来源、错修订拒绝，过期返回 `WAIT_EXPIRED`，来源 UNKNOWN 不消费。消费原子推进 Run 和局部修订，事件引用新修订，保留原等待检查点封印，由显式 `resume` 以 `ctx.acceptedWait(registeredSource)` 重水化的同一类型化输入继续，下一次封印把事件标记为已并入；进程在发布前或消费后、handler 检查点前死亡，重启都找到同一 prompt 与同一输入且不重放。暂停/取消意图拒绝消费；`control`、超时与离线重连属 T04b–d，尚未开放。本节为实施候选，不代表 T03/T04 独立验收或版本发布。

`ClientWorkflowStoreElement#control(runId, expectedControlRevision, action)`（T04b 实施候选）当前接纳静默根的 pause/resume/cancel；控制修订独立 CAS，不修改既有执行检查点修订。暂停期间拒绝等待消费与执行；恢复控制不执行业务，待发布等待沿用 waitId，仅重新绑定控制修订，原发布修订及确认状态保持不变。静默且外部事实已结算时取消，关闭待消费等待；可信绝对期限到期时发布 TIMED_OUT，不伪造业务结果。活动取消先持久登记停止意图，保持活动阶段并通过现有 reason 返回 STOP_CANCEL_REQUESTED（显式期限到期为 STOP_TIMEOUT_REQUESTED）；同连接复用原生 AbortSignal，其他连接依靠持久准入/结算边界拒绝后续工作。真实根与子预约结算后才发布 CANCELLED/TIMED_OUT，拒绝迟到业务成功，未知外部事实保留原始围栏，仍可独立观察。活动暂停先登记 STOP_PAUSE_REQUESTED，阻止新持久准入，不中断已入场工作；实际根检查点封存后进入 PAUSED，已完成的有效业务终态可胜出，无安全封印和有效结果则为 UNKNOWN，不准盲目恢复。恢复沿用原账本及检查点。不承诺任意代码栈恢复或跨进程即时中断。 根取消或超时并真实结清所有预约后，尚未接受结果的子 Run 查询继承根终止阶段和不可交付状态；保留原始子行、修订与预约供审计，已接受子结果不变，不赋予独立子控制或伪造业务结果。 原 owner 不再运行且遗留取消/超时预约时，显式 resume 在同 Host、不同 owner、可信原所有者停止证明、当前授权及精确 revision 下复用原账本保守结算；不重执行业务，不退回历史累计消耗，不抹除未知外部事实与围栏。未取得证明或结算权限时拒绝推进。中断的暂停仍不承诺无安全封印恢复。

离线与重连（T04c）：本地确定性 continuation 可在远程服务不可用时独立执行。Host 通过既有待办页发现外部任务，按原始关联身份发布并确认；查询本身不授权调度。远程来源无法验证时保留 WAITING/UNKNOWN 与原等待身份，不消费未证实事件；重连后由登记来源对原始权威事实重新验证，或通过既有 observeOperation 只读原始操作，不盲目提交。验证成功后显式 resume，已接受事件不重放。SDK 不管理网络连通性、后台重试、多端同步。

### 从 Memory 组装当前 Context（0.11.6 T05 候选）

在实际持久 continuation 中显式选择业务必需的 MemoryRef 和可选候选，不需要 LLM 选择记忆或管理模型账本：

```ts
import { selectMemoryContext, assembleMemoryModelRequest, generateMemoryModel } from '@kaicreator/domain-harness';
// ctx 为实际 DurableExecutionContext；requiredRefs、optionalRefs 来自已授权领域 Memory。
const projection = selectMemoryContext(ctx.root, ctx.memory, 8, 8192, {
  required: requiredRefs, optional: optionalRefs,
});
if (projection.kind === 'accepted') {
  // 非模型业务可直接消费当前领域事实；需要模型时使用同一 ModelElement。
  const prepared = assembleMemoryModelRequest(ctx.root, ctx.memory, request, projection.value);
  if (prepared.kind === 'accepted') {
    const proposal = await generateMemoryModel(ctx.root, model, prepared.value);
    // 仍由领域验证 proposal，模型输出不等于授权或业务完成。
  }
}
```

必需引用不可被静默省略；可选项受限时 complete=false。compactMemoryContext 从当前引用重新读取并保留必需项；validateMemoryArtifact 使用现有实际外部验证，拒绝失效投影。请求句柄不透明且绑定当前根，仅用于受控调用；普通持久模型调用不接受未绑定请求。模型计费由宿主网关负责；仅复用已有 Workflow 上限。未封印阶段不自动重放。T05 已在 R182/R185 限定接受实际本地双协议传输与真实业务，并按 R186 集成。特定远端模型服务的实际验证按应用交付范围另行记录；不因本地协议通过宣称远端服务通过。


### 普通确定性持久 Workflow（R177 候选）

无登记子实例、等待、外部操作或模型预算的根 continuation，普通调用仍受同一个 Workflow 计数器和当前授权约束；只在业务边界集中保存累计消耗，不再每次写入独立调用行。检查点前未完成累计保存，不发布结果或可继续的检查点；不自动重放无封印的中断阶段。复杂持久路径仍沿用已有机制，不引入新的运行时或公共配置。此为候选内部优化，待累计独立验收。


### 宿主首次创建与正常重开（R178 候选）

- 生成期用 `DurableRebindManifest.definitionDigest(definition)` 计算现有定义摘要，生成的 Domain App 可以固化摘要；不需要引用 SDK 私有模块，不授予执行权限。
- 宿主通过 `ClientWorkflowStoreElement.open(options, 'create-new')` 创建存储后，用 `inspectIdentity()` 读取当前已授权存储身份，将其保存在宿主自己的可信状态中。正常重开使用 `open-known` 和既有 `confirmContinuity`，SDK 不替宿主自证连续性。关闭或权限撤销后身份读取拒绝。
- 完整公开 SDK 示例：[durable-context.mts](skills/domain-harness-spec/references/examples/durable-context.mts)，涵盖共享 Memory、报价检查点、正常重开、修订预算后的业务拒绝。示例是单买家、单宿主正常流程，不是通用安全策略或接管平台。

### 客户端存储额度与生命周期（T06 候选）

- 字段 `maxEntries` 限制未显式撤销/失效的记录数。移除后可在全局额度内写入新事实；旧引用和被撤销的相同事实仍不能恢复使用。单纯到期而未撤销的记录不自动释放字段槽位。
- `maxMemoryRecords`、`maxPayloadBytes`、`maxPhysicalBytes`、扫描限额仍约束所有保留记录和墓碑。remove 清除业务值并保留撤销证据，不承诺 SQLite 文件缩小、物理安全擦除或无限循环写入。
- `maxRuns` 是保留的运行记录总数（默认 1000），包括已确认交付的终态，不是并发数。达到额度返回 BOUND_EXCEEDED，不会自动清空、覆盖或新建库。宿主可使用现有授权 `configureLimits` 调整容量，并保存新的可信存储身份；独立业务分区和存储生命周期由宿主管理，不能把未决外部操作、旧库去重身份或失效事实自动迁移/重置。SDK 不提供自动归档、轮转或终态记录删除。
