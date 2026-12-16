# Domain Harness 0.11.x — Final engineering handoff (0.11.11 R4)

STATUS: SCOPED ENGINEERING ACCEPTANCE; final exact ref/issue closure is recorded in #1930 and #1563 after the controller verifies actual readback. No official release or blanket model qualification. R1–R3 accepted historical engineering, R4 Z01–Z05 completed; Z06 has verified its bounded gates. Final full CI remains deferred per owner #1923.

## Developer and LLM entrypoints

- [Version and source inventory](../z01/README.md): canonical stage/SDK/Ext lineage; historical specs are not current API.
- [Component Skill catalog](../z02/README.md): 115 individual component Skills (49 SDK + 66 optional Ext), 126 public members, 13 installed packages. Use package-level SKILL.md and its index, load only needed component. SDK-only does not require Ext.
- [Domain App reference consumer](../../../../../examples/domain-app/v01111-final/README.md): ten representative discovery routes, actual quote, resource solver, existing adaptive model and terminal feedback; explicit authority, verification and failure semantics. Deterministic lookup, not a benchmark of LLM intelligence.
- [Evolution asset catalog](../z03/README.md): 60 actual assets (56 recovered originals +2 compatible replacements +2 derived); 11 scopes, 9 architectures, 5 roles; original two missing identities HOLD. DM0 first when sufficient, exact projection/recipe/runtime and authority required.
- [Experience and method cards](../z05/README.md): 781 source locators, 194 explicit receipt pointers, 12 actionable method cards, 1,202 known historical contexts (110 direct status or context; 1,092 source-reported only). Unknown/expired/unreferenced history remains explicit. Counts overlap.

## Actual final verification

[Acceptance and evidence chain](./acceptance.json), [native DAG snapshot](./dag.json), [installed Skill witness](./installed-skills.json), [application witness](./installed-app.json), [SDK-only witness](./sdk-only.json). The source and package tree from Z02 has not changed: all thirteen packed artifact digests and 115 leaf digests checked, SDK/Ext catalog and deterministic asset/experience regeneration passed; actual installed consumer was executed again. No full build/test/CI assertion at final R4 head. 26 engineering nodes/31 dependencies, 25 closed at pre-close snapshot; controller closes Z06 only after exact promotion. The final controller issue receipt binds final HEAD/TREE, version train and actual issue readback.

## Next development

Canonical branch after controller promotion: `version/v0.11.x`, equal to final `implementation/v0.11.11-evolution-ready-sdk` commit. Use it as the starting point of future domain-product development; no new version preallocated. Retain #1923 for full exact final CI after recovery, #1876 for 20 historical model research/adoption obligations, #1887 for independent oracle and #1499 for separate DIS conformance. No main merge, tag or npm/GitHub release. Do not weaken tests or pretend CI success; no additional training is required to finish R4. Future research should be driven by actual consumer needs and verified gaps, with model predictions advisory until independently verified and authorized.
