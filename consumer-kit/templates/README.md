# Domain Harness starter templates — 0.11.11 R5

Three profiles generate independent runnable projects from A01's exact SDK distribution.

| Profile | SDK/Ext packages | Example |
| --- | ---: | --- |
| Minimal | 1 | Deterministic quote, validation and terminal guard |
| Standard | 5 | Quote, domain knowledge, lexical retrieval, rules and resource schedule |
| Evolution | 6 | Standard plus actual existing pinned model and feedback |

Run from the repository or consumer-kit copy:

```sh
node consumer-kit/templates/init.mjs minimal /path/to/bundle /path/to/new-app
node consumer-kit/templates/init.mjs standard /path/to/bundle /path/to/new-standard
node consumer-kit/templates/init.mjs evolution /path/to/bundle /path/to/new-evolution
```

Evolution requires the three exact existing technical-replay inputs identified by source-pins.json. If using a kit-only copy or sparse checkout, provide the pinned files catalog.json, registry.json and model.json in a directory with --assets /path/to/replay. The initializer checks the digests before installation. No new model weights are stored in the repository. Use --offline only with the pinned external dependency cache available.

In the new project, run npm run check:dependencies, npm test and npm start. Each project has domain source, configuration, asset metadata, tests, package.json and portable lockfile, README, AGENTS, construction Skills and installed-leaf navigation, and a Woodpecker sample. After initialization no SDK source checkout is necessary. The domain owns its facts, constraints, guards and effects. The examples are visible technical fixtures, not production facts or authority. Start with a single package; use a Git monorepo when independent modules justify it.

Keep the authorized exact vendor files with the generated lockfile. The Woodpecker sample requires those files to be provisioned before the dependency check; missing files stop the pipeline. It does not configure artifact access automatically. Sample YAML and local commands were verified, not a new consumer Woodpecker run.

Maintain verification with node consumer-kit/templates/verify.mjs /path/to/bundle /path/to/replay --offline (omit --offline when needed). It creates fresh projects, tests, starts, relocates and reinstalls Standard, and tests failure cases. Linux Node 24.21.0/npm 11.19.0 verified. Actual project integration and final R5 CI remain A08. No new model fit or LLM effectiveness claim.
