# M149 — 两项独立P1定向整改

PREDECESSOR=6f4481544e1dd7ce4078840bf3520dc123a41b60
REVIEW_COMMENT=7482107430
ROLE=DESIGNER_REMEDIATION_NOT_INDEPENDENT

- P1-01 Explicit machine projection and historical supersession; activation only after exact review/ADS/Owner.；路径：rolePolicy.DM2.researchMaxParametersExclusive；rolePolicy.DM2.researchSizeSemantics；nodes[M01-L2].exitEvidence；r5_3DomainFirst.dm2TargetDeployment.screen；r5_3DomainFirst.minicpm5PriorityDelta.effectiveModelAdmission
- P1-02 Scope first, bounded resource dispatch and negative/no-model closure; no new canonical nodes.；路径：stages.MC01；stages.MC02；stages.MC03；stages.MC04；stages.MC05；stageSemantics；dispatchBudget；terminalRouting

## 决策表

| 样例 | 预期 | 实测静态 |
|---|---|---|
| MiniCPM15B screen | RESEARCH_SCREEN_ELIGIBLE_NOT_QUALIFIED | RESEARCH_SCREEN_ELIGIBLE_NOT_QUALIFIED |
| 30B exclusive | BLOCK_RESEARCH | BLOCK_RESEARCH |
| known implausible fit | BLOCK_RESEARCH | BLOCK_RESEARCH |
| unknown model identity | BLOCK_RESEARCH | BLOCK_RESEARCH |
| estimate only | BLOCK_TARGET_NOT_QUALIFIED | BLOCK_TARGET_NOT_QUALIFIED |
| over 16GiB | BLOCK_TARGET_NOT_QUALIFIED | BLOCK_TARGET_NOT_QUALIFIED |
| forced offload | BLOCK_TARGET_NOT_QUALIFIED | BLOCK_TARGET_NOT_QUALIFIED |
| Q3 | BLOCK_TARGET_NOT_QUALIFIED | BLOCK_TARGET_NOT_QUALIFIED |
| positive resource only | RESOURCE_PASS_ONLY_NOT_MODEL_QUALIFIED | RESOURCE_PASS_ONLY_NOT_MODEL_QUALIFIED |
| unactivated | NO_DISPATCH | NO_DISPATCH |
| missing contract | BLOCK_SCOPE_ADMISSION | BLOCK_SCOPE_ADMISSION |
| missing actual source | BLOCK_SCOPE_ADMISSION | BLOCK_SCOPE_ADMISSION |
| missing finite budget | BLOCK_SCOPE_ADMISSION | BLOCK_SCOPE_ADMISSION |
| unknown residual | BLOCK_SCOPE_ADMISSION | BLOCK_SCOPE_ADMISSION |
| native sufficient no skip receipts | RECORD_NO_MODEL_SKIPS | RECORD_NO_MODEL_SKIPS |
| native sufficient close | MC05_NATIVE_ONLY | MC05_NATIVE_ONLY |
| positive admission | MC01_ALLOWED_SUBJECT_TO_BUDGET_LEASE | MC01_ALLOWED_SUBJECT_TO_BUDGET_LEASE |
| runtime blocked | BLOCK_TECH | BLOCK_TECH |
| timeout exhausted | RECORD_TECH_NO_GO_SKIPS | RECORD_TECH_NO_GO_SKIPS |
| unsupported runtime close | MC05_TECH_NEGATIVE | MC05_TECH_NEGATIVE |
| actual technical pass | MC03_ALLOWED | MC03_ALLOWED |
| no fit needed | RECORD_NO_FIT_SKIP | RECORD_NO_FIT_SKIP |
| no-fit boundary | MC05_BOUNDARY | MC05_BOUNDARY |
| fit unknown | BLOCK_FIT_SCOPE | BLOCK_FIT_SCOPE |
| fit eligible | MC04_ALLOWED | MC04_ALLOWED |
| fit terminal | MC05_BOUNDARY | MC05_BOUNDARY |

结构：activeSourceUnchanged=true；onlyM01SizePhraseChanged=true；roleOnlySizeChanged=true；gatePolicyExact=true；frontierExact=true；pauseExact=true；scopeAdmissionExact=true；topologyExact=true；M01HistoricalReceiptExact=true；scopeBeforeCost=true；conditionalClosure=true；allVectorsPass=true；noActivation=true；originalWitnessPreserved=true

未运行模型；本自核非独立复核。历史对抗报告保持原字节。