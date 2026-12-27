"""Differential comparator: Node probe output vs Python runner output.

Usage:

    python compare.py cp <node.tsv> <py.tsv>
    python compare.py cp2 <node.tsv> <py.tsv>
    python compare.py path <node.tsv> <py.tsv>          # two exhaustive path positions
    python compare.py corpus <node.jsonl> <py.jsonl>
    python compare.py hrefset <node.jsonl> <py.jsonl>   # fixed set ({"url", "href"} rows)
    python compare.py rows <node.tsv> <py.tsv>          # bidi / random / joiners / pathrandom

Counts divergences by class (node-rejects/python-accepts, node-accepts/python-rejects,
both-accept-but-different-result), prints the first N examples per class and writes the full
listing to ``<py>.diffs.json``. Exit code 0 only when there are no divergences.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    mode, node_path, py_path = argv[0], Path(argv[1]), Path(argv[2])

    def read_cells(path: Path, columns: int):
        rows = []
        with open(path, encoding="utf-8", newline="") as f:
            for line in f:
                rows.append(line.rstrip("\r\n").split("\t"))
        return rows

    diffs: list[dict[str, object]] = []
    same = 0
    if mode == "hrefset":
        with open(node_path, encoding="utf-8", newline="") as f:
            node = [json.loads(line) for line in f]
        with open(py_path, encoding="utf-8", newline="") as f:
            py = [json.loads(line) for line in f]
        assert len(node) == len(py), (len(node), len(py))
        for n, p in zip(node, py):
            assert n["url"] == p["url"], (n["url"][:40], p["url"][:40])
            if n["href"] == p["href"]:
                same += 1
            else:
                diffs.append({"key": n["url"], "node": n["href"], "py": p["href"]})
    elif mode == "corpus":
        with open(node_path, encoding="utf-8", newline="") as f:
            node = [json.loads(line) for line in f]
        with open(py_path, encoding="utf-8", newline="") as f:
            py = [json.loads(line) for line in f]
        assert len(node) == len(py), (len(node), len(py))
        for n, p in zip(node, py):
            assert n["i"] == p["i"]
            if n["host"] == p["host"]:
                same += 1
            else:
                diffs.append({"i": n["i"], "node": n["host"], "py": p["host"]})
    else:
        node_rows = read_cells(node_path, 1)
        py_rows = read_cells(py_path, 1)
        assert len(node_rows) == len(py_rows), (len(node_rows), len(py_rows))
        for n, p in zip(node_rows, py_rows):
            if mode in ("cp", "cp2", "path"):
                assert n[0] == p[0], (n[0], p[0])
                n_cells, p_cells = n[1:], p[1:]
                diff_key = n[0]
            else:
                # bidi / joiners rows: <key>\t<label>\t<host>; random rows: <label>\t<host>
                assert n[-2] == p[-2], (n[-2][:40], p[-2][:40])
                n_cells, p_cells = [n[-1]], [p[-1]]
                diff_key = n[-2]
            if n_cells == p_cells:
                same += 1
            else:
                diffs.append({"key": diff_key, "node": n_cells, "py": p_cells})
    classes: dict[str, list[dict[str, object]]] = {
        "node_rejects_python_accepts": [],
        "node_accepts_python_rejects": [],
        "both_accept_result_differs": [],
    }
    for d in diffs:
        node_cells, py_cells = d["node"], d["py"]  # type: ignore[index]
        if mode == "corpus":
            nh = "!ERROR" if node_cells is None else node_cells
            ph = "!ERROR" if py_cells is None else py_cells
            d["node"], d["py"] = nh, ph
            node_cells, py_cells = nh, ph
            node_fails = node_cells is None
            py_fails = py_cells is None
        else:
            node_fails = any(c == "!" for c in node_cells)  # type: ignore[union-attr]
            py_fails = any(c == "!" for c in py_cells)  # type: ignore[union-attr]
        if node_fails and not py_fails:
            classes["node_rejects_python_accepts"].append(d)
        elif py_fails and not node_fails:
            classes["node_accepts_python_rejects"].append(d)
        else:
            classes["both_accept_result_differs"].append(d)
    total = same + len(diffs)
    print(f"mode={mode} total={total} same={same} diff={len(diffs)}")
    for name, entries in classes.items():
        print(f"  {name}: {len(entries)}")
        for d in entries[:10]:
            print(f"    {json.dumps(d, ensure_ascii=True)[:240]}")
    out = Path(str(py_path) + ".diffs.json")
    out.write_text(json.dumps(diffs, ensure_ascii=True, indent=1), encoding="utf-8", newline="\n")
    print(f"full listing: {out}")
    return 0 if not diffs else 1


if __name__ == "__main__":
    sys.exit(main())
