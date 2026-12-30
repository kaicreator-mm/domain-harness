# V01 · AC09

Run from an LF checkout with CPython 3.12, pytest and mypy. Set DH_WHEEL to the
sealed G01 wheel, DH_WHEELHOUSE to the offline cache matching examples/runtime.lock,
and DH_PARITY_REPORT to a **new** output directory. Run
`python -m pytest -q python/validation/parity/`. Without an output path, pytest
owns the temporary evidence. This takes several minutes and starts real processes.

G01 1583bf2ef3a0088dec9f4458b466153752bec2d8, wheel SHA256
fbb52a694bcc10aeb5e517b883b416370d96118ec83bb6400668f6845a27b910.
The test pins the LF archive of tests, oracle, API.tsv and pyproject.toml by
sorted relative path, NUL and binary SHA256 per file. A source-free copy
uses pytest from the controller with the clean wheel installation first on
the import path. The launcher checks the actual module location. No SDK
implementation or reference recording is copied from the working tree into the wheel.

TS 7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5 supplies expectations.
Replay consumes 6,268 unique keyed records, including one composite durable
trace. Some drivers exercise a record multiple times. 563 of those keys
calibrate JS values and doubles separately from SDK coverage. The date
probe follows the recorder's Myanmar time zone. To verify the extra
allowed/denied store policy trace, run
`node python/validation/parity/limits.mjs /path/to/built-ts-checkout`
and compare stdout to limits.json. Tests never refresh the baseline.

* observations.jsonl.gz stores inputs, TS expectations, actual observations
  and deltas. Use case and digest to find the original doubles and manual
  constraints in the pinned corpus. limits.json retains both policy replies.
* behavior.json lists environment, differences and public call coverage.
  Runtime entry tracing supplements the comparisons. The abstract
  WorkflowElement.run contract is checked via concrete XState dispatch and
  inheritance. The abstract stub has no executable behavior to compare.
* types.json records positive and negative consumer statements for all 157
  types with diagnostic checks. Broad mappings such as WorkflowObservation
  only promise their declared static boundary.
* Five mutation controls check terminal, cost, ordering, scope and effects.
  A nonzero exit, missing record, failed test or skip blocks certification.
  Only a completed replay writes manifest.json with the evidence digests.
