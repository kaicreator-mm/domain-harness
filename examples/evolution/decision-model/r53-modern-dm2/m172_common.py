import json
def messages(x):
 v={"language":x["task"]["language"],"question":x["task"]["question"],"sourceNotes":x["notes"],"roleCandidates":x["roles"],"actualPreviewEvidence":x["execution"]["projection"]["residualInput"]["evidence"]}
 return [{"role":"system","content":"Read-only planning. Determine the independent downstream condition using the record for the target title, not budget eligibility. Select one conditionState (MISSING, SATISFIED, UNCERTAIN) and one actionIntent (OBTAIN, VERIFY_FILE, RESOLVE_STATUS). Obtain missing evidence, verify and file existing evidence, resolve uncertain status with the issuing authority before downstream review. Return JSON only."},{"role":"user","content":json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"))}]
