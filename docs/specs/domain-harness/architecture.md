# DomainHarness · Language-Native SDK 架构

> [权威目录](./README.md) · 新设计 **CONFIRMED**；旧 microkernel/PackageSystem/Boot/Workflow 所有权 **SOURCE_REPLACED / MERGED**（PR #1694，R160 限定验收）；完整旧功能场景回归由 #1696 跟踪。

**架构取舍首先遵循 [CORE-01A](./core.md)：SDK 是嵌入式领域应用基础库，不是宿主控制平面。** 默认原生组合；持久化、模型与宿主集成按实际需要启用，不强制第二执行器、认证、计费或调度平台。

## ARCH-01 · 总体架构（CORE-01A / CORE-01B）

```text
Business: Domain App（领域根合同、Task/Child Workflow、资产、业务协议）
          Evolution（独立 Workflow、候选生产、训练、验证、交付）
                           │ 原生 Element / Function / Workflow
SDK:      跨领域 Standard 能力、受控执行、通用调用/通信、Evidence/Memory
                           │ 所需平台基础能力
Kernel:   适配 OS / Language Runtime / Host / 启动与最小生命周期（KDP）
                           │
Device / OS / Language / Host
```

层次描述职责及依赖，不是强制三包、三根类、三 ABI 或逐层转发。现行 Node/TypeScript SDK 单一公开产品包含 KDP 与 Standard Library；其他环境可有不同实现，不反向绑定具体业务。Kernel/SDK 本身也可含实现这些职责的 Business 代码（CORE-05/06），不改变 Domain App 领域任务的所有权。纯函数直接使用原生能力。Kernel 复用平台已有基础原语，不另造 OS/语言 Runtime；Windows/Linux Node 共用实现，差异才适配。KDP 唯一生命周期根不是业务 Workflow 根。

### Ext · 可选可复用组件库

