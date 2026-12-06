# Common generation core, scoped technical entry

Reuse exact existing r5_1-training/tabular_train.py and tabular_runtime.mjs. The registry supports the original six tabular recipes; source adapters are the exact prior sealed tabular loader and an explicitly unsealed synthetic queue cost fixture. The latter exercises a different objective (cost-regression rather than binary-outcome), not a registered new research scope. No independent novel reference or product qualification. Existing sealed source is read-only; a new invocation is technical, not an independent research receipt.

Place manifest.json, threshold.json, scope-registration.json and train-export.json from the original independent seal in existing/. Run make_fixtures.py; invoke generate.py --config existing-24.json --root existing --out output/existing-24 --node NODE, same for existing-48, novel-24 and novel-48 (novel root). Run test_workflow.mjs using Node22 with the actual SDK. New output directories required. Receipt pins common source bytes and input bytes; no cal/dev/test files read. Native guards and result callbacks remain explicit. This is a bounded core (tabular only); D1-11 requires independent novel-domain registration/seal and actual matched independent research, not the technical fixture. No product adoption.

## R5.2 registered batch entry
`registered_entry.py` is the unified dispatcher for the five **existing sealed training batches**, 16 registered recipes, 32 assets. It does not replace the portable tabular novel-domain generator `generate.py` or implement new estimators. Use `--root` pointing at the decision-model directory containing `r5_1-training`, and `--data` at the directory containing exact historical manifest.json, threshold.json, scope-registration.json and (for train) the selected scope's train-export.json. The original reference commit is 67ad5ffb3c2f1fc647b44db0f51f9bb5fee54f51. Example from the decision-model directory:

```sh
python r5_1-generation-core/registered_entry.py plan --root . --data /path/to/reference
python r5_1-generation-core/registered_entry.py verify --root . --data /path/to/reference
python r5_1-generation-core/registered_entry.py train --root . --data /path/to/tabular-reference --batch extended --out /new/run-directory --node /path/to/node22
python r5_1-generation-core/registered_entry_test.py . /path/to/tabular-reference /new/run-directory
```

Batch names tabular, extended, set, temporal, graph. Explicit train calls run one existing whole batch, not a single recipe; use matching historical dependency versions (sklearn/NumPy or PyTorch per batch). The entry verifies exact sources, stages only train data and required code into a new output root, preserves original outputs and verifies actual consumption/reload. Plan/verify never fit. Actual extended invocation reproduced 8/8 assets with Node22 reload; remaining four batch routes verified against existing assets, not newly launched through this entry. Evidence in registered-results. No new heldout evaluation or production qualification.
