"""Bounded R5.8 purpose-level admission gate.
Trust boundary: a controller supplies the SHA-256 of an independently reviewed,
immutable policy from its own trusted configuration, not from a data request.
No trusted policy is shipped authorizing real admission in this delta.
The gate returns a disposition, never opens files, trains, or changes custody.
"""
import hashlib
import hmac
import json

KEYS = ("assetId", "version", "scopeId", "purpose", "split")
MATCH = KEYS + ("sha256", "contractDigest", "sourceCommitOrDriveId")
FIELDS = MATCH + ("sourceManifestDigest", "rightsDisposition", "familyNamespace",
                  "lineage", "consumptionHistory", "referenceCustodian",
                  "admissionStatus", "limitations", "custody", "verificationReceipt")

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def valid_hash(x):
    return isinstance(x, str) and len(x) == 64 and all(c in "0123456789abcdef" for c in x)

def deny(reason):
    return {"allowed": False, "disposition": "QUARANTINED", "reason": reason}

def authorize(registry, request, *, trusted_policy=None, trusted_policy_digest=None):
    """Caller must isolate controller configuration from request-controlled data."""
    if not isinstance(registry, dict) or registry.get("schema") != "dh-r58-registry/v1":
        return deny("registry schema")
    if not isinstance(request, dict) or set(request) != set(MATCH):
        return deny("request shape")
    if any(not isinstance(request[k], str) or not request[k] for k in MATCH):
        return deny("request identity")
    if request["split"] != "train" or request["purpose"] != "TRAIN_ONLY_REUSE_VERIFICATION":
        return deny("unsupported purpose/split")
    assets = registry.get("assets")
    if not isinstance(assets, list) or any(not isinstance(a, dict) for a in assets):
        return deny("registry entries")
    rows = [a for a in assets if all(a.get(k) == request[k] for k in KEYS)]
    if len(rows) != 1:
        return deny("unknown or ambiguous asset")
    a = rows[0]
    if any(k not in a or a[k] in (None, "", [], {}) for k in FIELDS):
        return deny("incomplete registry")
    if any(a[k] != request[k] for k in MATCH):
        return deny("identity mismatch")
    if a["version"] != a["sourceCommitOrDriveId"]:
        return deny("source mapping")
    if not all(valid_hash(a[k]) for k in ("sha256", "contractDigest", "sourceManifestDigest")):
        return deny("digest format")
    if a["admissionStatus"] not in ("VERIFIED_SEMANTICS", "ADMITTED_SCOPED"):
        return deny("asset state")
    if not isinstance(a["custody"], dict) or a["custody"].get("protectedSplitsRead") is not False:
        return deny("custody")
    v = a["verificationReceipt"]
    if not isinstance(v, dict) or v.get("byteSha256") != a["sha256"] or not valid_hash(v.get("manifestDigest")):
        return deny("verification receipt")
    if not isinstance(trusted_policy, dict) or not valid_hash(trusted_policy_digest):
        return deny("trusted controller policy absent")
    try:
        actual = digest(trusted_policy)
        registry_digest = digest(registry)
    except (TypeError, ValueError):
        return deny("noncanonical authority")
    if not hmac.compare_digest(actual, trusted_policy_digest):
        return deny("authority digest mismatch")
    if trusted_policy.get("schema") != "dh-r58-reviewed-admission-policy/v1" or trusted_policy.get("registryDigest") != registry_digest:
        return deny("policy/registry binding")
    review = trusted_policy.get("review")
    if not isinstance(review, dict) or review.get("verdict") != "ACCEPT_SCOPED" or review.get("role") != "INDEPENDENT_NON_IMPLEMENTER" or not isinstance(review.get("comment"), int) or review["comment"] <= 0:
        return deny("independent authority")
    grants = trusted_policy.get("grants")
    if not isinstance(grants, list) or any(not isinstance(g, dict) for g in grants):
        return deny("grant shape")
    matched = [g for g in grants if g.get("request") == request]
    if len(matched) != 1:
        return deny("no exact grant")
    g = matched[0]
    if g.get("manifestDigest") != v["manifestDigest"] or g.get("verificationReceiptDigest") != digest(v) or g.get("disposition") != "ADMITTED_SCOPED":
        return deny("grant evidence")
    return {"allowed": True, "disposition": "ADMITTED_SCOPED", "purpose": request["purpose"],
            "split": request["split"], "authorityDigest": trusted_policy_digest,
            "reviewComment": review["comment"], "assetKey": [request[k] for k in KEYS],
            "fitAuthorized": False, "redistributionAuthorized": False}