Ext 与 SDK/Business 共用原生 Package、Element、Function、Workflow 及执行证据合同，不是强制中间运行层。核心 SDK 稳定精简，Ext 持续丰富通用数据、知识、规则、模型、算法、交互、流程等实际复用能力，Business 负责领域语义及组合。保持同一 monorepo 内独立可选包：Business → SDK/Ext；Ext → SDK 公开入口及必要 Ext（显式无环）；SDK 不依赖 Ext。每包可独立构建/测试/安装，附根接口、用途限制、依赖环境资源、真实示例、Skill/能力索引；供生成期选择和未来构建期裁剪组合。当前不强制物理拆尽 SDK 或建设动态加载器/全平台裁剪器。[Owner 决定 #1563/7413219245](https://github.com/kaicreator-mm/domain-harness/issues/1563#issuecomment-7413219245)。

## ARCH-02 · Package 插件

Package = ESM 模块集合，由原生 `import/export`、npm `dependencies/exports` 实现静态插件组织。App 显式 import 选定插件/Core 集合，不在运行时发现下载插件，也不构建另一套 Package Loader/Dependency Resolver。

## ARCH-03 · Element 与 Function

Element = 内聚 Class，可组合、继承；组合其它 Element 的 Class 自身也是 Element；Package 不是 Class。Function = 模块函数/实例方法/静态方法，原生直接调用，不强制包装成可反射分派的运行时对象。

## ARCH-04 · Standard 与 Business

Standard 是 SDK 内置的、在语言/运行时之上的应用级通用能力。Business 是 Kernel/SDK/Domain App 的具体需求代码，优先复用 Standard，不够再自定义 Element。二者不是专用根类或固定的 K/S/B 三层；不强制 Node API 全面 Element 化。

## ARCH-05 · KDP 最小职责

KDP 是特殊 Core 根、Order=0；框架读取已显式静态组合的 Core 元数据，按 Order 启动，跟踪真实生命周期进入，逆序执行可选 Exit，最终处理未捕获异常。KDP 不拥有所有 Standard Elements、尤其不垄断 Workflow/XState 引擎；不为普通业务方法做中央派发；不承担代码正确性和安装安全证明。

## ARCH-06 · 启动入口不再做 Pin 动态选型

静态 App 入口直接 import SDK/KDP/业务模块，并按确定的 Core 集合启动；不保留依赖 `boot(pin, context)`、`kdp-host-init/1`、动态 Target 验证的第二自举系统。这些旧 ABI 通过 v0.11.1 重构替换，不建立新 runtime Lock/Pin/InstalledRecord。

## ARCH-07 · Workflow 解耦

Workflow 的接口由抽象 Class 定义，SDK Standard `XStateWorkflowElement` 提供真实 actor 封装；原生 `StandardWorkflowSession` 与受控节点、类型化区域组合提供同一根预算下的固定和动态业务路径。业务 Workflow 定义可被 Kernel、SDK 和 Domain App 复用。可选 ModelElement 只为领域提出有限候选，非另一引擎。详见 [LIFE-20..22](./lifecycle-workflow.md)。KDP 可以使用它，但不提供独占的 XState 控制引擎，不重建第二个 Workflow VM。

## ARCH-08 · 生命周期与兜底

没有 Init/Exit 则跳过；唯一 KDP 按 Order 协调真实生命周期，逆序退出；业务自己处理业务错误，框架未捕获异常只做日志、Exit 和失败退出。框架读取 Code Metadata，不读取 Skill/TSDoc 作为执行规则。

## ARCH-09 · 禁止的重复系统

禁止专用 `FunctionRef → Binding → Target` 动态执行层、旧 App Lock/Boot Pin/InstalledRecord 及运行时校验、Extension 权限 DAG/PackageSystem 插件 Loader、KDP 独占 Workflow 引擎、所有 Package 强制空 Init、全部 helper Element 化、Package 函数强制归属 Class、独立 Agent-only 执行元数据或 docs-only 假冒代码 PASS。

组合能力按 EL-09..15 判断，仍是原生 Class/Function；Skill 与静态目录不参与运行时，能力抽取不增加第二执行、权限或状态系统。

## ARCH-10 · Capability 与 Invocation/Communication 分离

能力合同表达任务语义、输入输出及验证义务；具体模型、工具、算法、子 Workflow 的实现由适用 Element/Function 封装，调用方式用 Native、Process/CLI、HTTP 或按需运行库适配。可继承确实共享实现，可组合其他 Element，可用原生接口表达替换，不预设每种角色的类或统一无类型 execute。不同调用方式的超时、取消、结算、外部效果和资源语义不可伪造为等价；统一受控 Workflow 只处理明确合同、实际结果和边界，不懂领域协议。SDK 通用请求/响应、Workflow 调用关联合同和 HTTP 适配；可选 Ext 提供 IPC 等具体传输，SDK 不依赖 Ext。通用合同不定义领域消息格式/领域协议版本、远端业务授权、任务分配、设备发现或全局调度。宿主保有实际连接/资源/事务权威。

## ARCH-11 · 领域根合同与跨设备协作

Domain Root Workflow 是 Business 的逻辑组织和合同根，可由 Workflow 定义、任务类型、知识/规则、能力依赖、业务验证、权限、资产选择等已有领域合同共同表达。它不是 KDP、不是 SDK 全局单例，也不要求永久运行实例。一个实际 Task run 可以有自己的 execution root；业务根组织子 Workflow，业务决定是否同进程、同机进程或跨设备执行。远端子 Workflow 在自己的直接语言/Runtime 执行闭包及边界中运行，通过 Business 定义的协议和 SDK 通用通信交换必要输入、结果、状态和证据；父子逻辑/数据来源关联不意味着共享内存、同一个 KDP 或透明分布式取消。根管理任务目标、依赖、授权和结果，远端负责内部执行与实际结算；未知远端效果保持 UNKNOWN。Client/Server 是可选物理部署模式。单机、纯离线、服务器-only、多设备均适用。

## ARCH-12 · Evolution Workflow 与领域资产

Evolution 是独立 Business Workflow，不是 SDK 的特殊运行机制；可以和 Domain App 同程序或跨设备，仍保持独立任务状态、目标、预算及权限。当前任务只做有界局部适应和证据采集。Evolution 由普通能力完成经验归纳、归因、成果固化、已有资产改进、模型微调管理和验证。直接产物可为 Task Workflow 或其依赖资产；最终归于 Domain Root Workflow 的能力依赖，并满足当前根合同。经独立验证与 App/Host 授权后，在可信生成/构建/安装或业务数据版本选择阶段供未来任务采用，保留此前版本；不能兼容则拒绝或启动显式根合同/Domain App 版本变更，不能热改执行中的代码或权重。这里的资产引用/版本选择是业务语义，不恢复旧 runtime App Lock/Boot Pin。Backend、DomainForge、DomainSimulator 是独立产品，可复用 SDK，SDK 不反向依赖。完整进化业务的规范见 [Evolution 专项（独立业务设计）](https://github.com/kaicreator-mm/domain-harness/blob/f5de35971fcb056a765635ce31ebc335eedcba7d/docs/architecture/DomainHarness_EVOLUTION_ARCHITECTURE.md)；0.11.9 具体建设由版本合同约束，不把长期架构当成本版本所有实现要求。
