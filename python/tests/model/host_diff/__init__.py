"""Endpoint (host + path) differential toolkit (M01 WHATWG alignment, RV-M01-1).

Thin, re-runnable tools that pin the WHATWG endpoint parsing (since HYG3b C1 the host
halo lives in ``domain_harness.http._host``, re-imported by ``domain_harness.model._wire``) to
Node v22.23.3 ``new URL(...)`` byte-for-byte — hostname (six batteries) and href path
serialization (two exhaustive positions, fixed set, random pool):

- ``probe_*.mjs``  Node-side probes (single code point, two-base, corpus, bidi
  representatives, random multi-char, joiner contexts, two path positions, fixed
  href set, random paths). Each prints its Node/ICU versions and writes only the
  probe file given as argument.
- ``run_python.py`` Python-side runner over the same inputs (reads the Node probe
  output, re-derives every input, evaluates ``_normalize_url``).
- ``compare.py``   comparator: divergence counts by class + listings.
- ``generate_tables.py`` exception-table generator (writes the product data module
  ``_uts46_table.py`` and the sampling-pin data ``pins_data.py``; provenance header
  records Node/ICU versions, the TS baseline sha and the input SHA-256s).

The directory keeps its ``host_diff`` name (it grew out of the host battery; the
probes' provenance hashes and the README commands stay stable) but covers the whole
endpoint now. Raw probe outputs (several MB each) are NOT committed: keep them under
``D:\\xDev\\_tmp\\dh-py010-m01\\host-diff\\`` and re-record with the probe scripts
when needed. See README.md in this directory for the exact commands.
"""
