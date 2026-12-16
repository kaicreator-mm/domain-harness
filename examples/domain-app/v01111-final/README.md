# Domain App quick start — 0.11.11

A small application-side reference, not a new SDK API, model-training platform or production application. Choose installed components and verify their contracts; do not regenerate working Elements or load all 115 Skills into LLM context.

## Minimal SDK-only

In a separate Node.js >=22.12 project, install the actual 0.11.11 SDK tarball (use the locally built package; no registry publication is assumed). Copy this example directory into the consumer.

```sh
npm install /absolute/path/kaicreator-domain-harness-0.11.11.tgz
node verify.mjs --sdk-only
node discover.mjs --component @kaicreator/domain-harness readJson --read
```

SDK root Skill: `node_modules/@kaicreator/domain-harness/skills/domain-harness-spec/SKILL.md`. Its component index is `references/components/index.json`. Optional Ext packages each have root `SKILL.md` and `skills/index.json`. Read the specific leaf, then exact public declarations. No workspace source or deep runtime import required. This helper supports the ten curated task families and exact qualified component queries; it does not infer arbitrary tasks. Unknown/ambiguous intent requires explicit choice; missing package returns PACKAGE_UNAVAILABLE. Never install a package merely because generated text suggested it.

## Optional capabilities

Install only the needed Ext tarballs. For the complete ten-family demonstration install all 13 tarballs from the verified build. The example actually executes the quote workflow, the solver and model; other routes check Skill discovery, not an invocation of all components.

```sh
node discover.mjs '资源调度'
node discover.mjs '专项模型自适应模型' --read
```

For the full verification, prepare an explicit local asset directory with these three existing files, renamed as shown (no weight duplication in repository and no protected data):

| Consumer file | Repository source |
| --- | --- |
| catalog.json | docs/engineering/DomainHarness_EVOLUTION_ASSETS.json |
| registry.json | examples/evolution/v01111/dm1/adaptive/derivation/registry.json |
| model.json | examples/evolution/v01111/dm1/adaptive/derivation/assets/r3-tabular-risk-linear-3f69953f7412040a.json |

```sh
node verify.mjs /absolute/path/to/asset-directory
```

The reference pins the catalog/registry hashes at R4 Z03, then verifies the artifact and actual runtime identity, exact feature order, profile and manifest. For a new catalog release, deliberately revise the pinned example and revalidate; never disable digest checking. The model path is an explicitly authorized local input, not downloaded by the example.

## Application pattern

- `sdk-only.mjs`: application-owned QuoteWorkflow extends the abstract WorkflowElement; parse input with readJson; provide trusted fixture price, real native Session with explicit managed control when using terminal validation, and independent arithmetic guard. File success is kind SUCCEEDED, Workflow success status COMPLETE. No model.
- `solver.mjs`: public solver in native Workflow, independent domain constraint validation and known fixture lower bound. Budget exhaustion stays UNKNOWN.
- `adaptive.mjs`: bounded model role using the exact previously derived tabular asset, selected route, actual native execution, host authority/currentness/projection/hard guard, separate simulator-mechanism scoring and pinned terminal feedback. The deterministic DM0 comparator remains preferable when complete; this example deliberately exercises an available calibrated learned route in a synthetic technical context, not a deployment recommendation. No effects, automatic adoption, new training or external provider. For actual growth/repair and isolated selection/rollback reuse the existing R3 lifecycle witness; do not invent a global active pointer.
- `lookup.mjs` and `discover.mjs`: progressive installed Skill lookup. An LLM can read a selected leaf to obtain exact import, acquisition, signatures, member calls, outcome semantics, examples and restrictions. Discovery does not grant permission, interpret arbitrary code, execute a tool or establish qualification.

## Diagnose common failures

Check package/version, installed Skill index and public root when discovery fails. A wrong package or symbol is not a reason to guess a constructor. Managed workflows with terminal guards need actual control settings; WORKFLOW_CONTROL_REQUIRED is not an application success. Invalid input or authority denial is REJECT; stale source/unavailable route or exhausted exact solver may be UNKNOWN. Keep actual outcome and evidence; do not relax hard guards or retry effects blindly. Asset/runtime/profile mismatch stops execution before inference. Use real source values and independently verified outcome; a hash, model score or previous receipt alone does not establish authority.

The demonstration is deliberately small. It measures deterministic routing and real installed component consumption, not LLM task accuracy or new model quality. Historical evaluation and rollback evidence remain in R1–R3; no repeat fit, future data, new production qualification or release. Final cumulative Woodpecker CI remains deferred.
