# E02 / E04 / E05 live-provider and durable Memory witness

SDK/package base e7d636b4c418002c189a90dd58a2b779f408f057 (tree adc35265b1b8f7305f57b38fec0785dae858e2e4, Woodpecker #3413 SUCCESS exact base). Research scripts were untracked additions executed against the exact SDK base, then archived unchanged; SHA256SUMS binds the exact scripts and receipts. Node v24.21.0. No SDK change or Node 24 requirement inferred. Inputs and model responses retained here are synthetic only; no credential persisted.

Opt-in reproduction (requires trusted DH_DEEPSEEK_API_KEY environment; never print the value; no live provider calls in default npm test):
```sh
CI_COMMIT_SHA=$(git rev-parse HEAD) node --import tsx examples/native-domain-app/combined/verify-evolution-live.ts > /tmp/dh-live-research.json
node --import tsx examples/native-domain-app/combined/verify-evolution-live-diagnosis.ts /tmp/dh-live-research.json
```

Execution:
- First attempt job_01M8XJ137J00M54DGAFJHBQFQN exited 1 on App Memory candidate confirmation: raw JSON.stringify order comparison was incompatible with canonical codec roundtrip. Replaced with explicit field comparisons. No SDK fix; first attempt did not preserve full receipt, not counted in successful witness.
- Successful live six-call job_01M8XJ2ECJ00CKWEA05WCYTRXJ EXIT0: all calls COMPLETE with observed usage; two matched Prompt faults rejected, both fixes correct (3600/2400); omitted Context safe ASK, restored Context correct (3600). One call per condition, injected faults, author-owned oracle. Effective declared profile and request/response digest, actual request id and observation captured; provider-side model implementation/version and sampling parameters not verified. No broad quality/causality claim and no alternative model comparison.
- E05 actual existing SDK ClientWorkflowStoreElement + WorkflowMemoryElement, SQLite close/open-known then exact scoped query; authority-origin confirmed pure decision (inferred candidate denied), fresh Catalog planning and Guard, actual hit; changed pin/input MISS, changed principal/permission denied, changed current facts guard rejected, expiry MISS. Uncached matched real request used one invocation/152 observed tokens; hit used zero new model invocations. No external stock effects. Close/reopen in same process, not cold-process restoration proof; trusted local continuity and clock are fixture policies, not production authority or distributed authorization. No generalized indexing/performance, savings rate, monetary cost, or cross-model reuse claim.
- Job_01M8XJ6VY800MPGXHG44HKK02Y EXIT0: two live model calls (hypotheses then synthesis around deterministic checks of the earlier matched witnesses). Hypothesis structural/limited scope check passed; synthesis preserved prompt/context scoped result, model UNKNOWN and adoption REVIEW_REQUIRED. Proposed repeated sampling and alternative omission experiments were not executed; model hypotheses are not facts. This is sequential research orchestration, not autonomous end-to-end diagnosis or integrated live formal solver invocation. Historical E04 native Z3 receipt is separate.
- Strict targeted TypeScript and ESLint for both scripts passed in same job. No full historical matrix repeated locally.

Residual: E01 independent successor review; actual live failure paths/provider variance/alternative model capability UNKNOWN; production memory scope/host/adoption and generic automatic LLM+formal-tool controller not admitted. E07 remains proposal, no version split or implementation authorization.
