"""R5.2 scoped synthetic queue data adapter. Bind immutable reference before fit."""
from pathlib import Path
import json
from legal_queue_adapter import project_legal
def project_scoped(c,root,fields,digest,sha):
    root=Path(root)
    def read(n):return json.loads((root/n).read_bytes())
    m=read("reference-manifest.json");reg=read("registration.json")
    if c["scopeId"]!="r5.2.dm1.queue-allocation/v1" or m["schema"]!="r52-queue-reference/v1" or m["scopeId"]!=c["scopeId"] or reg["scopeId"]!=c["scopeId"] or m["registrationSha256"]!=sha(root/"registration.json") or m["trainSha256"]!=c["dataSha256"] or m["trainSha256"]!=sha(root/"train-export.json") or c["recipe"] not in reg["recipes"] or m["configSha256"][str(c["families"])]!=digest(c):raise ValueError("scoped registration/reference/config identity")
    if reg["contract"]!={k:c[k] for k in ["fields","flags","actions","costs"]}:raise ValueError("native contract")
    d=read("train-export.json")
    if d["schema"]!="r52-queue-train/v1" or d["scopeId"]!=c["scopeId"]:raise ValueError("scope data")
    # Reuse the exact legal-only projection, not a separate training implementation.
    legacy=dict(c,source="TECHNICAL_LEGAL_QUEUE_FIXTURE",scopeId="dm1.technical.queue-legal-allocation/v1")
    projection=dict(d,schema="dm1-technical-legal-queue/v1",scopeId=legacy["scopeId"])
    x,used,meta=project_legal(legacy,projection,fields,digest)
    return x,used,{**meta,"status":"SCOPED_FROZEN_SYNTHETIC_REFERENCE","referenceManifestSha256":sha(root/"reference-manifest.json"),"registrationSha256":sha(root/"registration.json"),"trainSha256":m["trainSha256"]}
