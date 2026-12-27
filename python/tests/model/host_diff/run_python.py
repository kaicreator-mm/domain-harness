"""Python-side differential runner: evaluate the same probe inputs through
``domain_harness.model._wire._normalize_url`` and emit the Node-probe output format.

Usage (from anywhere):

    python run_python.py cp <node-cp.tsv> <out.tsv>
    python run_python.py cp2 <node-cp2.tsv> <out.tsv>
    python run_python.py corpus <labels.json> <out.jsonl>
    python run_python.py bidi <bidi-node.tsv> <out.tsv>
    python run_python.py random <random-node.tsv> <out.tsv>
    python run_python.py joiners <joiners-node.tsv> <out.tsv>
    python run_python.py path <path-node.tsv> <out.tsv>          # two exhaustive positions
    python run_python.py hrefset <inputs.json> <out.jsonl>       # fixed set, same exclusion
    python run_python.py pathrandom <random-node.tsv> <out.tsv>

For cp/cp2 the inputs are re-derived from the hexadecimal code-point column; for the other
modes the (JSON-escaped) input column of the Node output is re-parsed. Every input is run as
``https://<input>/x`` through the real ``_normalize_url`` and the hostname (the href host
part, i.e. ``host_display`` including brackets for IPv6) is written, or ``!`` / ``null`` on
failure — exactly the Node probe's semantics.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent.parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from domain_harness.model._wire import _normalize_url  # noqa: E402


def hostname_of(raw_host: str) -> str:
    """``https://<raw>/x`` -> Node ``hostname`` equivalent (``!`` when parsing fails)."""
    normalized = _normalize_url("https://" + raw_host + "/x")
    if normalized is None:
        return "!"
    return normalized["host_display"]


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    mode, node_path, out_path = argv[0], Path(argv[1]), Path(argv[2])
    out = open(out_path, "w", encoding="utf-8", newline="\n")
    count = 0
    try:
        if mode in ("cp", "cp2"):
            with open(node_path, encoding="utf-8", newline="") as f:
                for line in f:
                    cells = line.rstrip("\r\n").split("\t")
                    cp = int(cells[0], 16)
                    ch = chr(cp)
                    if mode == "cp":
                        out.write(f"{cells[0]}\t{hostname_of(ch)}\n")
                    else:
                        cells_out = [hostname_of("a" + ch), hostname_of("\u0627" + ch)]
                        out.write(cells[0] + "\t" + "\t".join(cells_out) + "\n")
                    count += 1
        elif mode == "corpus":
            labels = json.loads(node_path.read_text(encoding="utf-8"))
            for i, label in enumerate(labels):
                host = hostname_of(label)
                out.write(json.dumps({"i": i, "host": None if host == "!" else host}, ensure_ascii=False) + "\n")
                count += 1
        elif mode in ("path", "pathrandom", "hrefset"):
            def href_of(url: str) -> str:
                normalized = _normalize_url(url)
                return "!" if normalized is None else normalized["href"]

            if mode == "path":
                with open(node_path, encoding="utf-8", newline="") as f:
                    for line in f:
                        cells = line.rstrip("\r\n").split("\t")
                        cp = int(cells[0], 16)
                        ch = chr(cp)
                        cells_out = [href_of("https://a.example/v1/" + ch + "/chat/completions"),
                                     href_of("https://api.example.com/v1/chat/completions" + ch)]
                        out.write(cells[0] + "\t" + "\t".join(cells_out) + "\n")
                        count += 1
            elif mode == "hrefset":
                inputs = json.loads(node_path.read_text(encoding="utf-8"))
                from urllib.parse import urlsplit
                for url in inputs:
                    try:
                        parts = urlsplit(url)
                        unobservable = bool(parts.username or parts.password or parts.query or parts.fragment)
                    except ValueError:
                        unobservable = False
                    if unobservable:
                        continue
                    href = href_of(url)
                    out.write(json.dumps({"url": url, "href": None if href == "!" else href}, ensure_ascii=False) + "\n")
                    count += 1
            else:
                with open(node_path, encoding="utf-8", newline="") as f:
                    for line in f:
                        parts = line.rstrip("\r\n").split("\t")
                        url_column = parts[-2]  # second-to-last column is the JSON-escaped URL
                        url = json.loads(url_column)
                        href = href_of(url)
                        out.write(url_column + "\t" + href + "\n")
                        count += 1
        else:
            with open(node_path, encoding="utf-8", newline="") as f:
                for line in f:
                    parts = line.rstrip("\r\n").split("\t")
                    label_column = parts[-2]  # second-to-last column is the JSON-escaped label
                    label = json.loads(label_column)
                    host = hostname_of(label)
                    out.write(label_column + "\t" + host + "\n")
                    count += 1
    finally:
        out.close()
    print(f"{mode}: {count} inputs evaluated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
