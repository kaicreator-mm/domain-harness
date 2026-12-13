from a02_admission import *
import copy
def run(registry):
    a=registry["assets"][0]
    req={k:a[k] for k in MATCH}
    # No actual admission: positive fixture is synthetic, isolated, never persisted as authority.
    assert not authorize(registry,req)["allowed"]
    fixture=copy.deepcopy(registry)
    f=fixture["assets"][0]
    f["assetId"]="SYNTHETIC-FIXTURE"
    reqf={k:f[k] for k in MATCH}
    policy={"schema":"dh-r58-reviewed-admission-policy/v1","registryDigest":digest(fixture),
            "review":{"role":"INDEPENDENT_NON_IMPLEMENTER","verdict":"ACCEPT_SCOPED","comment":1},
            "grants":[{"request":reqf,"manifestDigest":f["verificationReceipt"]["manifestDigest"],
                       "verificationReceiptDigest":digest(f["verificationReceipt"]),"disposition":"ADMITTED_SCOPED"}]}
    pin=digest(policy)
    checks=["real registry denies without trusted policy"]
    def check(name, result, expected=False):
        assert result["allowed"] is expected, name
        checks.append(name)
    check("synthetic exact grant",authorize(fixture,reqf,trusted_policy=policy,trusted_policy_digest=pin),True)
    for key in MATCH:
        x=dict(reqf);x[key]="WRONG"
        check("wrong "+key,authorize(fixture,x,trusted_policy=policy,trusted_policy_digest=pin))
    check("wrong authority digest",authorize(fixture,reqf,trusted_policy=policy,trusted_policy_digest="0"*64))
    forged=copy.deepcopy(policy);forged["review"]["comment"]=2
    check("forged policy",authorize(fixture,reqf,trusted_policy=forged,trusted_policy_digest=pin))
    wrong=copy.deepcopy(fixture);wrong["assets"][0]["custody"]["protectedSplitsRead"]=True
    check("custody violation",authorize(wrong,reqf,trusted_policy=policy,trusted_policy_digest=pin))
    dup=copy.deepcopy(fixture);dup["assets"].append(copy.deepcopy(f))
    check("ambiguous registry",authorize(dup,reqf,trusted_policy=policy,trusted_policy_digest=pin))
    bad=copy.deepcopy(policy);bad["review"]["role"]="IMPLEMENTER"
    check("self review denied",authorize(fixture,reqf,trusted_policy=bad,trusted_policy_digest=digest(bad)))
    bad=copy.deepcopy(policy);bad["grants"][0]["verificationReceiptDigest"]="0"*64
    check("wrong verification receipt",authorize(fixture,reqf,trusted_policy=bad,trusted_policy_digest=digest(bad)))
    check("fixture authority not real asset",authorize(registry,req,trusted_policy=policy,trusted_policy_digest=pin))
    return checks

if __name__ == '__main__':
    from pathlib import Path
    print(json.dumps(run(json.loads(Path(__file__).with_name('a02-registry.json').read_text()))))
