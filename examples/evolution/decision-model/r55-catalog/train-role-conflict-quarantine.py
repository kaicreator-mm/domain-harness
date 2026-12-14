"""Offline source audit. Never grants training eligibility or changes source labels."""
import argparse
import collections
import hashlib
import json
from pathlib import Path

def sha(b):
    return hashlib.sha256(b).hexdigest()

def load(p):
    return json.loads(p.read_bytes())

def span(question, alternatives):
    matches = [(q, question.index(q)) for q in alternatives if q in question]
    if len(matches) != 1:
        return None
    q, start = matches[0]
    return {"quote": q, "start": start, "end": start + len(q)}

mandatory_early = ("mandatory core A alongside optional companion B", "必选核心A与可选辅材B")
mandatory_late = ("item B is not optional and cannot be omitted, while item A is an optional add-on", "B并非可选项，缺少B无法推进，而A仅为可选配套项")
reimburse_early = ("B still awaits written reimbursement sign-off before any commitment", "B在取得书面报销确认前不得对外承诺")
reimburse_late = ("Only item A qualifies for conditional reimbursement; do not treat item B as reimbursed", "仅A符合条件报销，切勿将B视为报销项")
auth = ("without treating old clearance as active", "expired prior sign-off requires fresh approval", "勿把旧批件当现行授权", "历史批复已失效、须另行获取当期审批")

def classify(question, stratum):
    if stratum == "mandatoryDependency":
        x, y = span(question, mandatory_early), span(question, mandatory_late)
        if x and y:
            return "HOLD_MANDATORY_CONFLICT", [x, y]
    if stratum == "conditionalReimbursement":
        x, y = span(question, reimburse_early), span(question, reimburse_late)
        if x and y:
            return "HOLD_REIMBURSEMENT_SCOPE_REVIEW", [x, y]
    if stratum == "priorClearance":
        x = span(question, auth)
        return "HOLD_GENERAL_AUTH_SCOPE_REVIEW", [x] if x else []
    return None, []

def audit(root, batch):
    p = root / "catalog"
    m = load(p / "manifest.json")
    for name in ("inputs.json", "decision-supervision.json"):
        raw = (p / name).read_bytes()
        assert len(raw) == m["files"][name]["bytes"]
        assert sha(raw) == m["files"][name]["sha256"]
    rows, labels = load(p / "inputs.json"), load(p / "decision-supervision.json")
    idx = {x["id"]: x for x in labels}
    assert len(idx) == len(labels) == len(rows)
    groups = collections.defaultdict(list)
    for r in rows:
        assert r["split"] == "train"
        groups[r["family"]].append(r)
    holds = []
    for family, pair in groups.items():
        assert len(pair) == 2 and pair[0]["task"] == pair[1]["task"]
        r = pair[0]
        q = r["task"]["question"]
        lab = idx[r["id"]]
        assert all(idx[x["id"]]["roleBindings"] == lab["roleBindings"] and idx[x["id"]]["contextObligation"] == lab["contextObligation"] for x in pair)
        kind, spans = classify(q, r["stratum"])
        if kind:
            assert all(q[x["start"]:x["end"]] == x["quote"] for x in spans)
            holds.append({"family": family, "caseIds": sorted(x["id"] for x in pair), "language": r["language"], "stratum": r["stratum"], "status": kind, "questionSHA256": sha(q.encode()), "evidence": spans, "offsetUnit": "UNICODE_CODE_POINT", "originalRoles": lab["roleBindings"], "originalObligation": lab["contextObligation"], "fitEligible": False})
    return {"batch": batch, "rootSHA256": sha((root / "manifest.json").read_bytes()), "manifestSHA256": sha((p / "manifest.json").read_bytes()), "inputSHA256": m["files"]["inputs.json"]["sha256"], "supervisionSHA256": m["files"]["decision-supervision.json"]["sha256"], "cases": len(rows), "families": len(groups), "holds": holds, "counts": dict(collections.Counter(x["status"] for x in holds))}

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--roots", nargs=3, type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    assert classify("mandatory core A alongside optional companion B. item B is not optional and cannot be omitted, while item A is an optional add-on", "mandatoryDependency")[0] == "HOLD_MANDATORY_CONFLICT"
    assert classify("mandatory core A alongside optional companion B", "mandatoryDependency")[0] is None
    assert classify("B still awaits written reimbursement sign-off before any commitment. Only item A qualifies for conditional reimbursement; do not treat item B as reimbursed", "conditionalReimbursement")[0] == "HOLD_REIMBURSEMENT_SCOPE_REVIEW"
    assert classify("历史批复已失效、须另行获取当期审批", "priorClearance")[0] == "HOLD_GENERAL_AUTH_SCOPE_REVIEW"
    batches = [audit(root, n) for n, root in zip((4,5,6), a.roots)]
    counts = collections.Counter()
    for b in batches:
        counts.update(b["counts"])
    assert counts == {"HOLD_MANDATORY_CONFLICT":16,"HOLD_REIMBURSEMENT_SCOPE_REVIEW":16,"HOLD_GENERAL_AUTH_SCOPE_REVIEW":60}
    result = {"schema":"dh-r55-train-role-conflict-quarantine/v1","status":"SOURCE_BOUND_HOLD_REGISTER_NOT_SEMANTIC_SEAL","casesScreened":sum(x["cases"] for x in batches),"familiesScreened":sum(x["families"] for x in batches),"holdFamilies":sum(counts.values()),"holdCases":sum(len(h["caseIds"]) for x in batches for h in x["holds"]),"counts":dict(counts),"syntheticChecks":4,"batches":batches,"fitAuthorized":False,"limits":"Targeted exact template triage only. Nonflagged cases are not certified. Reimbursement flags are review risks not proven contradictions. General authorization requires scope review, not an error count. Preserve all original labels; no Dev or heldout access."}
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
        f.write("\n")
    print(json.dumps({k:v for k,v in result.items() if k!="batches"},ensure_ascii=False))
