"""R5.8 design-only structural and accounting reference tests; not runtime authority."""
import json, pathlib, sys, hashlib
from collections import Counter
def require(ok,msg):
    if not ok: raise AssertionError(msg)
DELIVERED={"DELIVERED_ARTIFACT","DELIVERED_NEGATIVE","DELIVERED_POSITIVE"}
def graph(units):
    ids={u["id"] for u in units}
    require(len(ids)==len(units),"duplicate unit")
    require(all(set(u["depends"])<=ids and u["id"] not in u["depends"] for u in units),"invalid dependency")
    order=[]
    while len(order)<len(units):
        ready=sorted(u["id"] for u in units if u["id"] not in order and set(u["depends"])<=set(order))
        require(bool(ready),"cycle")
        order+=ready
    return order
def receipt_ok(r, expected):
    # Illustrative logical checks; actual cryptographic review and evidence authentication remain separate.
    if any(r.get(k)!=expected[k] for k in ("unitId","scopeId","contractDigest","sourceHead")):return False
    if not all(r.get(k) for k in ("evidenceDigest","artifactPins","reviewReceipt")):return False
    if r.get("disposition") not in DELIVERED:return False
    if not r.get("reviewAccepted") or not r.get("applicableDependenciesSatisfied"):return False
    if r.get("refusedOperation") or r.get("missingRequiredEvidence") or r.get("unknownScope"):return False
    if r["disposition"]=="DELIVERED_POSITIVE":
        return r.get("actualMeasuredPass") is True and r.get("capabilityVerdict")=="SCOPED_POSITIVE"
    if r["disposition"]=="DELIVERED_NEGATIVE":
        return r.get("actualCompletedComparison") is True and r.get("capabilityVerdict")=="NOT_QUALIFIED"
    return r.get("verifiedApplicableArtifact") is True and r.get("capabilityVerdict")!="QUALIFIED"
def data_ok(a, target):
    if a.get("admissionStatus")!="ADMITTED_SCOPED":return False
    if not all(a.get(k) for k in ("assetId","version","sha256","sourceManifestDigest","familyNamespace","lineage","consumptionHistory")):return False
    if a.get("rightsDisposition")!="PERMITTED" or not a.get("bytesVerified") or not a.get("semanticsVerified"):return False
    if any(a.get(k)!=target[k] for k in ("scopeId","contractDigest","purpose","split")):return False
    if a.get("familyOverlap") is not False or a.get("historyKnown") is not True:return False
    if target["split"]=="INDEPENDENT_TEST":
        return a.get("referenceCustodian")=="INDEPENDENT" and a.get("implementerRawRead") is False and a.get("adaptiveExposure") is False and a.get("protocolReusePermitted") is True
    return True
def count_receipts(receipts, expected):
    # Conflicting or duplicate identities cannot inflate counts.
    grouped={}
    for r in receipts:
        if r.get("unitId") not in expected:continue
        grouped.setdefault(r["unitId"],[]).append(r)
    accepted=set()
    for uid,rs in grouped.items():
        unique={json.dumps(r,sort_keys=True) for r in rs}
        if len(unique)==1 and receipt_ok(rs[0],expected[uid]):accepted.add(uid)
    return accepted
