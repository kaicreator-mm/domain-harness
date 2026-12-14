"""R5.8 A02 train-only byte and schema verifier. Not an admission authority.
Controller must independently verify approved exact manifest before invoking on asset.
No reference archive, evaluation data, network or model execution.
"""
import hashlib
import json
import math
import sys
from pathlib import Path

SCOPE = "r5.1.dm1.tabular-risk/v1"
SHA = "27ca83693f5947809b234e80cb23503e0187e6fc013f3c93dd55843285800575"
CONSUMED = "c3345b52ffdde1985e9886c1889d6932a70237da8f18965f4e9c49602003a770"
FIELDS = {"temperature", "vibration", "load", "age"}
ACTIONS = ("MONITOR", "INSPECT", "ASK")

def require(ok, why):
    if not ok:
        raise ValueError(why)

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()).hexdigest()

def verify(raw, expected_sha, expected_consumed):
    require(hashlib.sha256(raw).hexdigest() == expected_sha, "byte identity")
    d = json.loads(raw)
    require(d["schema"] == "D1-train-export/v1" and d["scopeId"] == SCOPE, "scope/schema")
    require(d["nestedFamilies"] == [24, 48], "nested families")
    order = d["familyOrder"]
    require(len(order) == len(set(order)) == 48 and all(isinstance(x, str) and x for x in order), "family roster")
    require(not d["pairwise"] and not d["candidateCosts"], "unexpected objective")
    prefix = set(order[:24])
    for key, total, first in (("binaryOutcome", 224, 112), ("costRegression", 648, 324)):
        rows = d[key]
        binary = key == "binaryOutcome"
        require(len(rows) == total, "row count")
        seen = set()
        for r in rows:
            require(set(r) == ({"family", "features", "id", "label"} if binary else {"family", "features", "id", "label", "action"}), "row shape")
            require(r["family"] in order and isinstance(r["id"], str) and bool(r["id"]), "row lineage")
            identity = (r["id"], r.get("action"))
            require(identity not in seen, "duplicate row/action")
            seen.add(identity)
            fields = FIELDS if binary else FIELDS | {"action_" + a for a in ACTIONS}
            v = r["features"]
            require(set(v) == fields and all(type(v[k]) in (int, float) and math.isfinite(v[k]) and 0 <= v[k] <= 1 for k in fields), "feature domain")
            if binary:
                require(type(r["label"]) in (int, float) and r["label"] in (0, 1), "binary label")
            else:
                require(r["action"] in ACTIONS and [v["action_" + a] for a in ACTIONS] == [int(r["action"] == a) for a in ACTIONS], "action binding")
                require(type(r["label"]) in (int, float) and r["label"] in (0, 2, 3, 8), "cost label")
        require(len([r for r in rows if r["family"] in prefix]) == first, "nested row count")
    used = [r for r in d["binaryOutcome"] if r["family"] in prefix]
    require(digest(used) == expected_consumed, "historical consumption identity")
    return {"byteSha256": expected_sha, "scopeId": SCOPE, "families": 48, "binaryRows": 224, "costRows": 648, "prefixBinaryRows": 112, "consumptionDigest": expected_consumed, "admission": False, "crossSplitEvidence": "HISTORICAL_CUSTODIAN_ATTESTATION_REQUIRED"}

def verify_pinned(path):
    with Path(path).open("rb") as f:
        raw = f.read(189831)
    require(len(raw) == 189830, "byte length")
    return verify(raw, SHA, CONSUMED)

if __name__ == "__main__":
    print(json.dumps(verify_pinned(sys.argv[1]), sort_keys=True))
