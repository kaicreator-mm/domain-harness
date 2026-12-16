# Domain Harness construction Skills (0.11.11)

Start at [SKILL.md](./SKILL.md). The ten build-level Skills address domain analysis, architecture, component selection, Element and Workflow development, knowledge construction, model specialization, evolution, testing and existing-project integration. They complement the 115 exact R4 component leaves, not a new SDK runtime. [AGENTS.md](./AGENTS.md) is a reference for the domain project's root instructions; copy or reference it deliberately, not over an existing project's instructions.

Install the exact SDK and necessary Ext packages via A01. Keep this directory as a separate consumer-kit checkout/copy. Choose a single construction Skill from the root guide, and read only its relevant installed component leaf:

```sh
node consumer-kit/skills/resolve.mjs /path/to/installed-app workflow-development
node consumer-kit/skills/resolve.mjs /path/to/installed-app workflow-development --component StandardWorkflowSession --read
```

The first command lists referenced leaf identities and availability; the second reads one actual file. A missing optional package is not permission to install; UNKNOWN_CONSTRUCTION_SKILL, UNKNOWN_COMPONENT_FOR_SKILL and PACKAGE_UNAVAILABLE are explicit. Version or digest mismatch stops. No workspace source fallback. These are curated recommendations, not mandatory dependency sets or an arbitrary natural-language intent classifier.

Actual examples are exact immutable source links in index.json. Use the example's own instructions, verified public package roots and independent business guards; an example's historical success is not evidence of your project success.

Maintainers: from the repo root run `node consumer-kit/skills/build.mjs --check` (or --write after reviewed guidance changes). For a real installed full and SDK-only project, copy this directory outside checkout and run `node skills/verify.mjs /path/to/full /path/to/sdk-only`. This verifies all 10 construction Skills, 58 installed references to 36 distinct component leaves, single-leaf selection, missing optional package and 5 negative cases. Linux verification used A01 exact locked installs; actual quote and solver were rerun. No actual LLM-led construction benchmark in A03; A08 owns real project/agent pilots. No new training, runtime change or publication.