def main():
    x=json.load(sys.stdin); p=x["proposal"]; d=x["canonical"]; units=p["tracks"]["research"]["units"]
    tests=[]
    def check(name,cond):
        require(cond,name);tests.append(name)
    check("draft_no_authority",p["status"]=="DRAFT_NOT_ACTIVE" and all(p["activation"][k] is False for k in ("active","dispatch","qualification","production","release")))
    check("baseline_pins",p["base"]["head"]==x["sourceHead"] and p["base"]["canonicalBlob"]==x["canonicalBlob"])
    n=d["nodes"]; check("canonical_68",len(n)==68)
    check("static_114",sum(len(q["depends"]) for q in n)==114)
    complete={q["id"] for q in n if q["status"].startswith("COMPLETE")}
    terminal=complete|{q["id"] for q in n if q["status"].startswith("DONE_DISPOSITION")}
    check("legacy_counts",len(complete)==47 and len(terminal)==48 and sum(q["role"]=="DM2" and q["id"] in complete for q in n)==12)
    order=graph(units); check("research_dag_acyclic",len(order)==11)
    check("fixed_denominator",p["tracks"]["research"]["denominator"]==11 and all(u["status"]=="PENDING_REVIEW_NO_CREDIT" for u in units))
    mapping=Counter(k for u in units for k in u["legacy"])
    open_ids={q["id"] for q in n}-terminal
    check("all_twenty_open_legacy_mapped_once",set(mapping)==open_ids and all(v==1 for v in mapping.values()) and len(mapping)==20)
    check("no_preaccepted_research",p["tracks"]["research"]["initial"]=={"acceptedPositive":0,"acceptedNegative":0,"acceptedArtifact":0,"terminalIncomplete":0,"pending":11})
    check("final_review_no_self_cycle",units[-1]["id"]=="Z01" and "Z01" not in units[-1]["depends"])
    check("existing_inventory_not_double_counted",p["data"]["knownInventory"]["initial5400IncludedIn37800"] and p["data"]["knownInventory"]["externalAdmittedRecorded"]==0)
    e=dict(unitId="B01",scopeId="scope",contractDigest="c",sourceHead="h")
    good=dict(e,evidenceDigest="d",artifactPins=["p"],reviewReceipt="r",reviewAccepted=True,applicableDependenciesSatisfied=True,disposition="DELIVERED_ARTIFACT",verifiedApplicableArtifact=True,capabilityVerdict="NOT_QUALIFIED")
    check("valid_artifact_logical_fixture",receipt_ok(good,e))
    for key,value in [("sourceHead","wrong"),("scopeId","wrong"),("contractDigest","wrong"),("evidenceDigest",""),("reviewReceipt",""),("reviewAccepted",False),("applicableDependenciesSatisfied",False),("refusedOperation",True),("missingRequiredEvidence",True),("unknownScope",True),("capabilityVerdict","QUALIFIED"),("disposition","TERMINAL_INCOMPLETE")]:
        check("reject_receipt_"+key,not receipt_ok(dict(good,**{key:value}),e))
    neg=dict(good,disposition="DELIVERED_NEGATIVE",actualCompletedComparison=True)
    check("negative_experiment_is_deliverable_not_qualified",receipt_ok(neg,e))
    check("missing_execution_not_negative_success",not receipt_ok(dict(neg,actualCompletedComparison=False),e))
    check("positive_requires_measured_pass",not receipt_ok(dict(good,disposition="DELIVERED_POSITIVE",capabilityVerdict="SCOPED_POSITIVE"),e))
    check("duplicate_receipt_counts_once",len(count_receipts([good,good],{"B01":e}))==1)
    check("conflicting_receipt_counts_zero",len(count_receipts([good,dict(good,evidenceDigest="other")],{"B01":e}))==0)
    target=dict(scopeId="scope",contractDigest="c",purpose="eval",split="INDEPENDENT_TEST")
    asset=dict(target,assetId="a",version="1",sha256="s",sourceManifestDigest="m",familyNamespace="f",lineage=["l"],consumptionHistory=["unused"],admissionStatus="ADMITTED_SCOPED",rightsDisposition="PERMITTED",bytesVerified=True,semanticsVerified=True,familyOverlap=False,historyKnown=True,referenceCustodian="INDEPENDENT",implementerRawRead=False,adaptiveExposure=False,protocolReusePermitted=True)
    check("valid_data_logical_fixture",data_ok(asset,target))
    for key,value in [("admissionStatus","VERIFIED_BYTES"),("rightsDisposition","UNKNOWN"),("semanticsVerified",False),("scopeId","wrong"),("contractDigest","wrong"),("purpose","train"),("split","DEV"),("familyOverlap",True),("historyKnown",False),("referenceCustodian","IMPLEMENTER"),("implementerRawRead",True),("adaptiveExposure",True),("protocolReusePermitted",False)]:
        check("reject_data_"+key,not data_ok(dict(asset,**{key:value}),target))
    # These flags never grant product permission; legacy qualification is out of this design checker.
    check("research_does_not_mutate_legacy",x["canonicalDigestBefore"]==x["canonicalDigestAfter"])
    print(json.dumps({"schema":"dh-r58-design-self-check/v1","status":"PASS_DESIGN_ONLY","checks":len(tests),"tests":tests,"researchUnits":len(units),"researchEdges":sum(len(u["depends"]) for u in units),"topologicalOrder":order,"mappedLegacyOpen":len(mapping),"legacyCompleted":len(complete),"legacyTerminal":len(terminal),"newResearchCredit":0,"activation":False,"production":False,"limits":"Logical fixture tests and actual structural reconciliation only; no authenticated runtime admission, independent design review or model quality claim."},indent=2))
if __name__=="__main__":main()
