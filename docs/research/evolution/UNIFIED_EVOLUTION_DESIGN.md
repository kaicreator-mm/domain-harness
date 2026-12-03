# Domain-wide Evolution — unified design candidate (#1841)
Status: RESEARCH_DESIGN_CANDIDATE / NOT_CONFIRMED. No 0.11.8/0.11.9 split, no SDK implementation admission.
Owner principle: 从真实业务结果出发，沿执行轨迹追踪决策、知识、规则、上下文、提示词、模型及 Workflow 的依赖关系；通过可验证证据定位问题，并对真正存在问题的领域资产提出有界改进。

## 1. Evidence and design implications

Use accepted 0.11.7 execution evidence and earlier T01–T04 as input, not repeat the historical matrix. PR #1842 is research App-side only.

| Research | actual evidence / conclusion | design consequence |
| --- | --- | --- |
| E01 | Catalog trusted-runner source and tool occurrence/Effect controls; Workshop actual CLI input and result capture, independent oracle. Ordinary tampering rejected. | Shape and digest alone are not evidence of authenticity; a trusted caller must resolve execution source/authority and compare actual facts. No universal signing service or new trace DB. |
| E02 | Catalog missing context ASK; wrong rule revision UNKNOWN; missing catalog row UNKNOWN; restored row returns correct result. | Separate required, selected, passed, used and authoritative data; a missing/mismatched input does not prove a defective Rule. Prompt/model quality cannot be inferred from fixture results. |
| E03 | Four actual runs: control, parent input corruption, child result corruption, current step output corruption. All three faults rejected with same terminal code, but explicit scoped data boundary values identify correct fault. | Track first divergence from independent expected values along dependency edges, not just detection site or ancestry. |
| E04 | Catalog integer arithmetic directly contradicts wrong total; actual Workshop SciPy MILP+TS oracle validates constraints empirically. LLM synthesis in conversation, not automated service. External formal-tools native-operation result requires separate exact receipt. | Select simplest sufficient check; formal proof of rendered claim is not proof of real business fact. |
| E05 | Four matched observations share one Knowledge.price fault. Exact-key research policy reuses verified pure plan without extra planning call; changed pin/principal misses; changed facts rejected by current Guard. | Distinguish cross-task pattern, qualified exact experience and candidate; no reuse of effects/permission. Historical deterministic result only; see live-provider supplement for actual durable Memory and scoped call savings. |
| E06 | Wrong price 800 vs independent fixture price 1200: 1/5 correct before, 5/5 after repair; four wrong outcomes passed same-source Guard before; wrong budget candidate did not repair price, invalid ISBN still rejected, actual inventory unchanged. | Independent reference matters when original Validator shares faulty asset; test before/after, preserved constraints and controls; distinguish isolated adoption experiment from actual Package release. |

Receipts: research code HEAD 96479889a4fcb99084d1f5349cea82b5aab80eb7/TREE 5b5035f8c9c65b49f7a9fac2bdee8437cb4fc86a; Catalog preflight HEAD 406436158436040a8dce6ecad471f153306b1442/TREE 85d97b19a11a69b211306138e0b2354fc909ce26. Files in this directory are actual scoped outputs, not independent acceptance. Faults intentionally introduced in synthetic data and App-side boundaries; no production failure, live-model quality, full cross-domain generalization or product readiness claimed. Exact subsequent CI and independent review remain separate.

## 2. Logical flow: two time scales and one evolution cycle

Online user task: existing Workflow/Knowledge/Rules/Memory/Guard, necessary LLM and Tool, bounded recovery, current authority/Readback. Collect lightweight evidence and finish current task; no default formal solver or expensive diagnosis in the synchronous request.

Offline/after-task or on-demand: outcome/feedback -> S0 trusted evidence preparation -> S1 LLM competing hypotheses -> S2 typed claim/check selection -> S3 actual deterministic/formal or matched experiment -> S4 LLM synthesis -> S5 candidate validation/necessary human decision -> S6 controlled adoption -> later outcomes. These are logical responsibilities, not seven services. Start with App/Host orchestration and existing tools; automate only demonstrably repeated valuable work. Human reviews unresolved facts and high-impact changes/adoption, not raw logs.

Trigger options: manual issue or user correction; meaningful failed/incorrect outcome; repeated same-cause problems; repeated LLM fallback or high cost; sampled successful outcomes for efficiency. A correct business rejection, unavailable external authority, changed facts, insufficient evidence, no measurable benefit or failed regression can terminate NO_CHANGE / NEEDS_EVIDENCE / UNKNOWN / REJECTED. Do not label every error as an asset defect or force a candidate.

## 3. Minimal evidence and root-cause reasoning

