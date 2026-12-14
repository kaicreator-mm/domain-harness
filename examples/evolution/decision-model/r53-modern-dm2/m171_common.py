import json
import m154_mc03 as mc
COMMON="Read-only Catalog planning. A/甲 and B/乙 are separate titles. Budget preview is not downstream authorization. Determine independent condition from policy and record, not preview status: SATISFIED when valid evidence exists for target, MISSING when explicitly absent, UNCERTAIN when presence is unresolved. Select distinct policy and observation IDs, target and responsible owner. Action: one short specific sentence under 200 characters in requested language, no source IDs, numbers or currency. Native host renders budget status and rejected-request remediation."
def visible(x):
 return {"language":x["task"]["language"],"question":x["task"]["question"],"sourceNotes":x["notes"],"roleCandidates":x["roles"],"actualPreviewEvidence":x["execution"]["projection"]["residualInput"]["evidence"]}
def messages(x):
 return [{"role":"system","content":COMMON},{"role":"user","content":mc.canon(visible(x))}]
def schema(x):
 src=[n["id"] for n in x["notes"]]
 p={"target":{"enum":["A","B"]},"ruleSource":{"enum":src},"observationSource":{"enum":src},"conditionState":{"enum":["MISSING","SATISFIED","UNCERTAIN"]},"owner":{"enum":x["roles"]},"action":{"type":"string"}}
 return {"type":"object","properties":p,"required":list(p),"additionalProperties":False}
