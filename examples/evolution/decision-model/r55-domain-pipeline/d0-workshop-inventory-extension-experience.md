# Workshop / inventory evidence extension (R5.5)

Scope: existing train-only synthetic native receipts at base 41edebbcbc7500fdbe34ec0a5fe1164adaab5fa8, excluding held cases. Append-only sidecar; no historical receipt or DAG mutation.

Method: expose the workshop timeline already verified by the renderer, configured closures, and bounded budget admission information. Keep budget failure separate from reported solver infeasibility. For inventory, distinguish a present zero-stock record from a missing record; retain the digest-bound fixture policy without claiming that permission was consumed. No action authority, no stock mutation, no new solver calls.

Limitations: host digest binding is not external source authentication; minimum budget values are technical admission floors, not measured consumption. No independent semantic score or model qualification; no prospective reference access. Test invocation: node examples/evolution/decision-model/r55-domain-pipeline/d0-workshop-inventory-extension.test.mjs. Actual execution receipt must be recorded separately; do not count authored tests as passed.

Reuse: expose deterministic verified facts before assigning remaining language reasoning to DM2; distinguish missing, zero, and unknown values and policy designation from exercised authority. Revalidate if source schema or admission minima change.
