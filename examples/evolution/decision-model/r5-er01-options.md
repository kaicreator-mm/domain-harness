# ER01 DM3 purpose-specific service / evaluation option matrix — first public metadata wave
STATUS=IN_PROGRESS_PUBLIC_METADATA_ONLY_NO_PROVIDER_AUTHORITY
DATE=2026-12-06
Reuse E01–E07 only in its exact evidence scope; no qualified provider inferred. Distinct purposes: teacher, diagnosis, gray, fallback. Native/verifiable outputs first. Service families listed as research options, not approved calls.

| Source | Publicly documented capabilities and constraints | Candidate use |
|---|---|---|
| OpenAI API | structured response and function schemas; official pricing/data controls; model ID/snapshot, account retention and training-use rights to confirm per use | diagnosis, gray, fallback, teacher only if training-use rights explicitly verified |
| Anthropic Claude API | JSON schema structured outputs, qualified ZDR eligibility depends on features/account; official pricing and retention | diagnosis/gray and complex fallback; teacher candidate pending output usage terms |
| DeepSeek API | current official aliases/pricing, JSON output/tool/response API; aliases may change underlying model; open-platform terms explicitly address derivative training/distillation subject to terms | cost-sensitive teacher candidate, gray or fallback only after exact policy/account approval and actual evaluation |
| Native verification / local prior evidence | deterministic checks, tools, actual trace, independent reference; no external transfer | baseline across all purposes; stronger model only for residual gap |

Official sources checked https://developers.openai.com/api/docs/guides/structured-outputs ; https://platform.openai.com/pricing/ ; https://developers.openai.com/api/docs/guides/your-data ; https://platform.claude.com/docs/en/build-with-claude/structured-outputs ; https://platform.claude.com/docs/en/about-claude/pricing ; https://platform.claude.com/docs/en/manage-claude/api-and-data-retention ; https://api-docs.deepseek.com/quick_start/pricing/ ; https://api-docs.deepseek.com/api/create-response/ ; https://cdn.deepseek.com/policies/en-US/deepseek-open-platform-terms-of-service.html ; https://cdn.deepseek.com/policies/zh-CN/deepseek-open-platform-privacy-policy.html .
Before any invocation, pin actual model/version, endpoint, permitted data projection, authorization, output-use rights, region/retention, price per input/cache/output/tool and budget, including retry count; unknown blocks. Cost formula input tokens*input price + output tokens*output price + tool charges + verification/retry costs; log actual usage. Alias not proof of immutable version. No provider calls or data uploads; no account authority inferred. 
Teacher: compare independently verified generated candidate value/coverage/cost and later matched student outcome per M22. Diagnosis: trace-based attribution to knowledge/rules/context/prompt/tool/model/parent-child workflow; measure correct causal locus, executable bounded fix, verification cost. Gray: actual independently checked semantic/factual outcomes, native baseline and uncertainty. Fallback: only unresolved required scope; compare ASK/native and qualified DM1/DM2 alternatives, true residual resolution, safe fail and latency/cost. Record optional no-use distinctly. ER01 in progress: provider snapshot/account policy, rate/price capture, historical exact E evidence applicability still to resolve. No new external authority.
## Public version and price capture (2026-12-06)
DeepSeek official https://api-docs.deepseek.com/quick_start/pricing/ identifies deepseek-flash mapped to DeepSeek-V4.1-Flash-1017 and deepseek-v4-pro mapped to DeepSeek-V4-Pro-0813. JSON/tool/Responses supported; listed USD per MTok peak cache-miss input/output 0.30/1.20 and 1.32/3.96 respectively, off-peak 0.15/0.60 and 0.66/1.98; cache-hit input peak 0.006/0.044, off-peak 0.003/0.022. Mutable alias and public mapping do not prove actual exact invocation. Anthropic official https://platform.claude.com/docs/en/about-claude/pricing lists Sonnet 5.5 input/output 2/10 and Opus 5.5 4/20 USD/MTok; callable IDs and account permissions unresolved. OpenAI pricing URL redirected to business overview, no verified API rate from this retrieval; do not invent rate. Actual purpose contracts must pin callable model/snapshot, approval/output-use rights, retention, projection and hard cost budget before calling. ER01 remains in progress; exact E01–E07 historical applicability and account-level rights still unresolved. No calls, transfers, authorization or provider qualification.

## M157 historical reuse reconciliation (2026-12-07)
Actual exact PR #1842 HEAD e3cd03ff72cf79fa09643072bfb9801d7c92390b, eight files verified against two historical SHA256 manifests. [Reconciliation receipt](r53-modern-dm2/m157-history.json).