One logical evidence envelope, App-owned domain semantics:
- exact domain/package/asset pins and actual run/scope/occurrence/request/decision/tool identities; terminal Outcome plus independent authority/readback where applicable;
- required/selected/omitted/actual passed data, safe digest and source pointers; actual effective ModelProfile (model/protocol/settings/limits/route revision), Prompt/template and prepared request identity, selected tool/schema/result, budget and observed usage; unknown fields stay UNKNOWN;
- typed dependencies and data lineage from input/asset through decision/invocation/output to actual Outcome; scope ancestry is not value lineage. Record source resolution and expected/actual boundary evidence selectively on relevant paths, not full payloads or hidden reasoning;
- truth classes FACT/MODEL_CLAIM/HYPOTHESIS/FORMAL_RESULT/EMPIRICAL_RESULT/DOMAIN_VALIDATION/HUMAN_DECISION, limitations and source integrity/trust boundary. Hash is neither anonymization nor proof that facts are correct. Preserve source authority and content-access policies; on-demand protected access where necessary for semantic diagnosis.

S0 checks source identity, actual record resolution, immutable package and asset pins, invocation/occurrence and actual source/digest consistency, effect finality. Structural-only imports can inform hypotheses but not assert verified facts; missing required source makes scoped analysis incomplete. Real terminal failure is diagnosable, not automatically invalid evidence. Fixture trusted runner is a scoped source anchor, not a production cryptographic authentication scheme. Workshop captures one sequential invocation only; generic parallel lineage is not established.

S1: LLM emits finite competing hypotheses {affected asset, root cause, detection/propagation/origin, evidence refs, counterevidence, missing facts, proposed discriminating check, predicted result}. Prioritize likely causes and high business impact; do not treat confidence or fluent explanation as truth. Distinguish Definition/Selection/Propagation/Use/Capability/Validation/External issues. Multiple causes/UNKNOWN allowed.

## 4. Verification by asset / claim

| Asset | minimal check and causal experiment |
| --- | --- |
| Knowledge | resolve authority/source revision, required knowledge coverage, conflicts; compare matched task with one knowledge correction and independent fact/Oracle. |
| Rule/Policy | exact selected rule, applicability/priority and condition; static/SMT/Datalog checks only when formalized; matched normal/boundary inputs. Correct rejection is not a defect. |
| Context/Strategy | compare actual required/selected/omitted/passed content and budget; distinguish absent data from incorrect retrieval or transfer; isolate selection/format changes. |
| Prompt | hold task, factual context, tool schema and effective model constant, compare prompt variants on matched tasks; independent output quality check, repeat when stochastic. |
| Model/Profile | record effective config and actual request/result; compare matched tasks across model/settings while holding other factors; inability to distinguish from Prompt/Context means UNKNOWN. |
| Function/Tool | resolve actual call occurrence, normalized arguments, result, schema, authority; independently validate output and consumption. |
| Workflow | compare parent input, child received/computed/returned, current step, terminal guard/readback against independent expectations. Determine earliest explainable divergence; no blame solely on terminal detection site. |

S2/S3: Use simple deterministic code for direct predicates; choose qualified formal-tools typed operation only for claims such as satisfiability, rule consistency or bounded reachability where appropriate. Pin source, operation, actual runtime, input, budget, receipt and interpretation. A future DomainSimulator may use these tools for richer controlled simulation; no current dependency or production qualification presumed. Prompt/Context/Model semantics require matched experiments and authority, not formal proof of unstated assumptions. Keep validation outcomes independent of LLM. S4 references raw checks/receipts and counterexamples, does not overwrite verdicts.

## 5. Experience, repeated patterns and candidate lifecycle

Do not confuse TaskContext/Journal, exact pure experience and asset evolution:
- exact reuse only for a verified pure result, matching domain/package/asset/fact/permission/scope/validity and normalization; rerun current Guard, never reuse Effect, authority or expired facts. Reuse existing Memory where qualification supports it; offline Client must not require a Server for permitted exact reuse. A single LLM output without validation is merely a candidate. 
- aggregate issue evidence by actual cause/asset identity, pins, scope and comparable circumstances, not similar error text. Separate repeated same cause from unrelated symptoms and legitimate business decisions. Use representative repeated-task set and compare cost/quality; frequency and trigger thresholds are configurable policies, not hardcoded universal rules.
- candidate = {problem/evidence refs, affected exact asset pins, causal hypothesis, minimal proposed delta, applicability, expected outcome, risk, check/replay plan, actual validation, decision}. New candidate and active assets are separate. Keep no-change and rejected candidates, contradictions, UNKNOWN. No automatic promotion of one success.

