from a02_controller import *
from a02_admission import MATCH
import copy
def run(registry, frozen, dep):
    req = {k:registry["assets"][0][k] for k in MATCH}
    raw = lambda x: canonical(x)
    checks = []
    def check(name, response, want=False):
        assert response["allowed"] is want, (name,response)
        checks.append(name)
    check("real registry default deny", decide(raw(req),registry,frozen,dep,config={}))
    check("request cannot supply policy", decide(raw(dict(req,policyDigest="0"*64)),registry,frozen,dep,config={}))
    check("duplicate key rejected", decide(b'{"assetId":"a","assetId":"b"}',registry,frozen,dep,config={}))
    check("oversized request rejected", decide(b' '*8193,registry,frozen,dep,config={}))
    check("nonfinite JSON rejected", decide(b'{"x":NaN}',registry,frozen,dep,config={}))
    r = copy.deepcopy(registry);r["assets"][0]["custody"]["protectedSplitsRead"]=True
    check("registry mutation rejected",decide(raw(req),r,frozen,dep,config={}))
    f = copy.deepcopy(frozen);f["manifest"]["items"].pop()
    check("manifest mutation rejected",decide(raw(req),registry,f,dep,config={}))
    a = copy.deepcopy(dep);a["disposition"]="HOLD"
    check("dependency mutation rejected",decide(raw(req),registry,frozen,a,config={}))
    # Synthetic fixture only: never authorize the real registry with fabricated review.
    fixture=copy.deepcopy(registry);fixture["assets"][0]["assetId"]="SYNTHETIC-CONTROLLER-FIXTURE"
    row=fixture["assets"][0];request={k:row[k] for k in MATCH}
    globals0=decide.__globals__;saved=globals0["REGISTRY_DIGEST"]
    globals0["REGISTRY_DIGEST"]=digest(fixture)
    try:
        policy={"schema":"dh-r58-reviewed-admission-policy/v1","registryDigest":digest(fixture),
                "manifestDigest":MANIFEST_DIGEST,"dependencyReceiptDigest":DEPENDENCY_DIGEST,
                "review":{"issue":1847,"pr":1855,"comment":1,"role":"INDEPENDENT_NON_IMPLEMENTER","verdict":"ACCEPT_SCOPED"},
                "grants":[{"request":request,"manifestDigest":MANIFEST_DIGEST,
                           "verificationReceiptDigest":digest(row["verificationReceipt"]),"disposition":"ADMITTED_SCOPED"}]}
        config={"policy":policy,"policyDigest":digest(policy)}
        check("synthetic exact controller grant",decide(raw(request),fixture,frozen,dep,config=config),True)
        check("real asset not authorized by fixture grant",decide(raw(req),fixture,frozen,dep,config=config))
        check("wrong trusted pin denied",decide(raw(request),fixture,frozen,dep,config=dict(config,policyDigest="0"*64)))
        wrong=copy.deepcopy(policy);wrong["dependencyReceiptDigest"]="0"*64
        check("wrong policy dependency denied",decide(raw(request),fixture,frozen,dep,config={"policy":wrong,"policyDigest":digest(wrong)}))
        wrong=copy.deepcopy(policy);wrong["review"]["issue"]=1
        check("wrong review context denied",decide(raw(request),fixture,frozen,dep,config={"policy":wrong,"policyDigest":digest(wrong)}))
        wrong=copy.deepcopy(request);wrong["purpose"]="TRAIN"
        check("new fit denied",decide(raw(wrong),fixture,frozen,dep,config=config))
        check("caller path rejected",decide(raw(dict(request,path="/tmp/x")),fixture,frozen,dep,config=config))
    finally:globals0["REGISTRY_DIGEST"]=saved
    check("actual registry remains denied",decide(raw(req),registry,frozen,dep,config={}))
    return checks

if __name__ == '__main__':
    print(json.dumps(run(read_control(HERE/'a02-registry.json'),read_control(HERE/'a02-frozen-manifest.json'),read_control(HERE/'a01-unit-acceptance.json'))))
