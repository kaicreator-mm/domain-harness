"""Manifest verification and manual-expectation accounting (PROTOCOL.md §7).

The TS recorder writes ``ts-record-<label>.jsonl``, ``inventory.json`` and a ``manifest.json`` with
their sha256 digests. This module re-verifies every recorded sha256 (raising ``ProtocolError`` on any
mismatch), checks double-recording byte equality (``equal``) and recomputes ``manual_total`` and
``manual_mismatch`` with :func:`dh_oracle.compare.diff_manual`, preserving all other recorder fields.

CLI: ``python -m dh_oracle.manifest --reference <dir> [--whitelist <doubles.json>]``
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping

from . import compare, records
from .tagged import ProtocolError, canonical_json, loads_strict, sha256_hex

MANIFEST_PROTOCOL = "dh-oracle/manifest/v1"
DEFAULT_WHITELIST = Path(__file__).resolve().parent.parent / "scenarios" / "doubles.json"
SUMMARY_KEYS = ("equal", "manual_total", "manual_mismatch")


def _whitelist_map(whitelist: Any) -> dict[str, set[str]] | None:
    if whitelist is None:
        if DEFAULT_WHITELIST.is_file():
            return records.load_doubles_whitelist(DEFAULT_WHITELIST)
        return None
    if isinstance(whitelist, Mapping):
        return {str(name): set(params) for name, params in whitelist.items()}
    return records.load_doubles_whitelist(whitelist)


def _load_manifest(directory: Path) -> dict[str, Any]:
    path = directory / "manifest.json"
    if not path.is_file():
        raise ProtocolError("MISSING_MANIFEST", "/manifest", str(path))
    node = loads_strict(path.read_bytes().decode("utf-8"), "/manifest")
    if not isinstance(node, dict) or node.get("protocol") != MANIFEST_PROTOCOL:
        raise ProtocolError("BAD_MANIFEST", "/manifest/protocol", repr(node.get("protocol") if isinstance(node, dict) else type(node).__name__))
    if not isinstance(node.get("records"), dict):
        raise ProtocolError("BAD_MANIFEST", "/manifest/records", "expected records object")
    return node


def _compute_summary(directory: Path, manifest: dict[str, Any], whitelist: Any) -> tuple[dict[str, Any], dict[str, bytes]]:
    wl = _whitelist_map(whitelist)
    labels = manifest["records"]
    if "a" not in labels or "b" not in labels:
        raise ProtocolError("BAD_MANIFEST", "/manifest/records", "labels a and b are required")

    raw_by_label: dict[str, bytes] = {}
    parsed_by_label: dict[str, list[records.Record]] = {}
    for label in sorted(labels):
        entry = labels[label]
        if not isinstance(entry, dict) or not isinstance(entry.get("file"), str) or not isinstance(entry.get("sha256"), str):
            raise ProtocolError("BAD_MANIFEST", f"/manifest/records/{label}", "expected {file, sha256, cases}")
        file_path = directory / entry["file"]
        if not file_path.is_file():
            raise ProtocolError("MISSING_RECORD_FILE", f"/manifest/records/{label}/file", str(file_path))
        raw = file_path.read_bytes()
        actual_sha = sha256_hex(raw)
        if actual_sha != entry["sha256"]:
            raise ProtocolError("RECORD_SHA_MISMATCH", f"/manifest/records/{label}/sha256",
                                f"recorded {entry['sha256']} actual {actual_sha}")
        parsed = records.parse_jsonl(raw.decode("utf-8"), whitelist=wl)
        if "cases" in entry and entry["cases"] != len(parsed):
            raise ProtocolError("RECORD_COUNT_MISMATCH", f"/manifest/records/{label}/cases",
                                f"recorded {entry['cases']} actual {len(parsed)}")
        raw_by_label[label] = raw
        parsed_by_label[label] = parsed

    inventory_sha = manifest.get("inventory_sha256")
    if inventory_sha is not None:
        inventory_path = directory / "inventory.json"
        if not inventory_path.is_file():
            raise ProtocolError("MISSING_INVENTORY", "/manifest/inventory_sha256", str(inventory_path))
        actual_inv_sha = sha256_hex(inventory_path.read_bytes())
        if actual_inv_sha != inventory_sha:
            raise ProtocolError("INVENTORY_SHA_MISMATCH", "/manifest/inventory_sha256",
                                f"recorded {inventory_sha} actual {actual_inv_sha}")

    equal = all(raw_by_label[label] == raw_by_label["a"] for label in raw_by_label)

    manual_total = 0
    manual_mismatch: list[dict[str, Any]] = []
    for record in parsed_by_label["a"]:
        if record.manual is None:
            continue
        manual_total += 1
        diffs = compare.diff_manual(record.manual, record.expected)
        if diffs:
            manual_mismatch.append({"case": record.case, "diffs": [str(d) for d in diffs]})

    summary = {
        "equal": equal,
        "manual_total": manual_total,
        "manual_mismatch": manual_mismatch,
    }
    return summary, raw_by_label


def recompute_manifest(directory: str | Path, whitelist: Any = None) -> dict[str, Any]:
    """Return the manifest dict with recomputed summary fields (without writing to disk)."""
    directory = Path(directory)
    manifest = _load_manifest(directory)
    summary, _raw = _compute_summary(directory, manifest, whitelist)
    out = dict(manifest)
    out.update(summary)
    return out


def update_manifest(directory: str | Path, whitelist: Any = None) -> dict[str, Any]:
    """Verify recorded sha256 digests, recompute summary fields and write ``manifest.json``."""
    directory = Path(directory)
    updated = recompute_manifest(directory, whitelist)
    text = json.dumps(updated, ensure_ascii=True, indent=2) + "\n"
    (directory / "manifest.json").write_bytes(text.encode("utf-8"))
    return updated


def verify_manifest(directory: str | Path, whitelist: Any = None) -> dict[str, Any]:
    """Verify recorded file sha256 digests and that stored summary fields equal recomputation.

    Returns the verified ``manifest.json`` content as a ``dict``; raises ``ProtocolError`` on any
    digest mismatch, malformed record or stale summary field.
    """
    directory = Path(directory)
    manifest = _load_manifest(directory)
    summary, _raw = _compute_summary(directory, manifest, whitelist)
    for key in SUMMARY_KEYS:
        if key not in manifest or manifest[key] != summary[key]:
            raise ProtocolError("MANIFEST_SUMMARY_MISMATCH", f"/manifest/{key}",
                                f"stored {manifest.get(key)!r} recomputed {summary[key]!r}")
    return dict(manifest)


def compare_record_files(path_a: str | Path, path_b: str | Path) -> dict[str, Any]:
    """Compare two record files the way qualification needs (PROTOCOL.md §7).

    ``equal``: byte-identical (the same-environment double-record rule). ``env_only``: the files differ
    only in each record's informational ``env`` object, i.e. a replay on another platform/Node
    reproduced every input, expectation and manual expectation. Anything else lists ``diff_cases``.
    """
    def lines(path: str | Path) -> list[str]:
        data = Path(path).read_bytes().decode("utf-8")
        return [line for line in data.split("\n") if line]

    def without_env(line: str) -> str:
        node = loads_strict(line, "/line")
        if not isinstance(node, dict) or "env" not in node:
            raise ProtocolError("BAD_RECORD", "/line", "record without env")
        node.pop("env")
        return canonical_json(node)

    left, right = lines(path_a), lines(path_b)
    if left == right:
        return {"equal": True, "env_only": False, "diff_cases": []}
    diff_cases = []
    if len(left) == len(right):
        diff_cases = [json.loads(a)["case"] for a, b in zip(left, right) if without_env(a) != without_env(b)]
    else:
        diff_cases = ["<record count differs>"]
    return {"equal": False, "env_only": not diff_cases, "diff_cases": diff_cases}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify TS reference records and recompute manual mismatch summary.")
    parser.add_argument("--reference", required=True, type=Path, help="Directory written by ts/record.mjs")
    parser.add_argument("--whitelist", default=None, type=Path, help="Path to scenarios/doubles.json")
    args = parser.parse_args(argv)
    updated = update_manifest(args.reference, whitelist=args.whitelist)
    print(json.dumps({
        "status": "MANIFEST_UPDATED",
        "reference": str(args.reference),
        "equal": updated["equal"],
        "manual_total": updated["manual_total"],
        "manual_mismatch": len(updated["manual_mismatch"]),
    }, ensure_ascii=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised via subprocess / CLI
    raise SystemExit(main())
