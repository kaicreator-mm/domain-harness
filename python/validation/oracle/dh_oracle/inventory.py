"""Public-surface inventory checks: TS reference inventory vs API.tsv, and reference vs candidate.

The TS inventory is produced by ``ts/record.mjs`` from the repository's own
``scripts/sdk-capability-catalog.mjs`` ``inventory()`` at the fixed commit. ``verify_inventory``
binds it to the frozen API.tsv mapping; ``diff_inventory`` compares two inventories member by
member (used later to read a built wheel back against the reference).
"""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .compare import Diff, show
from .tagged import ProtocolError, loads_strict

INVENTORY_PROTOCOL = "dh-oracle/inventory/v1"
FORMS = ("class", "function", "type")
EXPECTED_VALUES = 49
EXPECTED_TYPES = 157
EXPECTED_TOTAL = 206


@dataclass(frozen=True)
class Inventory:
    ts_sha: str
    source: str                      # "src" (type-checked source) or "dist" (emitted declarations)
    exports: list[dict[str, Any]]

    def by_name(self) -> dict[str, dict[str, Any]]:
        return {row["name"]: row for row in self.exports}

    def values(self) -> list[str]:
        return sorted(row["name"] for row in self.exports if row["form"] != "type")

    def types(self) -> list[str]:
        return sorted(row["name"] for row in self.exports if row["form"] == "type")


def load_inventory(path: str | Path) -> Inventory:
    node = loads_strict(Path(path).read_bytes().decode("utf-8"), "/inventory")
    if not isinstance(node, dict) or set(node) != {"protocol", "ts_sha", "source", "exports"}:
        raise ProtocolError("BAD_INVENTORY", "/", "expected {protocol, ts_sha, source, exports}")
    if node["protocol"] != INVENTORY_PROTOCOL:
        raise ProtocolError("BAD_INVENTORY", "/protocol", repr(node["protocol"]))
    if node["source"] not in ("src", "dist"):
        raise ProtocolError("BAD_INVENTORY", "/source", repr(node["source"]))
    if not isinstance(node["exports"], list):
        raise ProtocolError("BAD_INVENTORY", "/exports", "expected a list")
    seen: set[str] = set()
    for position, row in enumerate(node["exports"]):
        row_path = f"/inventory/exports/{position}"
        if not isinstance(row, dict) or row.get("form") not in FORMS or not isinstance(row.get("name"), str):
            raise ProtocolError("BAD_INVENTORY", row_path, "expected {name, form, …}")
        if row["name"] in seen:
            raise ProtocolError("DUPLICATE_EXPORT", row_path + "/name", row["name"])
        seen.add(row["name"])
        for key in ("signatures", "members"):
            if not isinstance(row.get(key), list):
                raise ProtocolError("BAD_INVENTORY", f"{row_path}/{key}", "expected a list")
        for member in row["members"]:
            if not isinstance(member, dict) or {"name", "scope", "kind", "signature"} - set(member):
                raise ProtocolError("BAD_INVENTORY", row_path + "/members", "malformed member")
    return Inventory(node["ts_sha"], node["source"], node["exports"])


