"""Focused R5.8 design logical fixtures, NOT an authenticated runtime guard."""
import json,sys,hashlib
from collections import defaultdict
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def seal(x):
    return dict(x,receiptDigest=digest(x))
def key(x):return tuple(x[k] for k in ("itemId","scopeId","contractDigest"))
def leaves(manifest,records):
    md=digest(manifest); expected={key(i):i for i in manifest["items"]}
    if not expected or len(expected)!=len(manifest["items"]):return None
    groups=defaultdict(dict)
    for r in records:
        if r.get("manifestDigest")!=md or r.get("unitId")!=manifest["unitId"]:return None
        k=key(r)
        if k not in expected:return None
        if digest({a:b for a,b in r.items() if a!="receiptDigest"})!=r["receiptDigest"]:return None
        groups[k][r["receiptDigest"]]=r
    active={}
    for k,item in expected.items():
        g=groups[k]
        if not g:return None
        parents={r.get("supersedes") for r in g.values() if r.get("supersedes")}
        if not parents<=g.keys():return None
        roots=[r for r in g.values() if not r.get("supersedes")]
        if len(roots)!=1 or roots[0]["revision"]!=1:return None
        for r in g.values():
            if r.get("supersedes"):
                if r["revision"]!=g[r["supersedes"]]["revision"]+1 or not r.get("reviewedReason"):return None
        tips=set(g)-parents
        if len(tips)!=1:return None
        r=g[next(iter(tips))]
        if not r.get("reviewAccepted") or not r.get("evidenceDigest") or r.get("missingRequired") or r.get("refused"):return None
        verdict=r.get("verdict")
        if verdict not in ("SCOPED_POSITIVE","NOT_QUALIFIED","NOT_VALIDATED"):return None
        cls=item["evidenceClass"]
        if cls=="ARTIFACT" and not r.get("verifiedArtifact"):return None
        if cls=="ACTUAL" and not r.get("actual"):return None
        if cls=="DISPOSITION" and not (r.get("actual") or (r.get("need") in ("OPTIONAL","NOT_APPLICABLE") and r.get("verifiedNoUse") and verdict=="NOT_VALIDATED")):return None
        active[k]=r["receiptDigest"]
    return active
def accept(manifest,records,unit_receipt):
    active=leaves(manifest,records)
    if active is None:return False
    return (unit_receipt.get("manifestDigest")==digest(manifest) and unit_receipt.get("unitId")==manifest["unitId"]
        and unit_receipt.get("activeItemReceiptDigests")==sorted(active.values())
        and unit_receipt.get("coverageDigest")==digest(sorted(active.values()))
        and unit_receipt.get("reviewAccepted") is True and unit_receipt.get("exitChecklistPassed") is True
        and unit_receipt.get("dependenciesSatisfied") is True
        and unit_receipt.get("disposition") in ("DELIVERED_ARTIFACT","DELIVERED_NEGATIVE","DELIVERED_POSITIVE"))
def edge_allowed(edge,artifact,limitation,action):
    if action=="EXECUTE":return artifact
    if action=="RECONCILE":return artifact or (limitation and edge["mode"]=="LIMITATION_RECONCILIATION_ALLOWED")
    if action=="ARCHIVE":return edge["mode"]=="ARCHIVE_OR_COMPLETE"
    if action=="COMPLETE_PREREQUISITE":return artifact
    return False
def final_state(states,review,dossier):
    if len(states)==10 and all(v.startswith("DELIVERED_") for v in states.values()) and review and dossier:return "DELIVERED_ARTIFACT"
    return "TERMINAL_INCOMPLETE" if dossier else "BLOCKED"
