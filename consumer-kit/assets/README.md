# Domain-owned asset catalog and validation (0.11.11 R5)

This is a consumer-side **metadata** contract, not an asset store, loader, grant, training platform or production registry. A domain owns its facts, model applicability, data custody, licensing, authorization, adoption and rollback.

## Use

Copy the directory into a domain project or pin its exact kit revision. The JSON Schema defines structural fields; the mandatory dependency-free Node validator adds semantic and cross-field constraints. A valid record is not proof that the source is truthful or the payload is admissible.

```sh
node consumer-kit/assets/validate.mjs /path/to/catalog.json
node consumer-kit/assets/verify.mjs
```

Start with reference-catalog.json as a worked reference, not a mandatory dependency or automatically admitted data set. The seven kinds are knowledge, model, dataset, recipe, tool, evidence, experience. Create a domain-owned manifest using the structural schema; bind id/revision/scope, exact Git source head/path/blob (and SHA256 when available), license status, use limits, qualification evidence and kind-specific details. Unverified licensing is explicit; known licensing alone grants no access. Pin content independently before actual consumption. Dataset records describe split, family namespace/isolation, exposure and contract digest; a claimed split does not prove isolation. Keep the source's own family-level leakage verification and admission evidence. Model records retain artifact/runtime hash, schema, recipe, role, projection constraint and provenance. The original R4 catalog remains authoritative for full storage descriptors, exact projection/feature order, actual factory/runtime Skill and scope eligibility.

`validateCatalog` checks metadata and uniqueness of exact identity (id,revision,scope). `assessUse(asset,{id,revision,scope,purpose})` returns METADATA_ONLY, DENIED, or REQUIRES_INDEPENDENT_HOST_AUTHORIZATION. It never returns ALLOWED, reads payloads or executes a tool. The limited technical-replay and historical train-only verification references are not independent grants. Do not fit, redistribute, open mixed/protected data, use exposed data as blind, or adopt in production based on this helper. Actual authorization and current source/licence/split/evidence verification remain in the host. The initial schema intentionally does not encode new grants; add independently validated domain admission contracts separately.

For A06/A07, consume exact source metadata and actual R4 model catalog/installed Skills under existing technical witness constraints; use actual native guard and independent evaluation. For A02, start from the small relevant records rather than copying 91 entries blindly. For real projects, preserve source/negative/unknown context and do not substitute synthetic price fixtures for authoritative facts.

## Inherited catalog

91 metadata records: 60 model references (56 recovered +2 compatible replacements +2 derived), 12 historical domain plans, five exposed simulator protocol references, one historical train-only verification receipt, two original model HOLD evidence records, six SOURCE_ONLY lineage records, and five example references spanning knowledge, recipe, tool, evidence and experience. No new dataset, weight, fit, payload access, admission, production qualification or redistribution. Historical plan counts stay in R4 catalog and are not additive. Two missing original model identities remain HOLD.

Maintainers: `python3 consumer-kit/assets/build-reference.py --check` verifies the deterministic projection from pinned R4 catalog and explicit public metadata/example files. It does not dereference historical payloads or model storage locators. Actual verification: JSON Schema 2020-12 structural validation, 91 records, 15 negative checks, 12 use-boundary checks and external Node execution. See A05 receipt. The broader 0.11.11 R5 final CI is still pending A08.
