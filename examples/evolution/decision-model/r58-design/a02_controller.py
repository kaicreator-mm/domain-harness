"""A02 controller entry: request stdin is untrusted, deployment configuration is trusted.
No real authorization is bundled. The operator must pin independently accepted
policy via trusted service configuration; never expose environment/argv control
to a request producer. No filesystem data access, fit, or redistribution.
"""
import json
import os
import sys
import hmac
from pathlib import Path
from a02_admission import authorize, canonical, digest, deny, valid_hash

HERE = Path(__file__).resolve().parent
MAX_REQUEST = 8192
MAX_CONTROL_FILE = 262144
REGISTRY_DIGEST = "83c9c0e05cd2d6aec89a67a8c3e71cb30a30ee6c6664d95defca920c1f60e9b2"
MANIFEST_DIGEST = "8262e961ff3e686f2c36f12723ca323ae3010721efd0be59b945e852f3adbc7c"
DEPENDENCY_DIGEST = "3b8c7de01b9f0fae25c927c2caabc90a527ae3cfef5ea29274b5b14f2488abcb"

def unique_pairs(pairs):
    out = {}
    for k,v in pairs:
        if k in out:
            raise ValueError("duplicate JSON field")
        out[k] = v
    return out

def strict_json(raw, limit):
    if len(raw) > limit:
        raise ValueError("JSON limit")
    def no_constant(x):
        raise ValueError("invalid JSON constant")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_pairs,
                      parse_constant=no_constant)

def read_control(path):
    with Path(path).open("rb") as f:
        return strict_json(f.read(MAX_CONTROL_FILE + 1), MAX_CONTROL_FILE)

def decide(raw, registry, frozen, dependency, *, config):
    """config is exclusively controller-owned, never derived from raw or a request."""
    try:
        req = strict_json(raw, MAX_REQUEST)
        if not isinstance(registry, dict) or not hmac.compare_digest(digest(registry), REGISTRY_DIGEST):
            return deny("controller registry pin")
        if (frozen.get("status") != "FROZEN_APPROVED_EXACT" or
            frozen.get("manifestDigest") != MANIFEST_DIGEST or
            digest(frozen["manifest"]) != MANIFEST_DIGEST or
            frozen["manifest"]["unitId"] != "A02" or
            frozen["reviewReceipt"]["verdict"] != "APPROVE_EXACT_MANIFEST" or
            frozen["reviewReceipt"]["role"] != "INDEPENDENT_NON_IMPLEMENTER"):
            return deny("controller manifest pin")
        dep_body = {k:v for k,v in dependency.items() if k != "receiptDigest"}
        if (dependency.get("receiptDigest") != DEPENDENCY_DIGEST or
            digest(dep_body) != DEPENDENCY_DIGEST or
            dependency.get("unitId") != "A01" or
            dependency.get("disposition") != "DELIVERED_ARTIFACT" or
            frozen["contract"]["dependencyReceiptDigest"] != DEPENDENCY_DIGEST):
            return deny("controller dependency pin")
        pin = config.get("policyDigest")
        policy = config.get("policy")
        if not valid_hash(pin) or not isinstance(policy, dict):
            return deny("controller authority not installed")
        if policy.get("manifestDigest") != MANIFEST_DIGEST or policy.get("dependencyReceiptDigest") != DEPENDENCY_DIGEST:
            return deny("controller policy context")
        review = policy.get("review")
        if not isinstance(review, dict) or review.get("issue") != 1847 or review.get("pr") != 1855:
            return deny("controller review context")
        result = authorize(registry, req, trusted_policy=policy, trusted_policy_digest=pin)
        if not result["allowed"]:
            return result
        return {**result,"manifestDigest":MANIFEST_DIGEST,"dependencyReceiptDigest":DEPENDENCY_DIGEST,
                "registryDigest":REGISTRY_DIGEST,"dataRead":False,"newFit":False}
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        return deny("invalid control or request")

def main():
    # Only stdin carries request. No paths, authority, or pin accepted in request or argv.
    if len(sys.argv) != 1:
        return deny("unexpected controller arguments")
    try:
        registry = read_control(HERE / "a02-registry.json")
        frozen = read_control(HERE / "a02-frozen-manifest.json")
        dependency = read_control(HERE / "a01-unit-acceptance.json")
        pin = os.environ.get("DH_R58_A02_TRUSTED_POLICY_SHA256")
        path = os.environ.get("DH_R58_A02_TRUSTED_POLICY_FILE")
        # Explicit deployment trust root; no default bundled policy and no auto-discovery.
        config = {"policyDigest":pin,"policy":read_control(path) if pin and path else None}
        return decide(sys.stdin.buffer.read(MAX_REQUEST + 1),registry,frozen,dependency,config=config)
    except (OSError, ValueError, TypeError, RecursionError):
        return deny("controller configuration unavailable")

if __name__ == "__main__":
    print(json.dumps(main(),sort_keys=True))
