# BR01 structured-only technology options — first executed research wave
STATUS=COMPLETE_SCOPED_TECHNOLOGY_OPTIONS
DATE=2026-12-06
Reuse M01-R, 28-param and 961-param controls, native DM0, M04-B1 ablations, M03-B2 actual Workflow 28/28 parity; no language data or tokenizer. Existing R4 scope preserved. Literature from r5-initial-option-sources.md is seed evidence, not domain quality. Local package metadata and executed smoke establish practical CPU candidates. No formal training before BR03D independent reference and BR03I.
 
| Candidate | Concrete implementation / observed version | License / resources | Hypothesis, applicable scope and stopping rule |
|---|---|---|---|
| Native/rule/solver | existing SDK Workflow and formal-tools/Ext; SciPy 1.17.0 assignment comparator only in isolated research | repository existing boundary; SciPy BSD; CPU | deterministic known constraint, exact objective, ASK if insufficient; no learned model if sufficient |
| Linear/logistic | scikit-learn 1.8.0 observed installed, LogisticRegression | BSD-3-Clause, CPU | low-dimensional additive state/risk; transparent inexpensive baseline |
| Histogram GBDT | sklearn 1.8.0 HistGradientBoostingClassifier | BSD-3-Clause, CPU | nonlinear tabular thresholds/interactions |
| Categorical GBDT | CatBoost 1.2.8 | Apache-2.0, CPU thread_count=1 | high-value categorical heterogeneity; test only if contract contains categories with heldout entity split |
| Small MLP | sklearn 1.8.0 MLPClassifier and original 961-param control; PyTorch 2.10.0+cpu | BSD-3-Clause, CPU | nonlinear dense data, shared features; no forced size |
| Shared scoring / Deep Sets | PyTorch 2.10.0+cpu linear/MLP per item, sum/mean pooling; actual permutation smoke | BSD-3-Clause, CPU | variable candidate set, candidate interactions; compare independent scorer vs pooling when needed |
| Relational features / graph | explicit relation aggregation via NumPy/PyTorch; optional message passing/RelBench style | installed NumPy 2.3.5/PyTorch; CPU first; external GNN library version/license still unresolved, no dependency introduced | demonstrate relational split gain over simple features before adding PyG; prior no gain not global negative |
| Prediction+solver | sklearn regressors + existing native solver; SciPy 1.17.0 technical assignment comparator | CPU; professional environment outside SDK | predict hidden durations/demand then native optimize; evaluate downstream regret, not just RMSE |
| Sequential imitation / active evidence | DAgger reference, bounded simulator rollout and per-step shared scorer, native stop and budget | existing workflow/NumPy; CPU | actual feedback changes next action; compare static rule, one-step learned policy, bounded imitation; add RL only if real gap |

Primary implementation sources checked: https://scikit-learn.org/stable/ (BSD and algorithms), https://github.com/catboost/catboost (Apache-2, CPU), https://github.com/catboost/catboost/releases (1.2.8), plus initial Deep Sets/RelBench/SPO/DAgger publications. Installed versions are execution pins, not claimed latest; future dedicated environment locks and transitive dependency review before formal experiments. No PyG install or external model dependency added.

## BR02 draft screening matrix (not sealed contract)
1. Device state/failure risk: native threshold vs linear vs hist GBDT vs small MLP; time/entity split, false-negative cost, calibrated ASK, latency.
2. Inventory/resource selection: native deterministic baseline, linear/tree estimated demand + solver vs shared ranking; compare cost, service level, legality and regret; categorical CatBoost only if categories useful.
3. Knowledge/relationship applicability: native facts/rules vs aggregated relational features vs message passing only if heldout relational structures reveal gain; entity/family isolation; no natural language.
4. Workshop schedule: reuse actual R4 Workflow and tools; known-duration native comparator, learned duration + native solver, direct scorer only if useful; downstream objective, exact constraint legality, change in tool return.
5. Tool choice/evidence acquisition: native eligibility and stop vs independent scoring vs pooled candidate scoring vs bounded imitation; cost, success/ASK, termination, actual tool effects zero without authority.
Initial ~1k independent scenarios total adjustable per BR02, group/family/seed isolation; compare only applicable baselines, calibration/dev separately, learning curve expands only with signal. No dataset generation or sealed labels yet. Distinguish visible inputs/hidden truth and simulator from production.
 
## Actual CPU API smoke
Four fits/predict_proba on 128 arbitrary structured fixtures succeeded, finite 8x2 outputs; Deep Sets permutation delta 1.1920928955078125e-7; SciPy assignment cost 5. See executable `r5-br01-cpu-smoke.py` and receipt. No formal business training, quality result, independent labels, timing ranking or export qualification. BR01 still in progress: verify exact GNN/optional dependencies only if applicable, complete executable option/contract crosswalk and existing assets review before node closure.
## Closure
Four new contracts and existing Workshop registered in r5-br02-scopes.json. Use existing exact installed pins; defer external GNN library until actual gap, first explicit relation aggregation or minimal PyTorch message passing. No all-route sweep. Candidate simulator executed; 18/18 technical checks. This closes scoped research option selection, not implementation or model quality.
