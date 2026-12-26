"""Static planning checks only. No network, dispatch or application imports."""
import copy
import hashlib
import csv
import json
import re
from pathlib import Path

here = Path(__file__).resolve().parent
read = lambda name: (here / name).read_text(encoding="utf8")
dag = json.loads(read("dag.json"))
api = list(csv.DictReader(read("API.tsv").splitlines(), delimiter="\t"))
src = next((p / "packages/domain-harness/src" for p in here.parents
            if (p / "packages/domain-harness/src/index.ts").is_file()), None)


def require(condition, label):
    if not condition:
        raise ValueError(label)


def check(d, rows, cards):
    require(d["status"] == "PLANNING_ONLY" and d["ts"] in read("README.md")
            and d["r6"] in read("R6.md"), "identity")
    require(d["ts"] == "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5" and
            d["r6"] == "1be0c55d6d3fadb508bce4f365ab94fb0d0de456" and
            d["profile"] == "python-0.1.0-core" and d["target"] == "version/python-v0.1.0", "pins")
    tasks = {t["id"]: t for t in d["tasks"]}
    require(len(tasks) == len(d["tasks"]) == 25, "tasks")
    ids = re.findall(r"^## ([A-Z]\d\d)$", cards, re.M)
    require(len(ids) == 25 and set(ids) == set(tasks), "cards")
    require({t["ac"] for t in tasks.values()} == set(re.findall(
        r"^\| (AC\d+) ", read("Product.md"), re.M)), "acceptance")
    require(re.findall(r"^\| (R\d+) ", read("R6.md"), re.M)
            == [f"R{i:02}" for i in range(1, 9)], "R6")
    ancestors = {}
    for k, t in sorted(tasks.items(), key=lambda x: x[1]["layer"]):
        deps = t["requires"]
        require(len(set(deps)) == len(deps) and set(deps) <= ancestors.keys(), "cycle/missing")
        require(t["layer"] == 1 + max((tasks[x]["layer"] for x in deps), default=0), "layer")
        require(bool(deps) == (k != "A01"), "root")
        ancestors[k] = set(deps).union(*(ancestors[x] for x in deps))
        require(all(p.startswith("python/") and ".." not in p and "ext-" not in p
                    for p in t["paths"]), "scope")
        card = cards.split("## " + k + "\n")[1].split("\n## ")[0]
        require(all(x in card for x in [t["method"], t["verify"], t["title"], t["ac"],
                     "、".join(deps) or "无", *t["paths"]]), "card content")
        require(f"· {t['lane']} · QA-10 {t['qa']}**" in card, "lane/qa")
        require(t["review"] == "required" and t["paths"], "policy")
        require(set(t["exports"]) == {r["ts"] for r in rows if r["task"] == k}, "ownership")
        require(f"| {t['layer']} | [{k}](L3.md#{k.lower()}) | {t['title']} | {'、'.join(deps) or '无'} | {t['ac']} | {len(t['exports'])} | {t['lane']} |" in read("TASK_DAG.md"), "graph")
        for peer in set(ancestors) - ancestors[k] - {k}:
            for a in t["paths"]:
                for b in tasks[peer]["paths"]:
                    require(not (a.startswith(b) or b.startswith(a)), "parallel writes")
    require(len(ancestors["V03"]) == 24 and len(ancestors["G01"]) == 21, "joins")
    require(sum(len(t["requires"]) for t in tasks.values()) == 37, "edges")
    require(len(rows) == len({r["ts"] for r in rows}) == len({r["python"] for r in rows}) == 206, "API")
    require(sum(r["kind"] == "type" for r in rows) == 157, "types")
    for r in rows:
        filename, line = r["source"].split(":")
        require(r["task"] in tasks and filename in tasks[r["task"]]["source"], "source owner")
        if src:
            require(r["ts"] in (src / filename).read_text(encoding="utf8").splitlines()[int(line)-1], r["ts"])
    for task, needed in {"I01":["B03"], "W02":["W01","B02","I01"], "W03":["M01"],
                         "D01":["W03","B05"], "D03":["D02","D04"]}.items():
        require(set(needed) <= ancestors[task], "missing semantic predecessor")
    require(len(set(t["layer"] for t in tasks.values())) == 13, "depth")
    def digest(value):
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
    require(digest(rows) == "a729c001b0e08dd74b6a04073db8e8e21699ef2eda22615e56c98cb20fb05efe", "member or mapping drift")
    require(digest(d) == "f3f7530b72defc7169501d784beb88828563756d6e51324ce4840248f1a40a20", "contract drift")
    require(digest(cards) == "2b0403d4456258ba762b2a1a9b044621c0de16ecbe7f00e53a4875f45cacd595", "L3 drift")
    if src:
        names = set()
        for group in re.findall(r"export\s+(?:type\s+)?\{([^}]+)\}", (src / "index.ts").read_text(encoding="utf8")):
            names.update(n.strip() for n in group.split(",") if n.strip())
        require(names == {r["ts"] for r in rows}, "root exports")


if __name__ == "__main__":
    cards = read("L3.md")
    check(dag, api, cards)
    for i in range(15):
        d, a, c = copy.deepcopy(dag), copy.deepcopy(api), cards
        t = {v["id"]: v for v in d["tasks"]}
        if i == 0: t["A01"]["requires"] = ["V03"]
        if i == 1: t["V03"]["requires"].remove("V02")
        if i == 2: t["B01"]["requires"] = ["R6"]
        if i == 3: t["V02"]["paths"].append("../xModel-Ext/")
        if i == 4: a[0]["ts"] = a[1]["ts"]
        if i == 5: c = c.replace("## W02\n", "")
        if i == 6: t["M01"]["review"] = "none"
        if i == 7: t["I01"]["paths"].append(t["B01"]["paths"][0])
        if i == 8: d["target"] = "main"
        if i == 9: d["ts"] = ""
        if i == 10: a[0]["python"] = "fake"
        if i == 11: next(r for r in a if r["ts"] == "NativeWorkflowContext")["members"] = "-"
        if i == 12: t["A01"]["qa"] = "C"
        if i == 13: c = c.replace("· AGENT ·", "· CI ·", 1)
        if i == 14: t["D03"]["requires"].remove("D04")
        try:
            check(d, a, c)
        except ValueError:
            continue
        raise ValueError("mutation survived " + str(i))
    print("PASS planning: 25 tasks / 37 edges / 25 cards / 206 API / 8 R6 groups / 15 mutations")
    print("TS source check:", "PASS" if src else "NOT_RUN (standalone)")
