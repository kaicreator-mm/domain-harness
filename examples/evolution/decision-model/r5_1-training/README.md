# R5.1 DM1 portable tabular training module

Technical first implementation, not production qualification. Python 3.13.5 / numpy 2.3.5 / scikit-learn 1.8.0; Node22.16.0 actual inference.

- `tabular_train.py`: typed x/y rows, explicit route/objective/features/seed, fit Linear/Logistic, standalone Tree, RF; data-only JSON export and SHA256.
- `tabular_runtime.mjs`: validate digest/schema/model shape, finite numeric prediction, native-supplied legal mask helper. No Python or pickle in inference. It is not an ordinary SDK Workflow adapter and does not authorize effects.
- `test_tabular.py`: actual local fixture using arbitrary synthetic data; run `python -m py_compile tabular_train.py test_tabular.py && node --check tabular_runtime.mjs && OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python test_tabular.py`. `receipt.json` records actual results.

Use this module only with independently authorized exact train-only exports for a registered scope after D1-04/D1-05 applicable receipts exist. This implementation is a library and fixture, not a formal training launcher. Formal orchestration, scope-bound adapters, additional models/recipes, isolated resource measurement and independent research evaluation remain. The native Workflow must enforce action authority and consume actual tool/solver results; selectLegal is a technical helper, not a production gate. Negative predicted cost from unconstrained regression is a score, not a guaranteed calibrated business cost; define calibration/valid cost policy in each scope. No independent-test labels in this directory.