E06 validation: existing behavior + independent domain reference; compare old/new on matched task and independent held-out business examples. Check unaffected correct paths, invariants/permissions, readback, side effects and risk. If original validator shares the defective asset, use independent authority/oracle. Measure actual outcome improvement first, then LLM/tool calls and cost. No counterfactual claim without matched evidence. Distinguish verified candidate vs adoption decision; explicit approved immutable package/asset revision chosen for future tasks, existing running pins unchanged; preserve previous revision for rollback. Isolated research changes are not production adoption.

## 6. Responsibilities and necessary architecture boundaries

SDK: existing execution, Workflow/Task/Element/Function/Model/Tool, budget/Guard, observation and Memory; no evidence of new core public API. Domain App/Package: authoritative domain model, asset and actual invocation capture, safe content pointers and lineage, independent business validators, eligibility and candidate scope. App/Host optional offline analysis controller: collect authorized evidence, LLM hypotheses/synthesis, claim routing, experiments and candidate decision packet. Host/authority: access, real effects and readback. formal-tools: separately pinned optional tool execution. Future DomainSimulator: domain simulation/replay if qualified; DomainForge: candidate materialization and BUILD/Lock if qualified. No forced topology, separate Backend, second Runtime/Kernel, second Trace/Prompt/Memory DB, general agent platform or new repository. Existing storage/Memory and small evidence artifacts sufficient to start. Add SDK capability only after reproducible cross-Consumer missing seam.

## 7. Decision and qualification

Design is a candidate, not accepted L1/L2. Required before confirmation: successor E01 delta review; real external formal-tools operation receipt or explicit qualification gap; review the scoped live-provider Prompt/Context and durable Memory/call-savings witnesses below; retain uncontrolled Model capability as UNKNOWN; scoped research outcomes and limitations reviewed once. A later implementation must prove business-relevant causal diagnosis, improvement and safe no-change/unknown behavior, not just schema/CI success. Do not declare full generic product qualification from the controlled Catalog/Workshop examples. No version scope split or version implementation until Owner confirms unified design. After confirmation choose capability/implementation boundaries based on actual dependencies and business value, not historical version names.

### E04 supplementary actual external formal witness
Pinned formal-tools native typed z3/solve executed on Z3 4.8.12: inconsistent 2400 total UNSAT, corrected 3600 SAT, both EXIT_ZERO. See [inputs, receipts and scope](formal-native-926033e/README.md). This resolves the bounded native-operation research witness, not independent claim qualification, portable-bundle qualification, or automatic LLM diagnosis. Historical earlier NOT_RUN statements refer to their original execution heads.


### E02/E04/E05 supplementary live-provider and persistent Memory witnesses

See [actual inputs, receipts, script pins and qualifications](live-provider-e7d636b/README.md). Against the existing SDK, six actual DeepSeek Flash calls established matched injected Prompt/Context interventions: wrong Prompt rejected in both 3/2-unit cases, corrected Prompt yielded independently checked totals 3600/2400, omitted confirmed quantity yielded safe ASK, restoring it yielded 3600. These are scoped observations with one sample per condition, not proof of model capability or statistical robustness. Preserve actual required/selected/omitted context, effective declared profile, request/response provenance and observed usage; provider-internal version/sampling remain UNKNOWN.

Two additional actual model calls generated competing hypotheses and synthesized the recorded deterministic checks, keeping Model capability UNKNOWN and adoption REVIEW_REQUIRED. Hypothesis suggestions are unverified until the discriminating check executes; do not mistake fluent explanations or schema validation for a proof. Prior native Z3 SAT/UNSAT witness remains separate. Do not require formal-tools on online calls or force a solver on an ordinary Prompt/Context check.

Existing public ClientWorkflowStoreElement and WorkflowMemoryElement persisted an authority-qualified pure result in SQLite and recovered it after close/open-known. The exact matching task avoided one actual model call (matched uncached 152 observed tokens), while fresh deterministic business planning and Guard still ran. Changed package pin, input, identity, permission, current price and expiration were excluded; inferred candidate was not admitted, no inventory effects. Scope is a controlled same-process reopen, not universal cross-restart/production qualification. No SDK seam, new cache Element, or additional database justified by this witness. App remains responsible for canonical exact key, current facts, access scope, validation and allowed use.

Design consequence: separate verified pure semantic experience from business authority and from evolution candidates. Keep model generation, validation and adoption decisions separate; evidence/semantic limitations prevent automatic promotion. First delivery should implement only observed valuable paths and explicitly retain UNKNOWN when model capability, evidence provenance or adoption is unqualified. Independent review and Owner confirmation remain required, and no version boundaries have been frozen.
