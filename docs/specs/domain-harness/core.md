# DomainHarness · 核心规范

> [唯一规范](./README.md) 的根原则。新架构 **CONFIRMED**，v0.11.1 原生 SDK 源码 **SOURCE_ACCEPTED/MERGED（R160 / PR #1694）**；后续内部阶段仍须逐项实现/验收。DIS 跨语言语义不因 TS Profile 改动。

## CORE-01A · 最高产品原则：嵌入式 Domain App 基础 SDK（Owner 2026-12-01）

**DomainHarness 的最高产品与架构原则：为嵌入宿主 App 的 Domain App 提供简单、可复用、可靠的基础 SDK，使人和 Agent 构建、执行、维护实际领域应用更容易。** 本原则是 CORE-01 的强化，而非另一个产品；优先于各版本路线图、历史能力清单、L1/L2、Task DAG 与验收机制的技术选型。若下位合同偏离，先修订受影响合同和独立验证，不以较复杂的旧合同要求继续增加机制。不能借此取消真正必要的业务正确性、授权或安全不变量，也不能把作者判断当成独立验收。

- SDK 拥有：领域通用 Element/Function、Knowledge、Workflow/Task、Context/Memory、语义交互、按需 LLM/Tool、专业计算组合与结果验证；提供真正可直接用的常用 Standard 实现。优先原生 TypeScript 和现成成熟库，只有可观察的跨域复用价值才新增抽象。
- **核心与扩展边界（Owner 2026-12-02）**：SDK 提供通用领域工程能力，具体领域算法、外部服务和专业运行环境由 Domain App 按需引入。跨领域常用的真实能力、通用调用契约和必要通用依赖留在核心；耦合具体专业算法库、专业运行时或特定服务的可复用实现移入按需安装的独立扩展包，应用专有算法和规则归 Domain App。扩展使用原生 npm/ESM 静态依赖，仅经核心公开契约消费；核心不得反向依赖、隐式加载或启动扩展。无实际复用需求不建空包、注册平台或额外抽象；不因第三方依赖身份本身拆包。默认核心安装、导入及确定性业务不要求专业运行环境或商业服务凭据。
- **Ext 可复用组件库（Owner 2026-12-04）**：SDK 做减法，Ext 做加法，Business 做组合，Evolution 做持续优化。Ext 不仅隔离专业依赖，也收纳实际跨域可复用的轻量原生 Element/Function/Workflow。优先沉淀已有高价值实现，持续丰富组件与能力索引；Business 按需静态选用，SDK 不反向依赖，Ext 间必要依赖明确且无环。为 DomainForge 后续构建期裁剪/组合提供清晰能力及依赖边界，不新增运行期 Loader、注册器、强制基类或默认安装负担。[Owner 决定 #1563/7413219245](https://github.com/kaicreator-mm/domain-harness/issues/1563#issuecomment-7413219245)。
- 宿主 App/后端/实际业务 provider 拥有：应用入口与生命周期、用户身份与授权决策、业务数据和外部事务、网络和调度、模型服务与计费、部署和运维。SDK 可提供明确可选的适配能力，不重复建设其基础设施，不强制宿主采用 SDK 专属控制平面。KDP 仅保留已有最小生命周期职责，不接管宿主。
- 默认路径：静态 import 后直接组合 Class/Function；无需持久化、模型、额外注册中心、配置文件或独立服务即可运行适用的确定性 Workflow。持久化按需启用；保存有业务意义的类型化状态/检查点与 Memory，不默认持久化所有内部调用、观察、证明或费用。
- 执行限制是可配置的次数/深度/时间/容量等必要控制，不是计费系统。普通 LLM 输出和 Tool 建议不等于外部业务副作用；真正不可逆的业务动作由宿主/provider 权威处理，SDK 可选适配其结果、幂等及恢复，不创建第二权威。不能证明当前结果、权限或外部效果时拒绝或返回 UNKNOWN，不伪造成功。
- **版本与任务准入**：按 [QA-10](./engineering-quality.md) 做必要性判断：常用核心、按需支持、宿主职责/延期。先考虑删除或复用，再考虑新增。默认主路径与真实领域验收优先，不以接口数量、机制覆盖、极端场景穷举或内部账本完整性代替产品价值。此原则适用于所有后续版本和 Agent，无需每个版本重新决定产品定位。

## CORE-01B · 统一确定性执行、平台分层与领域合同（Owner 2026-12-04）

Owner 本轮确认项目级架构归属，正式固化设计，不代表源码资格或 DIS FULL_CONFORMANCE。与 CORE-01A、CORE-02–14 共同适用；详细架构见 [architecture.md](./architecture.md)。以下原则跨版本有效，覆盖旧 Client/Server 分期或将进化/模型作为独立 SDK 执行系统的表述。

- **Kernel / SDK / Business**：Kernel 提供 OS、语言 Runtime、宿主及启动方式的最小基础适配，复用原生能力；SDK 在相应 Kernel/原生环境上构建跨领域通用能力；Business 定义领域任务、根 Workflow、资产、领域协议及部署策略。不同运行环境可有不同 Kernel/SDK 实现，共用 DIS 语义与必要能力合同；不要求不同 OS 各建完整 Kernel，不要求逐调用经过 KDP，不预设物理拆包。每个直接执行闭包仍遵守 CORE-11。
- **统一执行**：模型、算法、逻辑工具、生成、训练及进化均通过原生 Element/Function/Workflow 组织，不因智能性建立额外 Runtime。执行控制、预算、权限、结果验证及处置规则确定；局部结果可以不确定、失败或 UNKNOWN。确定性约束不等于结果确定性、模型正确性或远端效果已确认。
- **能力与实现分离**：Element 依职责内聚、可继承/组合；Function 是原生操作；能力合同独立于具体实现、运行协议与设备位置。满足同合同及已验证适用范围的模型/工具/子 Workflow 可替换，保留具体业务语义。纯函数、无状态能力不强制空生命周期、基类或包装。Standard 优先、实际复用、专业依赖按 CORE-01A 外置。
- **通信职责**：SDK 提供真实通用通信/调用封装（本地、进程、远程等按实际需求），平台原语由 Kernel/宿主/语言提供；Business 自己定义领域协议、数据格式、任务选择、部署位置、跨设备协作和业务验证。SDK 不承担全局网络控制、业务消息语义、业务授权或远程 exactly-once 保证。
- **Workflow 优先于部署**：领域根 Workflow 是 Business 的任务组织/合同根，子 Workflow 可同进程或跨设备，各执行闭包使用自身 Kernel/SDK；根只组织业务目标、依赖、约束及结果，不直接管理远端每个内部节点。不强制 Client/Server、永不终止的根实例或跨设备共享 KDP。每个实际 run 的 root 与领域合同根可不同。
- **独立 Evolution**：进化是 Business 的独立 Workflow，可同机同进程或分离部署，独立生命周期、预算、状态和授权边界；正常任务只做必要局部适应、消费和证据反馈。进化生成的 Task Workflow 或其 Knowledge/Rule/Element/Function/Model 等依赖资产，必须满足 Domain Root Workflow 的现行领域合同，独立验证并经 App/Host 授权后供未来任务使用。合同内改进更新资产/Package 版本；合同不相容则拒绝或进入显式 Domain App 根合同版本变更。运行中不得擅自改代码/权重/权限。模型微调管理属于 Evolution，通过普通能力执行，SDK 不内置训练平台。
- **产品边界**：Backend、DomainForge、DomainSimulator 是独立产品，可使用 SDK；不作为核心强制依赖。0.11.9 是当前 Node/TS SDK 最终重构阶段，不代表所有平台、语言、训练或进化产品已实现。真正基础架构缺陷按 #1564/#1624 归属，不能借新版恢复旧动态 Loader、Boot Pin、运行期安装校验或新增第二权威。资产版本/引用采用现有静态依赖与业务合同，不恢复旧 DH 专用 Lock。

## 核心架构不变量

| ID | 原则 |
|---|---|
| CORE-01 | DomainHarness 是嵌入 Domain App 的 **SDK**，不是自建组件执行平台、第二 Runtime、必须安装的 Forge 或动态插件商店；核心 SDK 对外一个 `@kaicreator/domain-harness` 根入口；具有实际复用价值的可选 Ext（含轻量及专业组件）为同一 monorepo 内独立包，不增加核心入口。 |
| CORE-02 | **Package = 插件机制**：组织 ESM 模块集合、依赖与公开导出；插件在生成/安装/编译期静态确定，不要求运行期热插拔。 |
| CORE-03 | **Element = 复用机制**：在 TS Profile 中固定为一个内聚 Class，可继承与组合。普通 helpers 不必成为 Element。 |
| CORE-04 | **Function = 原生函数/方法**：Package 导出函数、Element 实例/静态方法都合法，无需强制归属 Element、动态 FunctionRef 与 Adapter。 |
| CORE-05 | SDK 内置 **Standard Elements** 是语言/运行时基础能力之上的常用**应用级复用能力**。**Business** 用普通代码优先复用适用的 Standard，不满足时创建自己的 Element；二者不是两套根类型。 |
| CORE-06 | KDP、SDK 和 Domain App 同用 Package/Element/Function 模型，区别是业务职责。KDP 是唯一生命周期根，Core.Order=0；K/S/B 不再是三套运行时 ABI。 |
| CORE-07 | DomainHarness 与 App 以**静态、可信、拥有者可控**为前提。正确性、安装及依赖在生成/交付阶段完成；Runtime 不做专用 Lock/Pin/InstalledRecord、权限或静态源码校验。 |
| CORE-08 | **Metadata 是代码的一部分，框架和普通代码读取它并执行**（如 Order）；**Skill + TSDoc/JSDoc 供 Agent** 理解、生成和审查。Agent 也可分析代码元数据。 |
| CORE-09 | Core 按唯一 Order 顺序进入；没有 Init/Exit 就跳过，不创建空 Element；实际进入后反序释放。Order 结构合法性在生成期保证。 |
| CORE-10 | 业务自行处理预期业务错误；非业务的代码/结构缺陷在生成期尽可能消除；未捕获异常时 KDP 最终兜底：脱敏日志、实际 Exit Hook、失败退出。 |
| CORE-11 | 一个 Package/Domain App 的直接执行闭包只有同一种语言与 Runtime。不同语言使用 DIS 语义与各自语言 Profile，不建立多语言混合执行 VM。 |
| CORE-12 | GitHub Exact SHA 与实际测试/审核才是交付证据。规范、源码、CI/Review 资格分开；不虚报 PASS，不因旧 SHA 通过就断言新代码已实现。 |
| CORE-13 | **标准实现优先（Standard Implementation First）**：对有明确、可观察的跨用途复用价值的非领域专有重复性应用能力，SDK 应提供真正可直接使用的 Standard 实现，而非仅接口、抽象类、示例或要求每个 Business 重写。让生成者聚焦领域知识、规则、专业计算及业务组合；不重复包装已足够便利的原生语言/运行时能力，不将领域政策硬编码为标准。具体职责见 [EL-04/EL-08](./element-package.md) 与 [QA-09](./engineering-quality.md)。 |
| CORE-14 | **Agent First, Human Compatible**：SDK 的核心设计目标之一是优先降低 LLM/Agent 理解、生成、组合、验证、修改及维护 Domain App 的成本，同时兼顾人类手工编程。采用清晰一致的原生语言 API、明确的类型/语义/边界、可直接复用的实现、可发现的规范与 Skill 导航及真实用例；不为 Agent 另建必需 DSL、执行 Runtime、专用生成器或第二套 API，不把生成者的正确性义务转移给 SDK Runtime。 |

## 基本对象

- **Package**：插件，是一个或多个 ESM 模块和资源。使用原生 npm 依赖、`import/export`；不要求 Package Class、独立 Manifest 生成器或 SDK Package Loader。
- **Element**：复用单元，普通 TypeScript Class；可有零或多个公开方法、私有代码和资源。组合其它 Element 的 Class 自己也属于 Element，Package 本身不是 Class。
- **Function**：模块公开函数或 Class 方法；直接原生调用，Package 级函数不强制包装成 Element。
- **Standard/Business**：可复用应用能力与具体业务实现/组合。KDP 与 SDK 自身亦可有 Business 代码；调用 Standard 无需经 KDP 中央转发。
- **Workflow**：SDK Standard Element，抽象 Class 定义接口、XState Class 提供实现，业务可直接复用，KDP 不独占。
- **Metadata**：`packageMeta`、Class `static metadata` 等实际可读取的 TS 代码；不维护一套 Agent-only Runtime Schema。

## 三个责任阶段

1. **生成、修改、生成期验证**：人/Agent/工具编写 TS Class/函数与元数据，对依赖、类型、Order、代码行为、测试负责。可以用独立 Validator，不强制生成器或 Forge。
2. **静态组合、编译、安装、交付**：App 明确导入 Package；使用 TS/Node/npm 的标准依赖、`package-lock.json`、`npm ci` 和可信发行流程。没有 DH 专用 App Lock/Boot Pin。
3. **运行**：框架读取执行元数据，按 Order 启动并在退出时清理，业务调用 Elements/Workflow；框架只处理最后未捕获故障。运行期不重扫源码、不动态选择 Function、不审查权限/安装证据。

原 `FunctionRef → ImplementationBinding → Target`、自有 PackageSystem 分派、Boot Pin、App Lock/InstalledRecord 属于 **HISTORICAL 旧执行系统**。历史实现和审计可继续追溯，不再作为新版 Runtime 的要求。术语使用准确的“生成”“生成期验证”“静态组合”“编译打包”“运行”，不以含糊 BUILD 一词替代全部阶段。

## DIS 语义与 TS Profile 的适用边界（R139 P1-5）

DIS v0.2.0 当前引用的是**候选研究文本**；下表是 DomainHarness 0.11.x 的限定采用和差异声明，**并不构成 DIS FULL_CONFORMANCE**。不能将 TypeScript 实现反向宣布为 DIS 语言中立定义的唯一形态。

| 对象/责任 | 沿用的 DIS 领域语义 | 本版 TypeScript 限定实施及验证 |
|---|---|---|
| Package / Element | 职责内聚、领域能力和资源复用；DIS-LANG-01..03 的单语言/Runtime 执行闭包 | Package=静态 ESM 插件模块集合，Element=Class，Standard/Business=用途类别；直接依赖与行为由生成期验证 |
| Function | 正式领域 Function 的输入/输出、结果、兼容性及可验证义务，见 DIS v0.2.0 候选 §§3–5 | 普通 TS `export function` **不自动满足全部 DIS 领域 Function 合同**。确实要发布领域 Function 时，作者应明确业务输入/输出/结果、版本兼容与测试；无需将所有函数包装 Class/FunctionRef |
| 启动 | 有单根入口与可选业务 Init/Exit 的语义 | **只按 KDP Order=0 开始执行一轮 Core Init 链**；不机械照搬 DIS 候选 §6 中 Package 链之后的第二轮 Business App Init |
| 可信组成 | 依赖和交付可审计 | 以静态可信 npm/ESM、生成期检查和交付证据实现；取消 DH 特有运行时 Lock/Pin/Target 证明 |
| 多语言 | 可针对不同语言 Profile 表达同一领域含义 | 一个 Package/Domain App 直接执行闭包使用同一种语言和 Runtime；异语言通过 FFI/进程边界明确隔离 |

Owner [#1685](https://github.com/kaicreator-mm/domain-harness/issues/1685) 为本版适用裁决来源；DIS 仍有独立候选/裁定程序。不要以本映射跳过 DIS 原始领域合同验证，也不因“DIS 兼容”恢复两轮 Init 或动态函数装载平台。