def load_api_tsv(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    names = [row["ts"] for row in rows]
    if len(rows) != EXPECTED_TOTAL or len(set(names)) != EXPECTED_TOTAL:
        raise ProtocolError("BAD_API_TSV", "/", f"{len(rows)} rows / {len(set(names))} unique names")
    return rows


def member_index(export: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    return {(m["scope"], m["name"]): m for m in export["members"]}


def api_members(row: dict[str, str]) -> list[tuple[str | None, str]]:
    """API.tsv ``members`` column: comma-separated member names; ``static <name>`` marks a static
    member, a bare name is matched against any scope. ``-`` means no direct members."""
    text = row["members"].strip()
    if text in ("", "-"):
        return []
    out: list[tuple[str | None, str]] = []
    for item in text.split(","):
        item = item.strip()
        scope, _, name = item.partition(" ")
        out.append((scope, name) if scope == "static" else (None, item))
    return out


def verify_inventory(inv: Inventory, api_rows: list[dict[str, str]], ts_src_dir: str | Path | None = None) -> list[Diff]:
    """Located differences between the TS inventory and the frozen API.tsv mapping."""
    out: list[Diff] = []
    by_name = inv.by_name()
    api_names = {row["ts"] for row in api_rows}
    for name in sorted(api_names - set(by_name)):
        out.append(Diff(f"/inventory/exports/{name}", "missing", "export", None))
    for name in sorted(set(by_name) - api_names):
        out.append(Diff(f"/inventory/exports/{name}", "extra", None, "export"))
    values, types = len(inv.values()), len(inv.types())
    if values != EXPECTED_VALUES:
        out.append(Diff("/inventory/count/values", "unequal", EXPECTED_VALUES, values))
    if types != EXPECTED_TYPES:
        out.append(Diff("/inventory/count/types", "unequal", EXPECTED_TYPES, types))
    if len(api_rows) != EXPECTED_TOTAL:
        out.append(Diff("/inventory/count/api_tsv", "unequal", EXPECTED_TOTAL, len(api_rows)))
    for row in api_rows:
        name = row["ts"]
        export = by_name.get(name)
        if export is None:
            continue
        base = f"/inventory/exports/{name}"
        if export["form"] != row["kind"]:
            out.append(Diff(base + "/form", "unequal", row["kind"], export["form"]))
        constructible = export["form"] == "function" or export.get("access") in ("public", "protected", "borrowed")
        if constructible and not export["signatures"]:
            out.append(Diff(base + "/signatures", "missing", "call/construct signature", None))
        members = member_index(export)
        for scope, member in api_members(row):
            if not any(key[1] == member and (scope is None or key[0] == scope) for key in members):
                out.append(Diff(f"{base}/members/{scope + ':' if scope else ''}{member}", "missing", "declared member", None))
        if ts_src_dir is not None and not verify_source_line(ts_src_dir, row, export):
            out.append(Diff(base + "/source", "unequal", row["source"], show(export.get("file"))))
    return out


def verify_source_line(ts_src_dir: str | Path, row: dict[str, str], export: dict[str, Any]) -> bool:
    """API.tsv ``source`` is ``file:line`` relative to packages/domain-harness/src; the name must be
    declared on that exact line of the fixed TS source."""
    filename, _, line_text = row["source"].partition(":")
    path = Path(ts_src_dir) / filename
    if not path.is_file():
        return False
    lines = path.read_text(encoding="utf-8").splitlines()
    try:
        line = lines[int(line_text) - 1]
    except (ValueError, IndexError):
        return False
    return row["ts"] in line and Path(export.get("file", filename)).name.replace(".d.ts", ".ts") == filename


def diff_inventory(reference: Inventory, candidate: Inventory, path: str = "/inventory") -> list[Diff]:
    """Member-level comparison of two inventories (same protocol). Objects compare by name."""
    out: list[Diff] = []
    ref, cand = reference.by_name(), candidate.by_name()
    for name in sorted(set(ref) - set(cand)):
        out.append(Diff(f"{path}/exports/{name}", "missing", "export", None))
    for name in sorted(set(cand) - set(ref)):
        out.append(Diff(f"{path}/exports/{name}", "extra", None, "export"))
    for name in sorted(set(ref) & set(cand)):
        base = f"{path}/exports/{name}"
        a, b = ref[name], cand[name]
        for key in ("form", "access"):
            if a.get(key) != b.get(key):
                out.append(Diff(f"{base}/{key}", "unequal", a.get(key), b.get(key)))
        if sorted(a["signatures"]) != sorted(b["signatures"]):
            for signature in sorted(set(a["signatures"]) - set(b["signatures"])):
                out.append(Diff(f"{base}/signatures", "missing", show(signature), None))
            for signature in sorted(set(b["signatures"]) - set(a["signatures"])):
                out.append(Diff(f"{base}/signatures", "extra", None, show(signature)))
        am, bm = member_index(a), member_index(b)
        for key in sorted(set(am) - set(bm)):
            out.append(Diff(f"{base}/members/{key[0]}:{key[1]}", "missing", am[key]["kind"], None))
        for key in sorted(set(bm) - set(am)):
            out.append(Diff(f"{base}/members/{key[0]}:{key[1]}", "extra", None, bm[key]["kind"]))
        for key in sorted(set(am) & set(bm)):
            member_path = f"{base}/members/{key[0]}:{key[1]}"
            for field in ("kind", "readonly", "optional", "signature"):
                if am[key].get(field) != bm[key].get(field):
                    out.append(Diff(f"{member_path}/{field}", "unequal", show(am[key].get(field)), show(bm[key].get(field))))
            if sorted(am[key].get("calls", [])) != sorted(bm[key].get("calls", [])):
                out.append(Diff(f"{member_path}/calls", "unequal", show(am[key].get("calls")), show(bm[key].get("calls"))))
        if a.get("definition") != b.get("definition"):
            out.append(Diff(f"{base}/definition", "unequal", show(a.get("definition")), show(b.get("definition"))))
    return out


def render_inventory(inv: Inventory, names: Iterable[str] | None = None) -> str:
    wanted = set(names) if names is not None else None
    lines = []
    for row in sorted(inv.exports, key=lambda r: r["name"]):
        if wanted is not None and row["name"] not in wanted:
            continue
        head = f"{row['name']} · {row['form']}" + (f" · {row['access']}" if row.get("access") else "")
        lines.append(head)
        for signature in row["signatures"]:
            lines.append(f"    signature: {signature}")
        for member in sorted(row["members"], key=lambda m: (m["scope"], m["name"])):
            flag = ("readonly " if member.get("readonly") else "") + ("optional " if member.get("optional") else "")
            calls = "".join(f"\n        call: {c}" for c in member.get("calls", []))
            lines.append(f"    {member['scope']}.{member['name']} · {member['kind']} · {flag}{member['signature']}{calls}")
        if row.get("definition"):
            lines.append("    definition: " + row["definition"])
    return "\n".join(lines)


def dumps(inv: Inventory) -> str:
    return json.dumps({"protocol": INVENTORY_PROTOCOL, "ts_sha": inv.ts_sha, "source": inv.source,
                       "exports": inv.exports}, ensure_ascii=True, separators=(",", ":"))