| Purpose | Reusable scoped evidence | Still missing |
|---|---|---|
| Diagnosis | E02 six actual matched calls, 3 PASS/2 REJECT/1 SAFE_ASK; E04 two hypothesis/synthesis calls around deterministic checks; separate local Z3 SAT/UNSAT | Current exact model/service permission, independent reference, causal alternatives, actual integrated verification where needed |
| Gray | E02 independently unchecked author fixture and safe ASK, exact historical Memory E05 hit avoids one model invocation | Current purpose-specific matched real residual and independent correctness/cost |
| Teacher | No independently sealed teacher output/student benefit in these receipts | Output-use permission, train-only seal, actual matched student benefit |
| Fallback | Historical safe ASK and deterministic guard are applicable design evidence | Actual necessary unresolved scope, authorized exact service and measured resolution/safe failure |

No current price or permission claim from historical evidence. Mutable alias deepseek-flash does not identify exact provider implementation. No new calls or transfers; ER01 remains IN_PROGRESS; ER02 not dispatched. DM2 priority unchanged.

## R5.3 ER01 public option refresh — 2026-12-08
STATUS=ACTUAL_PUBLIC_METADATA_AND_COST_ARITHMETIC_PASS_ACCOUNT_AUTHORITY_UNKNOWN
SOURCE_HEAD=5c755c7f2eece0302ae429762edb90837c3a95c0; source DAG blob a3cf0b2400339a431298c43aa4f932a7ca1b6872. No new provider calls or private data transfer.

Public listed USD/MTok, uncached input/output, standard short-context or conservative peak pricing. This is an illustrative same-token workload (100 requests × 4,000 input + 1,000 output tokens including reasoning), not a measured invoice, comparable quality panel, or approved dispatch budget. Excludes retries, tool costs, verification, cache storage/write and regional uplifts. Seven arithmetic cases checked against explicit expected values in ECMAScript, 7/7 passed.

| Public API name | Input | Output | Illustrative USD | Intended research lane (not qualified) |
|---|---:|---:|---:|---|
| deepseek-flash | 0.3 | 1.2 | 0.240 | gray/diagnosis; teacher conditional |
| deepseek-v4-pro | 1.32 | 3.96 | 0.924 | teacher/diagnosis; conditional fallback |
| gpt-6.2-sol | 2 | 10 | 1.800 | diagnosis/gray |
| gpt-6.2-astra | 8 | 40 | 7.200 | difficult diagnosis/fallback |
| claude-sonnet-5-5 | 2 | 10 | 1.800 | diagnosis/gray |
| claude-opus-5-5 | 4 | 20 | 3.600 | difficult diagnosis/fallback |
| gemini-3.1-pro-preview | 2 | 12 | 2.000 | diagnosis/gray; preview caveat |

Sources: https://developers.openai.com/api/docs/pricing (standard short context), https://developers.openai.com/api/docs/guides/your-data (default API training opt-out; retention varies by endpoint/account), https://platform.claude.com/docs/en/models/overview (API identifiers and rates), https://api-docs.deepseek.com/quick_start/pricing/ (peak, flash maps to V4.1-Flash-1017, pro maps to V4-Pro-0813; aliases mutable), https://ai.google.dev/gemini-api/docs/pricing (3.1 Pro preview, paid standard <=200k context; paid data not used for product improvement per public table). Public identifiers are not proof of an immutable served model or user account access. Data-use policy is not permission to train a student on outputs; applicable terms and account authorization must be checked separately, including exact approved output use. Teacher remains blocked absent verified rights and independently sealed train-only assets; diagnosis, gray and fallback each need purpose-specific authority and residual, projected data, exact invocation identity, independent evaluation and finite budget before any call. No ER02 dispatch or qualification. ER01 remains in progress because account-specific terms/rights are unresolved. Native verification and ASK remain the first control.

Method increment: separate catalog price, worst-case bounded token budget, actual invoice and verified business utility; avoid choosing provider by nominal token price alone. Use actual measured billable tokens and verification/retry/tool charges in future matched purpose panels. This public metadata increment may run while DM2 MC02 is blocked, without changing DM2 priority or original gates.

TM01 source audit extension: #1747 actual historical workshop planner uses explicit objective/calendar, deterministic MILP + exhaustive/constraint oracle and clarification; no fresh contextual note or new residual identified. #1853 actual qualification task is historical multi-domain SDK integration and does not itself provide fresh M04-L2 residual input/reference. #1489 is historical same-intent route identity limitation (static released-source finding and pre-release consumer reproduction), not a new semantic business residual. Retain as reusable native/engineering sources only. No inference that all residuals are absent; MC02 remains BLOCKED/UNKNOWN, no new model weights, data, GPU run or evaluation. 44/68 and #1859 pause unchanged.