def main():
    p=json.load(sys.stdin); u=p["tracks"]["research"]["units"]; ec=p["tracks"]["research"]["edgeContracts"]; ac=p["accounting"]["unitAcceptance"]
    checks=[]
    def ck(n,b):
        if not b:raise AssertionError(n)
        checks.append(n)
    edges={(e["from"],e["to"]):e for e in ec}
    ck("exact_16_edge_contracts",len(edges)==len(ec)==16 and set(edges)=={(d,z["id"]) for z in u for d in z["depends"]})
    ck("all_11_item_templates",set(ac["items"])=={z["id"] for z in u} and all(len(v)>0 and all(i["required"] for i in v) for v in ac["items"].values()))
    for uid in ("E01","E04"):
        ck(uid+"_four_mandatory_purposes",{i["scopeSelector"] for i in ac["items"][uid]}=={"TEACHER","DIAGNOSIS","GRAY","FALLBACK"})
    m={"unitId":"E04","items":[dict(itemId=i["itemId"],scopeId=i["scopeSelector"],contractDigest="contract-"+i["scopeSelector"],evidenceClass=i["evidenceClass"]) for i in ac["items"]["E04"]]}
    def record(i,**extra):
        x=dict(unitId="E04",manifestDigest=digest(m),itemId=i["itemId"],scopeId=i["scopeId"],contractDigest=i["contractDigest"],revision=1,evidenceDigest="e-"+i["scopeId"],reviewAccepted=True,actual=True,verdict="NOT_QUALIFIED")
        x.update(extra);return seal(x)
    rs=[record(i) for i in m["items"]]
    def unit(rs):
        ds=sorted(r["receiptDigest"] for r in rs)
        return dict(unitId="E04",manifestDigest=digest(m),activeItemReceiptDigests=ds,coverageDigest=digest(ds),reviewAccepted=True,exitChecklistPassed=True,dependenciesSatisfied=True,disposition="DELIVERED_ARTIFACT")
    ck("single_scope_partial_no_credit",not accept(m,rs[:1],unit(rs[:1])))
    ck("multi_scope_complete_one_unit",accept(m,rs,unit(rs)))
    ck("duplicate_scope_receipt_idempotent",accept(m,rs+[rs[0]],unit(rs)))
    ck("unit_receipt_missing_item_rejected",not accept(m,rs,unit(rs[:-1])))
    ck("unit_review_missing_rejected",not accept(m,rs,dict(unit(rs),reviewAccepted=False)))
    ck("unit_dependency_missing_rejected",not accept(m,rs,dict(unit(rs),dependenciesSatisfied=False)))
    conflict=record(m["items"][0],evidenceDigest="different")
    ck("same_scope_conflict_blocks",not accept(m,rs+[conflict],unit(rs)))
    successor=record(m["items"][0],revision=2,supersedes=rs[0]["receiptDigest"],reviewedReason="correct pin")
    current=[successor]+rs[1:]
    ck("valid_scoped_successor_preserves_other_items",accept(m,rs+[successor],unit(current)))
    ck("old_unit_receipt_stale_after_successor",not accept(m,rs+[successor],unit(rs)))
    ck("successor_cannot_erase_other_obligation",not accept(m,[rs[0],successor]+rs[1:3],unit(current[:3])))
    cross=record(m["items"][1],revision=2,supersedes=rs[0]["receiptDigest"],reviewedReason="cross")
    ck("cross_scope_supersession_rejected",not accept(m,rs+[cross],unit(rs)))
    fork=record(m["items"][0],revision=2,supersedes=rs[0]["receiptDigest"],reviewedReason="fork",evidenceDigest="fork")
    ck("fork_rejected",not accept(m,rs+[successor,fork],unit(current)))
    missing=record(m["items"][0],actual=False,need="REQUIRED",verifiedNoUse=True,verdict="NOT_VALIDATED")
    ck("required_missing_not_negative",not accept(m,[missing]+rs[1:],unit([missing]+rs[1:])))
    optional=record(m["items"][0],actual=False,need="OPTIONAL",verifiedNoUse=True,verdict="NOT_VALIDATED")
    ck("verified_optional_disposition",accept(m,[optional]+rs[1:],unit([optional]+rs[1:])))
    refused=record(m["items"][0],refused=True)
    ck("refusal_not_delivered",not accept(m,[refused]+rs[1:],unit([refused]+rs[1:])))
    ck("artifact_edge_missing_blocks",not edge_allowed(edges["A02","L01"],False,True,"EXECUTE") and not edge_allowed(edges["A02","L01"],False,True,"RECONCILE") and not edge_allowed(edges["A02","L01"],False,True,"COMPLETE_PREREQUISITE"))
    for a,b in [("E04","E05"),("B01","X01"),("L01","X01"),("E05","X01")]:
        e=edges[a,b]
        ck(a+"_"+b+"_limitation_only",edge_allowed(e,False,True,"RECONCILE") and not edge_allowed(e,False,True,"EXECUTE") and not edge_allowed(e,False,True,"COMPLETE_PREREQUISITE"))
    ck("incomplete_archive_allowed",edge_allowed(edges["X01","Z01"],False,True,"ARCHIVE"))
    states={z["id"]:"DELIVERED_ARTIFACT" for z in u if z["id"]!="Z01"}
    ck("all_ten_and_review_final",final_state(states,True,True)=="DELIVERED_ARTIFACT")
    ck("one_incomplete_prevents_Z01_and_11",final_state(dict(states,L01="TERMINAL_INCOMPLETE"),True,True)=="TERMINAL_INCOMPLETE")
    ck("missing_review_no_final_credit",final_state(states,False,True)=="TERMINAL_INCOMPLETE")
    ck("missing_dossier_blocked",final_state(states,True,False)=="BLOCKED")
    ck("all_existing_source_pins_full",all(len(i["head"])==40 and len(i["blob"])==40 for i in p["inheritance"]["sourcePins"]) and all(len(i["head"])==40 for i in p["inheritance"]["sideBranches"]))
    ck("future_authenticated_runtime_tests_explicit",len(p["implementationAcceptanceTests"])>=6)
    ck("no_authority_no_credit",not any(p["activation"][k] for k in ("active","dispatch","qualification","production","release")) and p["tracks"]["research"]["initial"]["pending"]==11)
    print(json.dumps(dict(status="PASS_FOCUSED_DESIGN_FIXTURES",checks=len(checks),tests=checks,units=11,edges=16,newCredit=0,limits="Synthetic logical inputs, not authenticated review, data or production admission. Original 44 historical checks inherited; no historical experiment repeated."),indent=2))
if __name__=="__main__":main()
